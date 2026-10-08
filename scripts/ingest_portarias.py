# -*- coding: utf-8 -*-
"""Gera data/portarias/<ano>.json a partir dos PDFs ja separados em
public/portarias/<ano>/<mes> - <NomeDoMes>/*.pdf.

Uso:
    python scripts/ingest_portarias.py 2021
    python scripts/ingest_portarias.py 2021 --revisao   # tambem grava um
        relatorio de baixa confianca (data/portarias/<ano>.revisao.txt)

Extracao por melhor esforco, nao por leitura individual de cada PDF:
numero/data/serie vem do nome do arquivo (100% confiavel); tipo, servidor(es)
e unidade vem de expressoes regulares sobre o texto extraido via pypdf.
Cobertura esperada (validada em amostra de 2021): SIAPE explicito em ~3% dos
casos, campus explicito em ~64%, vigencia com data-fim explicita em ~1-2%
(a maioria das portarias de pessoal e um ato pontual, sem prazo).

Este script NAO deve ser tratado como fonte de verdade absoluta: revise a
amostra sinalizada no relatorio antes de publicar os dados.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_PORTARIAS = ROOT / "public" / "portarias"
DATA_PORTARIAS = ROOT / "data" / "portarias"
DATA_OUTROS_ATOS = ROOT / "data" / "outros_atos"

FILENAME_RE = re.compile(
    r"^(Portaria_de_pessoal|Portaria_IFSul|Portaria)_(\d+)_(\d{4})-(\d{2})-(\d{2})(?:_v(\d+))?\.pdf$",
    re.IGNORECASE,
)

# Cada pasta de mes tem uma subpasta "Outros atos" com documentos que NAO sao
# portarias (Resolucao do CONSUP, Instrucao Normativa, Nota Tecnica etc.) —
# series de numeracao e orgaos emissores proprios, bem mais heterogeneos que
# o nome de arquivo das portarias. O nome do arquivo tem sempre o formato
# "<prefixo com o tipo e orgao>_<numero>_<data>[_vN].pdf"; numero nao pode
# conter "_" (senao o grupo guloso do prefixo engoliria o resto do nome).
OUTRO_ATO_FILENAME_RE = re.compile(
    r"^(?P<prefixo>.+?)_(?P<numero>[0-9A-Za-z\-]+)_(?P<ano>\d{4})-(?P<mes>\d{2})-(?P<dia>\d{2})(?:_v(?P<versao>\d+))?\.pdf$",
    re.IGNORECASE,
)

# Ordem importa: padroes mais especificos antes dos genericos (ex.: a
# "Resolucao CONSUP" tem que bater antes do "Resolucao" cru).
TIPOS_OUTRO_ATO: list[tuple[str, str]] = [
    (r"^Resolucao_CONSUP", "Resolução CONSUP"),
    (r"^Resolucao", "Resolução"),
    (r"^Instrucao_Normativa", "Instrução Normativa"),
    (r"^Nota_Tecnica", "Nota Técnica"),
    (r"^Edital", "Edital"),
    (r"^Ordem_de_Servico", "Ordem de Serviço"),
]


def fuzzy(frase: str) -> str:
    """Constroi um padrao regex tolerante a um espaco extra inserido no meio
    de palavras — artefato comum do texto extraido destes PDFs (kerning do
    layout original), que atinge palavras aleatorias em qualquer parte do
    documento (ex.: "segue" vira "s egue", "servidores" vira "servid ores",
    "Codigo Verificador" vira "Codi go Ver i fi c a dor"). So `\\s*` entre
    caracteres literais fixos, sem grupos repetidos aninhados — nao sofre o
    catastrophic backtracking que motivou a reescrita do regex de nomes."""
    palavras_fuzzy = [r"\s*".join(re.escape(c) for c in palavra) for palavra in frase.split(" ")]
    return r"\s+".join(palavras_fuzzy)


# Fronteira do corpo operativo: comeca em "resolve:" e termina no rodape de
# assinatura eletronica do SUAP. "Documento assinado eletronicamente" e uma
# ancora textualmente estavel (o problema e so a insercao de espacos, coberta
# pelo fuzzy() acima).
INICIO_CORPO_RE = re.compile(fuzzy("resolve") + r"\s*:", re.IGNORECASE)
RODAPE_RE = re.compile(fuzzy("Documento assinado eletronicamente"), re.IGNORECASE)

TIPO_KEYWORDS: dict[str, list[str]] = {
    "comissao": [r"comiss[aã]o"],
    "grupo_trabalho": [r"grupo de trabalho"],
    "nucleo": [r"n[uú]cleo"],
    "rsc": [r"reconhecimento de saberes e compet[eê]ncias", r"\bRSC\b"],
    "gratificacao": [r"fun[cç][aã]o gratificada", r"\bFG-?\d", r"\bCD-?\d", r"cargo em comiss[aã]o"],
    "exoneracao": [r"\bexonerar\b", r"\bdispensar\b", r"\bexonera[cç][aã]o\b"],
    "nomeacao": [r"\bnomear\b", r"\bnomea[cç][aã]o\b"],
    "cessao": [r"\bcess[aã]o\b", r"\bceder\b"],
    "afastamento": [r"afastamento"],
    "licenca": [r"licen[cç]a"],
    "diaria": [r"di[aá]rias?\b"],
    "abono_permanencia": [r"abono de perman[eê]ncia"],
    "aceleracao_promocao": [r"acelera[cç][aã]o da promo[cç][aã]o"],
    "progressao": [r"progress[aã]o funcional", r"promo[cç][aã]o por titula[cç][aã]o"],
    "pensao": [r"pens[aã]o civil", r"pens[aã]o por morte"],
    "remocao": [r"\bremo[cç][aã]o\b", r"redistribui[cç][aã]o"],
    "substituicao": [r"\bsubstituir\b", r"substitui[cç][aã]o"],
    "cancelamento": [r"\bcancelar\b", r"cancelamento"],
    "retificacao": [r"\bretificar\b", r"retifica[cç][aã]o"],
    # designacao por ultimo: e o verbo mais generico, varios outros tipos
    # tambem "designam" (uma comissao, um GT etc.) entao nao deve suprimir
    # os demais — mantemos tudo em uma lista e uma portaria pode ter N tipos.
    "designacao": [r"\bdesignar\b", r"\bdesigna\b", r"designa[çc][ãa]o"],
}

SIAPE_RE = re.compile(r"SIAPE\s*n?[ºo°.]?\s*[:\-]?\s*(\d{5,7})", re.IGNORECASE)

CAMPUS_RE = re.compile(r"c[aâ]mpus\s+([A-ZÀ-Ú][\wÀ-ÿ\-\.]*(?:\s+[A-ZÀ-Üa-zà-ÿ\-\.]+){0,4})", re.IGNORECASE)

DATA_FIM_RE = re.compile(r"\bat[ée]\s+(\d{2}/\d{2}/\d{4})")
DATA_INICIO_EXPLICITA_RE = re.compile(
    r"a partir de\s+(\d{2}/\d{2}/\d{4})|com efeitos? (?:financeiros? )?a partir de\s+(\d{2}/\d{2}/\d{4})",
    re.IGNORECASE,
)

# Referencia explicita a outra portaria sendo revogada/tornada sem efeito
# (ex.: "Art. 2° Revogar a Portaria nº 1993, de 24 de julho de 2025") — usada
# pra saber quando uma portaria expirou por ter sido substituida, nao so por
# ter passado da data de fim. Exige a data por extenso junto do numero (nao
# so o numero) pra reduzir falso positivo e pra conseguir o ANO da portaria
# revogada, que o texto normalmente nao repete perto do numero.
MESES_PT = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
# fuzzy() em cada mes (nao um generico [a-z]+) porque o mesmo artefato de
# espaco-fantasma no meio de palavras (ex.: "setembro" -> "setembr o") atinge
# nomes de mes tambem — um [a-zà-ÿ]+ simples para de capturar no espaco e
# perde a referencia inteira. A data aparece tanto por extenso ("de 24 de
# julho de 2025") quanto numerica ("de 16/09/2021", tambem sujeita ao mesmo
# artefato de espaco em volta das barras) — as duas sao aceitas.
_ALTERNATIVAS_MES = "|".join(fuzzy(mes) for mes in MESES_PT)
REVOGA_RE = re.compile(
    r"(?:" + fuzzy("revogar") + r"|" + fuzzy("tornar sem efeito") + r")"
    r"[^\d\n]{0,40}?(?P<numero>\d{1,5})[,\.]?\s*de\s+"
    r"(?:(?P<dia_ext>\d{1,2})\s+de\s+(?P<mes_ext>" + _ALTERNATIVAS_MES + r")\s+de\s+(?P<ano_ext>\d{4})"
    r"|(?P<dia_num>\d{2})\s*/\s*(?P<mes_num>\d{2})\s*/\s*(?P<ano_num>\d{4}))",
    re.IGNORECASE,
)

# Lista de nomes candidatos: captura apos "servidor(a)(s)/docente/discente/
# equipe formada por" ate um terminador tipico. Best-effort — nomes com
# hifen/apostrofo (D'Avila) e acentos sao aceitos; espacos duplos de
# artefatos do pdf sao tratados por parece_nome_valido (so exige que a
# PRIMEIRA palavra comece maiuscula, nao todas — um fragmento tipo "Pena
# lvade Farias" nao pode reprovar o nome inteiro por causa de um artefato
# de espacamento do pdf).
# "\bpara\b" generico (nao so "para exercer/desempenhar") cobre tanto "NOME
# para exercer a funcao..." quanto "NOME,para D III-01..." (sem espaco apos
# a virgula, outro artefato comum do layout).
# Janela limitada (nao aninhada) apos a ancora, pra evitar catastrophic
# backtracking que o regex anterior sofria quando o terminador nao aparecia.
_ANCORAS_NOME = [
    fuzzy(p) for p in ("servidoras", "servidores", "servidora", "servidor", "docente", "discente", "equipe formada por")
]
BLOCO_NOMES_RE = re.compile(
    r"(?:" + "|".join(_ANCORAS_NOME) + r")[,\s]+"
    r"(.{1,400}?)"
    r"(?=,?\s*(?:ocupante|matr[ií]cula|\bpara\b|do quadro|respectivamente|conforme|\.))",
    re.IGNORECASE | re.DOTALL,
)

# Cabecalho da tabela de beneficiarios usado em designacoes de colegiado/
# comissao a partir de meados de 2022 ("Nome [completo] Segmento SIAPE[/
# Matricula] [n.º]"). Ancora mais precisa que as frases de abertura abaixo:
# a frase de abertura destas portarias (ex.: "designar a equipe abaixo
# relacionada para, sob a coordenacao do primeiro, constituir o Colegiado do
# Curso Superior de Tecnologia...") as vezes contem "abaixo relacionada"
# BEM ANTES do cabecalho de verdade — comecar a varredura logo apos essa
# frase pega o meio dela mesma, onde uma quebra de linha do pypdf pode
# parecer um "Nome Sobrenome" e virar um falso beneficiario.
# [\s\S] (nao so [^\n]) porque em algumas extracoes cada palavra do
# cabecalho cai em sua propria linha ("Nome\nSegmento\nSIAPE/Matricula n.º").
_PADRAO_CABECALHO_TABELA = fuzzy("nome") + r"[\s\S]{0,40}" + fuzzy("segmento") + r"[\s\S]{0,40}" + fuzzy("siape")
CABECALHO_TABELA_RE = re.compile(_PADRAO_CABECALHO_TABELA, re.IGNORECASE)

# Tabelas de gestor/fiscal de contrato (ex.: designacoes por Instrucao
# Normativa SEGES/MPDG nº 5) usam a ordem INVERTIDA "Função Nome SIAPE Nº"
# — cada linha e "Gestor do Contrato Fulano de Tal 1234567", funcao ANTES
# do nome. extrair_nome_de_linha_tabela (que assume nome no inicio da
# linha) sozinho nao da conta: sem esse cabecalho especifico pra saber que
# e preciso descartar o prefixo de funcao primeiro, ele lia "Gestor",
# "Contrato" etc. como se fossem palavras do nome.
_PADRAO_CABECALHO_TABELA_FUNCAO = fuzzy("função") + r"[\s\S]{0,20}" + fuzzy("nome") + r"[\s\S]{0,20}" + fuzzy("siape")
CABECALHO_TABELA_FUNCAO_RE = re.compile(_PADRAO_CABECALHO_TABELA_FUNCAO, re.IGNORECASE)

PALAVRAS_FUNCAO_CONTRATO = {
    "gestor", "gestora", "fiscal", "fiscais", "administrativo", "administrativa",
    "tecnico", "tecnica", "setorial", "substituto", "substituta", "suplente",
    "titular", "preposto", "do", "da", "de", "contrato",
}


def remover_prefixo_funcao(palavras: list[str]) -> list[str]:
    """Descarta as palavras iniciais de uma linha "Função Nome SIAPE" que
    descrevem o papel (ex.: "Gestor do Contrato -", "Fiscal Técnico –
    Substituto"), devolvendo so a partir de onde o nome de verdade comeca."""
    i = 0
    while i < len(palavras):
        limpa = remover_acentos(palavras[i]).lower().strip(",.;:-–")
        if limpa and limpa not in PALAVRAS_FUNCAO_CONTRATO:
            break
        i += 1
    return palavras[i:]

# Gatilho de listas tabulares (ex.: "conforme segue:\nNOME DE PARA VIGENCIA\n
# Fulano de Tal\nI IV 03/12/2020"), onde nao ha um substantivo-ancora do tipo
# "servidor" antes de cada nome — sao vistos em portarias de progressao,
# aceleracao da promocao e incentivo a qualificacao com varios beneficiarios,
# e tambem (ultima alternativa) em designacoes de colegiado/comissao cuja
# frase de abertura nao tem nenhuma das frases acima (ex.: "designar o grupo
# relacionado para, sob a coordenacao do primeiro, constituir o
# Colegiado...") — nesses casos o proprio cabecalho da tabela e o gatilho.
GATILHO_TABELA_RE = re.compile(
    fuzzy("conforme segue") + r"|" + fuzzy("abaixo relacionad") + r"\w*" + r"|" + fuzzy("quadro abaixo")
    + r"|" + _PADRAO_CABECALHO_TABELA,
    re.IGNORECASE,
)

# Linha de rodape (codigo verificador/autenticacao do SUAP) que a extracao do
# pypdf as vezes intercala NO MEIO da tabela de nomes (a posicao visual do
# QR code cai dentro da area da tabela) — sem esse filtro ela e capturada
# como se fosse mais um nome de servidor.
RODAPE_VERIFICACAO_RE = re.compile(fuzzy("código verificador") + r"|" + fuzzy("código de autenticação"), re.IGNORECASE)

HEADER_TABELA_PALAVRAS = {
    "nome", "de", "para", "vigencia", "relacao", "classe", "padrao", "nivel",
    "referencia", "%", "cargo", "unidade", "campus", "situacao",
    "segmento", "siape", "n", "no", "n.o", "matricula",
}
CODIGO_LINHA_RE = re.compile(r"^[\sIVX%\d/\.\-]+$")

PARTICULAS = {"de", "da", "do", "dos", "das", "e", "junior", "júnior", "neto", "filho", "j."}

# Descritores que aparecem ENTRE a ancora e o nome de verdade em construcoes
# como "ex-servidor falecido NOME" (pensao por morte) — removidos antes de
# validar o nome, senao "falecido" reprova o candidato inteiro.
DESCRITORES_LIDERANTES = {"falecido", "falecida", "aposentado", "aposentada", "exservidor", "ex-servidor"}

# Palavras de referencia documental ou de coluna de tabela que, capitalizadas,
# tem cara de nome mas nao sao — cortam a captura do prefixo antes de virar
# "Fulano da Portaria", "Fulano Direta" (coluna "Relacao") ou "Fulano TAE"
# (coluna "Segmento": as duas categorias de servidor do IFSul, TAE e Docente).
PALAVRAS_NAO_NOME = {
    "portaria", "processo", "lei", "decreto", "edital", "instrucao",
    "resolucao", "art", "artigo", "quadro", "banca", "comissao", "portarias",
    "direta", "indireta", "tae", "docente", "discente", "segmento", "siape",
}


def normalizar_espacos(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def parece_nome_valido(candidato: str) -> bool:
    palavras = candidato.split()
    if len(palavras) < 2 or len(palavras) > 8:
        return False
    if any(ch.isdigit() for ch in candidato):
        return False
    return palavras[0][0].isalpha() and palavras[0][0].isupper()


def prefixo_nome_provavel(bloco: str) -> str | None:
    """Fallback quando o bloco capturado nao separa em fragmentos validos por
    virgula (ex.: terminador do BLOCO_NOMES_RE so bateu bem mais adiante,
    trazendo uma frase inteira junto) — pega so a sequencia inicial de
    palavras com cara de nome (maiusculas ou particulas), como
    extrai_nome_de_linha_tabela faz para linhas de tabela."""
    palavras = bloco.split()
    nome_palavras: list[str] = []
    for p in palavras:
        if any(ch.isdigit() for ch in p):
            break
        if remover_acentos(p).lower().rstrip(",.;:") in PALAVRAS_NAO_NOME:
            break
        if p.lower() not in PARTICULAS and not (p[0].isalpha() and p[0].isupper()):
            break
        nome_palavras.append(p)
    if 2 <= len(nome_palavras) <= 8:
        return " ".join(nome_palavras)
    return None


def dividir_lista_nomes(bloco: str) -> list[str]:
    """Divide um bloco de texto em nomes, parando no primeiro fragmento que
    nao parece nome (a lista de nomes e sempre contigua; uma vez que a lista
    acaba, o resto da frase nao deve ser tratado como mais um nome)."""
    bloco = normalizar_espacos(bloco)

    # Remove descritores antes do nome de verdade (ex.: "falecido NOME...").
    palavras_bloco = bloco.split()
    while palavras_bloco and remover_acentos(palavras_bloco[0]).lower().replace("-", "") in DESCRITORES_LIDERANTES:
        palavras_bloco.pop(0)
    bloco = " ".join(palavras_bloco)

    partes = re.split(r"\s*,\s*|\s+e\s+", bloco)
    nomes = []
    for parte in partes:
        parte = normalizar_espacos(parte)
        if not parte:
            continue
        if not parece_nome_valido(parte):
            break
        nomes.append(parte)

    # Nenhuma virgula separou nada (bloco inteiro virou 1 fragmento longo
    # demais, ex.: terminador so bateu no fim da frase) — tenta so o prefixo.
    if not nomes:
        prefixo = prefixo_nome_provavel(bloco)
        if prefixo:
            nomes.append(prefixo)

    return nomes


def eh_linha_cabecalho_tabela(linha: str) -> bool:
    palavras = [remover_acentos(p).lower().strip(".º°,;:") for p in linha.split()]
    return bool(palavras) and all(p in HEADER_TABELA_PALAVRAS for p in palavras)


def eh_linha_apenas_codigo(linha: str) -> bool:
    linha = linha.strip()
    return bool(linha) and bool(CODIGO_LINHA_RE.fullmatch(linha)) and any(ch.isdigit() for ch in linha)


# Quem assina a portaria aparece logo apos a tabela, no formato "Nome Completo
# \nCargo" (ex.: "Rodrigo Nascimento da Silva\nPro-reitor de Ensino"). Sem
# checar isso, o nome de quem assina vaza pra dentro da lista de
# beneficiarios da tabela. Cargos tipicos observados nas assinaturas do
# IFSul — se a linha SEGUINTE a um nome bate com um destes, o nome atual e a
# assinatura, nao um beneficiario, e a varredura da tabela para ali.
CARGO_ASSINATURA_RE = re.compile(
    r"^(reitor|reitora|vice[\s\-]?reitor|vice[\s\-]?reitora|pr[oó][\s\-]?reitor|pr[oó][\s\-]?reitora|"
    r"diretor|diretora|diretor[\s\-]geral|diretora[\s\-]geral|coordenador|coordenadora|chefe de gabinete)\b",
    re.IGNORECASE,
)


def extrair_nome_de_linha_tabela(linha: str) -> tuple[str, str | None] | None:
    """Extrai o nome no inicio da linha, parando no primeiro codigo de
    classe/padrao (numeral romano isolado), data ou percentual. Quando a
    linha e do formato "Nome Segmento SIAPE" (ex.: 2022 em diante), o token
    que causou a parada costuma ser o proprio numero do SIAPE — devolvido
    junto, ja que aqui a confianca e alta (um numero por linha, ao lado do
    nome, sem ambiguidade de quem e de quem)."""
    palavras = linha.split()
    nome_palavras: list[str] = []
    parou_em = len(palavras)
    for i, p in enumerate(palavras):
        if re.fullmatch(r"[IVX]{1,4}", p) or any(ch.isdigit() for ch in p) or p in {"%", "-"}:
            parou_em = i
            break
        if remover_acentos(p).lower().rstrip(",.;:") in PALAVRAS_NAO_NOME:
            parou_em = i
            break
        if p.lower() not in PARTICULAS and not (p[0].isalpha() and p[0].isupper()):
            parou_em = i
            break
        nome_palavras.append(p)

    if len(nome_palavras) < 2:
        return None

    # O SIAPE pode estar logo depois de onde o nome parou, mesmo que a parada
    # tenha sido por uma palavra de coluna (ex.: "TAE"/"Docente") antes dele —
    # ex.: "Natalia Dias TAE 1599919" para em "TAE", mas o SIAPE vem em seguida.
    siape = next((p for p in palavras[parou_em : parou_em + 2] if re.fullmatch(r"\d{5,7}", p)), None)
    return " ".join(nome_palavras), siape


SEGMENTOS_TABELA = {"docente", "tae", "discente"}


def mesclar_linhas_tabela_uma_coluna(linhas: list[str]) -> list[str]:
    """Em algumas extracoes cada campo da tabela (nome, segmento, SIAPE) cai
    em sua propria linha, em vez de "Nome Segmento SIAPE" numa linha so —
    remonta essas linhas para o formato que o parser abaixo espera. Nao
    mexe em nada quando o layout ja vem numa linha so (a linha seguinte a
    um nome nao vai bater com SEGMENTOS_TABELA nesse caso)."""
    resultado: list[str] = []
    i = 0
    while i < len(linhas):
        atual, proxima = linhas[i], linhas[i + 1] if i + 1 < len(linhas) else ""
        if atual and remover_acentos(proxima).lower() in SEGMENTOS_TABELA:
            seguinte = linhas[i + 2] if i + 2 < len(linhas) else ""
            resultado.append(f"{atual} {proxima} {seguinte}".strip())
            i += 3
        else:
            resultado.append(atual)
            i += 1
    return resultado


def extrair_nomes_tabela(corpo: str) -> list[tuple[str, str | None]]:
    gatilho = GATILHO_TABELA_RE.search(corpo)
    if not gatilho:
        return []

    inicio = gatilho.end()
    # Janela generosa: a frase de abertura ate o cabecalho de verdade pode
    # ser longa (ex.: preambulo de contrato citando orgao + empresa + CNPJ
    # antes da tabela "Função Nome SIAPE Nº" chegar, ~320 caracteres).
    cabecalho_nome = CABECALHO_TABELA_RE.search(corpo, inicio, inicio + 500)
    cabecalho_funcao = CABECALHO_TABELA_FUNCAO_RE.search(corpo, inicio, inicio + 500)

    # Quando os dois cabecalhos aparecem na janela (raro, mas o de funcao —
    # menos generico — ganha em empate), usa o que vem primeiro no texto.
    formato_funcao_primeiro = False
    if cabecalho_funcao and (not cabecalho_nome or cabecalho_funcao.start() <= cabecalho_nome.start()):
        inicio = cabecalho_funcao.end()
        formato_funcao_primeiro = True
    elif cabecalho_nome:
        inicio = cabecalho_nome.end()

    linhas = mesclar_linhas_tabela_uma_coluna([l.strip() for l in corpo[inicio:].split("\n")])
    encontrados: list[tuple[str, str | None]] = []
    nomes_vistos: set[str] = set()
    for i, linha in enumerate(linhas):
        # linha vazia ou so pontuacao residual (ex.: ":" sobrando de "segue:")
        # nao conta como sinal de fim de tabela — so pula.
        if not linha or not any(ch.isalpha() for ch in linha):
            continue
        if eh_linha_cabecalho_tabela(linha) or eh_linha_apenas_codigo(linha) or RODAPE_VERIFICACAO_RE.search(linha):
            continue

        linha_para_nome = linha
        if formato_funcao_primeiro:
            palavras_sem_funcao = remover_prefixo_funcao(linha.split())
            if not palavras_sem_funcao:
                continue
            linha_para_nome = " ".join(palavras_sem_funcao)

        resultado = extrair_nome_de_linha_tabela(linha_para_nome)
        if resultado is None:
            # Antes do primeiro nome valido, ainda pode ser so a continuacao
            # da frase que introduz a tabela (ex.: "...que,\nsob a
            # presidencia da primeira, constitui a Comissao..."); so trata
            # como fim da tabela depois de ja ter achado pelo menos 1 nome.
            if encontrados:
                break
            continue

        nome, siape = resultado

        # Quem assina a portaria aparece logo apos a tabela como "Nome\nCargo"
        # — se a PROXIMA linha com conteudo for um cargo de assinatura, este
        # nome e o signatario, nao um beneficiario: para aqui sem inclui-lo.
        proxima_com_conteudo = next((l for l in linhas[i + 1 :] if l), "")
        if CARGO_ASSINATURA_RE.search(remover_acentos(proxima_com_conteudo)):
            break

        if nome not in nomes_vistos:
            nomes_vistos.add(nome)
            encontrados.append((nome, siape))
    return encontrados


def corpo_operativo(texto: str) -> str:
    inicio = INICIO_CORPO_RE.search(texto)
    fim = RODAPE_RE.search(texto)
    if inicio and fim and fim.start() > inicio.end():
        return texto[inicio.end() : fim.start()]
    if inicio:
        return texto[inicio.end() :]
    return texto


def classificar_tipos(corpo: str) -> list[str]:
    tipos = [tipo for tipo, padroes in TIPO_KEYWORDS.items() if any(re.search(p, corpo, re.IGNORECASE) for p in padroes)]
    return tipos or ["outros"]


def extrair_unidade(corpo: str, unidades_canonicas: list[str]) -> tuple[str, bool]:
    """Retorna (unidade, baixa_confianca)."""
    m = CAMPUS_RE.search(corpo)
    if not m:
        return "Não especificado", False

    bruto = normalizar_espacos(m.group(1))
    # Sem espacos nos dois lados na hora de comparar: o mesmo artefato de
    # espaco-fantasma no meio de palavras que atinge nomes de servidor tambem
    # atinge nomes de campus (ex.: "Pelotas" vira "Pel otas"), e um "in"
    # simples nao bate mais com o nome canonico se isso acontecer.
    alvo = remover_acentos(bruto).lower().replace(" ", "")
    for unidade in unidades_canonicas:
        nome_unidade = remover_acentos(unidade.replace("Câmpus ", "").replace("Avançado ", "")).lower().replace(" ", "")
        if nome_unidade and nome_unidade in alvo:
            return unidade, False

    return f"Câmpus {bruto} (não conferido)", True


def remover_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def extrair_servidores(corpo: str) -> tuple[list[dict], bool]:
    """Percorre TODAS as ocorrencias de 'servidor(es)/docente/equipe' no
    corpo — uma portaria pode designar um titular e, na mesma frase ou em
    frase seguinte, uma lista de substitutos (ex.:
    Portaria_de_pessoal_0001_2021), e so olhar a primeira ocorrencia perderia
    esses nomes. Tambem tenta o padrao tabular ("conforme segue: NOME ...
    VIGENCIA ...") usado em portarias de progressao/incentivo com varios
    beneficiarios, que nao tem um substantivo-ancora antes de cada nome."""
    nomes: list[str] = []
    for m in BLOCO_NOMES_RE.finditer(corpo):
        for nome in dividir_lista_nomes(m.group(1)):
            if nome not in nomes:
                nomes.append(nome)

    # SIAPE por pessoa quando a propria linha da tabela traz o numero ao lado
    # do nome (formato usado a partir de 2022: "Nome Segmento SIAPE").
    siape_por_nome: dict[str, str] = {}
    for nome, siape in extrair_nomes_tabela(corpo):
        if nome not in nomes:
            nomes.append(nome)
        if siape:
            siape_por_nome[nome] = siape

    if not nomes:
        return [], True

    siapes_do_corpo = SIAPE_RE.findall(corpo)
    servidores = [{"nome": nome} for nome in nomes]
    if len(nomes) == 1 and len(siapes_do_corpo) == 1:
        servidores[0]["siape"] = siapes_do_corpo[0]
    for servidor in servidores:
        if servidor["nome"] in siape_por_nome:
            servidor["siape"] = siape_por_nome[servidor["nome"]]

    baixa_confianca = any(len(w) <= 2 and w.lower() not in PARTICULAS for nome in nomes for w in nome.split())
    return servidores, baixa_confianca


def extrair_ementa(corpo: str) -> str:
    m = re.search(r"Art\.?\s*1[ºo°.]?\s*(.{0,220})", corpo, re.IGNORECASE | re.DOTALL)
    if not m:
        return ""
    trecho = normalizar_espacos(m.group(1))
    ultimo_ponto = trecho.rfind(".")
    if ultimo_ponto > 40:
        trecho = trecho[: ultimo_ponto + 1]
    return trecho


def extrair_revogacoes(corpo: str) -> list[str]:
    """Numeros ("NNNN/AAAA", zero-padded como o campo `numero` das entradas)
    das portarias que esta revoga/torna sem efeito. O texto costuma citar o
    numero sem zero a esquerda (ex.: "Portaria nº 76"), diferente do campo
    `numero` desta ingestao (vem do nome do arquivo, zero-padded) — por isso
    o zfill(4) abaixo, pra bater com o formato usado em todo o resto do
    dataset na hora de cruzar essa referencia com outra portaria."""
    revogadas: list[str] = []
    for m in REVOGA_RE.finditer(corpo):
        if m.group("ano_ext"):
            mes_normalizado = remover_acentos(m.group("mes_ext")).lower().replace(" ", "")
            if mes_normalizado not in MESES_PT:
                continue
            ano = m.group("ano_ext")
        else:
            ano = m.group("ano_num")
        numero = str(int(m.group("numero"))).zfill(4)
        referencia = f"{numero}/{ano}"
        if referencia not in revogadas:
            revogadas.append(referencia)
    return revogadas


def extrair_vigencia(corpo: str, data_assinatura: str) -> tuple[str, str | None]:
    m_inicio = DATA_INICIO_EXPLICITA_RE.search(corpo)
    data_inicio = data_assinatura
    if m_inicio:
        bruta = m_inicio.group(1) or m_inicio.group(2)
        data_inicio = data_br_para_iso(bruta)

    m_fim = DATA_FIM_RE.search(corpo)
    data_fim = data_br_para_iso(m_fim.group(1)) if m_fim else None

    return data_inicio, data_fim


def data_br_para_iso(data_br: str) -> str:
    dia, mes, ano = data_br.split("/")
    return f"{ano}-{mes}-{dia}"


def processar_arquivo(caminho: Path, unidades_canonicas: list[str]) -> dict | None:
    m = FILENAME_RE.match(caminho.name)
    if not m:
        print(f"AVISO: nome fora do padrao, ignorado: {caminho.name}", file=sys.stderr)
        return None

    prefixo, numero, ano, mes, dia, versao = m.groups()
    versao_num = int(versao) if versao else 1
    data_assinatura_iso = f"{ano}-{mes}-{dia}"

    reader = PdfReader(str(caminho))
    texto = "\n".join(p.extract_text() or "" for p in reader.pages)
    corpo = corpo_operativo(texto)

    tipos = classificar_tipos(corpo)
    unidade, unidade_baixa_confianca = extrair_unidade(corpo, unidades_canonicas)
    servidores, servidores_baixa_confianca = extrair_servidores(corpo)
    ementa = extrair_ementa(corpo)
    data_inicio, data_fim = extrair_vigencia(corpo, data_assinatura_iso)
    revoga = extrair_revogacoes(corpo)
    texto = normalizar_espacos(corpo)

    # A partir de 2022 a serie "de pessoal" passou a ser nomeada so
    # "Portaria_NNNN_..." (sem o "_de_pessoal"), mantendo o mesmo teor —
    # so "Portaria_IFSul" continua sendo a serie institucional separada.
    serie = "ifsul" if prefixo.lower() == "portaria_ifsul" else "pessoal"
    relativo = caminho.relative_to(PUBLIC_PORTARIAS.parent).as_posix()

    entrada = {
        "id": f"{ano}-{serie}-{numero}",
        "numero": f"{numero}/{ano}",
        "ano": int(ano),
        "mes": int(mes),
        "arquivo": relativo,
        "unidade": unidade,
        "tipos": tipos,
        "ementa": ementa,
        "servidores": servidores,
        "dataInicio": data_inicio,
        "dataFim": data_fim,
        "revoga": revoga,
    }

    baixa_confianca = unidade_baixa_confianca or servidores_baixa_confianca or tipos == ["outros"] or not servidores
    return {"entrada": entrada, "texto": texto, "baixa_confianca": baixa_confianca, "motivo_revisao": [], "versao": versao_num}


def classificar_tipo_outro_ato(prefixo: str) -> tuple[str, str | None]:
    """Devolve (tipo legivel, orgao) a partir do prefixo do nome do arquivo
    (tudo antes de "_<numero>_<data>.pdf"). `orgao` e o que sobra do prefixo
    depois de remover o tipo reconhecido (ex.: "PROPESP IFSul", "Campus
    Pelotas-Visconde da Graca") — None quando so sobra "IFSul"/nada, que nao
    agrega informacao (a Resolucao CONSUP e sempre do IFSul como um todo)."""
    for padrao, label in TIPOS_OUTRO_ATO:
        m = re.match(padrao, prefixo, re.IGNORECASE)
        if not m:
            continue
        resto = prefixo[m.end() :].strip("_").replace("_", " ").replace("-", " - ").strip()
        orgao = resto if resto and resto.lower() != "ifsul" else None
        return label, orgao

    return prefixo.replace("_", " ").strip(), None


def processar_outro_ato(caminho: Path) -> dict | None:
    m = OUTRO_ATO_FILENAME_RE.match(caminho.name)
    if not m:
        print(f"AVISO: nome fora do padrao (outro ato), ignorado: {caminho.name}", file=sys.stderr)
        return None

    prefixo, numero, ano, mes, dia, versao = (
        m.group("prefixo"), m.group("numero"), m.group("ano"), m.group("mes"), m.group("dia"), m.group("versao"),
    )
    versao_num = int(versao) if versao else 1
    tipo, orgao = classificar_tipo_outro_ato(prefixo)

    reader = PdfReader(str(caminho))
    texto_bruto = "\n".join(p.extract_text() or "" for p in reader.pages)
    corpo = corpo_operativo(texto_bruto)
    ementa = extrair_ementa(corpo)
    texto = normalizar_espacos(corpo)

    relativo = caminho.relative_to(PUBLIC_PORTARIAS.parent).as_posix()
    slug = re.sub(r"[^0-9a-z]+", "-", f"{prefixo}-{numero}".lower()).strip("-")

    entrada = {
        "id": f"{ano}-{slug}",
        "tipo": tipo,
        "orgao": orgao,
        "numero": f"{numero}/{ano}",
        "ano": int(ano),
        "mes": int(mes),
        "data": f"{ano}-{mes}-{dia}",
        "arquivo": relativo,
        "ementa": ementa or None,
    }
    return {"entrada": entrada, "texto": texto, "versao": versao_num}


def main_outros_atos(ano: int) -> None:
    origem = PUBLIC_PORTARIAS / str(ano)
    if not origem.exists():
        print(f"ERRO: {origem} nao existe", file=sys.stderr)
        sys.exit(1)

    arquivos = sorted(p for p in origem.rglob("*.pdf") if p.parent.name == "Outros atos")
    print(f"Processando {len(arquivos)} outros atos de {ano}...", file=sys.stderr)

    por_id: dict[str, dict] = {}
    for i, caminho in enumerate(arquivos):
        resultado = processar_outro_ato(caminho)
        if resultado is None:
            continue
        id_ = resultado["entrada"]["id"]
        existente = por_id.get(id_)
        if existente is None or resultado["versao"] >= existente["versao"]:
            por_id[id_] = resultado
        if i % 200 == 0:
            print(f"  ...{i}/{len(arquivos)}", file=sys.stderr)

    resultados = [r["entrada"] for r in por_id.values()]
    textos = {r["entrada"]["id"]: r["texto"] for r in por_id.values()}

    DATA_OUTROS_ATOS.mkdir(parents=True, exist_ok=True)
    destino = DATA_OUTROS_ATOS / f"{ano}.json"
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)

    destino_texto = DATA_OUTROS_ATOS / f"{ano}.texto.json"
    with open(destino_texto, "w", encoding="utf-8") as f:
        json.dump(textos, f, ensure_ascii=False, indent=2)

    print(f"\nGravado {destino} com {len(resultados)} outros atos.", file=sys.stderr)
    print(f"Gravado {destino_texto} (texto integral, para busca por conteúdo).", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ano", type=int)
    parser.add_argument("--revisao", action="store_true", help="grava relatorio de entradas de baixa confianca")
    parser.add_argument(
        "--outros-atos",
        action="store_true",
        help="ingere a subpasta 'Outros atos' de cada mes (Resolucao, Instrucao Normativa etc.) em vez das portarias",
    )
    args = parser.parse_args()

    if args.outros_atos:
        main_outros_atos(args.ano)
        return

    origem = PUBLIC_PORTARIAS / str(args.ano)
    if not origem.exists():
        print(f"ERRO: {origem} nao existe", file=sys.stderr)
        sys.exit(1)

    unidades_canonicas = [
        "Reitoria",
        "Câmpus Bagé",
        "Câmpus Camaquã",
        "Câmpus Charqueadas",
        "Câmpus Gravataí",
        "Câmpus Lajeado",
        "Câmpus Passo Fundo",
        "Câmpus Pelotas",
        "Câmpus Pelotas - Visconde da Graça",
        "Câmpus Sapiranga",
        "Câmpus Sapucaia do Sul",
        "Câmpus Santana do Livramento",
        "Câmpus Venâncio Aires",
        "Câmpus Avançado Jaguarão",
        "Câmpus Avançado Novo Hamburgo",
    ]

    arquivos = sorted(origem.rglob("*.pdf"))
    print(f"Processando {len(arquivos)} arquivos de {args.ano}...", file=sys.stderr)

    # Algumas portarias sao reemitidas com sufixo "_vN" no nome do arquivo
    # (mesma serie/numero/ano, PDF corrigido). Mantemos so a versao mais
    # alta por id — a reemissao substitui a original, nao coexiste com ela.
    por_id: dict[str, dict] = {}
    baixa_confianca_por_id: dict[str, bool] = {}
    nome_arquivo_por_id: dict[str, str] = {}
    for i, caminho in enumerate(arquivos):
        resultado = processar_arquivo(caminho, unidades_canonicas)
        if resultado is None:
            continue
        entrada = resultado["entrada"]
        id_ = entrada["id"]
        existente = por_id.get(id_)
        if existente is None or resultado["versao"] >= existente["versao"]:
            por_id[id_] = resultado
            baixa_confianca_por_id[id_] = resultado["baixa_confianca"]
            nome_arquivo_por_id[id_] = caminho.name
        if i % 500 == 0:
            print(f"  ...{i}/{len(arquivos)}", file=sys.stderr)

    resultados = [r["entrada"] for r in por_id.values()]
    textos = {r["entrada"]["id"]: r["texto"] for r in por_id.values()}
    baixa_confianca_lista = [nome_arquivo_por_id[id_] for id_, sinalizada in baixa_confianca_por_id.items() if sinalizada]

    DATA_PORTARIAS.mkdir(parents=True, exist_ok=True)
    destino = DATA_PORTARIAS / f"{args.ano}.json"
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)

    destino_texto = DATA_PORTARIAS / f"{args.ano}.texto.json"
    with open(destino_texto, "w", encoding="utf-8") as f:
        json.dump(textos, f, ensure_ascii=False, indent=2)

    print(f"\nGravado {destino} com {len(resultados)} portarias.", file=sys.stderr)
    print(f"Gravado {destino_texto} (texto integral do corpo operativo, para busca por conteúdo).", file=sys.stderr)
    print(
        f"Sinalizadas para revisao (unidade/servidor de baixa confianca ou tipo=outros): "
        f"{len(baixa_confianca_lista)} ({100*len(baixa_confianca_lista)/len(resultados):.1f}%)",
        file=sys.stderr,
    )

    if args.revisao:
        relatorio = DATA_PORTARIAS / f"{args.ano}.revisao.txt"
        with open(relatorio, "w", encoding="utf-8") as f:
            f.write("\n".join(baixa_confianca_lista))
        print(f"Relatorio de revisao gravado em {relatorio}", file=sys.stderr)


if __name__ == "__main__":
    main()
