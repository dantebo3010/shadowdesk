# shadowdesk and broker, exchange and data-vendor terms

> **This is not legal advice.** The shadowdesk maintainers wrote this summary to help you see which venue terms touch the project. We are not lawyers. Terms change without notice, and many venues say that continuing to use their API means you accept the new version. Read the current terms yourself before you connect an account.
>
> **Current as of 21 December 2026.** We checked every source linked below on that date. Where a venue's page blocked our fetcher, we say so and mark the claim as **seen only in a search-engine excerpt of the official page**. Where we could not find a primary source at all, we say **not verified**.

> **Note for v0.1 as built.** Since this page was written, v0.1 also has a
> **paper** mode that sends orders to test accounts only (Alpaca paper, IB
> paper accounts on the paper port, Binance, Bybit and Deribit testnets, OKX
> demo trading). Data adapters stay read-only. Section 18 is applied as
> described in [venues.md](venues.md); items not yet built are listed there.

This page adds to [the regulatory guide](regulatory.md), which covers India (SEBI, NSE, Zerodha Kite) and crypto in India. It does not repeat that material.

## How to read this page

- **shadowdesk v0.1 never sends an order.** Simulation runs a historical rerun against a paper broker. Shadow mode reads live data and writes down what it would have done. Every adapter is read-only.
- **Each user brings their own account, keys and data subscriptions.** shadowdesk never holds keys for anyone else and never passes data between users.
- **Machine use and screen use.** Exchanges price and license data differently depending on whether a person looks at it on a screen or a program consumes it. This page calls the two **screen use** and **machine use**. Exchange documents use other words for the same split. shadowdesk in shadow mode is **machine use**: a program reads the data and makes decisions.
- **Verdicts.** Each venue gets one of three verdicts for v0.1:
  - **Fine for read-only shadow**: nothing we found in the terms conflicts with personal, read-only simulation and shadow use.
  - **Needs the user to acknowledge terms**: usable, but a term is unclear, not public, or puts a duty on the user. The adapter should stay off until the user records that they have read the terms.
  - **Avoid**: a term we found appears to prohibit shadowdesk's use. No adapter in v0.1.

## Verdicts at a glance

| Venue | Verdict | The deciding point |
|---|---|---|
| Interactive Brokers | Fine for read-only shadow | Keep TWS "Read-Only API" switched on. Market data needs the user's own subscriptions and questionnaires. |
| Alpaca | Fine for read-only shadow | Personal, non-commercial use. Paper accounts are open to anyone. |
| Charles Schwab Trader API | Needs acknowledgement | Governing agreement is behind a login. No paper trading. Weekly re-login. |
| Tradier | Fine for read-only shadow | "Personal use only" unless you are a partner. Sandbox exists. |
| OANDA v20 | Fine for read-only shadow | "Internal Use" includes analysis. Practice account exists. |
| Saxo OpenAPI | Needs acknowledgement | No market data in SIM. Live app needs a funded account and accepted disclaimers. |
| IG | **Avoid** | The API terms we found require software "developed by you and not a third party". |
| Tastytrade | Needs acknowledgement | Data use is "limited to trading" and watchlists. No bulk data collection. |
| Futu / moomoo | Needs acknowledgement | Mandatory in-app questionnaire and agreements. Text not public. |
| Tiger Brokers | Needs acknowledgement | API quotes bought separately. Agreement text not found. |
| Upstox | Fine for read-only shadow | Policy expressly allows private paper trading and local storage. |
| Dhan | Needs acknowledgement | No API terms found. Data API is a paid subscription. |
| Angel One SmartAPI | Needs acknowledgement | Login takes password and TOTP. Staff say personal use still needs a static IP. |
| Fyers | **Avoid** | Terms bar using exchange data for "paper trading ... and virtual trading purposes". |
| ICICI Breeze | Needs acknowledgement | No API-specific terms found. Daily session key. |
| Deribit | Fine for read-only shadow, **outside its restricted jurisdictions** | Personal use of market data only. US, Canada and Japan residents and UK retail clients are barred. |
| OKX | Needs acknowledgement | Personal use only. A clause ties AI-agent use to the AI provider's own terms. India, Canada, Japan, Hong Kong and most US users are restricted. |
| Bybit | Needs acknowledgement | API data terms not verified. Restricted in the US, Canada, Hong Kong, Singapore and more. |
| kabu STATION API (Japan) | **Avoid** | Using programs "created by third parties" is prohibited, "paid or free". |
| Massive (formerly Polygon.io) | Fine for read-only shadow | Individual plans allow "your own personal applications". |
| Databento | Needs acknowledgement | Live data needs a subscriber-status questionnaire or a venue licence. Internal use only. |

---

## 1. Interactive Brokers (IBKR)

IBKR's main documentation site blocked our fetcher (HTTP 403). The points below come from IBKR's older TWS API documentation on `interactivebrokers.github.io`, from `ibkrguides.com`, and from search-engine excerpts of `interactivebrokers.com`, as marked.

**APIs and library**
- Two official APIs: the TWS API (a socket connection to Trader Workstation or IB Gateway running on your machine) and the Client Portal Web API (REST through a local gateway or OAuth).
- Main Python library: **ib_async**, licence **BSD-2-Clause**. It says it "is not affiliated with Interactive Brokers Group, Inc." ([ib_async README](https://github.com/ib-api-reloaded/ib_async))

**Account, subscriptions and paper**
- A paper account mirrors the live account: "Trading permissions, market data subscriptions, base currency, and other account configurations are the same", and "A paper trading account will not be opened until your account has been funded." ([IBKR guide: About Paper Trading Accounts](https://www.ibkrguides.com/clientportal/aboutpapertradingaccounts.htm))
- Real-time and historical data through the API needs "live market data subscriptions for the requested instruments". Every user starts with 100 market data lines. Paper users can share the live user's subscriptions, but not while the live user is logged in elsewhere. ([TWS API docs: market data](https://interactivebrokers.github.io/tws-api/market_data.html))
- In Client Portal, users choose data for TWS, for third-party screen apps, or for "API trading applications", and some choices need agreements signed. Subscriptions are "terminated if you have not logged into Trader Workstation (TWS) for 60 days." ([IBKR guide: Subscribe to Market Data](https://www.ibkrguides.com/orgportal/usersettings/marketdatasubscriptions.htm))
- IBKR says "a handful of market data questionnaires" must be completed to get market data through the API, or the user is "set to deny API market data access". *Seen only in a search-engine excerpt* of [IBKR: Understanding Compliance Certifications](https://www.interactivebrokers.com/docs/market-data/compliance/understanding-certification). We could not read which questionnaires.
- Without a completed non-professional questionnaire, "the default market data status will be professional". *Search-engine excerpt* of [IBKR FAQ: market data non-professional questionnaire](https://ibkrguides.com/kb/market-data-non-professional.htm) (now redirects to an IBKR page we could not fetch).

**Automated access, personal use, simulation, storage, redistribution**
- We found no IBKR terms text forbidding personal automated use, simulation, or local storage. We could not read IBKR's API agreement itself. **Not verified.**
- The non-professional questionnaire asks whether you redistribute data to any third party. *Search-engine excerpt*, same FAQ as above. Redistribution would make you a professional subscriber.

**Rate limits**
- TWS API: "up to fifty messages per second", counted across all connected clients. ([TWS API introduction](https://interactivebrokers.github.io/tws-api/introduction.html))
- Historical data pacing violations: identical requests within 15 seconds; six or more requests for the same contract, exchange and tick type within two seconds; more than 60 requests in ten minutes. BID_ASK requests count twice. ([TWS API: historical limitations](https://interactivebrokers.github.io/tws-api/historical_limitations.html))
- Client Portal Web API: the CP Gateway is limited to 10 requests per second. Sources disagree on the global per-session limit (10 or 50 per second). Over-limit requests get HTTP 429 and the IP can be blocked for a time. *Search-engine excerpts* of [IBKR Web API docs](https://www.interactivebrokers.com/campus/ibkr-api-page/webapi-doc/). **The global figure is not verified.**

**What changes a read-only adapter**
- **TWS "Read-Only API" setting.** "By default, 'Read Only' is enabled as an additional precautionary measure." "Information about orders is not available to the API when read-only mode is enabled." ([TWS API: initial setup](https://interactivebrokers.github.io/tws-api/initial_setup.html)) shadowdesk must tell users to **leave it on**. Settings are kept separately for live and paper users, so check both.
- Paper sessions listen on port 7497 by default (same page). The adapter should default to the paper port and refuse the live port unless the user opts in.
- Because order information is hidden in read-only mode, the adapter cannot read open orders. Shadow mode does not need them.

**Verdict: fine for read-only shadow**, with Read-Only API on and the user's own subscriptions and questionnaires completed.

## 2. Alpaca

**API and library:** Trading API and Market Data API. Official Python SDK **alpaca-py**, licence **Apache-2.0**. ([alpaca-py](https://github.com/alpacahq/alpaca-py))

**Account and paper**
- "Anyone globally can create an Alpaca Paper Only Account!" Paper-only users are "only entitled to receive and make use of IEX market data." ([Alpaca: paper trading](https://docs.alpaca.markets/docs/paper-trading))
- The free plan gives IEX equities data and indicative options data. A paid plan covers all US exchanges and OPRA. ([Alpaca: market data](https://docs.alpaca.markets/docs/about-market-data-api))

**Terms** (from Alpaca's Terms and Conditions PDF linked on its disclosures page; the copy we read carries a 2021 creation date, so it may be out of date) ([Alpaca Terms and Conditions](https://files.alpaca.markets/disclosures/library/TermsAndConditions.pdf), [Alpaca disclosures](https://alpaca.markets/disclosures))
- "you agree to use the Services and Content solely for your own personal and non-commercial purposes."
- Making the Services "available to others through your own application (a 'User Application')" needs "30 days advance written notice" to Alpaca, and Alpaca may cut the app off.
- Content may not be copied or "transmitted or distributed in any way (including 'mirroring') to any other computer, server, web site or other medium for publication or distribution" without Alpaca's consent.
- Choosing the paid data plan means agreeing to the Nasdaq and NYSE subscriber agreements.
- Nothing we read limits simulation. Alpaca markets paper trading itself.

**Rate limits**
- Trading API: "currently 200 requests per minute, per account", HTTP 429 when exceeded. ([Alpaca support](https://alpaca.markets/support/usage-limit-api-calls)) The article dates from December 2022.
- Market Data API: 200 historical calls per minute on the free plan, more on the paid plan. WebSocket: 30 equity symbols on the free plan. ([Alpaca: market data](https://docs.alpaca.markets/docs/about-market-data-api))

**Adapter notes:** paper and live use different hosts and keys. The adapter should accept paper keys by default. We did not find a read-only key type for individual accounts. **Not verified.**

**Verdict: fine for read-only shadow.**

## 3. Charles Schwab Trader API

Schwab's developer portal blocked our fetcher (HTTP 403). Everything here is **seen only in search-engine excerpts** of `developer.schwab.com`.

- **Who:** the Individual Developer role gives "access to your existing Schwab brokerage accounts". "As an individual Developer, you are limited to creating a single App, and a Schwab brokerage account is required." ([Schwab: about the Individual Developer role](https://developer.schwab.com/user-guides/individual-developer/about-individual-developer-role))
- **Terms:** use of the program requires "acceptance of our Developer Program Agreement, which exclusively governs your participation". ([Schwab developer portal terms](https://developer.schwab.com/terms-and-conditions)) We could not read that agreement. **Its rules on simulation, storage and redistribution are not verified.**
- **Library:** the common Python client is **schwab-py**, licence **MIT**. It is "in no way endorsed by or affiliated with Charles Schwab", and "Paper trading is not supported." ([schwab-py](https://github.com/alexgolec/schwab-py))
- **Rate limits:** Schwab's own figures sit behind the login. Third-party sources cite about 120 non-order requests per minute. **Not verified.**
- **Tokens:** third-party sources say refresh tokens last 7 days, which means a human re-login each week. **Not verified from Schwab.**

**Verdict: needs the user to acknowledge terms.** The user must read the Developer Program Agreement themselves.

## 4. Tradier

- **API and library:** Brokerage API over REST and streaming. No official Python SDK. Tradier says "If your language can make HTTP requests, it can connect to the Tradier API." ([Tradier FAQ](https://docs.tradier.com/brokerage-api/overview/faq))
- **Personal use:** "Unless you are a Tradier Partner, Tradier APIs are intended for personal use only." (same FAQ)
- **Paper:** "All Tradier Brokerage account holders can create a paper trading account." Sandbox data is "delayed 15 minutes", and streaming is not offered in paper. (same FAQ)
- **Data:** "Market data is provided as part of an active Tradier Brokerage account — not sold or repackaged as a standalone data product", and it "cannot be redistributed to anyone without an active Tradier account." ([Tradier: build](https://tradier.com/build))
- **Rate limits (per minute, per token):** standard 120 production / 60 sandbox; market data 120 / 60; trading 60 / 60. Over-limit calls return HTTP 400 with "Quota Violation" in the body, not 429. ([Tradier: rate limiting](https://docs.tradier.com/docs/rate-limiting))

**Adapter note:** detect "Quota Violation" in a 400 body as a rate-limit signal.

**Verdict: fine for read-only shadow.**

## 5. OANDA v20

- **Library:** **v20-python**, licence **MIT**. ([OANDA v20-python](https://github.com/oanda/v20-python))
- **Licence grant (OANDA Corporation API License Agreement, August 2026):** use is "solely for the purposes of" creating custom interfaces, retrieving rates, accessing account information, and "creating automated trading systems for issuing Transactions to the OANDA Trading System or OANDA Trading System Practice." (Section 3.1) ([OANDA Corporation API License Agreement](https://legal.oanda.com/oc/api_license_agreement_oc/en))
- **Internal use only.** "Internal Use" covers "research and analysis ... and for other data processing use, analysis and distribution to you (if an individual)" but "not for redistribution of, or the provision of access to, the Licensed Materials to any third party". (definitions) You must not let any third party use the system, and must not pass OANDA rates "in any form whatsoever" to any third party. (Section 3.2(g)-(i)) Section 13(a) adds that you will not "retransmit the same from your premises for any purpose" without written permission.
- **Practice first.** An automated trading system "must be fully verified and tested in the OANDA Trading System Practice environment prior to its use", and "should not be left to run unattended." (Section 5, risk acknowledgements)
- **Copies log.** You must "maintain a log of the number of and location of all originals and copies of the Licensed Materials". (Section 3.2(b)) "Licensed Materials" means OANDA's API software and documentation, not market data, but a user who stores the API documentation or SDK should keep this in mind.
- Other OANDA entities (for example OANDA Europe Limited) have their own API licence. ([OANDA Europe API licence](https://legal.oanda.com/?code=api_licence_agreement&language=en))
- **Rate limits:** OANDA recommends at most 2 new connections per second and 100 requests per second on an open connection. ([OANDA best practices](https://developer.oanda.com/rest-live-v20/best-practices/))

**Verdict: fine for read-only shadow.** Simulation and shadow runs are "analysis" for "Internal Use".

## 6. Saxo OpenAPI

- **Library:** no official Python SDK found. The common one is **saxo_openapi** (community), licence **MIT**. ([saxo_openapi](https://github.com/hootnot/saxo_openapi))
- **SIM vs live:** SIM gives "a simulated $100,000.- account". **"reporting and market data are not available in SIM."** ([Saxo: environments](https://www.developer.saxo/openapi/learn/environments)) So shadow mode on real prices needs a live app.
- **Live app:** for "A direct retail or professional client of Saxo Group" who wants "an application for personal usage or for usage within your own entity". You must first create a SIM app, "Your live account must be funded", and you must "Go through, review and accept our disclaimers." "LIVE applications are extensively monitored." ([Saxo: direct clients requesting live credentials](https://www.developer.saxo/openapi/learn/direct-clients-request-for-openapi-application-credentials-for-the-live-environ))
- **Rate limits:** 120 requests per minute per session per service group; 1 order per second per session; 10,000,000 requests per day per app. HTTP 429 when exceeded. IP reputation blocks return 403 and can be permanent. ([Saxo: rate limiting](https://www.developer.saxo/openapi/learn/rate-limiting))
- We found no read-only key or scope for individual apps. **Not verified.**

**Verdict: needs the user to acknowledge terms** (the live-app disclaimers, which we could not read).

## 7. IG

- **Library:** **trading-ig**, licence **BSD-3-Clause**. "this is not an IG project". ([trading-ig](https://github.com/ig-python/trading-ig))
- **Account:** "API accounts cannot be created from a standalone demo account, unless that demo is linked to a live account." A demo account can be used for practice. ([IG: how to use IG's APIs](https://www.ig.com/en/trading-platforms/trading-apis/how-to-use-ig-api))
- **Rate limits:** 60 non-trading requests per minute per app; 100 trading requests per minute per account; 40 streaming subscriptions; "no possibility to increase the limits". Several concurrent streaming connections "may lead to your API key being suspended". "Subscription to equity prices is not available." ([IG Labs FAQ](https://labs.ig.com/faq.html)) A weekly allowance of 10,000 historical price points appears in IG staff forum replies. ([IG Labs forum](https://labs.ig.com/comment/69))
- **API terms (the problem).** An IG Labs forum post quotes IG's API terms as requiring that you use the API "for your own personal use", not for "publishing or distributing Data ... to third parties", and that **"any application or software that you use in conjunction with the API will be software/application that is developed by you and not a third party."** ([IG Labs forum, node 475](https://labs.ig.com/node/475)) The post is about ten years old and we could not find the current API terms. **Not verified as current.**
- IG customer agreements say market data must not be retransmitted or redistributed to third parties, and IG "may monitor your use of our market data". *Search-engine excerpts* of IG's customer agreements, for example the [UK spread betting agreement](https://api.ig.com/usermanagement/customeragreements/1184/en_GB).

**Verdict: avoid** until IG confirms in writing that open-source software the user runs is allowed.

## 8. Tastytrade

- **Library:** **tastytrade** (tastyware), licence **MIT**, "an unofficial SDK". ([tastyware/tastytrade](https://github.com/tastyware/tastytrade))
- **Sandbox:** separate sandbox and production credentials. ([tastytrade developer FAQ](https://developer.tastytrade.com/docs/faq/)) The docs say sandbox REST market data returns 502 and quote tokens give delayed data. *Search-engine excerpt* of the [developer docs](https://developer.tastytrade.com/docs/).
- **API Terms of Service (last updated 17 May 2023)** ([tastytrade API Terms of Service](https://assets.tastyworks.com/production/documents/USA/open_api_terms_and_conditions.pdf)). The developer FAQ says the logged-in version is the one you agree to, which may differ.
  - Permitted Purpose: receiving Data "to facilitate your entry into Transactions with us in your personal or other account" and to "build out your own value-add front end platform or algorithmic trading systems."
  - **"You agree your use of Data is limited to trading and where applicable any watchlist activity relating to entering into Transactions. You also agree this Agreement does not permit for subscribing to large cross-sections of the market for data collection purposes."**
  - You will not "copy, distribute, show, make available or publish any Data ... to any third party for whatever reason."
  - Records "sufficient to demonstrate compliance" must be kept "for a minimum of two (2) years from the end of the Agreement".
- **Rate limits:** no published REST quota; 429 with no headers. Streaming caps include 5 concurrent sessions and 25,000 subscriptions per session. *Search-engine excerpt* of [tastytrade: rate limits and backoff](https://developer.tastytrade.com/docs/guides/rate-limits-and-backoff/).

**Why it matters:** shadow mode never enters Transactions. Whether watching a strategy without trading counts as use "relating to entering into Transactions" is not clear.

**Verdict: needs the user to acknowledge terms.** Limit subscriptions to the user's own watchlist.

## 9. Futu / moomoo OpenAPI

- **Library:** **futu-api** (py-futu-api), licence **Apache-2.0**. ([py-futu-api](https://github.com/FutunnOpen/py-futu-api)) moomoo has a parallel API with the same rules. ([moomoo OpenD FAQ](https://openapi.moomoo.com/moomoo-api-doc/en/qa/opend.html))
- **Agreement:** "After the first login, you need to complete _API Questionnaire and Agreements_ before you can continue to use Futu API." ([Futu: authorities and quota](https://openapi.futunn.com/futu-api-doc/en/intro/authority.html)) If it is not completed, OpenD exits. ([Futu: OpenD FAQ](https://openapi.futunn.com/futu-api-doc/en/qa/opend.html)) The agreement text is shown only after login. **Not verified.**
- **Quote rights:** each market needs its own quote permission. Subscription and historical-candlestick quotas apply. Several markets are "Unsupported". (authorities page)
- **Paper:** paper trading is built in: set `trd_env = TrdEnv.SIMULATE`. "you do not need to unlock the account to place orders ... when using paper trading", while "Live trading requires unlocking first." ([Futu: trade FAQ](https://openapi.futunn.com/futu-api-doc/en/qa/trade.html))
- **Rate limits:** set per API. Example: Get Market Snapshot, "A maximum of 60 requests every 30 seconds". (authorities page)

**Adapter note:** live orders need an unlock call with the trade password. The adapter must **never call the unlock method and never store the trade password**. That makes a live order impossible even by mistake.

**Verdict: needs the user to acknowledge terms.**

## 10. Tiger Brokers

- **Library:** **tigeropen** (openapi-python-sdk), licence **Apache-2.0**. ([tigerfintech/openapi-python-sdk](https://github.com/tigerfintech/openapi-python-sdk))
- **Account:** individuals "complete online account opening and deposit funds" and then apply for API access. Paper accounts "suit development and testing and can be used without depositing funds". (Translated from [Tiger docs: account types](https://docs.itigerup.com/docs/account-type.md).)
- **Quotes:** real-time quotes "require separate purchase" for the API. ([Tiger docs: permissions](https://docs.itigerup.com/docs/permission.md)) Tiger's older English docs say app quote permissions do not carry over to the API, and only one device holds the permission at a time. *Search-engine excerpt* of Tiger's [quotation docs](https://quant.itigerup.com/openapi/en/python/operation/quotation/common.html), now redirected.
- **Rate limits:** counted per Tiger ID and per interface over a rolling 60 seconds: high-frequency 120 per minute, medium 60, low 10. Order placement and modification share 5 per second per account. Persistent excess can get the account "automatically blacklisted". HTTP 429, code 5. ([Tiger docs: rate limits](https://docs.itigerup.com/docs/ratelimit.md))
- **Terms:** we found no public developer agreement or redistribution clause. **Not verified.**

**Adapter note:** create the quote client once and do not let several shadowdesk processes grab quote permission from each other.

**Verdict: needs the user to acknowledge terms.**

## 11. Indian brokers other than Zerodha

The SEBI and NSE retail algo rules in the [regulatory guide](regulatory.md) apply to all of these. They bite on orders, not on reading data.

### Upstox

- **Library:** **upstox-python-sdk**, licence **MIT**. ([upstox-python](https://github.com/upstox/upstox-python))
- **API Usage Policy** ([Upstox API usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)), "for your own private use only":
  - "Paper trade with virtual capital" is allowed.
  - "Store market data locally, including bid and ask depth", with "No retention limit".
  - "You do not need a separate NSE, BSE or exchange market data licence for private use through Upstox APIs."
  - Not allowed: "Sharing, selling, showing or giving third parties access to market data from Upstox APIs", including on paper-trading or educational platforms.
- **Sandbox:** one sandbox app per user, for order APIs only. ([Upstox sandbox](https://upstox.com/developer/api-documentation/sandbox/))
- **Rate limits:** standard APIs (holdings, positions, candles and others) 50 per second, 500 per minute, 2,000 per 30 minutes. Order APIs 10 per second. HTTP 429, code UDAPI10005. ([Upstox rate limiting](https://upstox.com/developer/api-documentation/rate-limiting/))
- A forum reply says account-specific read endpoints need a whitelisted static IP from India. ([Upstox community](https://community.upstox.com/t/market-data-api-permission-for-personal-automated-research-and-paper-trading/18929)) **Not verified** against official docs.

**Verdict: fine for read-only shadow.** This is the clearest written permission for personal paper trading of any broker on this page.

### Dhan

- **Library:** **dhanhq**, licence **MIT**. It supports managing a static IP. ([DhanHQ-py](https://github.com/dhan-oss/DhanHQ-py))
- **Subscription:** the Trading API is free; the Data API (live feed, quotes, history) is a paid subscription. *Search-engine excerpt* of Dhan support pages; see [Dhan: data APIs](https://dhan.co/support/platforms/dhanhq-api/are-data-apis-available-for-all-exchanges-and-segments-on-dhan/).
- **No paper account:** "The DhanHQ Sandbox is not a paper-trading environment and does not provide live-market simulation using virtual funds." ([Dhan support](https://dhan.co/support/platforms/dhanhq-api/can-i-use-dhanhq-sandbox-for-paper-trading-with-virtual-money-and-live-market-data/))
- **Rate limits:** non-trading 20 per second; orders 10; data 5; quotes 1. ([Dhan: API rate limits](https://dhan.co/support/platforms/dhanhq-api/what-are-the-api-rate-limits-for-dhan/))
- **Terms:** we could not find Dhan's API terms of use. Dhan's documentation site loads by script and did not render for us. **Not verified.**

**Verdict: needs the user to acknowledge terms.**

### Angel One SmartAPI

- **Library:** **smartapi-python**. Neither the GitHub page nor PyPI states a licence. ([smartapi-python](https://github.com/angel-one/smartapi-python), [PyPI](https://pypi.org/project/smartapi-python/)) **Licence not verified.**
- **Login:** the official example builds a TOTP code in code with `pyotp` and calls `generateSession(username, pwd, totp)`. (same README)
- **Personal use and static IP:** a SmartAPI moderator says price data "cannot be further re-distributed" by the end user, and that personal use "is permitted. However at this point it still needs a static IP." *Search-engine excerpts* of the [SmartAPI forum](https://smartapi.angelone.in/smartapi/forum/topic/5733/use-of-static-api); the forum returned HTTP 503 to us.
- **Rate limits:** the docs table lists `getCandleData` at 2 per second, 40 per minute, 2,000 per hour per client code, with 403 on excess. Older moderator posts give higher figures, and users report 403s far below the limit. *Search-engine excerpts* of [SmartAPI docs](https://smartapi.angelone.in/docs) and the [rate-limit forum thread](https://smartapi.angelone.in/smartapi/forum/topic/4387/changes-in-api-rate-limit). **Not verified.**
- **Terms:** we did not find the SmartAPI terms text. **Not verified.**

**Verdict: needs the user to acknowledge terms.** The SDK's login pattern conflicts with shadowdesk's no-stored-secrets rule (see "Changes to the build").

### Fyers

- **Library:** **fyers-apiv3**, licence **MIT**. ([PyPI](https://pypi.org/project/fyers-apiv3/))
- **API Terms & Conditions** ([Fyers API terms](https://fyers.in/terms-and-conditions-api)):
  - Section 2: personal use, where the client "develops a private interface ... exclusively for customizing personal trading and investment experience".
  - Section 6: "The APIs are not meant for placing fully automated trades (trades placed without any manual intervention)."
  - **Section 11: "The said data shall not be used for the development of different charting, technical tools, paper trading, gaming, and virtual trading purposes."**
  - Section 11: data "is intended exclusively for trading and investment activities through FYERS" and may not be used "for placing or executing trades through any other stockbroker".
  - Section 12: no scraping, databases or "permanent or temporary copies" kept "with the intent of redistribution" without written consent.
- **Read-only app:** "A non-trading app gets Profile details, Transaction info, Historical data, and Quotes and market data." "Order placement is not granted." No static IP is needed for it. ([Fyers: create an individual app](https://fyers.in/api-docs/v3/getting-started/create-an-app/individual-app/))
- **Rate limits (since 16 October 2026):** data APIs on the free plan 5 per second, 50 per minute, 5,000 per day; higher on the paid plan. "if the per-minute rate limit is exceeded more than 3 times in a day, the user is blocked for the rest of the day." ([Fyers: plans and limits](https://fyers.in/api-docs/v3/getting-started/plans-and-limits/))

**Verdict: avoid.** Section 11 names paper trading and virtual trading outright. That is stronger than Zerodha's "mock trading" clause.

### ICICI Direct Breeze

- **Library:** **breeze-connect** (Breeze-Python-SDK), licence **MIT**. ([Breeze-Python-SDK](https://github.com/Idirect-Tech/Breeze-Python-SDK))
- **Account:** available to all ICICI Direct customers, and ICICI says it charges nothing for the API or data. "The session key needs to be generated every day ... This is a SEBI mandated requirement." *Search-engine excerpts* of [ICICI Direct Breeze FAQs](https://icicidirect.com/faqs/fno/breeze-api).
- **Rate limits:** "100 API calls per minute and 5000 API calls per day", across all endpoints. Orders are capped at 10 per second and must come from the registered static IP. ([Breeze API reference](https://api.icicidirect.com/breezeapi/documents/index.html))
- **Terms:** we found no Breeze-specific API terms. **Not verified.**

**Verdict: needs the user to acknowledge terms.** The tight daily cap of 5,000 calls means shadow mode must poll sparingly.

## 12. Crypto derivatives venues

shadowdesk reads crypto data through **ccxt** (MIT), as the [regulatory guide](regulatory.md) explains. Venue SDKs are listed for completeness.

### Deribit

- **Library:** we found no official Python SDK. Use ccxt.
- **Market data use:** the DRB Panama Terms of Service (clause 32.3) and the Deribit FZE Exchange Membership Terms (clause 2.10) say "The use of market data and/or derived data is for personal use only", and forbid aggregating, reselling, publishing or forwarding it without written approval. *Search-engine excerpts*: [Terms of Service (DRB Panama)](https://support.deribit.com/hc/en-us/articles/25944471089437-Terms-of-Service-DRB-Panama-Inc), [Membership Terms (FZE)](https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE). Deribit's support site returned HTTP 403 to us.
- **Restricted jurisdictions:** access "is not allowed" for anyone located in or resident of, among others, the United States, Canada, Japan, and "United Kingdom (Retail Clients not allowed)". India is not on the list. *Search-engine excerpt* of [Deribit: Restricted Jurisdictions](https://support.deribit.com/hc/en-us/articles/25944487427741-Restricted-Jurisdictions).
- **Automated access:** the API usage policy warns that "Excessive errors can result in IP banning", and "Unauthenticated requests are more likely to result in an IP ban". ([Deribit: API usage policy](https://docs.deribit.com/articles/api-usage-policy)) We found no clause against personal automated use.
- **Testnet:** a separate account at test.deribit.com. No identity checks, no real funds, separate keys. Liquidity does not match production. *Search-engine excerpt* of [Deribit Testnet](https://support.deribit.com/hc/en-us/articles/28685393662365-Deribit-Testnet). Testnet has its own rate-limit pool. ([Deribit: rate limits](https://docs.deribit.com/articles/rate-limits))
- **Rate limits:** non-matching-engine requests cost 500 credits from a 50,000 pool that refills at 10,000 per second (about 20 requests per second, bursts up to 100). Running out returns `too_many_requests` (10028) and **terminates the session**. Public requests are limited per IP. (same rate-limit page)
- **Read-only keys:** scopes include `account:read` ("Read-only access to account methods and data"), `trade:read` and `wallet:read`. ([Deribit: access scope](https://docs.deribit.com/articles/access-scope)) The granted scope comes back in the auth response.

**Verdict: fine for read-only shadow, outside Deribit's restricted jurisdictions.** For US, Canadian and Japanese residents and UK retail clients: avoid.

### OKX

- **Library:** **python-okx**, licence **MIT**, which calls itself "an unofficial Python wrapper". ([python-okx](https://github.com/okxapi/python-okx), [PyPI](https://pypi.org/project/python-okx/))
- **OKX API Agreement (last updated 28 July 2026)** ([OKX API Agreement](https://www.okx.com/en-us/help/okx-api-agreement)):
  - Section 9.4: "You may access and use Market Data solely for your own personal, non-commercial trading and account management purposes." The same limits apply to unauthenticated public endpoints.
  - Section 3.4 lets users connect their own LLMs or AI agents to read data and trade.
  - **Section 8.3(c):** if a Third-Party AI Provider's terms restrict a use case, "including but not limited to fully automated trading without human oversight," the user must not implement it.
  - Section 12.1(ii): restrict API key permissions "to the minimum scope required".
- **Key permissions:** Read, Trade, Withdraw. Demo trading uses the header `x-simulated-trading: 1`. ([OKX API v5 docs](https://www.okx.com/docs-v5/en/))
- **Rate limits:** set per endpoint. Public limits are per IP; private limits per user ID. (same docs)
- **Restricted locations** include Canada, Hong Kong, India, Japan and "certain jurisdictions within the United States" plus US territories. The UK, Australia and others lose derivatives. *Search-engine excerpt* of [OKX Risk & Compliance Disclosure](https://www.okx.com/en-us/help/risk-compliance-disclosure).

**Verdict: needs the user to acknowledge terms**, including the AI-provider clause.

### Bybit

- **Library:** **pybit**, the "Official Python3 API connector", licence **MIT**. ([pybit](https://github.com/bybit-exchange/pybit), [PyPI](https://pypi.org/project/pybit/))
- **Demo trading:** REST at `api-demo.bybit.com`. Public market data matches mainnet. ([Bybit: demo trading](https://bybit-exchange.github.io/docs/v5/demo))
- **Rate limits:** 600 requests per 5 seconds per IP. On "403, access too frequent", "terminate all HTTP sessions and wait for at least 10 minutes." ([Bybit: rate limits](https://bybit-exchange.github.io/docs/v5/rate-limit))
- **Keys:** `readOnly` = 1 means read only. A key with no IP bound "will expire after 90 days". *Search-engine excerpts* of [Bybit: API key info](https://bybit-exchange.github.io/docs/v5/user/apikey-info) and the [Bybit API FAQ](https://bybit-exchange.github.io/docs/faq).
- **Excluded jurisdictions** include the United States, mainland China, Hong Kong, Singapore and Canada; some Bybit entities also exclude the UK. *Search-engine excerpt* of [Bybit: service restricted countries](https://www.bybit.com/en/help-center/article/Service-Restricted-Countries).
- **API data terms:** Bybit's terms PDF timed out for us. **Not verified.**

**Verdict: needs the user to acknowledge terms.**

## 13. Japan: kabu STATION API

- **Who:** Mitsubishi UFJ eSmart Securities (formerly au Kabucom). The API is local only: it "only accepts requests from the same IP as kabu STATION", so it must run on the same PC as the kabu STATION app. Production uses port 18080; the verification environment uses 18081. ([kabu STATION API FAQ](https://kabucom.github.io/kabusapi/ptal/faq.html), [reference](https://kabucom.github.io/kabusapi/reference/index.html))
- **Rate limits:** 10 requests per second for orders and for information, balance and symbol-registration APIs. At most 50 registered symbols. (same FAQ and reference)
- **Library:** no official Python library. We did not check a community one, because of the next point.
- **Terms (our translation):**
  - Data obtained "may be used only when the customer uses it personally". Copying, processing, reuse, reposting, and sale, redistribution or shared use with third parties are prohibited. ([kabu STATION API portal](https://kabucom.github.io/kabusapi/ptal/))
  - **"Using programs and the like created by third parties is prohibited."** The FAQ adds that this applies "whether paid or free". (portal and FAQ)
- Third-party blogs say a Professional-tier account and Windows are needed. **Not verified.**

**Verdict: avoid.** shadowdesk is a program created by third parties.

## 14. Data-only vendors

### Massive (formerly Polygon.io)

- **Library:** **massive** (`massive-com/client-python`), licence **MIT**. "Polygon.io has rebranded as Massive.com on Oct 30, 2025." ([Massive Python client](https://github.com/massive-com/client-python))
- **Individual terms (last updated 24 November 2026)** ([Massive for Individuals Terms of Service](https://massive.com/legal/individuals-terms-of-service)):
  - Use is "solely for your own personal, non-commercial, and non-business purposes." (Section 2)
  - "You may use supported interfaces to build and run your own personal applications and analyses". (Section 2)
  - The terms cover "requests and purchases made by automated systems or AI agents you authorize." (Section 3.3)
  - "Data that Massive calculates or derives from Third-Party Data remains Third-Party Data". (Section 1)
  - You may not let others "use Information for their own purposes or make it available to anyone else." (Section 7)
  - Rules on data already downloaded sit in Section 8 of a separate Market Data Terms of Service, which we did not read. **Not verified.**
- **Rate limits:** Massive "may set, enforce, and change rate limits ... at any time" (Section 6.2). Third-party sources say the free plan allows 5 calls per minute. **Not verified from Massive.**

**Verdict: fine for read-only shadow** for individuals who qualify as non-professional.

### Databento

- **Library:** **databento** (databento-python), licence **Apache-2.0**. ([databento-python](https://github.com/databento/databento-python))
- **User Agreement (effective 31 January 2024)** ([Databento User Agreement](https://databento.com/legal/user-agreement)):
  - Licence "solely for its internal business purposes". (Section 1.1)
  - "Redistribution" covers furnishing data "or other information derived from the same to entities other than Customer". (Section 1.5(e))
  - On termination you "may no longer download, access, or use any Third-Party Data". (Section 9.3(i)) Whether stored copies may be kept is not addressed.
- **Live data:** you complete a questionnaire for each dataset to set your subscriber status, or upload an existing licence. "Some venues support personal non-[screen] use." Machine use is defined to include "algorithmic trading" and internal analytics. ([Databento: live data guide](https://databento.com/docs/portal/live-data))
- **Rate limits:** we did not find a published figure. **Not verified.**

**Verdict: needs the user to acknowledge terms.** Live data requires the user's own venue status answers.

---

## 15. Exchange market-data rules that hit automated users

### United States: NYSE (CTA) and Nasdaq (UTP)

**Non-professional subscriber, NYSE / CTA.** "'Nonprofessional Subscriber' refers to any natural person who receives market data solely for his/her personal, nonbusiness use and who is not a 'Securities Professional'". A Securities Professional is someone registered with the SEC, CFTC, a state agency, an exchange or a futures association; or engaged as an investment adviser; or doing such work for an exempt bank. ([CTA Nonprofessional Subscriber Policy, Nov 2016](https://www.ctaplan.com/publicdocs/ctaplan/Policy_Non-Professional_Subscribers_CTA.pdf))
- A day-trader qualifies if managing their own money and not assisting others, not sharing profits, and not taking office space as a consultant. (same policy, section F)
- Data received through an account not in a natural person's name makes the person professional, even for personal use. (same policy)
- Status must be re-verified "semi-annually". If a vendor wrongly qualifies a professional, the vendor is billed retroactively at the professional rate. (same policy)
- NYSE's comprehensive policy package repeats this definition. ([NYSE Proprietary Market Data Comprehensive Policy Package, 21 March 2022](https://www.nyse.com/publicdocs/nyse/data/NYSE_Proprietary_Market_Data_Comprehensive_Policy_Package.pdf), section 4)

**Non-professional subscriber, Nasdaq.** The same three-part test, applied to "any natural person". "All subscribers are deemed Professional or Business unless they are qualified as Non-Professional". *Search-engine excerpts* of [Nasdaq Equity 7 rules](https://listingcenter.nasdaq.com/rulebook/nasdaq/rules/nasdaq-equity-7) and [Nasdaq Data News 2007-33](https://www.nasdaqtrader.com/Tradernews.aspx?id=nva2007-033). Any use "for business, professional or other commercial purpose" is not compatible with non-professional status (same excerpts).

**Machine use, NYSE.** NYSE defines it as "accessing, processing or consuming NYSE Market Information ... for a purpose other than in support of" a person viewing it on screen or redistributing it. Machine use "includes trading uses such as high frequency or algorithmic trading as well as any trading in any asset class, automated order or quote generation ... investment analysis, ... risk management, compliance, and portfolio management." Category 1 is use "for its own behalf". (Comprehensive Policy Package, sections 2.1-2.3)

**Machine use, Nasdaq.** Nasdaq defines it as access "by a machine or automated Device" without a person viewing the data. Fee-liable uses include "all automated trading programs, applications, and scripts", even a spreadsheet that trades automatically. *Search-engine excerpt* of [Nasdaq Data News 2015-9](https://www.nasdaqtrader.com/TraderNews.aspx?id=dn2015-09).

**Does automated use change status or fees?**
- Automated use does **not** by itself change non-professional status. Both tests turn on who the person is and whether use is personal and non-business. NYSE says a large trader "does not lose his or her 'Nonprofessional Subscriber' status merely because" of the SEC large-trader rule. (CTA policy, section E)
- Machine use is a **separate licensing category** with its own fees on both exchanges. We could not find a clear statement on whether a non-professional individual who receives data through a retail broker owes machine-use fees. **Not verified.** In practice the broker decides. IBKR asks users to pick a data package for "API trading applications" separately from TWS. ([IBKR guide](https://www.ibkrguides.com/orgportal/usersettings/marketdatasubscriptions.htm))

**How brokers apply this**
- IBKR: professional by default until the questionnaire is done; the questionnaire asks about business use, trading for an entity, and redistribution; extra questionnaires gate API data. (Section 1 above)
- Alpaca: the paid plan means agreeing to the Nasdaq and NYSE subscriber agreements. (Section 2 above)
- Massive: individual plans are for personal, non-business use. (Section 14 above)

### India: NSE

- **NSE's machine-use policy** covers use of market data "as part of automated calculations or algorithms to support trading decision making processes", including "algorithmic trading", and derived values for internal analysis. Subscribers sign an agreement with NSE Data & Analytics and pay fees. *Search-engine excerpt* of [NSE: Policy for non-screen usage of market data](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Non_Dis%70lay_Policy.pdf); the server timed out for us. **We could not confirm whether it reaches a retail client who receives data from their own broker.**
- **What brokers say.** Upstox says no separate exchange licence is needed "for private use through Upstox APIs". ([Upstox policy](https://upstox.com/developer/api-documentation/api-usage-policy/)) Zerodha says redistributing Kite data "violates exchange data vending policies" (see the [regulatory guide](regulatory.md), Section 3). Fyers bans paper trading on exchange data (Section 11 above).
- **SEBI on sharing real-time prices.** A SEBI circular of 24 May 2024, reissued by NSE on 31 May 2024, requires that no real-time price data be shared with third parties unless needed for orderly market functioning. *Search-engine excerpt* of [NSE Data Usage and Sharing Policy](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_DataUsageandSharingPolicy.pdf). **Not verified from the SEBI text.**

### Major crypto exchanges

Crypto exchanges do not use a professional/non-professional split for their own API data. They use personal-versus-commercial instead.

- **Binance:** licence for "non-commercial personal or internal business use"; data feeds and paid services built on Binance data need written consent. (See the [regulatory guide](regulatory.md), Section 4; [Binance terms](https://www.binance.com/en/terms).)
- **OKX:** "solely for your own personal, non-commercial trading and account management purposes", and public endpoints carry the same limits. (Section 12)
- **Deribit:** "personal use only". (Section 12)
- **Kraken:** prior permission for "any non-personal commercial use of data from publicly accessible endpoints". (See the [regulatory guide](regulatory.md), Section 4.)

None of these terms charge separately for machine use by an individual. All of them forbid passing the data on.

---

## 16. Options and derivatives

### India: SEBI's F&O measures

**Circular SEBI/HO/MRD/TPD-1/P/CIR/2024/132, 1 October 2024** ([SEBI PDF](https://www.sebi.gov.in/sebi_data/attachdocs/oct-2024/1727786261636.pdf)):

| Para | Measure | From |
|---|---|---|
| 5.1 | **Upfront option premium.** "the upfront margin collection requirement shall also include net options premium payable at the client level." | 1 Feb 2025 |
| 5.2 | **No calendar-spread benefit on expiry day** for positions that include the contract expiring that day. | 1 Feb 2025 |
| 5.3 | **Intraday monitoring of position limits** for index derivatives, with at least 4 snapshots a day. | 1 Apr 2025 |
| 5.4 | **Contract size.** A new index derivative must be worth "not less than Rs. 15 lakhs" when introduced, and lot sizes are set to keep value "within Rs. 15 lakhs to Rs. 20 lakhs". | New contracts after 20 Nov 2024 |
| 5.5 | **One weekly expiry per exchange.** Each exchange may offer weekly-expiry derivatives on "only one of its benchmark index". | 20 Nov 2024 |
| 5.6 | **Tail-risk margin.** "an additional ELM of 2% for short options contracts" on expiry day. | 20 Nov 2024 |

SEBI says four of the six measures (5.2, 5.3, 5.5, 5.6) "are intended to address heightened activity in index options on expiry day". (para 6)

**Circular SEBI/HO/MRD/TPD-1/P/CIR/2025/79, 29 May 2025** ([SEBI PDF](https://www.sebi.gov.in/sebi_data/attachdocs/may-2025/1748521484014.pdf)) added: open interest measured as delta-based "Future Equivalent Open Interest" (para 5.1); intraday monitoring of market-wide position limits for single stocks (para 5.4); new position limits for index futures and options in FutEq terms (para 5.5); and a pre-open session for derivatives (para 5.6).

**SEBI studies of individual F&O traders**
- **FY22 (January 2023):** SEBI's later release says this report "found that 89% of individual equity F&O traders lost money in FY22." ([SEBI PR 22/2024](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2024/1727086965496.pdf)) We did not open the January 2023 report itself.
- **FY22–FY24 (PR 22/2024, 23 September 2024):** "93% of over 1 crore individual F&O traders incurred average losses of around ₹2 lakh per trader (inclusive of transaction costs) during the three years from FY22 to FY24." Aggregate losses "exceeded ₹1.8 lakh crores". "Only 1% of individual traders managed to earn profits exceeding ₹1 lakh". ([SEBI PR 22/2024](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2024/1727086965496.pdf))
- **FY25–FY26 (PR 50/2026, 20 August 2026):** "87.7% of individual traders continued to incur losses during FY26." Aggregate net losses "declined to about ₹91,685 crore in FY26". "Around 92% of aggregate losses incurred by individuals arose from options trading." "Approximately 59% of index options turnover occurred in contracts expiring on the same day (0DTE)". ([SEBI PR 50/2026](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787236407005.pdf), [study PDF](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787233601328.pdf))

**NSE algo rules as they apply to options orders.** The rules in the [regulatory guide](regulatory.md), Section 1, apply to options orders sent through an API: every API order counts as an algo order and needs a tag, the 10 orders-per-second threshold, and "Algo orders with order type as Market Order are not permitted". We found no separate NSE algo rule just for options. Dhan says it now converts API market orders to limit orders with market price protection. *Search-engine excerpt* of a [Dhan announcement](https://madefortrade.in/t/now-live-api-regulatory-changes-on-dhanhq/63385).

**Kite NFO data.** We found nothing in Kite Connect's terms that treats NFO (F&O) data differently from the terms already covered in the [regulatory guide](regulatory.md), Section 3.

### United States

- **Broker approval (FINRA Rule 2360(b)(16)).** A member may not accept an options order unless the customer's account is approved. A principal must "specifically approve or disapprove in writing the customer's account for options trading". The member must first furnish "the appropriate options disclosure document(s)". ([FINRA Rule 2360](https://www.finra.org/rules-guidance/rulebooks/finra-rules/2360))
- **Suitability (Rule 2360(b)(19)).** A member may not recommend an options trade unless it has "reasonable grounds to believe" it "is not unsuitable", and for an opening trade, that the customer "is financially able to bear the risks". (same rule)
- **Options Disclosure Document.** OCC's "Characteristics and Risks of Standardized Options" is the document that brokers must deliver. OCC's page blocked our fetcher. ([OCC: Options Disclosure Document](https://www.theocc.com/company-information/documents-and-archives/options-disclosure-document))
- **Alpaca options paper trading:** "In the Paper environment, options trading capability will be enabled by default". Levels: 1 covered calls and cash-secured puts; 2 adds buying calls and puts; 3 adds call and put spreads. In-the-money contracts are auto-exercised at expiry by default. ([Alpaca: options trading](https://docs.alpaca.markets/docs/options-trading))
- **IBKR options paper trading:** paper permissions mirror the live account (Section 1). IBKR's paper simulator fills from the top of the book only, has limited combo support, and processes exercise and expiry differently. *Search-engine excerpt* of [IBKR FAQ: paper trading limitations](https://www.interactivebrokers.com/support/faq/content/limitations-paper-trading-account-35807733).

### Crypto options

- **Deribit:** personal-use market data, IP bans for excessive errors, a separate testnet, and its restricted jurisdictions (Section 12).
- **Residency, by each venue's own terms:**

| Venue | India | UK | US |
|---|---|---|---|
| Deribit | Not on the restricted list | Retail clients not allowed | Restricted |
| OKX | Restricted location | Derivatives restricted | Restricted (except OKX US spot in some states) |
| Bybit | Not on the lists we saw | Excluded by some Bybit entities | Excluded |

(Sources in Section 12. For Indian users, the FIU-IND registration point in the [regulatory guide](regulatory.md), Section 4, still applies. We did not check whether Deribit or Bybit are registered with FIU-IND.)

- **UK rule:** since 6 January 2021 the FCA bans the sale, marketing and distribution to retail consumers of derivatives (CFDs, options and futures) that reference unregulated transferable cryptoassets, by firms acting in or from the UK. ([FCA PS20/10](https://www.fca.org.uk/publications/policy-statements/ps20-10-prohibiting-sale-retail-clients-investment-products-reference-cryptoassets))

### EU and UK retail derivatives, briefly

- ESMA's 2018 measures banned binary options for retail clients and restricted CFDs (leverage caps by asset class, margin close-out, negative balance protection, standard risk warning). National regulators then made their own permanent versions. ([ESMA press release](https://www.esma.europa.eu/press-news/esma-news/esma-adopts-final-product-intervention-measures-cfds-and-binary-options))
- **Why it matters to shadowdesk:** only for realism. These rules bind the broker, not the user. A simulation for an EU or UK retail user should not assume more leverage than the broker can legally give.

---

## 17. Other jurisdictions the venues bring in

Only points that matter to a personal, read-only, self-hosted tool.

- **Hong Kong (SFC).** The SFC licenses businesses carrying on "regulated activities", such as dealing in or advising on securities. Its handbook has a "trader" category for firms trading only for their own account. ([SFC: Do you need a licence?](https://www.sfc.hk/en/Regulatory-functions/Intermediaries/Licensing/Do-you-need-a-licence-or-registration), [SFC Licensing Handbook](https://www.sfc.hk/en/Rules-and-standards/Codes-and-guidelines/Guidelines/licensing-handbook)) We did not find SFC text on an individual running a personal algorithm. **Not verified.** Several crypto venues above exclude Hong Kong residents.
- **Singapore (MAS).** Direct market access is granted by an SGX trading member under a written agreement with minimum customer standards. SGX may suspend it without notice. ([SGX Rule 4.5A](https://rulebook.sgx.com/rulebook/45a-direct-market-access)) We found no MAS rule aimed at retail API or algo use. **Not verified.** Bybit excludes Singapore residents.
- **Japan (FSA).** High-speed trading needs FSA registration, and individuals can register. It covers automated trading with servers placed at or near an exchange's matching engine. ([FSA: to those engaging in high-speed trading](https://www.fsa.go.jp/common/shinsei/hst/index.html), [FSA comment responses, 2017](https://www.fsa.go.jp/news/29/syouken/20171227-0.pdf)) A self-hosted home tool is far from this. **Separately:** FSA supervisory guidelines say selling investment-analysis software can fall outside investment-adviser registration if anyone can buy it freely, but registration may be needed if users must keep receiving investment data or support from the seller. ([FSA supervisory guidelines, VII](https://www.fsa.go.jp/common/law/guide/kinyushohin/07.html)) shadowdesk must not offer paid signal feeds or support tied to trading decisions in Japan.
- **Australia (ASIC).** ASIC's electronic-trading rules put the duty on market participants: participants must have filters, and should arrange for clients using their own algorithms to test them against those filters. ([ASIC RG 241](https://download.asic.gov.au/media/qkgfookw/rg241-published-2-august-2022.pdf), RG 241.100) Nothing applies to a read-only tool. In a live mode, the user's broker may ask for testing.
- **Canada (CIRO).** Retail clients generally should not use direct electronic access. The CSA says "in general, retail investors should not be using DEA". CIRO's amendments are described as prohibiting an order-execution-only client "from using its own automated order system to generate orders". *Search-engine excerpts* of [CIRO: third-party electronic access](https://www.ciro.ca/newsroom/publications/provisions-respecting-third-party-electronic-access-marketplaces); CIRO's site returned HTTP 403 to us. **This matters for any future live mode for Canadian users.** It does not touch read-only use. Deribit, OKX and Bybit all restrict Canadian residents.

---

## 18. Changes to the build

1. **Terms acknowledgement gate.** Every adapter whose verdict is "needs acknowledgement" starts **off**. The user turns it on by recording the venue, the terms URL and the date they read it in config. The audit journal logs this.
2. **No adapters for IG, Fyers or kabu STATION in v0.1.** Each one's terms appear to bar shadowdesk's use (Sections 7, 11, 13).
3. **IBKR: Read-Only API stays on.** Docs tell users to keep TWS and IB Gateway "Read-Only API" checked for both live and paper users. The adapter defaults to the paper port 7497 and never calls an order method. A startup check should warn if it can read order data, since that suggests Read-Only is off. Whether ib_async's connect call has its own read-only flag is **not verified**.
4. **Futu: never unlock.** The adapter must never call the trade-unlock method or store the trade password. Without the unlock, live orders cannot be placed.
5. **Read-only keys, checked at start.** Deribit: request only `:read` scopes and refuse to run if the auth response grants any `:read_write` scope. Bybit: refuse unless the key info shows `readOnly` = 1. OKX: tell users to create keys with Read permission only. Fyers (if ever enabled): non-trading app only.
6. **No stored passwords or TOTP seeds, anywhere.** This extends the Kite rule in the regulatory guide. Angel One's SDK logs in with password plus a TOTP generated in code; Upstox exposes a TOTP login endpoint. shadowdesk must prompt a human for these each session and never persist them. Schwab refresh tokens are said to last 7 days, so plan for a weekly human re-login.
7. **Data stays with the venue it came from.** Fyers forbids using its data for trades through another broker; tastytrade and Tradier tie data to their own accounts. Shadow records must name the data venue, and the gate should reject a proposal whose intended execution venue differs from the data venue where terms require it.
8. **Bounded subscriptions.** For tastytrade, subscribe only to the user's watchlist; no market-wide sweeps ("large cross-sections of the market"). Apply a default symbol cap to every adapter.
9. **Per-venue rate limiters that fail closed.** Use the figures in each section at 80% or less. Special cases: Fyers blocks the user for the day after more than 3 per-minute breaches; Deribit ends the session on error 10028; Bybit needs a 10-minute pause after a 403; Tradier signals limits with HTTP 400 "Quota Violation"; ICICI Breeze has a 5,000-call daily cap; IBKR historical pacing counts BID_ASK twice.
10. **Residence check for crypto venues.** Ask the user's country of residence once. Refuse Deribit for the US, Canada and Japan and warn UK users that retail clients are barred; refuse OKX and Bybit for locations on their own restricted lists.
11. **No derived numbers in the repo.** Databento and Massive treat derived data as the vendor's data. Fixtures, tests and docs use synthetic data only, never computed values from a real feed.
12. **Record retention.** Keep the audit journal for at least the longest venue term the user enables: 5 years (Kite), or 2 years after the agreement ends (tastytrade).
13. **Human oversight stays on.** OKX's Section 8.3(c) binds users to their AI provider's limits on "fully automated trading without human oversight". shadowdesk's agent proposes and the gate decides; any later live mode must keep a human approval step by default.
14. **Non-professional status is the user's own answer.** shadowdesk never fills in a market-data questionnaire. Docs tell users that redistributing data, or using it for a business, can make them professional.

### Options defaults (when options are enabled in simulation or shadow)

- **Defined risk only.** Allow long calls and puts and debit or credit vertical spreads with a long leg. Reject naked short options and any position whose maximum loss cannot be computed in advance.
- **No new positions on expiry day.** Reject opening trades in any contract that expires that trading day. SEBI found about 59% of index options turnover by individuals is same-day expiry (PR 50/2026), and four of SEBI's six 2024 measures target expiry-day activity. Do not count calendar-spread offsets on the expiry day (SEBI para 5.2).
- **Limit orders only** for Indian contracts, in simulation too.
- **Size by contract value.** Indian index lots are now ₹15–20 lakh per contract; the gate's position-size limits must use contract value, not lot count.
- **Broker approval levels.** The gate's allowed strategies must not exceed the user's broker approval level (FINRA Rule 2360). Alpaca paper starts with options enabled; IBKR paper mirrors live permissions.
- **Risk disclosure shown when options are turned on**, and kept in the audit journal: options can lose the whole premium and can lose fast near expiry; SEBI's own studies found that most individual F&O traders in India lost money (link PR 22/2024 and PR 50/2026); US users should have received OCC's "Characteristics and Risks of Standardized Options" from their broker; UK residents may not buy crypto derivatives from UK firms (FCA PS20/10). Simulated results are hypothetical.

---

## 19. What we could not verify

- **IBKR:** the names and text of the API market-data questionnaires; IBKR's API agreement; the Client Portal Web API global rate limit (10 or 50 per second); whether ib_async has a read-only connect option. IBKR's main site blocked our fetcher.
- **Schwab:** the Developer Program Agreement, rate limits and token lifetimes. Behind a login, and the portal blocked our fetcher.
- **Alpaca:** whether the 2021-dated Terms and Conditions PDF is current; whether read-only keys exist.
- **IG:** the current API terms. We found only a ten-year-old forum quotation of the "developed by you and not a third party" clause.
- **Futu / moomoo and Tiger:** the API agreements shown after login.
- **Dhan, Angel One, ICICI Breeze:** API terms of use. Angel One's SDK licence. Whether Angel One and Upstox need a static IP for data-only use.
- **Bybit:** its terms on API data. Its legal PDF timed out.
- **Deribit:** we read its terms and restricted list only as search excerpts; its support site returned 403.
- **Massive:** its Market Data Terms of Service (Section 8, downloaded data) and current rate limits.
- **Databento:** rate limits; whether stored data may be kept after termination.
- **kabu STATION:** the account tier needed.
- **Machine-use fees for individuals:** whether NYSE, Nasdaq or NSE charge them to a non-professional individual who gets data through a retail broker.
- **NSE machine-use policy:** its scope. The PDF timed out.
- **SEBI circular of 24 May 2024 on sharing real-time prices:** seen only as quoted in an NSE policy excerpt.
- **OCC ODD page** and **CIRO notice:** both returned HTTP 403; our wording comes from search excerpts.
- **Hong Kong and Singapore:** no regulator text found on a personal algorithm or retail API use.
- **FIU-IND status** of Deribit, OKX and Bybit for Indian users.

---

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
