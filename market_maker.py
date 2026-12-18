"""MARKET MAKER do FundCast: é com ele que o usuário fala no ASI:One.
Fluxo: usuário -> (Scout, se a startup não está no backtest) -> Trader -> resposta com probabilidade.
Rode com:  python market_maker.py"""
import json, time
from datetime import datetime, timezone
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import (STARTUPS, Apostas, PedidoAposta, PedidoSinais, Sinais, achar_startup, json_seguro,
                   lista_startups, novo_id, preco_de_mercado, resposta, texto_da_mensagem, texto_placar)
import config

agent = Agent(name="fundcast_market_maker", seed=config.SEED_MARKET_MAKER, port=8001,
              mailbox=True, publish_agent_details=True)

LIMITE_SEGUNDOS = 120
pendentes = {}   # pedido_id -> {usuario, nome, resumo, fontes, chave, inicio}

AJUDA = ("I'm FundCast: a prediction market where AI traders bet on whether a startup will raise "
         "its next round within 6 months. Try:\n"
         "- 'What are the odds Ramp raises its next round?' (any startup)\n"
         f"- 'Odds for Acme AI?' (backtest: {lista_startups()})\n"
         "- 'scoreboard' (which strategy is most accurate)")

chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    texto = texto_da_mensagem(msg)
    baixo = texto.lower()
    if not texto or baixo in ("hi", "hello", "hey", "help", "oi", "start"):
        await ctx.send(sender, resposta(AJUDA))
        return
    if "placar" in baixo or "scoreboard" in baixo:
        await ctx.send(sender, resposta(texto_placar()))
        return

    pid = novo_id()
    chave = achar_startup(texto)
    if chave:   # startup do backtest: sinais já guardados, vai direto ao Trader
        s = STARTUPS[chave]
        pendentes[pid] = {"usuario": sender, "nome": s["nome"], "resumo": "", "fontes": "", "chave": chave, "inicio": time.time()}
        await ctx.send(config.ADDR_TRADER, PedidoAposta(pedido_id=pid, nome=s["nome"], sinais_json=json.dumps(s["sinais"])))
    else:       # qualquer outra: pede sinais ao Scout primeiro
        pendentes[pid] = {"usuario": sender, "nome": "", "resumo": "", "fontes": "", "chave": None, "inicio": time.time()}
        await ctx.send(config.ADDR_SCOUT, PedidoSinais(pedido_id=pid, pergunta=texto))
    ctx.logger.info(f"Pedido {pid} aberto: {texto}")


@agent.on_message(Sinais)
async def on_sinais(ctx: Context, sender: str, s: Sinais):
    p = pendentes.get(s.pedido_id)
    if not p:
        return
    if not s.ok:
        pendentes.pop(s.pedido_id, None)
        await ctx.send(p["usuario"], resposta(s.erro or "I couldn't find signals for that startup."))
        return
    p.update(nome=s.nome, resumo=s.resumo, fontes=s.fontes)
    await ctx.send(config.ADDR_TRADER, PedidoAposta(pedido_id=s.pedido_id, nome=s.nome, sinais_json=s.sinais_json))


@agent.on_message(Apostas)
async def on_apostas(ctx: Context, sender: str, a: Apostas):
    p = pendentes.pop(a.pedido_id, None)
    if not p:
        return
    apostas = json_seguro(a.apostas_json, [])
    if not apostas:
        await ctx.send(p["usuario"], resposta("The Trader could not place bets. Please try again."))
        return
    preco = preco_de_mercado(apostas)
    linhas = [f"- {x['estrategia']}: {x['probabilidade']:.0%} ({x['creditos']} credits). {x['motivo']}" for x in apostas]
    partes = [f"Odds that {p['nome']} raises its next round within 6 months: {preco:.0%}",
              "Trader bets:\n" + "\n".join(linhas)]
    if p["resumo"]:
        partes.append(f"Signals (Scout): {p['resumo']}")
    if p["fontes"]:
        partes.append(f"Sources: {p['fontes']}")
    if p["chave"]:
        real = STARTUPS[p["chave"]]["resultado"]
        partes.append(f"Backtest: in real life it {'DID raise' if real else 'did NOT raise'}.")
    partes.append(texto_placar())
    partes.append("Simulated credits. Not investment advice.")
    await ctx.send(p["usuario"], resposta("\n\n".join(partes)))


# Se o Scout ou o Trader não responder, avisa o usuário em vez de ficar mudo
@agent.on_interval(period=15.0)
async def limpar_atrasados(ctx: Context):
    agora = time.time()
    for pid, p in list(pendentes.items()):
        if agora - p["inicio"] > LIMITE_SEGUNDOS:
            pendentes.pop(pid, None)
            await ctx.send(p["usuario"], resposta("The agents took too long to respond. Please try again in a minute."))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address)
    agent.run()
