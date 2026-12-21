# shadowdesk and the rules: a plain-English guide

> **This is not legal advice.** It is a summary written by the shadowdesk maintainers to help you understand which rules touch this project. We are not lawyers. Rules change, and how they apply to you depends on where you live and what you do. If real money or other people's money is involved, talk to a qualified professional.
>
> **Current as of 21 December 2026.** That is the date we last checked every source linked below. If you are reading this much later, check the sources again.

## The short version

- **shadowdesk v0.1 never sends an order to a real-money account.** *Simulation* tests ideas on historical data against a pretend broker. *Shadow* mode watches live prices and writes down what it would have done; it sends nothing. *Paper* mode sends orders only to broker paper accounts and exchange testnets, where no real money moves, and a guard refuses any other host or account. `shadowdesk live` refuses to start.
- **It is for your own account only.** If you run it for anyone else's money, you need a licence from a regulator such as SEBI in India. shadowdesk is not a fund, not a "hedge fund", not an adviser, and it makes no promise about returns.
- **India's retail algo trading rules apply when orders are sent.** sim and shadow send none, so the order-side rules do not bite. You still have to follow your data providers' terms (Zerodha, crypto exchanges), and those terms matter a great deal (see [Section 3](#3-zerodha-kite-connect)).
- **The key number** for India: a retail trader's own algo needs exchange registration only above **10 orders per second, per exchange (per segment)**. Below that, orders still have to carry a generic exchange tag. ([NSE implementation standards, May 2025](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf))

---

## 1. India: SEBI's retail algo trading framework

### What the rules are

SEBI's circular **"Safer participation of retail investors in Algorithmic trading"** (SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013, 4 February 2025) is the main rule. ([SEBI circular page](https://www.sebi.gov.in/legal/circulars/feb-2025/safer-participation-of-retail-investors-in-algorithmic-trading_91614.html), [PDF](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf)) In plain terms:

- **Your broker is responsible.** For algo trading through APIs, "brokers shall be the principal" and any algo provider is the broker's agent. (Para 5.I(a))
- **Every algo order gets a tag.** All algo orders through a broker's API must carry "a unique identifier provided by Stock Exchange". (Para 5.I(b), 5.II(b))
- **Your own code needs registration only above a threshold.** Algos "developed by tech-savvy retail investors themselves, using programming knowledge" have to be registered with the exchange, through the broker, "only if they cross the specified order per second threshold". You may use such an algo for your family (self, spouse, dependent children and dependent parents) but not for other investors. (Para 5.I(c))
- **No open APIs.** Brokers must "not permit open APIs" and must allow access only through a unique API key and a **static IP whitelisted by the broker**. Logins must use OAuth and two-factor authentication. (Para 5.I(d))
- **Black-box algos need a licence.** If the user cannot see the logic, the provider must register as a SEBI **Research Analyst**. (Para 5.V)
- **Exchanges keep a kill switch** for orders from any algo ID. (Para 5.IV(a)(iii))

### The orders-per-second threshold (exact wording)

NSE's implementation standards (circular NSE/INVG/67858, 5 May 2025) set the number. ([NSE PDF](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf))

- "The Threshold Order Per Second (TOPS) is initially set at not exceeding **10 orders per second** per exchange /segment and may be adjusted by the stock exchanges as needed after due notice to the market." (Section F)
- Below 10 OPS per exchange, "the client will not be required to register for algorithmic trading". The count uses "the calendar clock second of the broker server". (Section B.2)
- Orders below the threshold **still need a tag**. The exchange issues "a generic algo ID" for them. (Section B.3) NSE's system-audit and FAQ material refers to this generic tagging for clients under 10 OPS. ([NSE retail algo FAQ, Nov 2025](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail%20Algo_03112025_NSE.pdf), Q8)
- Above 10 OPS you must register the algo with **each** exchange where it will trade, through your broker. (Section C.1)
- Brokers must reject orders over the limit and may set a **lower** per-client limit. (Sections B.5, F)
- Brokers must keep an audit trail of API orders for at least 5 years. (Section I(a))
- "All API sessions shall be compulsorily logged out every day before the start of the next trading day." (Section A.8)

**How Zerodha applies it:** Zerodha's FAQ says the limit is "10 orders per second (OPS) per client (trading) account", "not per app", and that extra requests are rejected with HTTP 429. ([Zerodha Kite Connect FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)) Kite Connect's docs also list caps of 400 orders per minute and 5,000 orders per day per user or API key. ([Kite Connect docs, exceptions and rate limits](https://kite.trade/docs/connect/v3/exceptions/))

### Other order-side rules you would meet in a live mode

- **Static IP for orders only.** Zerodha: a static IP is needed "to place orders via the Kite API". "All other API endpoints (WebSocket data, order book, positions, etc.) remain accessible from any IP." A static IP is needed for orders "regardless of your order rate". ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))
- **Every API order counts as an algo order.** NSE's FAQ, citing its operational modalities circular NSE/INVG/69255 (22 July 2025), says "all orders received via API from clients are considered Algo orders and require appropriate tagging". ([NSE FAQ](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail%20Algo_03112025_NSE.pdf), Q8)
- **No market orders from algos.** NSE's FAQ quotes its consolidated circular: "Algo orders with order type as Market Order are not permitted". (Q11) Zerodha requires market protection on market orders sent through the API. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))
- **Static IPs are only for "tech-savvy" clients.** A newer NSE circular, NSE/INSP/77559 (20 November 2026), says a static IP "is intended only for 'Tech-savvy Retail Investors' who develop their own algos using programming knowledge". Brokers must take a written undertaking from such clients. The undertaking includes accepting that they have "no recourse to the Investor Grievance mechanism of the Exchange in the event of losses incurred on account of the logic of Algo used". ([NSE PDF](https://nsearchives.nseindia.in/content/circulars/INSP77559.pdf)) Zerodha's Kite Connect terms now include this undertaking as Section 13. It covers registering a static IP or placing orders from one, and it requires that "the algo logic resides at my end". ([Kite Connect terms](https://kite.trade/terms/))
- **Manual orders are not algo orders.** Zerodha says orders placed through Kite Publisher fall outside the algo framework "as the end user places the orders manually". ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))

### When it took effect

| Date | What happened | Source |
|---|---|---|
| 4 Feb 2025 | Framework issued. Original start date 1 Aug 2025. | [SEBI circular](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf), para 7 |
| 5 May 2025 | NSE implementation standards (10 OPS, static IP, tagging) | [NSE/INVG/67858](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf) |
| 29 Jul 2025 | Start moved to 1 Oct 2025 | Recited in [SEBI circular of 30 Sep 2025](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1759232056254.pdf), para 1 |
| 30 Sep 2025 | Brokers that are ready go live 1 Oct 2025. Others follow a glide path. Brokers that miss the milestones are barred from onboarding new retail API-algo clients from 5 Jan 2026. | [SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/132](https://www.sebi.gov.in/legal/circulars/sep-2025/extension-of-timeline-for-implementation-of-sebi-circular-dated-february-04-2025-on-safer-participation-of-retail-investors-in-algorithmic-trading-_96979.html), paras 4-5 |
| **1 Apr 2026** | **Framework applies to all stock brokers.** | Same circular, para 8. NSE confirms "The Retail Algo framework was implemented with effect from April 1, 2026" in [NSE/INSP/77559](https://nsearchives.nseindia.in/content/circulars/INSP77559.pdf) |
| 20 Nov 2026 | NSE tightens static-IP and tech-savvy rules, with immediate effect | [NSE/INSP/77559](https://nsearchives.nseindia.in/content/circulars/INSP77559.pdf) |

BSE issued matching notices, including implementation standards on 6 May 2025 (notice 20250506-3). We did not read the BSE text itself, only BSE notice listings that refer to it. ([BSE notice 20250930-66](https://www.bseindia.com/markets/MarketInfo/DispNewNoticesCirculars.aspx?page=20250930-66))

### Why simulation and shadow mode sit outside these rules

Every duty above applies to **orders**: tagging orders, counting orders per second, whitelisting the IP that sends orders, registering algos that send orders. The SEBI circular defines "Algo" as "orders generated using automated execution logic". ([SEBI circular](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf), para 1) Zerodha's FAQ says the static-IP rule is for placing orders and that other endpoints work from any IP. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))

In simulation and shadow mode shadowdesk sends no orders, so there is nothing to tag, count, register or whitelist.

**That does not mean shadow mode has no rules at all.** Reading data from Zerodha or an exchange is governed by *their* terms. Those terms carry real obligations, and one of them may limit simulation and shadow use of Kite data (see Section 3). Also, SEBI treats paper trading *offered to the public* as a problem (see Section 2).

---

## 2. Running it for other people's money

shadowdesk is built for **one person trading their own account**. The moment it is used for anyone else, Indian law (and most other countries' laws) needs a licence. Here is why, in plain terms.

| If you... | You are probably acting as a... | The rule |
|---|---|---|
| Manage or trade someone else's money or securities under an agreement with them | **Portfolio Manager** | SEBI (Portfolio Managers) Regulations, 2020, Reg. 2(1)(o): a portfolio manager is "a body corporate" that, under a contract with a client, "advises or directs or undertakes on behalf of the client ... the management or administration of a portfolio of securities". ([SEBI consolidated text](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2022/1661747030267.pdf)) |
| Give advice on buying or selling securities for a fee | **Investment Adviser** | SEBI (Investment Advisers) Regulations, 2013, Reg. 2(1)(m): any person who "for consideration, is engaged in the business of providing investment advice". Reg. 3(1): nobody may act as one, or hold themselves out as one, without SEBI registration. ([2013 Gazette text](https://www.sebi.gov.in/sebi_data/attachdocs/1358779330956.pdf), [current consolidated text](https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1785912187595.pdf)) |
| Publish buy/sell/hold calls or price targets on listed securities | **Research Analyst** | SEBI (Research Analysts) Regulations, 2014, Reg. 2(1)(u) and Reg. 3(1). ([SEBI RA FAQ](https://www.sebi.gov.in/sebi_data/attachdocs/1418122025732.pdf)) The algo circular also requires black-box algo providers to register as Research Analysts. ([SEBI circular](https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf), para 5.V) |
| Pool money from several people and trade it | **Alternative Investment Fund (AIF)** | SEBI (AIF) Regulations, 2012, Reg. 2(1)(b): a "privately pooled investment vehicle which collects funds from investors". Reg. 3(1): "no entity or person shall act as an Alternative Investment Fund unless it has obtained a certificate of registration". ([SEBI AIF Regulations](https://www.sebi.gov.in/sebi_data/commondocs/AIFRegulations2012.pdf)) |

### Why shadowdesk must never call itself a "hedge fund" or a "fund"

- In Indian law **"hedge fund" is a defined term.** SEBI's AIF Regulations, Reg. 2(1)(l), define a hedge fund as "an Alternative Investment Fund which employs diverse or complex trading strategies". ([SEBI AIF Regulations](https://www.sebi.gov.in/sebi_data/commondocs/AIFRegulations2012.pdf)) Calling the project a hedge fund means claiming to be something that needs SEBI registration.
- Registration rules also catch anyone who **"holds out"** as a regulated person. The IA and RA Regulations both bar holding yourself out without registration. ([IA Regulations](https://www.sebi.gov.in/sebi_data/attachdocs/1358779330956.pdf), Reg. 3(1)) A name or tagline can count as holding out.
- AIFs may not ask the public for money: a fund "shall not solicit or collect funds except by way of private placement". ([SEBI AIF Regulations](https://www.sebi.gov.in/sebi_data/commondocs/AIFRegulations2012.pdf)) An open-source project that sounds like a fund and is public on GitHub would look like a public offer.

### Why shadowdesk gives no advice and claims no returns

- **SEBI targets return claims by algo platforms.** Its circular of 2 September 2022 (SEBI/HO/MIRSD/DOP/P/CIR/2022/117) says brokers offering algo trading shall not "directly or indirectly make any reference to the past or expected future return/performance of the algorithm". They also may not associate with any platform that does. ([SEBI circular PDF](https://www.sebi.gov.in/sebi_data/attachdocs/sep-2022/1662126014448.pdf), para 4.1)
- **An API connection counts as association.** In a March 2026 order about TradeTron, SEBI's adjudicating officer held that indirect association includes a broker that "enables or facilitates the functioning of such platform through integration of information technology systems". ([SEBI adjudication order](https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/ORDER_1774428858.pdf), para 16) So if a tool that connects to a broker's API publishes performance claims, the broker is exposed, and the broker may cut off access.
- **SEBI-regulated firms may not associate with people giving unregistered advice or return claims.** SEBI circular SEBI/HO/MIRSD/MIRSD-PoD-1/P/CIR/2024/143 (22 October 2024) and its clarification of 29 January 2025 cover "association" with people who give advice or make claims of return without being registered. ([SEBI circular page](https://www.sebi.gov.in/legal/circulars/oct-2024/association-of-persons-regulated-by-the-board-and-their-agents-with-certain-persons_87837.html))
- **Public paper trading is a SEBI concern.** In Press Release 27/2024 (4 November 2024), SEBI warned that platforms "offering virtual trading services or paper trading or fantasy games to the public based on stock price data of listed companies" are "in violation of Securities Contract (Regulation) Act, 1956 and SEBI Act, 1992". ([SEBI PR 27/2024](https://www.sebi.gov.in/sebi_data/attachdocs/nov-2024/1730717924773.pdf)) shadowdesk's paper results are for the user alone. It must never become a public paper-trading service, leaderboard or contest.
- **Using recent prices in teaching material is limited.** From 1 July 2026, SEBI rules say people "engaged solely in education" should not use market price data from the preceding thirty days to name securities in a way that suggests future price, advice or recommendation. ([SEBI circular, 8 May 2026](https://www.sebi.gov.in/sebi_data/attachdocs/may-2026/1778242522289.pdf), para 6.2) That rule is aimed at educators and finfluencers. The safe course for shadowdesk's own docs, demos and screenshots is still to use data older than 30 days, or made-up data.

---

## 3. Zerodha Kite Connect

Everything here comes from Zerodha's own pages. Zerodha can change its terms at any time, and continuing to use the APIs counts as accepting the changes. ([Kite Connect terms](https://kite.trade/terms/))

### Personal use

- The APIs "may be for personal use, where You, a Client, develops a private interface exclusively for customising personal trading and investment experience". ([Kite Connect terms](https://kite.trade/terms/), Section 2)
- The licence is "for use within India and for the period of this agreement with Zerodha". (Section 2)
- Your passwords, API keys, secrets and client IDs "are intended to be used only by you". (Section 4)
- You must keep "complete and accurate trails, books, records, and logs" showing you complied with the terms, "for at least 5 years (or as per applicable law)", and Zerodha may audit them on notice. ([Kite Connect terms](https://kite.trade/terms/), Section 5)
- To share an app with other users, Zerodha staff on the developer forum say you must contact Zerodha's Kite Connect compliance team about multi-user access. ([Kite forum](https://kite.trade/forum/discussion/9947/how-to-share-the-app))

### Limits on data and on simulation

- Live market data from Kite Connect **may not be shown to the public**, and you may not reverse engineer it. (Section 2)
- **"You are not permitted to use the APIs and/or live market data for virtual/mock trading apps, trading related games"**, or to mislead others. Breaking this may lead to "immediate termination of your access to Kite Connect". (Section 2) **This matters for shadowdesk.** See "What we don't know yet".
- You may not "scrape, build databases, or otherwise create permanent copies of such content, or keep cached copies with the intent of redistributing", or redistribute or publish it. (Section 4)
- Zerodha's FAQ: showing or redistributing Kite Connect data on external platforms "violates exchange data vending policies". Kite Connect "is an order execution platform, not a data distribution service". ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))
- The terms say the APIs "are not meant for placing fully automated trades (without manual intervention)". For full automation you "should seek necessary approvals from the exchange". ([Kite Connect terms](https://kite.trade/terms/), Section 2(e))

### The subscription

- There is a free "Personal" app and a paid "Connect" subscription. The Personal app has "no live market data or historical data" and cannot stream WebSocket data. Live and historical data come only with the paid Connect app. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)) shadowdesk's Kite adapter therefore needs the user's own paid Connect subscription. Each user pays for and holds their own keys.
- There is no sandbox. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))
- Data rate limits: quotes 1 request/second, historical candles 3 requests/second, other endpoints 10 requests/second. ([Kite Connect docs](https://kite.trade/docs/connect/v3/exceptions/))

### Access tokens and the daily login

- After a manual login you get a `request_token`, which lasts "only a few minutes". You exchange it for an `access_token`. ([Kite Connect docs, user login](https://kite.trade/docs/connect/v3/user/))
- The access token expires "at `6 AM` on the next day (regulatory requirement)", unless you log out earlier. (Same page)
- Never put your `api_secret` in a client-side app, and do not make the `access_token` public. (Same page)
- **Do not automate the login.** Zerodha staff say "The Kite Connect login flow requires user authentication using the login credentials and TOTP" and "we do not recommend automating the login process". ([Kite forum, August 2026](https://forum.kite.trade/discussion/16212/batch-automating-kite-login)) NSE's standards separately require all API sessions to log out every day. ([NSE/INVG/67858](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf), A.8)

So shadowdesk must ask a human to log in to Kite once each trading day. It must never store a Zerodha password or TOTP secret, and never script the login page.

---

## 4. Crypto in India

### Tax on virtual digital assets (VDAs)

The **Income-tax Act, 2025** replaced the 1961 Act from **1 April 2026**. ([PIB press release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2248005&reg=48&lang=2)) ([Income-tax Act, 2025, section 1](https://www.incometaxindia.gov.in/w/section-1-1)) The two main crypto rules:

| Rule | 2025 Act (from 1 Apr 2026) | 1961 Act (before) |
|---|---|---|
| **30% tax** on income from transferring a VDA. Only the cost of acquisition is deductible. A VDA loss cannot be set off against any other income or carried forward. | [Section 194, Table Sl. No. 4](https://wm.incometaxindia.gov.in/w/section-194-78) | [Section 115BBH](https://www.incometaxindia.gov.in/documents/20117/11892059/Section+-+115BBH_en_310100.pdf/585c890f-88ac-6c4e-e3d1-53c40b59b6f6?t=1765998241629&version=1.0) |
| **1% TDS** on "any sum by way of consideration for transfer of a virtual digital asset" paid to a resident. Small annual totals are exempt: ₹50,000 for some individuals and HUFs, ₹10,000 for others. | [Section 393(1), Table Sl. No. 8(vi)](https://wm.incometaxindia.gov.in/w/section-393-5) (exemption at item 12 of the related table) | [Section 194S](https://www.incometaxindia.gov.in/w/section-194s-1) |

Simulation and shadow mode make no transfers, so they create no tax event. A later live mode would.

### FIU-IND registration of exchanges

- VDA service providers were brought under India's anti-money-laundering law (PMLA) in **March 2023**. Providers serving India, "whether offshore or onshore", must register with FIU-IND as a Reporting Entity. These obligations "are activity-based and are not contingent on physical presence of the entity in India". ([PIB, 9 September 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2308131&reg=3&lang=1))
- FIU-IND has acted against offshore exchanges that were not registered. On 28 December 2023 it issued show-cause notices to nine offshore exchanges, **including Binance and Kraken**, and asked for their URLs to be blocked. ([PIB, 28 December 2023](https://www.pib.gov.in/PressReleasePage.aspx?PRID=1991372&reg=48&lang=2)) More notices went to 25 providers in October 2025 and to 15 in September 2026, with takedown notices for their apps and websites. ([PIB, October 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2173758&reg=48&lang=2), [PIB, September 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2308131&reg=3&lang=1))
- FIU-IND fined Binance by an order dated 19 June 2024. ([FIU-IND order](https://fiuindia.gov.in/pdfs/judgements/Binance_Order_10_2024.pdf))
- The government's own warning: "Crypto products and NFTs are unregulated and can be highly risky. There may be no regulatory recourse for any loss from such transactions." ([PIB, September 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2308131&reg=3&lang=1))
- **RBI:** RBI's 2018 circular barring banks from crypto dealings is no longer valid after the Supreme Court's order of 4 March 2020. Banks may still apply KYC, anti-money-laundering and FEMA checks. ([RBI notification, 31 May 2021](https://rbi.org.in/Scripts/NotificationUser.aspx?Id=12103&Mode=0))

**What this means for users:** If you live in India, use an exchange that is registered with FIU-IND. shadowdesk cannot check that for you. We could not find an official, current list of registered VDA providers on FIU-IND's website (see "What we don't know yet"). Reading *public* prices from an exchange is not trading on it. Still, a future live mode must not route Indian users' orders to an exchange that FIU-IND has acted against.

### Exchange API terms and rate limits

shadowdesk reads crypto data through **ccxt**, which is released under the **MIT licence**. ([ccxt LICENSE](https://github.com/ccxt/ccxt/blob/master/LICENSE.txt))

| Exchange | Automated data access | Rate limits |
|---|---|---|
| **Binance** | Public market-data endpoints "do not require any authentication" and are also served from `data-api.binance.vision`. ([Binance docs](https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only)) The terms of use ban bots, scripts and similar tools used "in any manner not purposely provided through Binance Services", so use the official API only. Some regional terms limit the licence to personal or internal use. ([Binance terms](https://www.binance.com/en/terms)) | Limits are "based on the IPs, not the API keys". After a 429 you must back off. Repeated violations lead to an "automated IP ban" (HTTP 418) lasting "from 2 minutes to 3 days". The current weights are published in `/api/v3/exchangeInfo`. ([Binance limits](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/limits)) |
| **Coinbase** (Advanced Trade) | Public REST responses "are cached for 1 second". Use WebSocket for live data. ([Coinbase REST docs](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/rest-api)) | Older Coinbase docs gave public endpoints 10 req/s per IP and private endpoints 30 req/s per user. That URL now redirects and the current page did not show the figures, so treat them as unconfirmed. Coinbase's docs put unauthenticated WebSocket messages at 8 per second per IP. ([Coinbase WebSocket limits](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/websocket/websocket-rate-limits)) |
| **Kraken** | Use of the APIs is subject to Kraken's terms. "You must seek our prior permission" for "any non-personal commercial use of data from publicly accessible endpoints". ([Kraken API docs, legacy site](https://docs-legacy.kraken.com/api/docs/guides/global-intro/)) Personal use for your own account is fine. | Each key has a call counter (max 15-20 depending on tier) that decays every second. Going over returns `EAPI:Rate limit exceeded`. ([Kraken rate limits](https://docs.kraken.com/api/docs/guides/spot-rest-ratelimits/)) |
| **CoinDCX** (India) | Has a public API. Its terms grant a "revocable, restricted license" and say the user "shall not redistribute ... or disseminate the Market Data" (Section 2.3(c)). Indian law and Mumbai courts govern. ([CoinDCX API docs](https://docs.coindcx.com/)) | The docs publish per-endpoint limits for trading calls. We did not find a confirmed limit for public market-data calls. |

---

## 5. Elsewhere, briefly

- **United States.** FINRA's **pattern day trader** rule (four or more day trades in five business days, with a **$25,000** minimum equity) has been **replaced**. The SEC approved new intraday margin standards. FINRA Regulatory Notice 26-10 says they take effect **4 June 2026**, and brokers may phase them in until **20 October 2027**. ([FINRA Regulatory Notice 26-10](https://www.finra.org/sites/default/files/2026-04/Regulatory-Notice-26-10.pdf)) So depending on your broker, you may still see the old rule until late 2027. **Alpaca** has free paper trading, available to anyone worldwide with an email address, using the same API as live trading. ([Alpaca paper trading docs](https://docs.alpaca.markets/us/docs/paper-trading)) It is the natural US test bed for a later live mode.
- **European Union.** **MiCA** (Regulation (EU) 2023/1114) has applied to crypto-asset service providers since **30 December 2024**. Transitional "grandfathering" ended no later than **1 July 2026**, and earlier in many member states. ([ESMA statement, December 2024](https://www.esma.europa.eu/sites/default/files/2024-12/ESMA75-453128700-1396_Statement_on_MiCA_transitional_measures.pdf), [ESMA statement on end of transitional periods](https://www.esma.europa.eu/sites/default/files/2025-12/ESMA75-113276571-1631_Statement_on_end_of_MiCA_transitional_periods.pdf)) MiCA licenses the *service providers*, not individuals trading their own coins. **MiFID II Article 17** places algorithmic trading duties on an "investment firm that engages in algorithmic trading". People dealing only on their own account are generally exempt under Article 2(1)(d) unless, for example, they are market makers, members of a trading venue, or use **high-frequency** techniques. ([MiFID II consolidated text](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02014L0065-20250117), [ESMA single rulebook, Article 2](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mifid-ii/article-2-exemptions))
- **United Arab Emirates.** In Dubai (outside DIFC), anyone carrying on virtual asset activities "by way of business" needs a **VARA** licence. ([VARA Regulations 2023](https://rulebooks.vara.ae/sites/default/files/en_net_file_store/VARA_EN_18_VER1.pdf), [Dubai Law No. 4 of 2022](https://rulebooks.vara.ae/sites/default/files/en_net_file_store/VARA_EN_338_VER1.pdf)) Securities brokerage onshore is licensed by the federal **SCA**. ([SCA licensing](https://beta.sca.gov.ae/en/services/services-catalogue/financial-activity-licensing.aspx)) In **ADGM**, the FSRA regulates virtual asset activities. ([ADGM guidance](https://assets.adgm.com/download/assets/Guidance+Virtual+Asset+Activities+in+ADGM+20231218.pdf/f7702902704711efa4c3fe3e7821af93)) These are rules for businesses. An individual trading their own account is not the target.
- **United Kingdom.** Since **8 October 2023**, anyone promoting cryptoassets to UK consumers must follow the FCA's financial promotion rules, "wherever they are based". Unlawful promotion "may be committing a criminal offence". ([FCA PS23/6](https://www.fca.org.uk/publication/policy/ps23-6.pdf), [FCA press release](https://www.fca.org.uk/news/press-releases/fca-sets-expectations-ahead-incoming-crypto-marketing-rules)) shadowdesk does not market any cryptoasset. Its README and posts must not read as an invitation to buy crypto.

---

## 6. What shadowdesk does in response

Check each item against the build before every release.

1. **No order path to a real-money account in v0.1.** Market-data and account adapters are read-only by construction: they expose no `place_order`, `modify_order` or `cancel_order`. Orders exist only in a separate execution interface that v0.1 lets reach **test accounts only**: broker paper accounts (Alpaca paper, IB accounts starting `DU`) and exchange testnets (Binance, Bybit and Deribit testnets, OKX demo). A guard refuses any other host or account, and `live` mode refuses to start. *Why:* keeps v0.1 outside the SEBI order-side framework (Section 1), since no order reaches an exchange.
2. **Read-only keys for shadow; testnet keys for paper.** In shadow mode, ccxt keys must be read-only, with no trade and no withdraw permission. Paper mode uses separate testnet or paper-account keys, never live-account keys. The adapter should refuse to start if the exchange reports trade or withdraw rights, where the exchange exposes that.
3. **Default orders-per-second cap well under 10.** The risk gate enforces a default of **2 orders per second, per broker account, per exchange segment**. It is configurable but hard-capped at **5**, which stays well under the 10 OPS threshold even counting retries. Rejected requests count toward Zerodha's limit too. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)) Simulation applies the same cap so that results are realistic.
4. **Market-data rate limiting per source.** Kite: quotes 1/s, historical 3/s. Binance: back off on 429 and stop on 418. Use WebSocket rather than polling where offered.
5. **Symbol allowlist.** The gate rejects any proposal for a symbol not on the user's allowlist. The allowlist must not include Indian securities segments, order types or contracts the exchanges restrict for algos. Simulated Indian algo orders use **limit orders only, no market orders**. (NSE FAQ Q11)
6. **Audit journal.** Append-only, timestamped records of every agent proposal, gate decision (with the rule that fired), simulated fill and data source. Keep it for at least 5 years by default. Kite Connect's terms require users to keep logs showing compliance for at least 5 years ([Kite Connect terms](https://kite.trade/terms/), Section 5), and NSE uses the same horizon for brokers' audit trails ([NSE/INVG/67858](https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf), I(a)). This applies in shadow mode too.
7. **Kill switch.** One command and one file flag halt all proposal processing immediately. The gate also trips it automatically on rule breaches, such as an OPS breach, loss limits or data staleness. This mirrors the exchange kill switch described in the SEBI circular, para 5.IV(a)(iii).
8. **No secrets in logs.** API keys, secrets, `access_token`s and TOTP material are redacted from logs, journals, agent transcripts and error traces. A test checks this. Kite: never embed the `api_secret` client-side and never expose the `access_token`. ([Kite docs](https://kite.trade/docs/connect/v3/user/))
9. **Human daily login for Kite.** No scripted login and no stored Zerodha password or TOTP seed. The token is treated as expiring at 6 AM IST.
10. **No redistribution of data.** Market data stays on the user's machine. No hosted dashboard, no shared data cache, no committing data files to the repo. Demo data in docs is synthetic or older than 30 days.
11. **"Own account" framing everywhere.** README, CLI help and docs say: for your own account, your own keys, your own decisions. Never "fund", "hedge fund", "managed account", "signals", "tips" or "advice".
12. **No performance claims.** No backtest returns, win rates, P&L screenshots, ratings or "expected returns" in the README, docs, release notes or social posts. Simulation output is labelled hypothetical and is never published by the project.
13. **No public paper-trading service.** No leaderboard, contest, shared portfolio or hosted simulation for other users (SEBI PR 27/2024).
14. **Agent proposals are not advice.** The agent proposes and the deterministic gate decides, and both happen on the user's own machine for the user alone. The project never runs a shared agent that sends proposals to other people.
15. **Live mode stays out of v0.1.** Any future live epic needs its own regulatory review covering: tech-savvy client status and the static IP undertaking, generic algo-ID tagging by the broker, no market orders, Zerodha Section 2(e) on full automation, and FIU-IND status of the target crypto exchange. A human-approved order flow, such as Kite Publisher, should be considered first. ([Zerodha FAQ](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs))

---

## 7. What we don't know yet

- **Is shadowdesk a "virtual/mock trading app" under Kite Connect's terms?** The terms ban using "the APIs and/or live market data for virtual/mock trading apps". ([Kite Connect terms](https://kite.trade/terms/), Section 2) The clause seems aimed at public paper-trading products, but its words do not say so. A purely personal simulation or shadow run on Kite data might fall inside it. **We have not found any statement from Zerodha either way.** Until Zerodha confirms in writing, the Kite adapter should be off by default in simulation and shadow mode, and the docs should flag this.
- **Can Kite historical data be stored locally for private backtests?** The terms ban permanent copies "with the intent of redistributing". Private storage without redistribution is not clearly addressed. Recent developer-forum questions on exactly this had no official answer that we could find.
- **Does an AI-written strategy count as "develops my own algos using programming knowledge"?** That is the test for the tech-savvy static-IP route ([NSE/INSP/77559](https://nsearchives.nseindia.in/content/circulars/INSP77559.pdf)). It matters only for a live mode, but we cannot answer it from the sources.
- **Is a published open-source project an "algo provider"?** The SEBI circular requires algo providers to be empanelled with exchanges. We found no exchange statement on free, self-hosted open-source code that the user runs and configures themselves.
- **Which crypto exchanges are registered with FIU-IND today?** We found FIU-IND enforcement notices but no official, current public register on fiuindia.gov.in. We could not confirm whether Binance, Kraken, Coinbase or CoinDCX are currently registered.
- **Coinbase Advanced Trade REST limits.** The figures in Section 4 come from an older docs page that now redirects. The current page did not show them.
- **BSE's implementation standards.** We relied on NSE's text and did not read BSE's notice 20250506-3 directly.
- **The exact NSE operational modalities text (NSE/INVG/69255).** We cite it only as quoted in NSE's own FAQ and later circulars. The original PDF did not download for us.
- **UAE securities regulator name.** One SCA-hosted page uses the name "Capital Market Authority". We could not confirm whether the SCA has been renamed.
- **Whether the 10 OPS threshold changes.** NSE says it "may be adjusted by the stock exchanges ... after due notice to the market". We found no change as of 21 December 2026.

---

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
