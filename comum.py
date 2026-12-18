"""FundCast: peças compartilhadas pelos 3 agentes. Não precisa mexer aqui, exceto na lista STARTUPS."""
import json
from datetime import datetime, timezone
from uuid import uuid4
from uagents import Model
from uagents_core.contrib.protocols.chat import ChatMessage, EndSessionContent, TextContent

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
# 2. STARTUPS do BACKTEST: casos com resultado conhecido.
#    Sinais de ANTES da rodada. resultado True = levantou em até 6 meses.
#    OS 3 ABAIXO SÃO FICTÍCIOS. Troque por casos reais antes da demo.
# =====================================================================
STARTUPS = {
    "acme ai": {"nome": "Acme AI", "proxima_rodada": "Series A", "resultado": True,
                "sinais": {"vagas_abertas": 14, "crescimento_time_6m": 0.40, "lancou_produto_3m": True,
                           "demissoes": False, "fundador_saiu": False, "meses_sem_noticia": 1,
                           "investidor_top": True, "meses_desde_ultima_rodada": 16, "ultima_rodada": "Seed"}},
    "bolt pay": {"nome": "Bolt Pay", "proxima_rodada": "Series B", "resultado": False,
                 "sinais": {"vagas_abertas": 2, "crescimento_time_6m": -0.10, "lancou_produto_3m": False,
                            "demissoes": True, "fundador_saiu": False, "meses_sem_noticia": 7,
                            "investidor_top": False, "meses_desde_ultima_rodada": 30, "ultima_rodada": "Series A"}},
    "nuvem verde": {"nome": "Nuvem Verde", "proxima_rodada": "Series A", "resultado": True,
                    "sinais": {"vagas_abertas": 6, "crescimento_time_6m": 0.20, "lancou_produto_3m": True,
                               "demissoes": False, "fundador_saiu": False, "meses_sem_noticia": 2,
                               "investidor_top": False, "meses_desde_ultima_rodada": 14, "ultima_rodada": "Seed"}},
}


def achar_startup(texto: str):
    t = texto.lower()
    for chave, s in STARTUPS.items():
        if chave in t or s["nome"].lower() in t:
            return chave
    return None


# =====================================================================
# 3. MENSAGENS entre agentes (A2A). Tudo que é dicionário vai como JSON em texto.
# =====================================================================
class PedidoSinais(Model):      # Market Maker -> Scout
    pedido_id: str
    pergunta: str               # o texto que o usuário escreveu


class Sinais(Model):            # Scout -> Market Maker
    pedido_id: str
    ok: bool
    nome: str
    sinais_json: str            # dicionário com os CAMPOS
    resumo: str
    fontes: str
    erro: str = ""


class PedidoAposta(Model):      # Market Maker -> Trader
    pedido_id: str
    nome: str
    sinais_json: str


class Apostas(Model):           # Trader -> Market Maker
    pedido_id: str
    apostas_json: str           # lista de {estrategia, probabilidade, creditos, motivo}


# =====================================================================
# 4. ESTRATÉGIAS do Trader (regras simples e explicáveis)
# =====================================================================
def _limitar(p):
    return round(max(0.05, min(0.95, p)), 2)


def _creditos(p):
    return max(10, int(abs(p - 0.5) * 200))   # quanto mais longe de 50%, mais aposta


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
    return " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()


def lista_startups():
    return ", ".join(s["nome"] for s in STARTUPS.values())


def novo_id():
    return str(uuid4())


def json_seguro(texto, padrao):
    try:
        return json.loads(texto)
    except Exception:
        return padrao
