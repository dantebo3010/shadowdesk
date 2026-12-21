# Controls

Each shadowdesk control, where it lives in the code, how it is tested, and
the closest chapter in Esploro Group Press's
[Governed by Design](https://github.com/esploro-group/governed-by-design)
(UK banking volume, draft). Chapter ids are stable; the book's text is
CC BY-NC-SA 4.0, so this page links and cites it rather than copying it.

| Control | In shadowdesk | Tested by | Governed by Design |
|---|---|---|---|
| Mandate and authority limits | `desk/mandate.yaml`; its SHA-256 in every run | `test_team.py` (mandate change detected) | `GOV-3` (accountability, risk appetite), `GOV-9` (decision controls, transaction limits), `ARC-5` (policy lifecycle) |
| Deterministic risk gate with reason codes | `risk.py`, `options/risk.py`, `gate.py` | `test_risk.py`, `test_options.py` | `GOV-9` (processing controls), `ARC-3` (making controls unskippable), `ARC-5` (policy enforcement model), `IMP-5` |
| Order rate limit (default 2, ceiling 5) | `risk.py` | `test_risk.py` | `GOV-9` (transaction limits) |
| Limit-only orders on NSE and BSE | `risk.py`, options sim | `test_risk.py`, `test_options.py` | `GOV-9` |
| Kill switches (drawdown, daily loss, halt, reconciliation) | `risk.py`, `shadow.py`, `oms.py` | `test_risk.py`, `test_paper.py` | `GOV-9` (kill switches, circuit breakers), `ARC-8`, `IMP-10`, `IMP-20` (runbooks) |
| Hash-chained journal and `verify` | `journal.py`, `verify.py` | `test_journal.py` | `GOV-10` (audit evidence, retention), `ARC-3` (mandatory audit trail), `IMP-16` |
| Secrets kept out of logs and journal | `secrets.py` | `test_secrets.py` | `GOV-10` |
| Mode ladder and promotion | `shadow.py` (`check_promotion`), `cli.py` | `test_team.py`, `test_paper.py` | Closest: `GOV-3` (tiered approach), `GOV-12` (phased deployment), `ARC-12` (canary deployment) |
| Segregation of duties and single-use approvals | `team.py` | `test_team.py` | `GOV-3` (three lines of defence) |
| Paper reaches test accounts only; live refused | `execution/`, `gate.py` | `test_paper.py` | `ARC-3` |
| Read-only data adapters | `data/base.py`, `venues.py` | `test_readonly.py` | `ARC-3` |
| No execution tool for agents | `mcp_server.py` | `test_mcp.py` | `ARC-3` |
| Venue terms, residency and key scope | `terms.py`, `keycheck.py` | `test_terms.py`, `test_integrations.py` | `GOV-9` |
| Model and backtest risk | sigc compile check, autoxgb card hash | `test_integrations.py` | `GOV-4`, `IMP-15` |
| Options risk disclosure recorded | `options/disclosure.py` | `test_options.py` | `GOV-10` |
| Market-abuse checks (advisory) | `integrations/carveout.py` | `test_integrations.py` | Not covered by the UK volume (algorithmic trading and market-abuse controls belong to the proposed capital-markets volume) |

The book has no shadow or paper stage; the mapping for the mode ladder is the
closest match, not an exact one.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
