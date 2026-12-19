"""CONCIERGE do FundCast (antigo Market Maker, mesmo endereço): é com ele que o investidor fala no ASI:One.
1) Perfil/tese  -> Thesis agent
2) "find startups for my thesis" -> Scout (descobrir) -> Thesis (ranking por encaixe)
3) "scout <empresa>" -> Scout (memo + Glasser) -> Blackstar (notícias) -> Thesis (encaixe + chances) -> memo final
Rode com:  python market_maker.py"""
import json, time
from datetime import datetime, timezone
from pathlib import Path
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import (Avaliacao, PedidoAvaliacao, PedidoPerfil, PedidoPesquisa, PedidoRelatorio, Perfil, Pesquisa,
                   RelatorioPronto, achar_formato, json_seguro, novo_id, resposta, texto_da_mensagem, texto_placar)
import config

ADDR_THESIS = config.ADDR_TRADER          # o Thesis agent usa o endereço do antigo Trader
ADDR_SCOUT = config.ADDR_SCOUT
ADDR_OUTCOME_MEMORY = getattr(config, "ADDR_OUTCOME_MEMORY", "")   # Outcome Memory, por hdukkipa (opcional)
ADDR_BLACKSTAR = getattr(config, "ADDR_BLACKSTAR", "")             # Blackstar News Intelligence, por akshobhya_gupta_dev
ADDR_REPORTER = getattr(config, "ADDR_REPORTER", "")               # Reporter (4º agente). Vazio = gera o MD aqui mesmo

agent = Agent(name="fundcast_market_maker", seed=config.SEED_MARKET_MAKER, port=8001,
              mailbox=True, publish_agent_details=True)

LIMITE_SEGUNDOS = 240
LIMITE_NEWS = 25
HISTORICO = Path(__file__).parent / "historico.json"
pendentes, fila_news, fila_memoria = {}, [], []
ultimo = {}   # última pesquisa de cada usuário, para 'report as pdf'

AJUDA = ("I'm FundCast, a research copilot for investors. 3 steps:\n"
         "1) Tell me your thesis, e.g. 'Name: Ana Souza; Email: ana@fund.vc; Location: San Francisco; Thesis: AI agents "
         "for SMB back-office; Niche: fintech, AI agents; Stage: pre-seed, seed; Avoid: crypto'\n"
         "2) 'Find startups for my thesis' -> a ranked list of real startups that fit you\n"
         "3) 'Scout ramp.com' (any company) -> a pre-meeting memo filtered by your thesis: traction, funding, team, "
         "risks, thesis fit, questions for founders, odds of raising next round, sources\n"
         "4) 'Report as pdf' (or md, docx, html, txt, json) -> your last research as a document\n"
         "Also: 'my profile', 'history'.")

PALAVRAS_PERFIL = ["thesis", "tese", "i invest", "we invest", "name:", "nome:", "email", "i'm an investor",
                   "i am an investor", "profile:", "stage:", "niche:"]
PALAVRAS_DESCOBRIR = ["find", "discover", "suggest", "recommend", "startups for", "deal flow", "dealflow",
                      "matches", "pipeline", "sourcing"]


def ler_hist():
    try:
        return json.loads(HISTORICO.read_text())
    except Exception:
        return []


def salvar_hist(r):
    h = ler_hist(); h.append(r)
    HISTORICO.write_text(json.dumps(h, ensure_ascii=False, indent=2))


def perfil_de(ctx, usuario):
    return ctx.storage.get(f"perfil:{usuario}") or "{}"


FORMATOS_CURTOS = {"pdf", "md", "docx", "html", "txt", "json", "markdown", "word"}


def intencao(baixo, palavras):
    if not baixo or (palavras & {"hi", "hello", "hey", "help", "oi", "start", "olá", "ola"} and len(palavras) <= 3):
        return "ajuda"
    if baixo.startswith(("report", "relatório", "relatorio", "export")) or baixo.strip() in FORMATOS_CURTOS:
        return "relatorio"
    if "my profile" in baixo or "show profile" in baixo:
        return "ver_perfil"
    if "history" in baixo:
        return "historico"
    if "scoreboard" in baixo or "backtest" in baixo:
        return "placar"
    if baixo.startswith(("scout", "research")):
        return "scout"
    campos = ["name:", "nome:", "email", "thesis:", "tese:", "niche:", "stage:", "location:", "profile:"]
    if sum(c in baixo for c in campos) >= 2:
        return "perfil"
    if any(p in baixo for p in PALAVRAS_DESCOBRIR):
        return "descobrir"
    if len(baixo) > 60 and any(p in baixo for p in PALAVRAS_PERFIL):
        return "perfil"
    return "scout"


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    texto = texto_da_mensagem(msg)
    if ADDR_BLACKSTAR and sender == ADDR_BLACKSTAR:
        await on_news(ctx, texto); return
    if ADDR_OUTCOME_MEMORY and sender == ADDR_OUTCOME_MEMORY:
        if fila_memoria and texto:
            await ctx.send(fila_memoria.pop(0), resposta(f"From Outcome Memory (by hdukkipa):\n{texto}"))
        return

    baixo = texto.lower()
    palavras = set(baixo.replace("!", " ").replace("?", " ").replace(",", " ").split())
    acao = intencao(baixo, palavras)
    perfil = perfil_de(ctx, sender)
    tem_perfil = perfil != "{}"

    if acao == "ajuda":
        await ctx.send(sender, resposta(AJUDA)); return
    if acao == "ver_perfil":
        await ctx.send(sender, resposta(f"Your profile: {perfil}" if tem_perfil else "No profile yet. " + AJUDA)); return
    if acao == "relatorio":
        dados = ultimo.get(sender)
        if not dados:
            await ctx.send(sender, resposta("Run a research first, e.g. 'Scout ramp.com' or 'Find startups for my thesis'.")); return
        formato = achar_formato(baixo) or "pdf"
        if not ADDR_REPORTER:
            await ctx.send(sender, resposta(md_simples(dados))); return
        pid = novo_id()
        pendentes[pid] = {"usuario": sender, "modo": "relatorio", "inicio": time.time(), "dados": dados}
        await ctx.send(ADDR_REPORTER, PedidoRelatorio(pedido_id=pid, formato=formato, dados_json=json.dumps(dados, ensure_ascii=False)))
        return
    if acao == "placar":
        await ctx.send(sender, resposta(texto_placar())); return
    if acao == "historico":
        h = [r for r in ler_hist() if r.get("usuario") == sender][-5:]
        linhas = [f"- {r['data'][:16]} {r['tipo']}: {r['alvo']}" for r in h] or ["- nothing yet"]
        await ctx.send(sender, resposta("Your recent FundCast research:\n" + "\n".join(linhas)))
        if ADDR_OUTCOME_MEMORY:
            fila_memoria.append(sender)
            await ctx.send(ADDR_OUTCOME_MEMORY, resposta(f"Recall what you stored about FundCast research. {texto}", fim=False))
        return

    pid = novo_id()
    pendentes[pid] = {"usuario": sender, "modo": acao, "pergunta": texto, "perfil": perfil, "inicio": time.time(),
                      "relatorio": "", "fontes": "", "news": "", "nome": "", "sinais_json": "{}"}
    if acao == "perfil":
        await ctx.send(ADDR_THESIS, PedidoPerfil(pedido_id=pid, texto=texto)); return
    if acao == "descobrir" and not tem_perfil:
        pendentes.pop(pid)
        await ctx.send(sender, resposta("First tell me your thesis so I can filter for you.\n\n" + AJUDA)); return
    await ctx.send(sender, resposta("On it. Researching now, this takes about 30-90 seconds...", fim=False))
    await ctx.send(ADDR_SCOUT, PedidoPesquisa(pedido_id=pid, modo=acao, pergunta=texto, perfil_json=perfil))


@agent.on_message(Perfil)
async def on_perfil(ctx: Context, sender: str, m: Perfil):
    p = pendentes.pop(m.pedido_id, None)
    if not p:
        return
    ctx.storage.set(f"perfil:{p['usuario']}", m.perfil_json)
    d = json_seguro(m.perfil_json, {})
    await ctx.send(p["usuario"], resposta(
        f"Thesis saved for {d.get('name') or 'you'}:\n- Thesis: {d.get('thesis')}\n- Niches: {', '.join(d.get('niches') or [])}\n"
        f"- Stages: {', '.join(d.get('stages') or [])}\n- Location/geographies: {d.get('location')} / {', '.join(d.get('geographies') or [])}\n\n"
        "Now try: 'Find startups for my thesis' or 'Scout <company or website>'."))
    salvar_hist({"data": datetime.now(timezone.utc).isoformat(), "usuario": p["usuario"], "tipo": "profile", "alvo": d.get("thesis")})


@agent.on_message(Pesquisa)
async def on_pesquisa(ctx: Context, sender: str, r: Pesquisa):
    p = pendentes.get(r.pedido_id)
    if not p:
        return
    if not r.ok:
        pendentes.pop(r.pedido_id, None)
        await ctx.send(p["usuario"], resposta(r.erro)); return
    p.update(nome=r.nome, relatorio=r.relatorio, fontes=r.fontes, sinais_json=r.sinais_json, candidatos_json=r.candidatos_json)
    if r.modo == "scout" and ADDR_BLACKSTAR:
        p["news_desde"] = time.time(); fila_news.append(r.pedido_id)
        await ctx.send(ADDR_BLACKSTAR, resposta(
            f"Give me the latest news and overall sentiment (positive/neutral/negative) about the company {r.nome}, in 3 short bullets.", fim=False))
        return
    await avaliar(ctx, r.pedido_id)


async def on_news(ctx, texto):
    if not fila_news or not texto:
        return
    pid = fila_news.pop(0)
    if pid in pendentes:
        pendentes[pid]["news"] = texto
        await avaliar(ctx, pid)


async def avaliar(ctx, pid):
    p = pendentes.get(pid)
    if p:
        await ctx.send(ADDR_THESIS, PedidoAvaliacao(pedido_id=pid, modo=p["modo"], perfil_json=p["perfil"],
                                                    sinais_json=p["sinais_json"], candidatos_json=p.get("candidatos_json", "[]")))


@agent.on_message(Avaliacao)
async def on_avaliacao(ctx: Context, sender: str, a: Avaliacao):
    p = pendentes.pop(a.pedido_id, None)
    if not p:
        return
    if p["modo"] == "descobrir":
        partes = [a.texto, p["relatorio"], "Next: 'Scout <name>' for a full memo on any of them."]
        alvo = "thesis matches"
    else:
        partes = [p["relatorio"], a.texto]
        if p["news"]:
            partes.append(f"Latest news (Blackstar News Intelligence, by akshobhya_gupta_dev):\n{p['news'][:700]}")
        alvo = p["nome"]
    if p["fontes"]:
        partes.append(f"Sources: {p['fontes']}")
    partes.append("Research aid, not investment advice. Say 'report as pdf' to get this as a document.")
    await ctx.send(p["usuario"], resposta("\n\n".join(partes)))
    tese = json_seguro(p["perfil"], {}).get("thesis") or ""
    ultimo[p["usuario"]] = {"titulo": f"FundCast research: {alvo}", "gerado_em": datetime.now(timezone.utc).isoformat(),
                            "tese": tese, "relatorio": p["relatorio"] if p["modo"] == "scout" else p["relatorio"],
                            "avaliacao": a.texto, "news": p["news"],
                            "fontes": [f.strip() for f in p["fontes"].split(",") if f.strip()]}
    salvar_hist({"data": datetime.now(timezone.utc).isoformat(), "usuario": p["usuario"], "tipo": p["modo"], "alvo": alvo})
    if ADDR_OUTCOME_MEMORY and p["modo"] == "scout":
        await ctx.send(ADDR_OUTCOME_MEMORY, resposta(f"Store: FundCast scouted {alvo} on {datetime.now(timezone.utc).date()}. {a.texto[:400]}", fim=False))


def md_simples(d):
    return "\n\n".join([f"# {d['titulo']}", f"Thesis: {d.get('tese') or '-'}", d.get("relatorio", ""), d.get("avaliacao", ""),
                         d.get("news", ""), "Sources:\n" + "\n".join(d.get("fontes") or [])])


@agent.on_message(RelatorioPronto)
async def on_relatorio(ctx: Context, sender: str, r: RelatorioPronto):
    p = pendentes.pop(r.pedido_id, None)
    if not p:
        return
    if r.url:
        txt = f"Your {r.formato.upper()} report is ready: {r.url}"
    elif r.arquivo:
        txt = f"Your {r.formato.upper()} report was generated ({r.arquivo.split('/')[-1]}). Markdown version:\n\n{r.texto}"
    else:
        txt = r.texto
    await ctx.send(p["usuario"], resposta((r.erro + "\n\n" + txt).strip()))


@agent.on_interval(period=5.0)
async def vigiar(ctx: Context):
    agora = time.time()
    for pid in list(fila_news):
        p = pendentes.get(pid)
        if not p:
            fila_news.remove(pid)
        elif agora - p.get("news_desde", agora) > LIMITE_NEWS:
            fila_news.remove(pid); await avaliar(ctx, pid)
    for pid, p in list(pendentes.items()):
        if agora - p["inicio"] > LIMITE_SEGUNDOS:
            pendentes.pop(pid, None)
            await ctx.send(p["usuario"], resposta("The research took too long. Please try again in a minute."))


@agent.on_event("startup")
async def inicio(ctx: Context):
    ctx.logger.info(f"Outcome Memory: {'ON' if ADDR_OUTCOME_MEMORY else 'off'} | Blackstar: {'ON' if ADDR_BLACKSTAR else 'off'}")


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address)
    agent.run()
