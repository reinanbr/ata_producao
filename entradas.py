"""Detecção automática dos arquivos do mês (vídeo, pauta, lista de participação
do Meet, ata-modelo do mês anterior e nome da ata de saída) + verificações da pauta.

Os arquivos são procurados em várias pastas, nesta ordem de preferência: a pasta
da ata (--pasta), as indicadas em --buscar-em / $ATA_PASTAS, gerador_ata/cache e
~/Downloads. Assim dá para gerar a ata direto do que veio do Meet/e-mail.

Convenções de nome esperadas (as mesmas usadas até hoje):
  vídeo        : "... 2026_11_06 09_53 GMT-03_00 - Recording.mp4"  (data/hora do Meet)
  participação : "... 2026_11_06 09_53 GMT-03_00 - Participação.xlsx" (ou .csv)
  pauta        : "11 - Pauta PPGCTA - Novembro 2026.docx" (ou .md/.txt)
  ata          : "10 - ATA REUNIÃO PPGCTA - OUTUBRO 2026.docx"
"""
import csv
import datetime as dt
import html
import os
import re
import unicodedata
import zipfile

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
               "sexta-feira", "sábado", "domingo"]
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".m4a", ".mp3", ".wav"}
PAUTA_EXT = {".docx", ".md", ".txt"}
PARTICIPACAO_EXT = {".xlsx", ".csv"}


def _norm(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


_MESES_NORM = [_norm(m) for m in MESES]


def meses_citados(texto):
    """Números (1-12) dos meses citados por extenso no texto, na ordem do calendário."""
    t = _norm(texto)
    return [i + 1 for i, m in enumerate(_MESES_NORM) if re.search(rf"\b{m}\b", t)]


def data_por_extenso(d):
    return f"{d.day:02d} de {MESES[d.month - 1]} de {d.year}"


def dia_da_semana(d):
    return DIAS_SEMANA[d.weekday()]


def data_hora_da_gravacao(nome_arquivo):
    """(date, time|None) a partir de '... 2026_11_06 09_53 ...'; (None, None) se não houver."""
    m = re.search(r"(20\d\d)[_-](\d\d)[_-](\d\d)(?:[ _T]+(\d\d)[_:h](\d\d))?", nome_arquivo)
    if not m:
        return None, None
    data = dt.date(int(m[1]), int(m[2]), int(m[3]))
    hora = dt.time(int(m[4]), int(m[5])) if m[4] else None
    return data, hora


def _ano_mes_do_nome(nome):
    meses = meses_citados(nome)
    anos = re.findall(r"\b(20\d\d)\b", nome)
    if len(meses) == 1 and anos:
        return int(anos[-1]), meses[0]
    return None


def pastas_de_busca(pasta, extras=(), cache=None):
    """Pastas onde procurar as entradas, sem repetição e só as que existem."""
    cands = [pasta, *extras, *filter(None, os.environ.get("ATA_PASTAS", "").split(os.pathsep)),
             cache, os.path.expanduser("~/Downloads")]
    out = []
    for c in cands:
        if c and os.path.isdir(c) and os.path.realpath(c) not in map(os.path.realpath, out):
            out.append(os.path.abspath(c))
    return out


def _listar(pastas, exts):
    if isinstance(pastas, str):
        pastas = [pastas]
    out = []
    for pasta in pastas:
        for f in sorted(os.listdir(pasta)):
            p = os.path.join(pasta, f)
            if f.startswith(("~$", ".")) or not os.path.isfile(p):
                continue
            if os.path.splitext(f)[1].lower() in exts:
                out.append(p)
    return out


def _prioridade(pastas, p):
    """Desempate: arquivo da pasta mais preferida vence (pastas[0] é a principal)."""
    d = os.path.realpath(os.path.dirname(p))
    for i, pasta in enumerate(pastas):
        if os.path.realpath(pasta) == d:
            return -i
    return -len(pastas)


def achar_video(pastas):
    """O vídeo com a data mais recente no nome (empate/sem data: pasta preferida, depois o mais novo)."""
    pastas = [pastas] if isinstance(pastas, str) else pastas
    videos = _listar(pastas, VIDEO_EXT)
    if not videos:
        raise FileNotFoundError(f"Nenhum vídeo/áudio encontrado em: {', '.join(pastas)}")

    def chave(p):
        d, h = data_hora_da_gravacao(os.path.basename(p))
        return (d or dt.date.min, h or dt.time.min, _prioridade(pastas, p), os.path.getmtime(p))

    return max(videos, key=chave)


def achar_pauta(pastas, data):
    pastas = [pastas] if isinstance(pastas, str) else pastas
    candidatas = [p for p in _listar(pastas, PAUTA_EXT) if "pauta" in _norm(os.path.basename(p))]
    nome_mes = _MESES_NORM[data.month - 1]
    boas = [p for p in candidatas
            if re.search(rf"\b{nome_mes}\b", _norm(os.path.basename(p)))
            and str(data.year) in os.path.basename(p)]
    if not boas:  # fallback: número do mês no início do nome ("11 - Pauta ...")
        boas = [p for p in candidatas if re.match(rf"0?{data.month}\b", os.path.basename(p))]
    if not boas:
        raise FileNotFoundError(
            f"Pauta de {MESES[data.month - 1]}/{data.year} não encontrada em: {', '.join(pastas)} "
            "(esperado algo como '11 - Pauta PPGCTA - Novembro 2026.docx'); use --pauta.")
    return max(boas, key=lambda p: (_prioridade(pastas, p), os.path.getmtime(p)))


def achar_modelo(pastas, data, excluir=None):
    """A ata (.docx) mais recente ANTERIOR ao mês da reunião."""
    pastas = [pastas] if isinstance(pastas, str) else pastas
    candidatas = []
    for p in _listar(pastas, {".docx"}):
        nome = os.path.basename(p)
        if excluir and os.path.abspath(p) == os.path.abspath(excluir):
            continue
        if not re.search(r"\bata\b", _norm(nome)):
            continue
        am = _ano_mes_do_nome(nome)
        if am and am < (data.year, data.month):
            candidatas.append((am, _prioridade(pastas, p), os.path.getmtime(p), p))
    if not candidatas:
        raise FileNotFoundError(f"Nenhuma ata anterior a {MESES[data.month - 1]}/{data.year} em: "
                                f"{', '.join(pastas)}; use --template.")
    return max(candidatas)[-1]


def achar_participacao(pastas, data, hora=None):
    """Lista de participação exportada pelo Meet, da mesma data (e hora, se houver) do vídeo; None se não houver."""
    pastas = [pastas] if isinstance(pastas, str) else pastas
    boas = []
    for p in _listar(pastas, PARTICIPACAO_EXT):
        nome = os.path.basename(p)
        if not re.search(r"particip|attendance|presen", _norm(nome)):
            continue
        d, h = data_hora_da_gravacao(nome)
        if d == data:
            boas.append((h == hora, _prioridade(pastas, p), os.path.getmtime(p), p))
    return max(boas)[-1] if boas else None


def _linhas_xlsx(path):
    """Linhas (listas de str) da 1ª planilha de um .xlsx, sem dependências externas."""
    with zipfile.ZipFile(path) as z:
        nomes = z.namelist()
        compart = []
        if "xl/sharedStrings.xml" in nomes:
            xml = z.read("xl/sharedStrings.xml").decode("utf-8")
            compart = [html.unescape(re.sub(r"<[^>]+>", "", si))
                       for si in re.findall(r"<si>(.*?)</si>", xml, re.DOTALL)]
        planilha = sorted(n for n in nomes if re.match(r"xl/worksheets/sheet\d+\.xml$", n))[0]
        xml = z.read(planilha).decode("utf-8")
    linhas = []
    for row in re.findall(r"<row[^>]*>(.*?)</row>", xml, re.DOTALL):
        cel = {}
        for col, attrs, inner in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.DOTALL):
            v = re.search(r"<v>(.*?)</v>", inner or "", re.DOTALL)
            t = re.search(r"<t[^>]*>(.*?)</t>", inner or "", re.DOTALL)
            if 't="s"' in attrs and v:
                val = compart[int(v.group(1))]
            else:
                val = html.unescape(v.group(1) if v else t.group(1) if t else "")
            cel[col] = val.strip()
        if cel:
            idx = lambda c: sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(c)))  # noqa: E731
            n = max(map(idx, cel))
            linhas.append([next((v for c, v in cel.items() if idx(c) == i), "") for i in range(1, n + 1)])
    return linhas


def ler_participacao(path):
    """[{nome, email, duracao, entrada, saida}] a partir do .xlsx/.csv do Meet.
    Contas institucionais (PPGCTA, SECRETARIA) também vêm; o prompt as trata."""
    if path.lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig", newline="") as f:
            linhas = list(csv.reader(f))
    else:
        linhas = _linhas_xlsx(path)
    if not linhas:
        return []
    cab = [_norm(c) for c in linhas[0]]

    def col(*chaves):
        for i, c in enumerate(cab):
            if any(k in c for k in chaves):
                return i
        return None

    i_nome, i_sobre = col("nome", "first name", "name"), col("sobrenome", "last name")
    i_email, i_dur = col("e-mail", "email"), col("dura")
    i_ent, i_sai = col("entrada", "joined", "join"), col("saida", "left", "leave")
    pega = lambda r, i: r[i].strip() if i is not None and i < len(r) else ""  # noqa: E731
    out = []
    for r in linhas[1:]:
        nome = " ".join(x for x in (pega(r, i_nome), pega(r, i_sobre)) if x and x != "|").strip()
        if not nome:
            continue
        email = pega(r, i_email)
        out.append({"nome": re.sub(r"\s+", " ", nome).strip(" |-"),
                    "email": email if "*" not in email else "",  # e-mails mascarados não ajudam
                    "duracao": pega(r, i_dur), "entrada": pega(r, i_ent), "saida": pega(r, i_sai)})
    return out


def nome_saida(pasta, data):
    return os.path.join(
        pasta, f"{data.month:02d} - ATA REUNIÃO PPGCTA - {MESES[data.month - 1].upper()} {data.year}.docx")


def _minutos(hhmm):
    m = re.match(r"(\d{1,2})[:h](\d\d)", hhmm or "")
    return int(m[1]) * 60 + int(m[2]) if m else None


def estimar_inicio_gravacao(hora_nome, presentes, duracao_s, tolerancia_min=5):
    """O horário no nome do vídeo é o da abertura da sala do Meet, que pode ser bem antes do início
    da gravação. Com a lista de participação, estima o início como (horário em que a maioria saiu)
    - (duração do vídeo). Retorna (time, aviso|None); sem dados suficientes, devolve hora_nome."""
    saidas = [m for m in (_minutos(p.get("saida")) for p in presentes) if m is not None]
    if not saidas or not duracao_s:
        return hora_nome, None
    fim = max(set(saidas), key=lambda m: (saidas.count(m), m))  # saída mais comum = fim da reunião
    if saidas.count(fim) < max(2, len(saidas) // 3):
        return hora_nome, None
    ini = fim - round(duracao_s / 60)
    if hora_nome is not None and abs(ini - (hora_nome.hour * 60 + hora_nome.minute)) <= tolerancia_min:
        return hora_nome, None
    if not 0 <= ini < 24 * 60:
        return hora_nome, None
    estimado = dt.time(ini // 60, ini % 60)
    aviso = (f"A gravação deve ter começado por volta de {estimado:%H:%M}, e não às "
             f"{hora_nome:%H:%M} do nome do arquivo (abertura da sala): a maioria saiu às "
             f"{fim // 60:02d}:{fim % 60:02d} e o vídeo tem {round(duracao_s / 60)} min. "
             "Os horários da transcrição usam essa estimativa (margem de 1-2 min)."
             if hora_nome else
             f"Início da gravação estimado em {estimado:%H:%M} pela lista do Meet e pela duração do vídeo.")
    return estimado, aviso


def verificar_pauta(texto_pauta, data):
    """Avisos sobre erros de cópia comuns na pauta (mês do título, mês da ata em apreciação)."""
    avisos = []
    linhas = [l.strip(" *\t") for l in texto_pauta.splitlines() if l.strip(" *\t")]
    titulo = " ".join(linhas[:2])
    errados = [m for m in meses_citados(titulo) if m != data.month]
    if errados:
        avisos.append(
            f"O título da pauta cita {', '.join(MESES[m - 1].upper() for m in errados)}, mas a reunião foi em "
            f"{data_por_extenso(data)} (provável erro de cópia da pauta anterior).")

    # datas por extenso no corpo ("realizar-se no dia 04 de novembro de 2026") que não batem com a reunião
    for m in re.finditer(r"(?:dia\s+)?(\d{1,2})\s+de\s+([a-zç]+)\s+de\s+(20\d\d)", _norm(texto_pauta)):
        try:
            d = dt.date(int(m[3]), _MESES_NORM.index(m[2]) + 1, int(m[1]))
        except (ValueError, IndexError):
            continue
        if "dia" in m.group(0) and d != data:
            avisos.append(f"A pauta convoca a reunião para \"{m.group(0)}\", mas a gravação é de "
                          f"{data_por_extenso(data)} (provável erro de cópia da pauta anterior).")

    mes_anterior = 12 if data.month == 1 else data.month - 1
    m = re.search(r"aprecia[cç][aã]o da ata[^\n]*", texto_pauta, re.IGNORECASE)
    if m:
        citados = meses_citados(m.group(0))
        if citados and mes_anterior not in citados:
            avisos.append(
                f"A pauta diz \"{m.group(0).strip(' *')}\", mas a ata a ser apreciada deveria ser a de "
                f"{MESES[mes_anterior - 1]} (reunião anterior).")
    return avisos
