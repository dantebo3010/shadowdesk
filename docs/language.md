# Language guide

How we talk about shadowdesk in the README, docs, posts and replies. A test checks the README and docs against the "Don't say" column.

| Say | Don't say | Why |
|---|---|---|
| "your own trading desk", "desk tooling for small teams", "run your account like a professional desk" | "personal hedge fund", "your own hedge fund", "AI fund" | A fund pools and manages money for others. That is a regulated activity almost everywhere (SEBI PMS/AIF in India, SEC/CFTC in the US, the FCA in the UK, VARA in Dubai). Calling software a fund invites a regulator to treat it as one. |
| "proposes trades", "automates inside limits you sign" | "trades for you", "makes you money while you sleep", "set and forget" | It implies the software manages your money, or promises an outcome. |
| "test an idea", "track record in shadow mode" | "proven strategies", "winning strategies", "beats the market", "alpha" (as a claim) | These are performance claims. SEBI bars brokers from associating with platforms that cite algo returns, and most regulators treat return claims as promotions. |
| "hypothetical", "simulated", "shadow results" | Any return, win-rate or Sharpe figure from real data in public material | Even accurate past figures count as performance advertising. Synthetic demo output must be labelled synthetic. |
| "for your own account", "for your fund's own account" | "manage clients' money", "copy my trades", "signals for subscribers" | Advising or managing for others needs registration (investment adviser, research analyst, portfolio manager). |
| "the controls professional desks use" | "institutional-grade returns", "hedge-fund performance" | Describe the process, never the outcome. |
| "you approve", "you sign the mandate" | "fully autonomous AI trader" | The human stays accountable, and saying so is accurate. |

Always include, near any call to action: **"Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker."**
