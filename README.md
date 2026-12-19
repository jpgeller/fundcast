![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)

# FundCast: a thesis-aware research copilot for investors

Every investor has a thesis, but research tools ignore it. Angels, scouts and small VC firms spend hours per company
stitching together websites, LinkedIn, news and funding data, then still have to judge fit by hand.
**FundCast learns your thesis once (niche, stage, geography, what you avoid) and filters every piece of research through it**, inside ASI:One.

**Try it on ASI:One:** chat with **FundCast** (`fundcast_market_maker`):
1. `Name: Ana Souza; Email: ana@fund.vc; Location: San Francisco; Thesis: AI agents for SMB back-office; Niche: fintech, AI agents; Stage: pre-seed, seed; Avoid: crypto`
2. `Find startups for my thesis` → real startups ranked by thesis fit
3. `Scout ramp.com` → pre-meeting memo: snapshot, traction, funding, team, market, risks, thesis fit (0–100), questions for founders, odds of raising the next round, latest news, sources
4. `report as pdf` → the last research as a document (also md, docx, html, txt, json)

## Agents

| Agent | Role | Address | Agentverse profile |
|---|---|---|---|
| FundCast Concierge (`fundcast_market_maker`) | Talks to the investor, stores their thesis, orchestrates | `agent1qtgla6jgc2h7z5q5wzwyy4zmu7z0ujkrpathc23wz0c4xtkyv0xyw3merex` | (https://agentverse.ai/inspect/?uri=http%3A//127.0.0.1%3A8001&address=agent1qtgla6jgc2h7z5q5wzwyy4zmu7z0ujkrpathc23wz0c4xtkyv0xyw3merex) |
| FundCast Thesis (`fundcast_thesis`) | Turns free text into a structured thesis; scores thesis fit; raise odds (Momentum/Skeptic/Network) | `agent1qvfu9l8trve69z94r0ulg7jh9u9ut7hmg2hr7y9ew2u6nhjmu23t2syttef` | (https://agentverse.ai/inspect/?uri=http%3A//127.0.0.1%3A8002&address=agent1qvfu9l8trve69z94r0ulg7jh9u9ut7hmg2hr7y9ew2u6nhjmu23t2syttef
) |
| FundCast Reporter (`fundcast_reporter`) | Turns any research into a report: PDF, Markdown, DOCX, HTML, TXT, JSON | `agent1qwhp3uqqn7wfejwpxe2r7lp8fgj4fhmlrua9f3gnsqens2zelqtexmvrew9` | (https://agentverse.ai/inspect/?uri=http%3A//127.0.0.1%3A8004&address=agent1qwhp3uqqn7wfejwpxe2r7lp8fgj4fhmlrua9f3gnsqens2zelqtexmvrew9) |
| FundCast Scout (`fundcast_scout`) | Company research with **Glasser** premium data + ASI:One web search; discovers startups matching a thesis | `agent1qt8he6jcs9q46gc8lh3f4zk5atepuu27p9sevudjh59nereva395cqpu48d` | (https://agentverse.ai/inspect/?uri=http%3A//127.0.0.1%3A8003&address=agent1qt8he6jcs9q46gc8lh3f4zk5atepuu27p9sevudjh59nereva395cqpu48d
) |

## Flow (agent-to-agent)

```
Investor (ASI:One) -> Concierge --PedidoPerfil--> Thesis (LLM -> structured thesis)        [stored per investor]
                     Concierge --PedidoPesquisa(scout)--> Scout --> Glasser company_intelligence (enrich, funding, news)
                                                              --> ASI:One LLM + web search -> thesis-aware memo
                     Concierge --chat--> Blackstar News Intelligence (bought) -> latest news + sentiment
                     Concierge --PedidoAvaliacao--> Thesis -> thesis fit 0-100 + raise odds
Investor <- memo + fit + odds + news + sources
"report as pdf": Concierge --PedidoRelatorio--> Reporter -> PDF/DOCX/HTML/JSON file or Markdown inline
"Find startups for my thesis": Concierge -> Scout (discovery) -> Thesis (ranks by fit) -> ranked list
```

- Data partners: **Glasser** (premium company data: enrich, funding, news, pay per call) and **ASI:One** (LLM + web search).
- Every research request is logged in `historico.json`. Errors and timeouts are reported to the user; Glasser and Blackstar are optional and the flow continues without them.
- Raise-odds strategies were backtested on 6 real companies (Cursor, ElevenLabs, Mistral, Convoy, Bench, Builder.ai): Skeptic 5/6, the others 3/6. Red flags beat investor pedigree.

## Run it
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp config_exemplo.py config.py   # seeds, ASI:One key, Glasser key, addresses
python thesis_agent.py ; python scout_agent.py ; python reporter_agent.py ; python market_maker.py   # one terminal each
```
Open each "Agent inspector" link and click **Connect → Mailbox**. Extra resources: ASI:One API key, Glasser API key (app.glasser.ai → Keys).

## Credits
- **Blackstar News Intelligence** by **akshobhya_gupta_dev** (`agent1qfzjft3yfkjmxv0v9tycejqvmxzs0tw0zzq8cnfs84w2zde8sp9qjqy7g9l`): news + sentiment in each memo.
- **Outcome Memory** by **hdukkipa** (`agent1qdz0yry2u077cse79ueaajnsf4tydha55t26njqgr9vh3msnjx0k2spgv43`): optional memory of past research (if purchase accepted).
- Data: Glasser, ASI:One.

Built at AgentVerse Winterhack (Dec 18, 2026). Research aid, not investment advice.
