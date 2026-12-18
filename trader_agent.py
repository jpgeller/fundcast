"""TRADER do FundCast: 3 estratégias (Momentum, Cético, Rede) num agente só.
Rode com:  python trader_agent.py"""
import json
from datetime import datetime, timezone
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, chat_protocol_spec
from comum import (STARTUPS, Apostas, PedidoAposta, achar_startup, apostar_todas, json_seguro,
                   lista_startups, preco_de_mercado, resposta, texto_da_mensagem, texto_placar)
import config

agent = Agent(name="fundcast_trader", seed=config.SEED_TRADER, port=8002,
              mailbox=True, publish_agent_details=True)


# A2A: o Market Maker manda os sinais, o Trader devolve 3 apostas
@agent.on_message(PedidoAposta)
async def on_pedido(ctx: Context, sender: str, pedido: PedidoAposta):
    sinais = json_seguro(pedido.sinais_json, {})
    apostas = apostar_todas(sinais)
    ctx.logger.info(f"Apostas em {pedido.nome}: {[(a['estrategia'], a['probabilidade']) for a in apostas]}")
    await ctx.send(sender, Apostas(pedido_id=pedido.pedido_id, apostas_json=json.dumps(apostas, ensure_ascii=False)))


# Chat direto no ASI:One (exigência do evento: todo agente fala chat)
chat = Protocol(spec=chat_protocol_spec)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    texto = texto_da_mensagem(msg)
    chave = achar_startup(texto)
    if not chave:
        await ctx.send(sender, resposta(
            "I'm the FundCast Trader. I bet with 3 strategies: Momentum (growth), Skeptic (red flags) "
            "and Network (investors). Ask me about a backtest startup "
            f"({lista_startups()}) or use the FundCast Market Maker for any startup.\n\n" + texto_placar()))
        return
    s = STARTUPS[chave]
    apostas = apostar_todas(s["sinais"])
    linhas = [f"- {a['estrategia']}: {a['probabilidade']:.0%} ({a['creditos']} credits). {a['motivo']}" for a in apostas]
    await ctx.send(sender, resposta(
        f"My bets on {s['nome']} raising its {s['proxima_rodada']} within 6 months "
        f"(combined price {preco_de_mercado(apostas):.0%}):\n" + "\n".join(linhas)))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)

if __name__ == "__main__":
    print("ENDEREÇO:", agent.address)
    agent.run()
