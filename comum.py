"""FundCast: peças compartilhadas pelos 3 agentes. Não precisa mexer aqui, exceto na lista STARTUPS."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from uagents import Model
from uagents_core.contrib.protocols.chat import ChatMessage, EndSessionContent, TextContent
import requests

# =====================================================================
# 1. SINAIS que o Scout coleta e os traders usam.
#    Ajuste depois da pesquisa com as investidoras (seção 7 do spec).
#    None = "não sei" (a estratégia ignora o sinal).
# =====================================================================
CAMPOS = {   # chave: descrição em inglês (vai no prompt do Scout)
    "vagas_abertas": "number of open job postings today (int)",
    "crescimento_time_6m": "headcount growth over the last 6 months as a fraction, 0.3 = +30% (float)",
    "lancou_produto_3m": "launched a major product or feature in the last 3 months (bool)",
    "demissoes": "had layoffs in the last 12 months (bool)",
    "fundador_saiu": "a co-founder left in the last 12 months (bool)",
    "meses_sem_noticia": "months since the last relevant news (int)",
    "investidor_top": "a top-tier fund led or joined the last round (bool)",
    "meses_desde_ultima_rodada": "months since the last funding round (int)",
    "ultima_rodada": "name of the last round, e.g. Seed, Series A (str)",
}

ROTULOS = {   # nomes em inglês mostrados ao usuário
    "vagas_abertas": "Open roles", "crescimento_time_6m": "Headcount growth (6m)",
    "lancou_produto_3m": "Launched product (3m)", "demissoes": "Layoffs (12m)",
    "fundador_saiu": "Co-founder left (12m)", "meses_sem_noticia": "Months since last news",
    "investidor_top": "Top-tier investor", "meses_desde_ultima_rodada": "Months since last round",
    "ultima_rodada": "Last round",
}

# =====================================================================
# 2. STARTUPS do BACKTEST: casos REAIS com resultado conhecido.
#    "data_previsao" = momento simulado da aposta (6 meses antes do desfecho).
#    Os sinais usam só fatos públicos de ANTES dessa data. None = não confirmado.
#    resultado True = levantou nova rodada em até 6 meses.
# =====================================================================
STARTUPS = {
    "anysphere": {
        "nome": "Anysphere (Cursor)", "apelidos": ["cursor"], "proxima_rodada": "Series A",
        "data_previsao": "2024-03", "resultado": True,
        "desfecho": "Raised a $60M Series A (a16z, Thrive) in Aug 2024, then a $105M Series B in Dec 2024.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": True,
                   "demissoes": False, "fundador_saiu": False, "meses_sem_noticia": None,
                   "investidor_top": True, "meses_desde_ultima_rodada": 5, "ultima_rodada": "Seed (OpenAI Startup Fund, Oct 2023)"},
        "fontes": ["https://techcrunch.com/2024/08/09/anysphere-a-github-copilot-rival-has-raised-60m-series-a-at-400m-valuation-from-a16z-thrive-sources-say",
                   "https://cursor.com/blog/series-b"],
    },
    "elevenlabs": {
        "nome": "ElevenLabs", "apelidos": ["eleven labs"], "proxima_rodada": "Series C",
        "data_previsao": "2024-08", "resultado": True,
        "desfecho": "Raised a $180M Series C (a16z, ICONIQ) in Jan 2025.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": True,
                   "demissoes": False, "fundador_saiu": False, "meses_sem_noticia": 1,
                   "investidor_top": True, "meses_desde_ultima_rodada": 7, "ultima_rodada": "Series B (a16z, Jan 2024)"},
        "fontes": ["https://elevenlabs.io/blog/series-c",
                   "https://techcrunch.com/2025/01/30/elevenlabs-raises-180-million-in-series-c-funding-at-3-3-billion-valuation"],
    },
    "mistral": {
        "nome": "Mistral AI", "apelidos": ["mistral ai"], "proxima_rodada": "Series A",
        "data_previsao": "2023-10", "resultado": True,
        "desfecho": "Raised a EUR 385M Series A (a16z, Lightspeed) in Dec 2023, 6 months after its seed.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": True,
                   "demissoes": False, "fundador_saiu": False, "meses_sem_noticia": 1,
                   "investidor_top": True, "meses_desde_ultima_rodada": 4, "ultima_rodada": "Seed (Lightspeed, Jun 2023)"},
        "fontes": ["https://tech.eu/2023/12/11/mistral-ai-confirms-385m-series-a-funding-round",
                   "https://lsvp.com/building-with-mistral-why-we-doubled-down/"],
    },
    "convoy": {
        "nome": "Convoy", "apelidos": [], "proxima_rodada": "Series F",
        "data_previsao": "2023-04", "resultado": False,
        "desfecho": "No new round. Shut down in Oct 2023 after multiple layoffs.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": None,
                   "demissoes": True, "fundador_saiu": False, "meses_sem_noticia": 1,
                   "investidor_top": True, "meses_desde_ultima_rodada": 12, "ultima_rodada": "Series E ($260M, 2022)"},
        "fontes": ["https://www.cnbc.com/2023/10/19/bezos-backed-freight-firm-convoy-shuts-down-read-ceo-memo-here.html",
                   "https://www.freightwaves.com/news/loaded-and-rolling-convoy-shuts-down"],
    },
    "bench": {
        "nome": "Bench Accounting", "apelidos": ["bench"], "proxima_rodada": "Series D",
        "data_previsao": "2024-06", "resultado": False,
        "desfecho": "No new round. Shut down abruptly on Dec 27, 2024.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": None,
                   "demissoes": None, "fundador_saiu": None, "meses_sem_noticia": None,
                   "investidor_top": True, "meses_desde_ultima_rodada": 36, "ultima_rodada": "Series C ($60M, 2021)"},
        "fontes": ["https://en.wikipedia.org/wiki/Bench_Accounting",
                   "https://techcrunch.com/2025/02/05/bench-burned-through-135-million-before-shutting-down"],
    },
    "builder.ai": {
        "nome": "Builder.ai", "apelidos": ["builder ai", "builderai"], "proxima_rodada": "Series E",
        "data_previsao": "2024-11", "resultado": False,
        "desfecho": "No new equity round (only $50M debt in Oct 2024 and an insider rescue). Entered insolvency in May 2025.",
        "sinais": {"vagas_abertas": None, "crescimento_time_6m": None, "lancou_produto_3m": None,
                   "demissoes": None, "fundador_saiu": False, "meses_sem_noticia": 1,
                   "investidor_top": True, "meses_desde_ultima_rodada": 18, "ultima_rodada": "Series D ($250M, May 2023)"},
        "fontes": ["https://en.wikipedia.org/wiki/Builder.ai",
                   "https://techcrunch.com/2025/05/20/once-worth-over-1b-microsoft-backed-builder-ai-is-running-out-of-money"],
    },
}


def achar_startup(texto: str):
    t = texto.lower()
    for chave, s in STARTUPS.items():
        nomes = [chave, s["nome"].lower()] + s.get("apelidos", [])
        if any(n in t for n in nomes):
            return chave
    return None


# =====================================================================
# 3. MENSAGENS entre agentes (A2A). Dicionários vão como JSON em texto.
# =====================================================================
class PedidoPerfil(Model):        # Concierge -> Thesis
    pedido_id: str
    texto: str                    # o que o investidor escreveu sobre si


class Perfil(Model):              # Thesis -> Concierge
    pedido_id: str
    ok: bool
    perfil_json: str
    erro: str = ""


class PedidoPesquisa(Model):      # Concierge -> Scout
    pedido_id: str
    modo: str                     # "scout" (uma empresa) ou "descobrir" (achar startups na tese)
    pergunta: str
    perfil_json: str              # "{}" se o investidor ainda não tem perfil


class Pesquisa(Model):            # Scout -> Concierge
    pedido_id: str
    ok: bool
    modo: str
    nome: str = ""
    relatorio: str = ""           # memo em texto, filtrado pela tese
    sinais_json: str = "{}"       # dados estruturados da empresa (modo scout)
    candidatos_json: str = "[]"   # lista de startups (modo descobrir)
    fontes: str = ""
    erro: str = ""


class PedidoAvaliacao(Model):     # Concierge -> Thesis
    pedido_id: str
    modo: str
    perfil_json: str
    sinais_json: str = "{}"
    candidatos_json: str = "[]"


class Avaliacao(Model):           # Thesis -> Concierge
    pedido_id: str
    texto: str
    ranking_json: str = "[]"


# =====================================================================
# 4. ESTRATÉGIAS do Trader (regras simples e explicáveis)
# =====================================================================
def _limitar(p):
    return round(max(0.05, min(0.95, p)), 2)


def _creditos(p):
    return max(10, int(round(abs(p - 0.5) * 200)))   # quanto mais longe de 50%, mais aposta


def momentum(s):
    p, m = 0.5, []
    if (s.get("vagas_abertas") or 0) >= 10:
        p += 0.2; m.append(f"{s['vagas_abertas']} open roles")
    c = s.get("crescimento_time_6m")
    if c is not None and c >= 0.25:
        p += 0.15; m.append(f"team grew {int(c * 100)}% in 6 months")
    if c is not None and c < 0:
        p -= 0.2; m.append("team shrinking")
    if s.get("lancou_produto_3m"):
        p += 0.1; m.append("launched a product recently")
    return p, m or ["no strong growth signal"]


def cetico(s):
    p, m = 0.55, []
    if s.get("demissoes"):
        p -= 0.25; m.append("recent layoffs")
    if s.get("fundador_saiu"):
        p -= 0.25; m.append("a co-founder left")
    if (s.get("meses_sem_noticia") or 0) >= 6:
        p -= 0.15; m.append(f"{s['meses_sem_noticia']} months of silence")
    if (s.get("meses_desde_ultima_rodada") or 0) >= 24:
        p -= 0.1; m.append("last round over 2 years ago")
    return p, m or ["no red flags"]


def rede(s):
    p, m = 0.5, []
    if s.get("investidor_top"):
        p += 0.2; m.append("backed by a top-tier fund that usually follows on")
    meses = s.get("meses_desde_ultima_rodada")
    if meses is not None and 12 <= meses <= 24:
        p += 0.1; m.append(f"{meses} months since last round, typical window")
    elif meses is not None and meses < 9:
        p -= 0.1; m.append("raised very recently, too early for another")
    return p, m or ["no investor information"]


ESTRATEGIAS = {"Momentum": momentum, "Skeptic": cetico, "Network": rede}


def apostar_todas(sinais: dict):
    apostas = []
    for nome, f in ESTRATEGIAS.items():
        p, motivos = f(sinais)
        p = _limitar(p)
        apostas.append({"estrategia": nome, "probabilidade": p,
                        "creditos": _creditos(p), "motivo": "; ".join(motivos)})
    return apostas


def preco_de_mercado(apostas):
    total = sum(a["creditos"] for a in apostas)
    return sum(a["probabilidade"] * a["creditos"] for a in apostas) / total


def placar():
    """Backtest: por estratégia (e mercado), quantas acertou entre as startups com resultado conhecido."""
    acertos = {n: 0 for n in ESTRATEGIAS}
    acertos["Market"] = 0
    total = 0
    for s in STARTUPS.values():
        ap = apostar_todas(s["sinais"])
        total += 1
        for a in ap:
            acertos[a["estrategia"]] += int((a["probabilidade"] >= 0.5) == s["resultado"])
        acertos["Market"] += int((preco_de_mercado(ap) >= 0.5) == s["resultado"])
    return acertos, total


def texto_placar():
    acertos, total = placar()
    linhas = [f"- {n}: {a} of {total} correct" for n, a in acertos.items()]
    return "Backtest scoreboard (rounds that already happened):\n" + "\n".join(linhas)


# =====================================================================
# 5. CHAT (ASI:One)
# =====================================================================
def resposta(texto, fim=True):
    conteudo = [TextContent(type="text", text=texto)]
    if fim:
        conteudo.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=conteudo)


def texto_da_mensagem(msg: ChatMessage):
    """Junta o texto e remove menções tipo '@agent1q...' que o ASI:One coloca na mensagem."""
    import re
    texto = " ".join(c.text for c in msg.content if isinstance(c, TextContent))
    texto = re.sub(r"@\S+", " ", texto)
    return re.sub(r"[ \t]+", " ", texto).strip()


def lista_startups():
    return ", ".join(s["nome"] for s in STARTUPS.values())


def novo_id():
    return str(uuid4())


def json_seguro(texto, padrao):
    try:
        return json.loads(texto)
    except Exception:
        return padrao


# =====================================================================
# 6. LLM do ASI:One (usado pelo Scout e pelo Thesis)
# =====================================================================
ASI_URL = "https://api.asi1.ai/v1/chat/completions"


def llm(prompt: str, chave: str, modelo: str = "asi1", busca_web: bool = False, timeout: int = 90) -> str:
    """Chama o ASI:One. Tenta combinações de modelo/busca até uma funcionar. Levanta RuntimeError se nada der certo."""
    headers = {"Authorization": f"Bearer {chave.strip()}", "Content-Type": "application/json"}
    tentativas = [(modelo, busca_web), (modelo, False), ("asi1-mini", busca_web), ("asi1-mini", False)]
    ultimo = ""
    for m, b in tentativas:
        corpo = {"model": m, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}
        if b:
            corpo["web_search"] = True
        r = requests.post(ASI_URL, json=corpo, headers=headers, timeout=timeout)
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
        ultimo = f"HTTP {r.status_code}: {r.text[:200]}"
        print(f"[LLM] falhou model={m} web_search={b} -> {ultimo}")
        if r.status_code in (401, 403):
            break
    raise RuntimeError(ultimo)


def extrair_json(texto: str, padrao):
    """Pega o primeiro objeto/lista JSON de uma resposta de LLM."""
    for a, b in (("{", "}"), ("[", "]")):
        i, f = texto.find(a), texto.rfind(b)
        if i != -1 and f > i:
            try:
                return json.loads(texto[i:f + 1])
            except Exception:
                pass
    return padrao


# =====================================================================
# 7. REPORTER (4º agente): relatório em MD / PDF / DOCX / HTML / TXT / JSON
# =====================================================================
class PedidoRelatorio(Model):     # Concierge -> Reporter
    pedido_id: str
    formato: str                  # pdf | md | docx | html | txt | json
    dados_json: str               # {"titulo","gerado_em","tese","relatorio","avaliacao","news","fontes":[...]}


class RelatorioPronto(Model):     # Reporter -> Concierge
    pedido_id: str
    formato: str
    texto: str = ""               # versão Markdown (sempre vem, serve de plano B)
    arquivo: str = ""             # caminho do arquivo salvo no computador
    url: str = ""                 # link público (opcional)
    erro: str = ""


FORMATOS = {"pdf": "pdf", "docx": "docx", "word": "docx", "md": "md", "markdown": "md",
            "html": "html", "txt": "txt", "text": "txt", "json": "json"}


def achar_formato(texto: str) -> str:
    for p in texto.lower().replace(".", " ").split():
        if p in FORMATOS:
            return FORMATOS[p]
    return ""
