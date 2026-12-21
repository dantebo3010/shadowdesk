---
name: shadowdesk-propose-trades
description: Research and propose orders to a shadowdesk desk through its risk gate. Use when the user asks you to propose trades, rebalance, act on a signal, or test an idea in shadow or paper mode.
---

# Propose trades through the gate

You propose; the fixed risk gate decides. You can never send an order yourself: shadowdesk's
MCP server has no execution tool.

1. Read first: `desk_info` (allowlist, limits, mode), `get_portfolio`, `get_bars`,
   `get_signals`, `get_model_scores`, `get_event_risk`, and the strategy card
   (`search_knowledge`, `get_knowledge_item`).
2. Keep proposals inside the mandate: symbols on the allowlist, no shorting unless allowed,
   limit orders for NSE and BSE, small sizes. Quantities are units, not money.
3. Call `propose_orders` with a one-paragraph rationale that cites the knowledge items you used.
4. Report each outcome as the gate gave it (accept, submitted, reject, held, unfilled) with its
   reason code. Never argue with a rejection or resubmit to get around a limit.
5. Write what you learned with `write_note` (it is saved as a draft for a person to review).

In shadow mode fills are hypothetical; in paper mode orders go to a test account only. Not
investment advice.
