---
name: shadowdesk-review-shadow
description: Review a shadowdesk shadow or paper session. Use when the user asks how the shadow desk did, to review would-be fills, or whether a strategy is ready for paper.
---

# Review a shadow session

1. Call `get_report` (whole run, or `day=YYYY-MM-DD`) and `get_journal`.
2. Explain: hypothetical return and drawdown, would-be fills marked to later prices, costs,
   rejections by reason code, kill-switch events, and whether the journal verifies.
3. Compare with the strategy card's expectations and the sim. Point out where shadow and sim
   differ and why (fills, costs, data gaps).
4. For promotion to paper, say what is needed: a person reviews the card
   (`shadowdesk review`), someone other than the requester approves the promotion
   (`shadowdesk promote ... --to paper`), and doctor's paper checklist is clear. You cannot
   approve anything yourself.

Results are hypothetical. Not investment advice.
