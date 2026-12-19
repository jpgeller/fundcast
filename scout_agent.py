"""SCOUT do FundCast: pesquisa para investidores, filtrada pela tese.
Modo "scout": memo completo de UMA empresa (dados Glasser + busca web do ASI:One).
Modo "descobrir": acha startups que encaixam na tese do investidor.
Rode com:  python scout_agent.py"""
import asyncio, json, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4
import requests
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import CAMPOS, PedidoPesquisa, Pesquisa, extrair_json, json_seguro, llm, resposta, texto_da_mensagem
import config

agent = Agent(name="fundcast_scout", seed=config.SEED_SCOUT, port=8003,
              mailbox=True, publish_agent_details=True)

GLASSER_KEY = getattr(config, "GLASSER_API_KEY", "").strip()
GLASSER = "https://api.glasser.ai"


# ------------------------------------------------------------------ Glasser (dados premium)
def glasser_empresa(dominio: str, acao: str) -> dict:
    """POST /v1/solutions/gtm/company_intelligence. Espera até ~25 s se a execução for assíncrona."""
    h = {"Authorization": f"Bearer {GLASSER_KEY}", "Content-Type": "application/json", "Idempotency-Key": str(uuid4())}
    r = requests.post(f"{GLASSER}/v1/solutions/gtm/company_intelligence", headers=h,
                      json={"domain": dominio, "action": acao}, timeout=40)
    if r.status_code not in (200, 202):
        raise RuntimeError(f"Glasser {acao} HTTP {r.status_code}: {r.text[:200]}")
    d = r.json()
    fim = time.time() + 25
    while d.get("status") in ("QUEUED", "RUNNING") and time.time() < fim:
        time.sleep(2)
        url = d.get("result_url") or d.get("run_url") or f"/v1/runs/{d.get('id')}"
        url = url if url.startswith("http") else GLASSER + url
        d = requests.get(url, headers={"Authorization": f"Bearer {GLASSER_KEY}"}, timeout=20).json()
    print(f"[Glasser] {acao} {dominio}: status={d.get('status')} charge={d.get('charge_usd') or d.get('request_charge')}")
    return {"action": acao, "status": d.get("status"), "output": d.get("output")}


def dados_glasser(dominio: str) -> str:
    if not GLASSER_KEY or not dominio:
        return ""
    with ThreadPoolExecutor(3) as ex:
        futs = [ex.submit(glasser_empresa, dominio, a) for a in ("enrich", "funding", "news")]
        res = []
        for f in futs:
            try:
                res.append(f.result(timeout=60))
            except Exception as e:
                print(f"[Glasser] falhou: {e}")
    return json.dumps(res, ensure_ascii=False, default=str)[:7000]


# ------------------------------------------------------------------ prompts
P_IDENTIFICAR = """The user wrote: "{pergunta}". Which company are they asking about? Search the web if needed.
Reply ONLY with JSON: {{"name": "company name or empty", "domain": "main website domain like acme.com or empty"}}"""

P_MEMO = """You are a senior VC analyst writing a pre-meeting brief for this investor:
{perfil}

Company: {nome} ({dominio}).
Premium data from Glasser (may be empty): {glasser}

Search the web for recent, specific facts. Be concrete: numbers, dates, names, products, customers. Never invent facts;
write "unknown" if you cannot confirm. Write every section FOR THIS INVESTOR'S THESIS (niches, stage, geography).
Reply ONLY with JSON:
{{"name": str,
  "facts": {{"hq": str, "setor": str, "estagio": str, "descricao": "1 sentence",
            "funcionarios": str, "ultima_rodada": str, {campos}}},
  "memo": {{"snapshot": "2-3 sentences: what they do, for whom, business model",
            "traction": "concrete signals: revenue/users/customers/hiring/growth with numbers and dates",
            "funding": "rounds, amounts, dates, lead investors",
            "team": "founders and relevant background",
            "market": "market and main competitors",
            "risks": "specific red flags or open questions",
            "thesis_fit": "why it does or does not fit THIS investor's thesis, stage and geography",
            "questions": ["3 sharp questions to ask the founders"]}},
  "sources": ["url", "url"]}}"""

P_DESCOBRIR = """You are a VC scout. Find 6 real startups that fit this investor:
{perfil}
Extra request: "{pergunta}"
Search the web for recent startups (prefer founded or funded in the last 3 years) that match the niches, stage and geography.
Never invent companies. Reply ONLY with a JSON list:
[{{"nome": str, "site": str, "hq": "city, country", "setor": str, "estagio": "pre-seed|seed|series a|series b|growth",
   "ultima_rodada": "round, amount, date", "descricao": "1 sentence", "por_que_encaixa": "1 sentence tied to the thesis",
   "fonte": "url"}}]"""


def perfil_txt(perfil: dict) -> str:
    if not perfil:
        return "(no profile: generalist early-stage VC in the US)"
    return json.dumps({k: perfil.get(k) for k in ("thesis", "niches", "stages", "geographies", "location", "check_size", "avoid")}, ensure_ascii=False)


def montar_relatorio(nome, d):
    m = d.get("memo", {})
    f = d.get("facts", {})
    q = m.get("questions") or []
    blocos = [f"{nome}: {f.get('descricao') or ''}".strip(),
              f"HQ: {f.get('hq') or 'unknown'} · Sector: {f.get('setor') or 'unknown'} · Stage: {f.get('estagio') or 'unknown'} · Team: {f.get('funcionarios') or 'unknown'}",
              f"Snapshot: {m.get('snapshot', 'unknown')}",
              f"Traction: {m.get('traction', 'unknown')}",
              f"Funding: {m.get('funding', 'unknown')}",
              f"Team: {m.get('team', 'unknown')}",
              f"Market: {m.get('market', 'unknown')}",
              f"Risks: {m.get('risks', 'unknown')}",
              f"Fit with your thesis: {m.get('thesis_fit', 'unknown')}"]
    if q:
        blocos.append("Questions for the founders:\n" + "\n".join(f"- {x}" for x in q))
    return "\n\n".join(blocos)


async def pesquisar(modo: str, pergunta: str, perfil: dict) -> dict:
    """Nunca levanta exceção. Devolve campos para a mensagem Pesquisa."""
    k, mdl = config.ASI_ONE_API_KEY, config.ASI_ONE_MODEL
    try:
        if modo == "descobrir":
            bruto = await asyncio.to_thread(llm, P_DESCOBRIR.format(perfil=perfil_txt(perfil), pergunta=pergunta), k, mdl, True, 120)
            cands = extrair_json(bruto, [])
            if not isinstance(cands, list) or not cands:
                return {"ok": False, "erro": "I couldn't find matching startups right now. Try again or refine your thesis."}
            linhas = [f"- {c.get('nome')} ({c.get('hq')}, {c.get('estagio')}): {c.get('descricao')} Why: {c.get('por_que_encaixa')} [{c.get('fonte')}]" for c in cands]
            return {"ok": True, "nome": "", "relatorio": "Startups that match your thesis:\n" + "\n".join(linhas),
                    "candidatos_json": json.dumps(cands, ensure_ascii=False),
                    "fontes": ", ".join(c.get("fonte", "") for c in cands if c.get("fonte"))}
        ident = extrair_json(await asyncio.to_thread(llm, P_IDENTIFICAR.format(pergunta=pergunta), k, mdl, True, 60), {})
        nome, dominio = (ident.get("name") or "").strip(), (ident.get("domain") or "").strip()
        if not nome:
            return {"ok": False, "erro": "I couldn't identify the company. Include its name or website, e.g. 'scout ramp.com'."}
        glasser = await asyncio.to_thread(dados_glasser, dominio)
        campos = ", ".join(f'"{c}": <{v}>' for c, v in CAMPOS.items())
        bruto = await asyncio.to_thread(llm, P_MEMO.format(perfil=perfil_txt(perfil), nome=nome, dominio=dominio or "unknown",
                                                           glasser=glasser or "none", campos=campos), k, mdl, True, 120)
        d = extrair_json(bruto, {})
        if not d:
            return {"ok": False, "erro": "The research came back empty. Please try again in a minute."}
        f = d.get("facts", {})
        sinais = {c: f.get(c) for c in CAMPOS}
        sinais.update({c: f.get(c) for c in ("hq", "setor", "estagio", "descricao", "funcionarios")})
        sinais["nome"] = nome
        fontes = d.get("sources") or []
        if glasser:
            fontes = fontes + ["Glasser premium data (company_intelligence: enrich, funding, news)"]
        return {"ok": True, "nome": nome, "relatorio": montar_relatorio(nome, d),
                "sinais_json": json.dumps(sinais, ensure_ascii=False), "fontes": ", ".join(fontes)}
    except Exception as e:
        return {"ok": False, "erro": f"Research failed ({str(e)[:120] or type(e).__name__}). Please try again in a minute."}


@agent.on_message(PedidoPesquisa)
async def on_pedido(ctx: Context, sender: str, p: PedidoPesquisa):
    ctx.logger.info(f"Pesquisa {p.modo}: {p.pergunta}")
    d = await pesquisar(p.modo, p.pergunta, json_seguro(p.perfil_json, {}))
    await ctx.send(sender, Pesquisa(pedido_id=p.pedido_id, modo=p.modo, **{k: v for k, v in d.items() if k in Pesquisa.__fields__}))


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    d = await pesquisar("scout", texto_da_mensagem(msg), {})
    texto = d["relatorio"] + (f"\n\nSources: {d['fontes']}" if d.get("fontes") else "") if d["ok"] else d["erro"]
    await ctx.send(sender, resposta(texto))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address, "| Glasser:", "ON" if GLASSER_KEY else "off")
    agent.run()
