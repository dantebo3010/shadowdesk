# shadowdesk

**A professional trading desk for one trader or a small team.**

A research team, a risk desk and a compliance check: for one person, or shared by a small team with clear roles. Your AI agent researches and proposes. Limits that you sign decide. Every strategy proves itself in simulation and shadow before it touches money.

---

## The pitch

Professional desks don't win on ideas alone. They win on process. Every idea is written down and tested. Every order passes a risk check. Nothing goes live until it has a track record, and when something goes wrong, they can trace why.

Until now that process took a large team. shadowdesk gives it to a solo trader or a small team, working through Claude Code or Codex.

- **Your agent does the research.** It reads prices, signals, model scores and the event calendar, writes up its reasoning, and proposes trades.
- **Your rules decide.** A fixed risk gate checks every proposal against limits that you set and sign: position sizes, maximum daily loss, drawdown and allowed markets. The agent cannot go around it.
- **Strategies earn their way to real money.** Each one climbs a ladder: simulation, then shadow (live prices, no orders), then paper (test accounts), then live. It only moves up when it meets the criteria you set and you approve.
- **Everything is on the record.** Every idea, decision and order is kept in a tamper-evident journal and a searchable knowledge base, so you can always answer "why did we make that trade?"
- **Built for small teams too.** Give people roles: researcher, risk and approver. The person who proposes a strategy or mandate can't also approve it (segregation of duties, through closegate). The knowledge base is shared through git, and every journal entry records who or what acted.
- **It runs on your machine.** No hosted service, no account with us, and your keys never leave your computer.

Works with crypto exchanges (through ccxt), Interactive Brokers and Alpaca, with Zerodha and other brokers on the way. It is built on Esploro's open-source tools for signals, models, event risk and compliance.

## Who it's for

- Crypto traders who want automation with real guardrails.
- Small trading teams, prop desks and small funds that want a shared desk process (research notes, risk limits, four-eyes sign-off and an audit trail) without building one from scratch, for their own account.
- Anyone who wants to test an idea properly before risking money on it.

## What it is not

- **Not a fund.** It does not manage, pool or hold anyone's money.
- **Not investment advice.** It does not tell you what to buy, and nothing it produces is a recommendation.
- **Not a promise of profit.** Trading can lose money, including more than you expect. Simulated and shadow results are hypothetical and do not predict live results.
- **Not a hosted service.** You run it yourself, and you are responsible for your account, your broker's terms and the rules that apply to you.

> **Status: early work in progress.** The code is being built now. Simulation, shadow and paper modes come first; live trading follows in v0.2. Nothing here is published to any package registry yet.

## Read more

- [Language guide](docs/language.md): the words we use about shadowdesk, and the ones we don't.
- [Regulatory notes](docs/regulatory.md): SEBI's algo trading rules, broker API terms, crypto rules in India and elsewhere. Not legal advice.

---

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**
