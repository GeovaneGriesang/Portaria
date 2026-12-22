# -*- coding: utf-8 -*-
"""Atualizacao automatica: procura Boletins Internos novos no site do IFSul,
baixa, desmembra em atos individuais, ingere, versiona e publica no servidor.

Uso:
    py scripts/atualizar_boletins.py            # ciclo completo
    py scripts/atualizar_boletins.py --verificar  # so mostra o que ha de novo
    py scripts/atualizar_boletins.py --sem-deploy # tudo menos o envio ao servidor

Fluxo, para cada mes publicado e ainda ausente em public/portarias:
  1. baixa o PDF do boletim;
  2. confere no cabecalho se o periodo do boletim e mesmo o do mes esperado;
  3. roda dividir_boletim.py em modo validacao e so segue se nao houver ato
     sem titulo, sem assinatura ou com assinatura duplicada;
  4. roda dividir_boletim.py --escrever e confere PDFs gerados x indice;
  5. roda ingest_portarias.py (portarias e outros atos) do ano;
  6. commit de data/ e push;
  7. envia data/ e a pasta do mes ao servidor, recompila e reinicia o app;
  8. confere que os tres sites da maquina respondem.
Qualquer falha interrompe o processo e gera aviso. Nada e sobrescrito.

Configuracao local (fora do repositorio), em
%LOCALAPPDATA%\\PortariaIFSul\\config.ini:

    [deploy]
    host = <endereco do servidor>
    usuario = <usuario ssh>
    chave = <caminho da chave ssh>
    pasta = <pasta do app no servidor>
    url_portaria = <endereco publico do app>
    urls_vizinhas = <outros sites da mesma maquina, separados por espaco>

    [whatsapp]
    telefone = 5551999999999
    apikey = 123456

Para rodar no proprio servidor (sem ssh nem envio de arquivos), usar
modo = local em [deploy] e definir PORTARIA_IFSUL_HOME com a pasta onde ficam
config.ini, log e boletins baixados. Nesse modo o script faz um git pull antes
de comecar e roda os processos pesados com prioridade baixa.

O aviso por WhatsApp usa o CallMeBot (https://www.callmebot.com/blog/free-api-whatsapp-messages/).
"""
import argparse
import configparser
import datetime as dt
import html
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
PUBLIC_PORTARIAS = ROOT / "public" / "portarias"

PAGINA_BOLETINS = "https://www.ifsul.edu.br/lnk-servidor-sigepe/item/1650-boletins"
BASE_SITE = "https://www.ifsul.edu.br"
URL_SITE_PUBLICO = "https://movaci.com.br/portaria"

if os.environ.get("PORTARIA_IFSUL_HOME"):
    PASTA_LOCAL = Path(os.environ["PORTARIA_IFSUL_HOME"])
elif os.environ.get("LOCALAPPDATA"):
    PASTA_LOCAL = Path(os.environ["LOCALAPPDATA"]) / "PortariaIFSul"
else:
    PASTA_LOCAL = Path.home() / ".local" / "share" / "PortariaIFSul"
PASTA_DOWNLOADS = PASTA_LOCAL / "boletins"
ARQUIVO_LOG = PASTA_LOCAL / "atualizacao.log"
ARQUIVO_CONFIG = PASTA_LOCAL / "config.ini"
ARQUIVO_PUBLICADO = PASTA_LOCAL / "dados_publicados.txt"

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
MESES_NOME_PASTA = {
    1: "01 - Janeiro", 2: "02 - Fevereiro", 3: "03 - Março", 4: "04 - Abril",
    5: "05 - Maio", 6: "06 - Junho", 7: "07 - Julho", 8: "08 - Agosto",
    9: "09 - Setembro", 10: "10 - Outubro", 11: "11 - Novembro", 12: "12 - Dezembro",
}
MESES_LEGIVEL = {n: nome.split(" - ")[1].lower() for n, nome in MESES_NOME_PASTA.items()}

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PortariaIFSul/1.0"


class FalhaAtualizacao(Exception):
    pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def log(msg: str) -> None:
    linha = f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(linha, flush=True)
    PASTA_LOCAL.mkdir(parents=True, exist_ok=True)
    with open(ARQUIVO_LOG, "a", encoding="utf-8") as f:
        f.write(linha + "\n")


def carregar_config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    if ARQUIVO_CONFIG.exists():
        cfg.read(ARQUIVO_CONFIG, encoding="utf-8")
    return cfg


def avisar(cfg: configparser.ConfigParser, mensagem: str) -> None:
    """Manda a mensagem por WhatsApp (CallMeBot) se configurado; sempre
    registra no log. Falha no aviso nao derruba o processo."""
    log(f"AVISO: {mensagem}")
    telefone = cfg.get("whatsapp", "telefone", fallback="").strip()
    apikey = cfg.get("whatsapp", "apikey", fallback="").strip()
    if not telefone or not apikey:
        log("WhatsApp nao configurado; aviso ficou so no log.")
        return
    url = "https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
        {"phone": telefone, "text": mensagem, "apikey": apikey}
    )
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            log(f"WhatsApp enviado (HTTP {r.status}).")
    except Exception as e:  # noqa: BLE001
        log(f"Falha ao enviar WhatsApp: {e}")


def decodificar(dados: bytes | None) -> str:
    """Saida de subprocessos: UTF-8 quando possivel, senao a codificacao
    padrao do console do Windows (python -I ignora PYTHONIOENCODING)."""
    dados = dados or b""
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode("cp1252", "replace")


def rodar(cmd: list[str], cwd: Path = ROOT, entrada: bytes | None = None) -> subprocess.CompletedProcess:
    log("$ " + " ".join(cmd))
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    # Sem janela de console quando roda pelo Agendador de Tarefas (pythonw).
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(cmd, cwd=cwd, input=entrada, capture_output=True, env=env, creationflags=flags)
    saida, erro = decodificar(proc.stdout), decodificar(proc.stderr)
    proc.saida, proc.erro = saida, erro  # type: ignore[attr-defined]
    if proc.returncode != 0:
        raise FalhaAtualizacao(f"comando falhou ({proc.returncode}): {' '.join(cmd)}\n{erro[-2000:]}{saida[-1000:]}")
    return proc


def baixar(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


# ---------------------------------------------------------------------------
# Descoberta de boletins
# ---------------------------------------------------------------------------
RE_LINK = re.compile(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
RE_TITULO_BOLETIM = re.compile(
    r"^boletim interno do ifsul\s*-\s*(" + "|".join(MESES) + r")\s*(?:de\s*|/\s*)?(\d{4})$"
)


def listar_boletins_publicados() -> dict[tuple[int, int], str]:
    pagina = baixar(PAGINA_BOLETINS).decode("utf-8", "replace")
    encontrados: dict[tuple[int, int], str] = {}
    for href, ancora in RE_LINK.findall(pagina):
        texto = re.sub(r"<[^>]+>", " ", ancora)
        texto = re.sub(r"\s+", " ", sem_acento(html.unescape(texto))).strip().lower()
        m = RE_TITULO_BOLETIM.match(texto)
        if not m:
            continue
        chave = (int(m.group(2)), MESES.index(m.group(1)) + 1)
        encontrados.setdefault(chave, urllib.parse.urljoin(BASE_SITE, html.unescape(href)))
    return encontrados


def ultimo_mes_existente() -> tuple[int, int]:
    ultimo = (0, 0)
    for pasta_ano in PUBLIC_PORTARIAS.iterdir():
        if not pasta_ano.is_dir() or not pasta_ano.name.isdigit():
            continue
        for pasta_mes in pasta_ano.iterdir():
            m = re.match(r"^(\d{2}) - ", pasta_mes.name)
            if m and any(pasta_mes.glob("_indice_*.csv")):
                ultimo = max(ultimo, (int(pasta_ano.name), int(m.group(1))))
    return ultimo


# ---------------------------------------------------------------------------
# Processamento de um boletim
# ---------------------------------------------------------------------------
RE_PERIODO = re.compile(r"BOLETIM INTERNO DO IFSUL\s*-\s*(\d{2})/(\d{2})/(\d{4})")
RE_CONTADOR = {
    "sem_titulo": re.compile(r"Sem título reconhecido:\s*(\d+)"),
    "sem_assinatura": re.compile(r"Sem bloco de assinatura:\s*(\d+)"),
    "assinatura_dupla": re.compile(r"Com mais de 1 bloco de assinatura:\s*(\d+)"),
    "atos": re.compile(r"Atos detectados:\s*(\d+)"),
}


def conferir_periodo(pdf: Path, ano: int, mes: int) -> None:
    reader = PdfReader(str(pdf))
    for pagina in reader.pages[:5]:
        m = RE_PERIODO.search((pagina.extract_text() or "").upper())
        if m:
            if (int(m.group(3)), int(m.group(2))) != (ano, mes):
                raise FalhaAtualizacao(
                    f"o PDF baixado é de {m.group(2)}/{m.group(3)}, não de {mes:02d}/{ano}"
                )
            return
    raise FalhaAtualizacao("não achei o período do boletim no cabeçalho do PDF")


def processar(ano: int, mes: int, url: str, py: list[str]) -> dict:
    nome_mes = f"{MESES_LEGIVEL[mes]}/{ano}"
    pasta_mes = PUBLIC_PORTARIAS / str(ano) / MESES_NOME_PASTA[mes]
    if pasta_mes.exists() and any(pasta_mes.rglob("*.pdf")):
        raise FalhaAtualizacao(f"{pasta_mes} já tem PDFs; não vou mexer")

    PASTA_DOWNLOADS.mkdir(parents=True, exist_ok=True)
    pdf = PASTA_DOWNLOADS / f"Boletim_Interno_do_IFSul_{ano}-{mes:02d}.pdf"
    log(f"Baixando boletim de {nome_mes}: {url}")
    conteudo = baixar(url)
    if not conteudo.startswith(b"%PDF"):
        raise FalhaAtualizacao("o download não é um PDF")
    pdf.write_bytes(conteudo)
    log(f"Salvo em {pdf} ({len(conteudo) / 1_048_576:.1f} MB)")
    conferir_periodo(pdf, ano, mes)

    validacao = rodar(py + [str(SCRIPTS / "dividir_boletim.py"), str(pdf), str(ano), str(mes)])
    contadores = {k: int(rx.search(validacao.erro).group(1)) for k, rx in RE_CONTADOR.items()}  # type: ignore[attr-defined]
    log(f"Validação: {contadores}")
    problemas = {k: v for k, v in contadores.items() if k != "atos" and v}
    if problemas or contadores["atos"] == 0:
        raise FalhaAtualizacao(f"validação do desmembramento pediu revisão manual: {contadores}")

    escrita = rodar(py + [str(SCRIPTS / "dividir_boletim.py"), str(pdf), str(ano), str(mes), "--escrever"])
    if "ATENÇÃO" in escrita.erro or "AVISO" in escrita.erro:  # type: ignore[attr-defined]
        raise FalhaAtualizacao("o desmembramento terminou com avisos:\n" + escrita.erro[-1500:])  # type: ignore[attr-defined]

    total = sum(1 for _ in pasta_mes.rglob("*.pdf"))
    outros = sum(1 for _ in (pasta_mes / "Outros atos").glob("*.pdf"))
    log(f"Desmembrado: {total} atos ({total - outros} portarias + {outros} outros atos)")
    return {"ano": ano, "mes": mes, "pasta": pasta_mes, "total": total, "outros": outros}


def ingerir(ano: int, py: list[str]) -> None:
    rodar(py + [str(SCRIPTS / "ingest_portarias.py"), str(ano), "--revisao"])
    rodar(py + [str(SCRIPTS / "ingest_portarias.py"), str(ano), "--outros-atos"])


def registrar_data_atualizacao() -> None:
    """Data exibida no aviso inicial do site (src/lib/atualizacao.ts)."""
    conteudo = json.dumps({"data": dt.date.today().isoformat()}, indent=2) + "\n"
    (ROOT / "data" / "atualizacao.json").write_text(conteudo, encoding="utf-8", newline="\n")


def versionar(resultados: list[dict]) -> None:
    meses = ", ".join(f"{MESES_LEGIVEL[r['mes']]}/{r['ano']}" for r in resultados)
    plural = "os boletins" if len(resultados) > 1 else "o boletim"
    corpo = "\n".join(
        f"{MESES_LEGIVEL[r['mes']].capitalize()}/{r['ano']}: {r['total']} atos "
        f"({r['total'] - r['outros']} portarias + {r['outros']} outros atos)."
        for r in resultados
    )
    registrar_data_atualizacao()
    rodar(["git", "add", "--", "data"])
    if not rodar(["git", "diff", "--cached", "--name-only", "--", "data"]).saida.strip():  # type: ignore[attr-defined]
        log("Nada mudou em data/; sem commit.")
        return
    rodar(["git", "commit", "-m", f"Desmembra e ingere {plural} de {meses}\n\n{corpo}", "--", "data"])
    rodar(["git", "push", "origin", "HEAD"])


# ---------------------------------------------------------------------------
# Deploy incremental: so data/ e as pastas de mes novas
# ---------------------------------------------------------------------------
def modo_local(cfg: configparser.ConfigParser) -> bool:
    return cfg.get("deploy", "modo", fallback="remoto").strip().lower() == "local"


def no_destino(cfg: configparser.ConfigParser, comando: str) -> list[str]:
    """Comando de shell que roda no servidor: via ssh na maquina de
    desenvolvimento, direto no modo local."""
    return ["bash", "-c", comando] if modo_local(cfg) else ssh_base(cfg) + [comando]


def ssh_base(cfg: configparser.ConfigParser) -> list[str]:
    try:
        host, usuario, chave = (cfg.get("deploy", k) for k in ("host", "usuario", "chave"))
    except (configparser.NoSectionError, configparser.NoOptionError) as e:
        raise FalhaAtualizacao(f"configuração de deploy incompleta em {ARQUIVO_CONFIG}: {e}") from e
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=30", "-i", chave, f"{usuario}@{host}"]


def publicar(cfg: configparser.ConfigParser, resultados: list[dict]) -> None:
    destino = cfg.get("deploy", "pasta")
    local = modo_local(cfg)
    buffer = io.BytesIO()
    def permissoes_unix(info: tarfile.TarInfo) -> tarfile.TarInfo:
        # No Windows o tarfile marca pastas sem permissao de escrita.
        info.mode = 0o755 if info.isdir() else 0o644
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        return info

    if not local:
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
            tar.add(ROOT / "data", arcname="data", filter=permissoes_unix)
            for r in resultados:
                tar.add(r["pasta"], arcname=r["pasta"].relative_to(ROOT).as_posix(), filter=permissoes_unix)
        log(f"Enviando {buffer.tell() / 1_048_576:.1f} MB ao servidor")
        rodar(ssh_base(cfg) + [f"tar -xf - -C {destino}"], entrada=buffer.getvalue())

    baixa = "nice -n 19 " if local else ""
    rodar(no_destino(cfg, f"cd {destino} && {baixa}npm install --no-audit --no-fund && {baixa}npm run build"))
    rodar(no_destino(cfg, "pm2 restart portaria && pm2 save"))

    # Enderecos publicos: a distribuicao de portas internas dos outros sites
    # da maquina muda com o tempo, o que o publico ve nao.
    url_portaria = cfg.get("deploy", "url_portaria", fallback="")
    outras_urls = cfg.get("deploy", "urls_vizinhas", fallback="").split()
    checagem = rodar(no_destino(cfg, 
        f"sleep 8; for u in {url_portaria} {' '.join(outras_urls)}; "
        "do echo \"$u $(curl -s -o /dev/null -w '%{http_code}' $u)\"; done"
    )).saida  # type: ignore[attr-defined]
    log("Checagem:\n" + checagem.strip())
    codigos = dict(linha.split() for linha in checagem.strip().splitlines() if linha.strip())
    if codigos.get(url_portaria) != "200":
        raise FalhaAtualizacao(f"o site das portarias não respondeu 200 depois do deploy: {codigos}")
    outros_fora = {u: c for u, c in codigos.items() if u != url_portaria and not c.startswith(("2", "3"))}
    if outros_fora:
        raise FalhaAtualizacao(f"outro site da máquina respondeu erro depois do deploy: {outros_fora}")


def hash_dados() -> str:
    return rodar(["git", "rev-parse", "HEAD:data"]).saida.strip()  # type: ignore[attr-defined]


def recuperar_pendencias(cfg: configparser.ConfigParser) -> None:
    """Modo local: termina o que uma execucao anterior deixou pela metade
    (commit sem push, ou dados novos que nao chegaram a ser publicados).
    Sem isso, uma falha no meio do ciclo deixaria os PDFs gravados, a proxima
    verificacao veria "nada novo" e o site ficaria desatualizado."""
    if rodar(["git", "status", "--porcelain", "--", "data"]).saida.strip():  # type: ignore[attr-defined]
        raise FalhaAtualizacao("há alterações em data/ que não foram versionadas (execução anterior interrompida); precisa de revisão manual")
    rodar(["git", "fetch", "origin", "master"])
    if int(rodar(["git", "rev-list", "--count", "origin/master..HEAD"]).saida.strip()):  # type: ignore[attr-defined]
        log("Há commits locais sem push; enviando.")
        rodar(["git", "push", "origin", "HEAD"])
    atual = hash_dados()
    if not ARQUIVO_PUBLICADO.exists():
        ARQUIVO_PUBLICADO.write_text(atual + "\n", encoding="utf-8")
    elif ARQUIVO_PUBLICADO.read_text(encoding="utf-8").strip() != atual:
        log("Os dados versionados diferem dos publicados no site; refazendo a publicação.")
        publicar(cfg, [])
        ARQUIVO_PUBLICADO.write_text(atual + "\n", encoding="utf-8")
        avisar(cfg, f"Portarias IFSul: retomei uma publicação que tinha ficado pela metade. Site atualizado. {URL_SITE_PUBLICO}")


# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verificar", action="store_true", help="só lista o que há de novo, sem baixar nada")
    parser.add_argument("--sem-deploy", action="store_true", help="não envia ao servidor nem faz push")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    cfg = carregar_config()
    local = modo_local(cfg)
    py = ["nice", "-n", "19", sys.executable, "-I"] if local else [sys.executable, "-I"]
    log("=== Verificação de boletins novos ===")

    try:
        if local and not args.verificar:
            recuperar_pendencias(cfg)
        publicados = listar_boletins_publicados()
        ultimo = ultimo_mes_existente()
        novos = sorted(k for k in publicados if k > ultimo)
        log(f"Último mês no site: {ultimo[1]:02d}/{ultimo[0]}. Publicados no IFSul: {len(publicados)}. "
            f"Novos: {', '.join(f'{m:02d}/{a}' for a, m in novos) or 'nenhum'}")
        if not novos or args.verificar:
            return

        if local:
            rodar(["git", "pull", "--ff-only", "origin", "master"])

        if rodar(["git", "status", "--porcelain", "--", "data"]).saida.strip():  # type: ignore[attr-defined]
            raise FalhaAtualizacao("há alterações não versionadas em data/; resolva antes de automatizar")

        resultados = []
        for ano, mes in novos:
            resultados.append(processar(ano, mes, publicados[(ano, mes)], py))
        for ano in sorted({r["ano"] for r in resultados}):
            ingerir(ano, py)

        if args.sem_deploy:
            log("--sem-deploy: dados gerados localmente, sem commit, push ou envio ao servidor.")
            return

        versionar(resultados)
        publicar(cfg, resultados)
        if local:
            ARQUIVO_PUBLICADO.write_text(hash_dados() + "\n", encoding="utf-8")

        resumo = "; ".join(
            f"{MESES_LEGIVEL[r['mes']]}/{r['ano']}: {r['total'] - r['outros']} portarias e {r['outros']} outros atos"
            for r in resultados
        )
        avisar(cfg, f"Portarias IFSul: boletim novo publicado no site ({resumo}). {URL_SITE_PUBLICO}")
    except Exception as e:  # noqa: BLE001
        avisar(cfg, f"Portarias IFSul: a atualização automática parou e precisa de revisão. Motivo: {e}"[:900])
        sys.exit(1)
    finally:
        log("=== Fim ===")


if __name__ == "__main__":
    main()
