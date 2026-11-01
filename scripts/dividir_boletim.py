# -*- coding: utf-8 -*-
"""Desmembra um Boletim Interno do IFSul (um PDF com todas as portarias e
outros atos de um mes) nos PDFs individuais usados por este projeto, e gera
o indice do mes.

Uso:
    python scripts/dividir_boletim.py <caminho_do_boletim.pdf> <ano> <mes> [--escrever]

Sem --escrever, roda em modo de validacao: imprime o que seria gerado (sem
tocar em nada) e, se ja existir uma pasta do mes com dados, compara com o
indice real ja existente — usado pra validar o script antes de confiar nele
pra gerar dados novos. Ver instrucoes completas no histórico do projeto.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_portarias import (  # noqa: E402
    MESES_PT,
    corpo_operativo,
    normalizar_espacos,
    remover_acentos,
)

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_PORTARIAS = ROOT / "public" / "portarias"

MESES_NOME_PASTA = {
    1: "01 - Janeiro", 2: "02 - Fevereiro", 3: "03 - Março", 4: "04 - Abril",
    5: "05 - Maio", 6: "06 - Junho", 7: "07 - Julho", 8: "08 - Agosto",
    9: "09 - Setembro", 10: "10 - Outubro", 11: "11 - Novembro", 12: "12 - Dezembro",
}

# ---------------------------------------------------------------------------
# Deteccao de titulo de ato (aplicada ao texto da pagina ja normalizado: sem
# acento, maiusculo — assim nao precisamos de uma variante acentuada de cada
# nome de mes/orgao). Ordem importa: padroes mais especificos antes dos
# genericos (ex.: "PORTARIA IFSUL" tem que bater antes do "PORTARIA" cru).
# ---------------------------------------------------------------------------
RE_PORTARIA_IFSUL = re.compile(r"PORTARIA\s+IFSUL\s*N[º°.]*\s*(\d+|NONE)")
RE_PORTARIA_PESSOAL = re.compile(r"PORTARIA\s+DE\s+PESSOAL\s*N[º°.]*\s*(\d+|NONE)")
RE_RESOLUCAO = re.compile(r"RESOLUCAO\s+CONSUP\s*/?\s*IFSUL\s*N[º°.]*\s*(\d+|NONE)")
RE_IN = re.compile(r"INSTRUCAO\s+NORMATIVA\s+([A-Z0-9/\-\s]*?)\s*N[º°.]*\s*(\d+|NONE)")
RE_NT = re.compile(r"NOTA\s+TECNICA\s+([A-Z0-9/\-\s]*?)\s*N[º°.]*\s*(\d+[\-0-9]*|NONE)")
RE_PORTARIA = re.compile(r"PORTARIA\s*N[º°.]*\s*(\d+|NONE)")

# (regex, prefixo_arquivo, tem_grupo_orgao)
TITULO_PATTERNS: list[tuple[re.Pattern, str, bool]] = [
    (RE_PORTARIA_IFSUL, "Portaria_IFSul", False),
    (RE_PORTARIA_PESSOAL, "Portaria_de_pessoal", False),
    (RE_RESOLUCAO, "Resolucao_CONSUP_IFSul", False),
    (RE_IN, "Instrucao_Normativa", True),
    (RE_NT, "Nota_Tecnica", True),
    (RE_PORTARIA, "Portaria", False),
]

TIPO_LEGIVEL = {
    "Portaria_IFSul": "Portaria IFSul",
    "Portaria_de_pessoal": "Portaria de pessoal",
    "Resolucao_CONSUP_IFSul": "Resolução CONSUP",
    "Instrucao_Normativa": "Instrução Normativa",
    "Nota_Tecnica": "Nota Técnica",
    "Portaria": "Portaria",
}

RE_DATA_EXTENSO = re.compile(
    r"\bDE\s+(\d{1,2})\s+DE\s+(" + "|".join(m.upper() for m in MESES_PT) + r")\s+DE\s+(\d{4})"
)
RE_DATA_ASSINATURA = re.compile(r"\bEM\s+(\d{2})/(\d{2})/(\d{4})\s+\d{2}:\d{2}:\d{2}")
RE_ASSINADO = re.compile(r"DOCUMENTO\s+ASSINADO\s+ELETRONICAMENTE")

LINHAS_BOILERPLATE_PREFIXO = [
    re.compile(r"^BOLETIM INTERNO DO IFSUL\b"),
    re.compile(r"^CODIGO VERIFICADOR"),
    re.compile(r"^CODIGO DE AUTENTICA"),
]
# Frases que, por algum motivo de extração do pypdf, às vezes saem
# duplicadas e coladas sem espaço na mesma linha (ex.: "MINISTÉRIO DA
# EDUCAÇÃOMINISTÉRIO DA EDUCAÇÃO...INSTITUTO FEDERAL...INSTITUTO
# FEDERAL...") — um regex ancorado em início/fim de linha não reconhece
# isso como boilerplate e a próxima linha de verdade (o título do ato)
# deixa de ser "a primeira linha útil". Removendo essas frases como
# substring (não como linha inteira) resolve tanto o caso normal quanto o
# duplicado: se so sobrar espaço em branco, a linha é boilerplate.
FRASES_BOILERPLATE_SUBSTRING = [
    "IMPRESSAO DO DOCUMENTO",
    "MINISTERIO DA EDUCACAO",
    "SECRETARIA DE EDUCACAO PROFISSIONAL E TECNOLOGICA",
    "INSTITUTO FEDERAL DE EDUCACAO, CIENCIA E TECNOLOGIA SUL-RIO-GRANDENSE",
]
RE_CAPA = re.compile(r"BOLETIM INTERNO DO IFSUL.{0,5}\d{2}/\d{2}/\d{4}\s*(ATE|A)\s*\d{2}/\d{2}/\d{4}", re.DOTALL)


def normalizar_pagina(texto: str) -> str:
    """Acento removido, maiúsculo, e livre do caractere invisível U+200B (e
    de um '+' solto) que o boletim às vezes insere logo antes do título de
    um ato — sem isso, essa linha "vazia por fora" vira a primeira linha
    útil da página e o título de verdade, na linha seguinte, nunca é
    checado."""
    return remover_acentos(texto).upper().replace("​", "")


def eh_linha_boilerplate(linha: str) -> bool:
    if any(p.search(linha) for p in LINHAS_BOILERPLATE_PREFIXO):
        return True
    resto = linha
    for frase in FRASES_BOILERPLATE_SUBSTRING:
        resto = resto.replace(frase, "")
    return not resto.strip()


def primeira_linha_util(texto_normalizado: str) -> str:
    """O título de um ato é sempre a primeira linha substantiva da página
    (logo após o cabeçalho/timbre repetido em toda página) — citações a
    outras portarias dentro do corpo do texto (ex.: "considerando a
    Portaria IFSul nº 1.945/2014...") NUNCA aparecem aí, só mais adiante no
    parágrafo. Restringir a detecção a essa linha evita falsos positivos
    que uma busca na página inteira pegaria."""
    linhas = [l.strip().lstrip("+").strip() for l in texto_normalizado.split("\n")]
    linhas_uteis = [l for l in linhas if l and not eh_linha_boilerplate(l)]
    return linhas_uteis[0] if linhas_uteis else ""


def detectar_titulo(texto_normalizado: str) -> dict | None:
    linha = primeira_linha_util(texto_normalizado)
    if not linha:
        return None
    for regex, prefixo, tem_orgao in TITULO_PATTERNS:
        m = regex.match(linha)
        if not m:
            continue
        if tem_orgao:
            orgao_bruto, numero = m.group(1), m.group(2)
        else:
            orgao_bruto, numero = None, m.group(1)
        return {"prefixo": prefixo, "numero": numero, "orgao_bruto": (orgao_bruto or "").strip()}
    return None


def classificar_pagina(texto: str) -> str:
    normalizado = normalizar_pagina(texto)
    stripped = normalizado.strip()

    if not stripped:
        return "vazia"

    if detectar_titulo(normalizado):
        return "titulo"

    if RE_CAPA.search(normalizado) and len(stripped) < 200:
        return "vazia"

    linhas = [l.strip() for l in normalizado.split("\n")]
    linhas_uteis = [l for l in linhas if l and not eh_linha_boilerplate(l)]

    if not linhas_uteis:
        if "MINISTERIO DA EDUCA" in normalizado:
            return "timbre_isolado"
        return "vazia"

    return "conteudo"


def extrair_data_ato(textos_paginas: list[str], titulo_normalizado: str) -> str | None:
    """Prioriza a data de assinatura (numerica, imune a erro de digitação no
    nome do mes, ex.: 'GOSTO' em vez de 'AGOSTO' visto num boletim real)
    sobre a data por extenso do titulo."""
    texto_completo = "\n".join(textos_paginas)
    normalizado = normalizar_pagina(texto_completo)

    m_assinatura = RE_DATA_ASSINATURA.search(normalizado)
    if m_assinatura:
        dia, mes, ano = m_assinatura.groups()
        return f"{ano}-{mes}-{dia}"

    m_extenso = RE_DATA_EXTENSO.search(titulo_normalizado)
    if m_extenso:
        dia, mes_nome, ano = m_extenso.groups()
        mes_num = MESES_PT.get(mes_nome.lower())
        if mes_num:
            return f"{ano}-{mes_num:02d}-{int(dia):02d}"

    return None


def dividir_em_atos(textos_paginas: list[str]) -> list[dict]:
    """Agrupa indices de pagina (0-based) em atos. Regra principal: uma
    pagina com titulo de ato comeca um ato novo, independente de ter
    encontrado assinatura na pagina anterior ou nao (cobre o caso de um
    anexo sem assinatura antes do ato seguinte). Uma pagina com timbre
    isolado logo antes de um titulo entra no ato que comeca ali. Paginas
    vazias/separadoras/capa nunca entram em nenhum ato."""
    classes = [classificar_pagina(t) for t in textos_paginas]
    n = len(textos_paginas)

    titulos_idx = [i for i, c in enumerate(classes) if c == "titulo"]
    if not titulos_idx:
        return []

    atos = []
    for pos, idx_titulo in enumerate(titulos_idx):
        inicio = idx_titulo
        if inicio > 0 and classes[inicio - 1] == "timbre_isolado":
            inicio -= 1

        fim = (titulos_idx[pos + 1] - 1) if pos + 1 < len(titulos_idx) else (n - 1)

        paginas_ato = [i for i in range(inicio, fim + 1) if classes[i] in ("titulo", "conteudo", "timbre_isolado")]
        if not paginas_ato:
            continue

        titulo_info = detectar_titulo(normalizar_pagina(textos_paginas[idx_titulo]))
        textos_do_ato = [textos_paginas[i] for i in paginas_ato]
        texto_completo = "\n".join(textos_do_ato)
        normalizado_completo = normalizar_pagina(texto_completo)

        atos.append(
            {
                "paginas": paginas_ato,  # 0-based
                "titulo_info": titulo_info,
                "data": extrair_data_ato(textos_do_ato, normalizar_pagina(textos_paginas[idx_titulo])),
                "tem_assinatura": bool(RE_ASSINADO.search(normalizado_completo)),
                "qtd_assinaturas": len(RE_ASSINADO.findall(normalizado_completo)),
                "texto": texto_completo,
            }
        )

    return atos


def normalizar_orgao_para_arquivo(orgao_bruto: str) -> str:
    """Segmento de órgão pro nome do arquivo (ex.: 'Instrucao_Normativa_PROPESP_IFSul_...').
    Best-effort: a capitalização exata usada em arquivos antigos (ex.: a
    diferença entre 'PROPESP' maiúsculo e 'IFSul' com só o F maiúsculo) não
    dá pra reconstruir com confiança a partir do texto já normalizado em
    maiúsculas — aqui cada palavra vira Capitalizada de forma uniforme, o
    que já é suficiente pra separar os arquivos corretamente mesmo que o
    estilo não bata 100% com o de meses anteriores."""
    limpo = orgao_bruto.strip().rstrip(".,").replace("/", " ")
    partes = [p.capitalize() for p in limpo.split() if p]
    return "_".join(partes)


def nome_arquivo_ato(titulo_info: dict, data_iso: str | None, pagina_inicial_1based: int) -> str:
    prefixo = titulo_info["prefixo"]
    numero = titulo_info["numero"]
    data_str = data_iso or "data-desconhecida"

    if numero == "NONE" or not numero.isdigit():
        return f"Portaria_SN_{data_str}_pg{pagina_inicial_1based}.pdf"

    if prefixo == "Instrucao_Normativa":
        numero_fmt = numero.zfill(3)
        orgao = normalizar_orgao_para_arquivo(titulo_info["orgao_bruto"])
        meio = f"_{orgao}" if orgao and orgao.upper() != "IFSUL" else "_IFSul"
        return f"Instrucao_Normativa{meio}_{numero_fmt}_{data_str}.pdf"

    if prefixo == "Nota_Tecnica":
        orgao = normalizar_orgao_para_arquivo(titulo_info["orgao_bruto"]) or "DAI_IFSul"
        return f"Nota_Tecnica_{orgao}_{numero}_{data_str}.pdf"

    numero_fmt = numero.zfill(4)
    return f"{prefixo}_{numero_fmt}_{data_str}.pdf"


def eh_outro_ato(prefixo: str) -> bool:
    return prefixo in ("Resolucao_CONSUP_IFSul", "Instrucao_Normativa", "Nota_Tecnica")


RE_ART1 = re.compile(r"ART\.?\s*1[ºO°.]?\s*(.*)", re.IGNORECASE | re.DOTALL)
RE_DATA_TITULO_FIM = re.compile(
    r"DE\s+\d{1,2}\s+DE\s+(" + "|".join(m.upper() for m in MESES_PT) + r")\s+DE\s+\d{4}\.?",
    re.IGNORECASE,
)
RE_INICIO_AUTORIDADE = re.compile(r"\bO\s+(PRESIDENTE|REITOR)\b", re.IGNORECASE)


def extrair_descricao_indice(texto_ato: str, eh_outro: bool, limite: int = 260) -> str:
    """Portaria: texto do Art. 1º (mesma âncora de `extrair_ementa`, mas
    truncamento em ~260 caracteres com reticências — não no último ponto —
    pra bater com o padrão já usado nos índices existentes). Resolução/
    Instrução Normativa/Nota Técnica: a ementa é o parágrafo entre a data
    do título e "O Presidente"/"O Reitor", já que normalmente não têm
    "Art. 1º" logo em seguida como as portarias."""
    if eh_outro:
        m_data = RE_DATA_TITULO_FIM.search(texto_ato)
        resto = texto_ato[m_data.end() :] if m_data else texto_ato
        m_fim = RE_INICIO_AUTORIDADE.search(resto)
        trecho = resto[: m_fim.start()] if m_fim else resto
        texto = normalizar_espacos(trecho)
    else:
        corpo = corpo_operativo(texto_ato)
        m = RE_ART1.search(corpo)
        texto = normalizar_espacos(m.group(1)) if m else normalizar_espacos(corpo)

    if len(texto) > limite:
        return texto[:limite].rstrip() + "…"
    return texto


def formatar_paginas(paginas_0based: list[int]) -> str:
    paginas_1based = [p + 1 for p in paginas_0based]
    if len(paginas_1based) == 1:
        return str(paginas_1based[0])
    return f"{paginas_1based[0]}-{paginas_1based[-1]}"


def resumo_ato(ato: dict) -> str:
    info = ato["titulo_info"]
    prefixo = info["prefixo"] if info else "???"
    numero = info["numero"] if info else "?"
    return f"{prefixo} nº{numero} | páginas {formatar_paginas(ato['paginas'])} | data={ato['data']} | assinaturas={ato['qtd_assinaturas']}"


def escrever_atos(
    reader: PdfReader,
    atos: list[dict],
    pasta_mes: Path,
    nome_boletim: str,
) -> list[dict]:
    """Grava um PDF por ato e devolve as linhas do índice (uma por ato, na
    mesma ordem). Atos sem título reconhecido NÃO são gravados — ficam de
    fora do índice e são listados à parte pra revisão manual, em vez de
    arriscar um nome de arquivo errado."""
    pasta_outros_atos = pasta_mes / "Outros atos"
    pasta_mes.mkdir(parents=True, exist_ok=True)
    pasta_outros_atos.mkdir(parents=True, exist_ok=True)

    nomes_usados: dict[str, int] = {}
    linhas_indice = []

    for ato in atos:
        info = ato["titulo_info"]
        if info is None:
            continue

        pagina_inicial_1based = ato["paginas"][0] + 1
        nome = nome_arquivo_ato(info, ato["data"], pagina_inicial_1based)

        # Numero repetido pro mesmo tipo (ja visto em Resolucoes reais,
        # ex.: 366/2023, 429/2024, 725/2026) — acrescenta _pgNN em vez de
        # sobrescrever.
        if nome in nomes_usados:
            nomes_usados[nome] += 1
            base = nome[:-4]
            nome = f"{base}_pg{pagina_inicial_1based}.pdf"
        else:
            nomes_usados[nome] = 1

        subpasta = pasta_outros_atos if eh_outro_ato(info["prefixo"]) else pasta_mes
        destino = subpasta / nome

        if destino.exists():
            print(f"AVISO: {destino} já existe — pulado, não sobrescrito.", file=sys.stderr)
            continue

        writer = PdfWriter()
        for i in ato["paginas"]:
            writer.add_page(reader.pages[i])
        with open(destino, "wb") as f:
            writer.write(f)

        descricao = extrair_descricao_indice(ato["texto"], eh_outro_ato(info["prefixo"]))
        data_br = "/".join(reversed(ato["data"].split("-"))) if ato["data"] else ""
        arquivo_rel = f"Outros atos\\{nome}" if eh_outro_ato(info["prefixo"]) else nome

        linhas_indice.append(
            {
                "arquivo": arquivo_rel,
                "tipo": TIPO_LEGIVEL[info["prefixo"]],
                "numero": "s/n" if (info["numero"] == "NONE" or not info["numero"].isdigit()) else info["numero"],
                "data": data_br,
                "paginas": formatar_paginas(ato["paginas"]),
                "boletim": nome_boletim,
                "descricao": descricao,
            }
        )

    return linhas_indice


def escrever_indice(linhas: list[dict], destino_csv: Path) -> None:
    with open(destino_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["arquivo", "tipo", "numero", "data", "paginas", "boletim", "descricao"], delimiter=";"
        )
        writer.writeheader()
        writer.writerows(linhas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boletim", type=Path)
    parser.add_argument("ano", type=int)
    parser.add_argument("mes", type=int)
    parser.add_argument("--escrever", action="store_true", help="grava os PDFs e o indice (default: so mostra o plano)")
    args = parser.parse_args()

    reader = PdfReader(str(args.boletim))
    textos_paginas = [p.extract_text() or "" for p in reader.pages]
    print(f"Total de páginas no boletim: {len(textos_paginas)}", file=sys.stderr)

    atos = dividir_em_atos(textos_paginas)
    print(f"Atos detectados: {len(atos)}", file=sys.stderr)

    sem_titulo_detectado = [a for a in atos if a["titulo_info"] is None]
    sem_assinatura = [a for a in atos if not a["tem_assinatura"]]
    mais_de_uma_assinatura = [a for a in atos if a["qtd_assinaturas"] > 1]

    for ato in atos:
        print(resumo_ato(ato))

    print(f"\nSem título reconhecido: {len(sem_titulo_detectado)}", file=sys.stderr)
    for a in sem_titulo_detectado:
        print(f"  página {formatar_paginas(a['paginas'])}", file=sys.stderr)
    print(f"Sem bloco de assinatura: {len(sem_assinatura)}", file=sys.stderr)
    print(f"Com mais de 1 bloco de assinatura: {len(mais_de_uma_assinatura)}", file=sys.stderr)

    if not args.escrever:
        print("\n(modo validação — nada foi gravado; use --escrever para gerar os arquivos)", file=sys.stderr)
        return

    pasta_mes = PUBLIC_PORTARIAS / str(args.ano) / MESES_NOME_PASTA[args.mes]
    linhas_indice = escrever_atos(reader, atos, pasta_mes, args.boletim.name)
    escrever_indice(linhas_indice, pasta_mes / f"_indice_{args.ano}-{args.mes:02d}.csv")

    total_pdfs = sum(1 for _ in pasta_mes.rglob("*.pdf"))
    print(f"\nGravados {len(linhas_indice)} PDFs + índice em {pasta_mes}", file=sys.stderr)
    print(f"Conferência: {total_pdfs} PDFs na pasta do mês, {len(linhas_indice)} linhas no índice.", file=sys.stderr)
    if total_pdfs != len(linhas_indice):
        print("ATENÇÃO: os totais acima não batem — revisar antes de confiar nos dados.", file=sys.stderr)


if __name__ == "__main__":
    main()
