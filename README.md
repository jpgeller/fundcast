![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

# FundCast: a prediction market for startup fundraising

**Will this startup raise its next round in 6 months?** Angels, scouts and small VCs decide on gut feel because the signals (hiring, headcount growth, launches, layoffs, silence, investors) are scattered. FundCast turns them into a probability inside ASI:One.

**Try it on ASI:One:** chat with **FundCast Market Maker** and send:
- `What are the odds Ramp raises its next round?`
- `scoreboard`

## Agents

| Agent | What it does | Address | Agentverse profile |
|---|---|---|---|
| FundCast Market Maker | User entry point. Collects bets and prices the probability | `agent1qtgla6jgc2h7z5q5wzwyy4zmu7z0ujkrpathc23wz0c4xtkyv0xyw3merex` | [Profile](https://agentverse.ai/agents/details/agent1qtgla6jgc2h7z5q5wzwyy4zmu7z0ujkrpathc23wz0c4xtkyv0xyw3merex/playground/profile) |
| FundCast Scout | Finds public signals on any startup via ASI:One LLM + web search, with sources | `agent1qt8he6jcs9q46gc8lh3f4zk5atepuu27p9sevudjh59nereva395cqpu48d` | [Profile](https://agentverse.ai/agents/details/agent1qt8he6jcs9q46gc8lh3f4zk5atepuu27p9sevudjh59nereva395cqpu48d/playground/profile) |
| FundCast Trader | Bets with 3 strategies: Momentum, Skeptic, Network | `agent1qvfu9l8trve69z94r0ulg7jh9u9ut7hmg2hr7y9ew2u6nhjmu23t2syttef` | [Profile](https://agentverse.ai/agents/details/agent1qvfu9l8trve69z94r0ulg7jh9u9ut7hmg2hr7y9ew2u6nhjmu23t2syttef/playground/profile) |

## How it works (agent-to-agent)

```
User (ASI:One) -> Market Maker --PedidoSinais--> Scout --(ASI:One API, web search)
                               <--Sinais-------
                  Market Maker --PedidoAposta--> Trader (Momentum / Skeptic / Network)
                               <--Apostas------
User <- probability + reasons + sources + backtest scoreboard
```

- All 3 agents use uAgents, are registered on Agentverse (mailbox) and implement the Agent Chat Protocol.
- Market price = credit-weighted average of the 3 strategies' probabilities. Credits are simulated.
- Backtest: strategies are scored on startups whose next-round outcome is already known.
- Error handling: timeouts (120 s) and Scout failures are reported to the user.

## Run it

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp config_exemplo.py config.py   # fill seeds + ASI:One API key
python trader_agent.py           # copy its address into config.py
python scout_agent.py            # copy its address into config.py
python market_maker.py
```
Open each "Agent inspector" link printed in the terminal and click **Connect → Mailbox**.

**Extra resources:** an ASI:One API key (https://asi1.ai).

## Credits
Marketplace items we bought and used:
- _TBD: item name, creator, address_
- _TBD: item name, creator, address_

Built at AgentVerse Winterhack (Dec 18, 2026). Simulated credits; small backtest. Not investment advice.
