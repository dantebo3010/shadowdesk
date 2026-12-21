---
name: shadowdesk-post-mortem
description: Write a post-mortem for a shadowdesk incident or losing period. Use when the kill switch tripped, a reconciliation failed, a strategy lost more than expected, or the user asks "what went wrong".
---

# Post-mortem

1. Gather facts from `get_journal` (decisions, kill_switch, reconcile, order records) and
   `get_report`. Quote journal sequence numbers and hashes; do not paraphrase numbers.
2. Write with `write_note` (kind post-mortem), in this shape: what happened (timeline with
   journal seq numbers), impact (hypothetical or paper), why the gate did or did not stop it,
   what we change (limits, strategy card, data), and open questions.
3. Leave it as a draft. A person reviews it with `shadowdesk review`.

No blame, no guesses presented as facts. Not investment advice.
