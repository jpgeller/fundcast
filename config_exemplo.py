"""COPIE este arquivo para config.py e preencha. NUNCA suba o config.py no GitHub (seeds e chave são segredos)."""

# 1) Seeds: frases secretas, uma por agente. Mesmo seed = mesmo endereço sempre.
SEED_MARKET_MAKER = "troque-por-uma-frase-secreta-longa-mm-123"
SEED_TRADER = "troque-por-uma-frase-secreta-longa-trader-456"
SEED_SCOUT = "troque-por-uma-frase-secreta-longa-scout-789"

# 2) Chave da API do ASI:One (só o Scout usa). Crie em https://asi1.ai (área de desenvolvedor / API Keys).
ASI_ONE_API_KEY = "cole-sua-chave-aqui"
ASI_ONE_MODEL = "asi1"   # se der erro de modelo, troque para "asi1-mini"

# 3) Endereços (preencha DEPOIS de rodar Trader e Scout pela primeira vez; eles imprimem "ENDEREÇO: agent1q...")
ADDR_TRADER = "agent1q...COLE_AQUI"
ADDR_SCOUT = "agent1q...COLE_AQUI"
