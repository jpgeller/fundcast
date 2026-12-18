"""SCOUT do FundCast: busca sinais públicos de qualquer startup com o LLM do ASI:One (com busca na web).
Rode com:  python scout_agent.py"""
import asyncio, json
from datetime import datetime, timezone
import requests
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import CAMPOS, ROTULOS, PedidoSinais, Sinais, resposta, texto_da_mensagem
import config

agent = Agent(name="fundcast_scout", seed=config.SEED_SCOUT, port=8003,
              mailbox=True, publish_agent_details=True)

URL = "https://api.asi1.ai/v1/chat/completions"

PROMPT = """You are a venture capital analyst. The user wrote: "{pergunta}"
1) Identify the startup they are asking about.
2) Search the web for recent public signals about it.
Reply ONLY with valid JSON, no text before or after, in this format:
{{"nome": "startup name, or empty if none",
  "sinais": {{{campos}}},
  "resumo": "3 sentences in English with the most important signals",
  "fontes": ["url1", "url2"]}}
Use null for any signal you cannot confirm. Do not invent numbers."""


def chamar_llm(pergunta: str) -> dict:
    campos = ", ".join(f'"{k}": <{v}>' for k, v in CAMPOS.items())
    corpo = {"model": config.ASI_ONE_MODEL, "web_search": True, "temperature": 0.2,
             "messages": [{"role": "user", "content": PROMPT.format(pergunta=pergunta, campos=campos)}]}
    r = requests.post(URL, json=corpo, timeout=90,
                      headers={"Authorization": f"Bearer {config.ASI_ONE_API_KEY}"})
    r.raise_for_status()
    texto = r.json()["choices"][0]["message"]["content"]
    inicio, fim = texto.find("{"), texto.rfind("}")   # tira texto extra em volta do JSON
    return json.loads(texto[inicio:fim + 1])


async def buscar(pergunta: str) -> dict:
    """Devolve {ok, nome, sinais, resumo, fontes, erro}. Nunca levanta exceção."""
    try:
        d = await asyncio.to_thread(chamar_llm, pergunta)
        if not d.get("nome"):
            return {"ok": False, "erro": "I couldn't identify the startup. Include its name, e.g. 'What are the odds Ramp raises its next round?'"}
        sinais = {k: d.get("sinais", {}).get(k) for k in CAMPOS}
        fontes = d.get("fontes") or []
        return {"ok": True, "nome": d["nome"], "sinais": sinais, "resumo": d.get("resumo", ""),
                "fontes": ", ".join(fontes) if isinstance(fontes, list) else str(fontes), "erro": ""}
    except Exception as e:
        return {"ok": False, "erro": f"Could not fetch signals ({type(e).__name__}). Please try again in a minute."}


# A2A: o Market Maker pede sinais
@agent.on_message(PedidoSinais)
async def on_pedido(ctx: Context, sender: str, pedido: PedidoSinais):
    ctx.logger.info(f"Buscando sinais: {pedido.pergunta}")
    d = await buscar(pedido.pergunta)
    await ctx.send(sender, Sinais(pedido_id=pedido.pedido_id, ok=d["ok"], nome=d.get("nome", ""),
                                  sinais_json=json.dumps(d.get("sinais", {}), ensure_ascii=False),
                                  resumo=d.get("resumo", ""), fontes=d.get("fontes", ""), erro=d.get("erro", "")))


# Chat direto no ASI:One: "sinais da Ramp" -> resumo padrão (é isso que vendemos no marketplace)
chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    d = await buscar(texto_da_mensagem(msg))
    if not d["ok"]:
        await ctx.send(sender, resposta(d["erro"]))
        return
    linhas = [f"- {ROTULOS[k]}: {'not confirmed' if v is None else v}" for k, v in d["sinais"].items()]
    await ctx.send(sender, resposta(
        f"Public signals for {d['nome']}:\n{d['resumo']}\n\n" + "\n".join(linhas) + f"\n\nSources: {d['fontes'] or 'none'}"))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address)
    agent.run()
