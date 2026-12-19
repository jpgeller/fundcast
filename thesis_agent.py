"""THESIS AGENT do FundCast: entende o investidor (nome, e-mail, localização, tese, nicho, fase)
e avalia o encaixe de cada startup com a tese, além das chances de levantar a próxima rodada.
Usa o MESMO seed e porta do antigo Trader, então o endereço não muda.
Rode com:  python thesis_agent.py"""
import asyncio, json
from datetime import datetime, timezone
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import (Avaliacao, PedidoAvaliacao, PedidoPerfil, Perfil, apostar_todas, extrair_json, json_seguro,
                   llm, preco_de_mercado, resposta, texto_da_mensagem)
import config

agent = Agent(name="fundcast_thesis", seed=config.SEED_TRADER, port=8002,
              mailbox=True, publish_agent_details=True)

PROMPT_PERFIL = """Extract an investor profile from the text below. Reply ONLY with JSON:
{{"name": str or null, "email": str or null, "firm": str or null, "location": str or null,
  "thesis": "one sentence", "niches": [str], "stages": [str from: pre-seed, seed, series a, series b, growth],
  "geographies": [str], "check_size": str or null, "avoid": [str]}}
Text: \"\"\"{texto}\"\"\""""

ESTAGIOS = ["pre-seed", "seed", "series a", "series b", "series c", "growth"]


def normalizar_estagio(t):
    t = (t or "").lower().replace("série", "series").replace("serie", "series")
    for e in sorted(ESTAGIOS, key=len, reverse=True):
        if e in t:
            return e
    return ""


def perfil_simples(texto):
    """Plano B sem LLM: lê linhas 'campo: valor'."""
    p = {"name": None, "email": None, "firm": None, "location": None, "thesis": texto[:200], "niches": [],
         "stages": [], "geographies": [], "check_size": None, "avoid": []}
    for linha in texto.replace(";", "\n").split("\n"):
        if ":" not in linha:
            continue
        k, v = [x.strip() for x in linha.split(":", 1)]
        k = k.lower()
        if "name" in k or "nome" in k: p["name"] = v
        elif "mail" in k: p["email"] = v
        elif "loca" in k or "based" in k: p["location"] = v; p["geographies"] = [v]
        elif "thesis" in k or "tese" in k: p["thesis"] = v
        elif "niche" in k or "nicho" in k or "sector" in k: p["niches"] = [x.strip() for x in v.split(",")]
        elif "stage" in k or "fase" in k: p["stages"] = [normalizar_estagio(x) or x.strip().lower() for x in v.split(",")]
        elif "firm" in k or "fund" in k: p["firm"] = v
        elif "avoid" in k: p["avoid"] = [x.strip() for x in v.split(",")]
    return p


async def montar_perfil(texto):
    try:
        bruto = await asyncio.to_thread(llm, PROMPT_PERFIL.format(texto=texto), config.ASI_ONE_API_KEY, config.ASI_ONE_MODEL, False, 60)
        p = extrair_json(bruto, {})
        if isinstance(p, dict) and p.get("thesis"):
            return p
    except Exception as e:
        print(f"[Thesis] LLM falhou, usando leitor simples: {e}")
    return perfil_simples(texto)


def texto_perfil(p):
    return (f"Investor profile saved:\n- Name: {p.get('name') or '-'} ({p.get('firm') or 'independent'})\n"
            f"- Email: {p.get('email') or '-'}\n- Location: {p.get('location') or '-'}\n"
            f"- Thesis: {p.get('thesis') or '-'}\n- Niches: {', '.join(p.get('niches') or []) or '-'}\n"
            f"- Stages: {', '.join(p.get('stages') or []) or '-'}\n- Geographies: {', '.join(p.get('geographies') or []) or '-'}\n"
            f"- Check size: {p.get('check_size') or '-'}\n- Avoid: {', '.join(p.get('avoid') or []) or '-'}")


def encaixe(perfil, emp):
    """Nota de 0 a 100 de encaixe com a tese + motivos, a partir de dados da empresa."""
    if not perfil:
        return None, ["no investor profile yet"]
    nota, motivos = 0, []
    texto_emp = " ".join(str(emp.get(k) or "") for k in ("setor", "descricao", "nome", "por_que_encaixa")).lower()
    nichos = [n.lower() for n in (perfil.get("niches") or []) if n]
    palavras = {w for n in nichos for w in n.replace("/", " ").split() if len(w) > 2}
    if nichos and (any(n in texto_emp for n in nichos) or any(w in texto_emp for w in palavras)):
        nota += 40; motivos.append("matches your niche")
    elif nichos:
        motivos.append("outside your stated niches")
    est = normalizar_estagio(emp.get("estagio") or emp.get("ultima_rodada"))
    alvos = [normalizar_estagio(s) for s in (perfil.get("stages") or [])]
    if est and est in alvos:
        nota += 30; motivos.append(f"stage fits ({est})")
    elif est:
        motivos.append(f"stage {est} is not in your range")
    geos = [g.lower() for g in (perfil.get("geographies") or []) + [perfil.get("location") or ""] if g]
    hq = (emp.get("hq") or "").lower()
    if hq and any(g.split(",")[0].strip() in hq or hq.split(",")[-1].strip() in g for g in geos):
        nota += 20; motivos.append(f"based in your geography ({emp.get('hq')})")
    elif hq:
        motivos.append(f"HQ {emp.get('hq')} is outside your focus")
    evitar = [a.lower() for a in (perfil.get("avoid") or []) if a]
    if any(a in texto_emp for a in evitar):
        nota -= 30; motivos.append("touches something you avoid")
    else:
        nota += 10
    return max(0, min(100, nota)), motivos


@agent.on_message(PedidoPerfil)
async def on_perfil(ctx: Context, sender: str, m: PedidoPerfil):
    p = await montar_perfil(m.texto)
    await ctx.send(sender, Perfil(pedido_id=m.pedido_id, ok=True, perfil_json=json.dumps(p, ensure_ascii=False)))


@agent.on_message(PedidoAvaliacao)
async def on_avaliacao(ctx: Context, sender: str, m: PedidoAvaliacao):
    perfil = json_seguro(m.perfil_json, {})
    if m.modo == "descobrir":
        cands = json_seguro(m.candidatos_json, [])
        ranking = []
        for c in cands:
            nota, motivos = encaixe(perfil, c)
            ranking.append({**c, "fit": nota or 0, "fit_motivos": motivos})
        ranking.sort(key=lambda x: x["fit"], reverse=True)
        linhas = [f"{i+1}. {c.get('nome')} — thesis fit {c['fit']}/100 ({'; '.join(c['fit_motivos'])})" for i, c in enumerate(ranking)]
        await ctx.send(sender, Avaliacao(pedido_id=m.pedido_id, texto="Thesis fit ranking:\n" + "\n".join(linhas),
                                         ranking_json=json.dumps(ranking, ensure_ascii=False)))
        return
    sinais = json_seguro(m.sinais_json, {})
    nota, motivos = encaixe(perfil, sinais)
    apostas = apostar_todas(sinais)
    odds = preco_de_mercado(apostas)
    partes = []
    if nota is not None:
        partes.append(f"Thesis fit: {nota}/100 ({'; '.join(motivos)})")
    partes.append(f"Odds of raising the next round within 6 months: {odds:.0%}\n" +
                  "\n".join(f"- {a['estrategia']}: {a['probabilidade']:.0%}. {a['motivo']}" for a in apostas))
    await ctx.send(sender, Avaliacao(pedido_id=m.pedido_id, texto="\n\n".join(partes)))


chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    texto = texto_da_mensagem(msg)
    if len(texto) < 25:
        await ctx.send(sender, resposta(
            "I'm the FundCast Thesis agent. Tell me who you are and what you invest in, e.g.:\n"
            "'Name: Ana Souza; Email: ana@fund.vc; Location: San Francisco; Thesis: AI tools that automate "
            "back-office work for SMBs; Niche: fintech, AI agents; Stage: pre-seed, seed; Avoid: crypto'\n"
            "and I'll turn it into a structured investment thesis that FundCast uses to filter research."))
        return
    p = await montar_perfil(texto)
    await ctx.send(sender, resposta(texto_perfil(p)))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address)
    agent.run()
