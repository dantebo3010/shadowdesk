---
name: shadowdesk-first-run
description: Run shadowdesk's offline tour and explain it. Use when the user has just installed shadowdesk, asks "what is shadowdesk", "show me shadowdesk", "run shadowdesk try", or wants a walkthrough of the desk, its risk gate, journal or reports.
---

# First run: the shadowdesk tour

1. Call the `run_tour` MCP tool (or run `shadowdesk try` if the CLI is installed). It builds a
   starter desk in a temporary folder, simulates three strategies (crypto momentum, an equity
   trend, a NIFTY put credit spread), rehearses shadow mode and verifies every journal. It is
   offline and uses SYNTHETIC data.
2. Walk the user through the result in plain words:
   - what each strategy did (return, drawdown, number of trades), saying clearly that the data
     is generated and the numbers mean nothing about a real market;
   - what the risk gate rejected and why, using the reason codes;
   - for the options strategy, the risk disclosure that was shown, and that only defined-risk
     structures are allowed by default;
   - that "journal OK" means the hash chain checked out, so nothing was changed afterwards.
3. Say what comes next: `shadowdesk setup` installs the whole stack (signals, events, models,
   the regulatory checks, m9m and grite) at pinned versions, then `shadowdesk doctor` shows each
   component and what shadow on real data and paper need; `shadowdesk init` makes another desk.

Never present any number as a prediction or a recommendation. End with: "Not investment advice.
Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or
broker."
