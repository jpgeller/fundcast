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

# 4) Agentes COMPRADOS no marketplace (deixe "" para desligar)
ADDR_OUTCOME_MEMORY = ""   # Outcome Memory, por hdukkipa. Quando aceitarem a compra, cole: "agent1qdz0yry2u077cse79ueaajnsf4tydha55t26njqgr9vh3msnjx0k2spgv43"
ADDR_BLACKSTAR = "agent1qfzjft3yfkjmxv0v9tycejqvmxzs0tw0zzq8cnfs84w2zde8sp9qjqy7g9l"   # Blackstar News Intelligence, por akshobhya_gupta_dev (compra aceita)

# 5) Glasser (dados premium de empresas, usado pelo Scout). Crie a chave em https://app.glasser.ai (página Keys).
GLASSER_API_KEY = ""   # deixe "" para rodar sem Glasser

# 6) Reporter (4º agente). Seed novo; o endereço você pega ao rodar reporter_agent.py pela 1ª vez
SEED_REPORTER = "troque-por-uma-frase-secreta-longa-reporter-321"
ADDR_REPORTER = ""        # cole aqui depois; vazio = o Concierge manda o relatório em Markdown sozinho
PUBLICAR_LINK = False     # EXTRA: True sobe o PDF em tmpfiles.org e manda link público (apaga em 60 min)
