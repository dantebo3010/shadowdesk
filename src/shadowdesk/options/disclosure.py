"""The options risk disclosure, shown whenever an options strategy runs.

Its SHA-256 is journalled with every options session, with whether a person
acknowledged it (``strategy.disclosure_acknowledged`` in the config).
"""

from __future__ import annotations

from shadowdesk.journal import sha256_text

OPTIONS_RISK_DISCLOSURE = """\
OPTIONS RISK DISCLOSURE (read before using options, even in simulation)
- Options can lose the whole premium paid, and can lose it fast near expiry.
  Sold options can lose more than the premium received; shadowdesk only allows
  defined-risk structures by default.
- SEBI's own studies found most individual F&O traders in India lost money:
  93% over FY22-FY24 (SEBI PR 22/2024,
  https://www.sebi.gov.in/sebi_data/attachdocs/sep-2024/1727086965496.pdf) and
  87.7% in FY26 (SEBI PR 50/2026,
  https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787236407005.pdf).
- In the US, your broker must give you OCC's "Characteristics and Risks of
  Standardized Options" before approving options trading
  (https://www.theocc.com/company-information/documents-and-archives/options-disclosure-document).
- UK residents: UK firms may not sell crypto derivatives to retail clients
  (FCA PS20/10, https://www.fca.org.uk/publications/policy-statements/ps20-10-prohibiting-sale-retail-clients-investment-products-reference-cryptoassets).
- Simulated and shadow results are hypothetical, on modelled prices and fills.
Not investment advice. shadowdesk is software you run yourself; it is not a
fund, adviser or broker."""

DISCLOSURE_SHA256 = sha256_text(OPTIONS_RISK_DISCLOSURE)
