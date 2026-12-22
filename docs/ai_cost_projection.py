# Measured (staging copy of production, Dec 21): notice analysis (Haiku, text only) $0.0021 avg; company analysis (Sonnet) $0.0229 avg.
NOTICE_TEXT = 0.0021; NOTICE_DOCS = 0.015   # with attachments read: assume ~7x tokens (not measured; no analysis has read documents yet)
COMPANY = 0.0229; ASK = 0.015               # Ask-AI question: assumed between the two measured kinds
NOTICES_PER_MONTH = 119.4 * 30              # stored construction notices per month (measured mean per posting day)
# Per-customer monthly usage scenarios: (company analyses, ask-AI questions, distinct notices opened)
SCEN = {"light": (10, 5, 15), "typical": (25, 20, 35), "heavy": (60, 60, 80)}
def ai_cost(n, s, docs_share=0.3):
    ca, q, opened = SCEN[s]
    distinct = min(NOTICES_PER_MONTH, n * opened * 0.6)    # customers overlap on notices; analyses are shared
    shared = distinct * (NOTICE_TEXT * (1 - docs_share) + NOTICE_DOCS * docs_share)
    return n * (ca * COMPANY + q * ASK) + shared
def infra(n):  # hosting + email + other fixed costs per month (estimates)
    host = 13 if n <= 25 else 30 if n <= 50 else 60 if n <= 100 else 120 if n <= 250 else 220
    email = 0 if n <= 50 else 20 if n <= 250 else 35
    return host + email
def stripe(price): return price * 0.029 + 0.30
print("customers | AI light | AI typical | AI heavy | infra | AI typical per customer")
for n in (10, 25, 50, 100, 250, 500):
    print(n, *(round(ai_cost(n, s), 2) for s in SCEN), infra(n), round(ai_cost(n, "typical") / n, 3))
print()
print("Gross margin (typical AI usage), revenue minus AI, hosting/email and card fees")
print("customers | " + " | ".join(f"${p}" for p in (99, 149, 199, 299)))
rows = []
for n in (10, 25, 50, 100, 250, 500):
    line = [n]
    for p in (99, 149, 199, 299):
        rev = n * p; cost = ai_cost(n, "typical") + infra(n) + n * stripe(p)
        line.append(f"${rev:,.0f} rev, ${rev - cost:,.0f} ({(rev - cost) / rev * 100:.0f}%)")
    print(*line, sep=" | ")
print()
print("Heavy usage worst case at $99:", [(n, round((n*99 - ai_cost(n,'heavy',0.6) - infra(n) - n*stripe(99))/(n*99)*100,1)) for n in (10,100,500)])
print("$50 monthly cap reached at typical usage by about", next(n for n in range(1,2000) if ai_cost(n,'typical') > 50), "customers")
print("Analyzing every construction notice with documents (not authorized):", round(NOTICES_PER_MONTH * NOTICE_DOCS, 2), "per month; text only:", round(NOTICES_PER_MONTH * NOTICE_TEXT, 2))
