# Uzbekistan Market Research — Phase 1

_Compiled August 2026. All figures sourced; see [Sources](#sources)._

## 1. Market fundamentals

| Dimension | Finding | Implication for a solo builder |
|---|---|---|
| Population | ~36–37M, young median age | Large addressable base, youth-heavy |
| Internet penetration | ~83–89% (33.1M users end-2025), up from 55% in 2020 | No longer an access problem |
| Device mix | **89% of internet users are mobile-only**; desktop 11% | Mobile-first is mandatory, not a preference |
| Mobile subs | ~136 per 100 inhabitants (2026) | Multi-SIM normal; phone number = identity |
| Connectivity | 4G at 92% coverage; 5G piloting in Tashkent (2025), regional capitals targeted 2027 | Urban is fine; **regional 4G is real but unreliable → offline tolerance matters** |
| Messaging | **Telegram reaches ~70–85% of the population (~25M users)**, 174k channels. YouTube 7.2M, Instagram 4.8M, TikTok 3.5M | Telegram has replaced email/SMS as default infrastructure. This is the single most distinctive channel fact about this market. |
| Language | Uzbek (Latin, official & dominant for youth), Russian (business/urban), Karakalpak (regional). Cyrillic Uzbek still common with older users | UI in Uzbek Latin first, Russian second. Search/data must be **Cyrillic-tolerant**, not Cyrillic-first |

### Payments
- **Click + Payme cover ~85% of all online payments.** Among non-bank apps on Humo rails (Jan 2025): Click 36.7%, Paynet 24.0%, Payme 23.8% — top three = 84.5%.
- Domestic card networks: **Uzcard (30M+ active cards)**, **Humo (18M+)**. Both are reachable automatically through Click and Payme.
- Payme monthly transaction volume has exceeded **$800M**.
- **Practical conclusion:** integrate Payme and Click. Do not attempt direct Uzcard/Humo acquiring. Stripe/PayPal are irrelevant here.

### Regulatory
- Base law: **"On Personal Data" No. ZRU-547 (2 July 2019)**, with a strict localization regime in force from April 2021 — Uzbek citizens' personal data had to be processed on technical means physically in Uzbekistan, in a database registered with the DPA.
- **Amendments in force 27 March 2026 dismantled the blanket rule.** Storage/processing abroad is now permitted if three conditions hold simultaneously: information-security requirements met, compliance with international data-protection standards, and oversight by authorised Uzbek state bodies. **Certain categories remain local-only.** (Amendments were driven partly by wanting Apple Pay / Google Pay to launch.)
- **Design consequence:** the regime relaxed but did not disappear. Build so the datastore can be relocated to an Uzbek host without a rewrite — no managed-cloud lock-in, plain Postgres, config-driven connection.
- Sector licensing: **fintech** (CBU licensing, currency control — heavy), **health** (Ministry of Health; new GMP regime from 1 Jan 2026; sector explicitly criticised for "outdated licensing requirements" and "absence of a unified electronic database for private clinics"), **labour recruitment** (intermediation is licensed).
- Tax digitalisation is a genuine forcing function: **online cash registers are mandatory** in trade and services (Tax Committee reiterated Jan 2026); e-invoicing mandatory above 1bn UZS (~$100k) annual turnover; >1.2bn electronic receipts issued for online purchases.
- **Digital Uzbekistan 2030** strategy is the umbrella driving all of the above.

### Ecosystem
- **IT Park Ventures expanded its fund from $10M to $30M** (Global Tech Weekend Tashkent 2026). Ideation $10–30k, MVP $50–150k, growth $150–300k; shifting toward Seed/Series A in 2026.
- 2025: **$329M invested, +522% YoY, 140 deals** (61% seed, 31% pre-seed, 8% Series A+). $293.7M foreign, $35.3M domestic.
- 2026 YTD: $132.6M, but heavily distorted by Uzum ($81.5M + $50M convertible). Early-stage (<$15M) hit a record ~$12M quarter.
- **StartupBlink 2026: Uzbekistan #79 globally, fastest annual ecosystem-score increase in the world, "Country of the Year 2026."**
- 782 startups, ~100 funded, $490M raised cumulatively. National target: 5,000 startups and $2B VC by 2030.

## 2. What is already solved — do not build here

| Category | Incumbent | Status |
|---|---|---|
| Ride-hailing | Yandex Go | Formally declared **dominant/monopoly** by the Competition Committee. 479M trips / $799.6M in 2025 |
| Food & goods delivery | Yandex Eats, Express24 | Officially deemed **monopolized**; consolidating onto one platform |
| E-commerce / super-app | Uzum (Market + Bank + Tezkor) | Raised $81.5M + $50M in 2026 alone |
| Payments | Click, Payme, Paynet | 85% of online payments |
| Classifieds | OLX.uz (ex-Torg.uz) | Category owner |
| Retail POS / inventory | **Billz** | **TBC Bank acquired 53% for $9M (June 2025), $20M post-money.** 4,000+ businesses, 1.5M txn/month. Now has bank distribution |
| Trades / handyman marketplace | Ustabor.uz (since 2016), Handyman UZ | Occupied |
| Clinic discovery | Med24.uz (2,000+ clinics), Clinics.uz (1,500 clinics / 6,500 doctors), Kliniki.uz (1,900+) | Three directories already competing |
| Learning-centre CRM | **Modme, EduCRM, EducationCRM, CRM Edu, EduTizim, Zukkoma, Edulog** | **Saturated — 7+ local products.** Ruled out early |
| Shopkeeper debt ledger | pDaftar, Nasiya Savdo | The Khatabook/BukuWarung slot is **taken** |
| B2B FMCG ordering | Smartsatu (regional), distributor ERPs | Occupied |
| Intercity rides & parcels | Yandex Go added "Межгород" May 2026 (23 routes) + intercity parcel (Tashkent/Samarkand/Bukhara/Ferghana) | Just closed in 2026 |

This is the most important research output: **the obvious consumer categories are gone.** Uzbekistan in 2026 is past the land-grab phase. A solo builder must find a niche that is high-frequency and monetisable but too small or too content-heavy for Uzum/Yandex/TBC to bother with.

## 3. Candidate scoring

Scored 1–5, higher is better for a solo/small team (so "Competition" = 5 means *low* competition, "Reg. risk" = 5 means *low* risk).

| Niche | Market size | Competition (low=good) | Monetization | Solo feasibility | Reg. risk (low=good) | **Total** |
|---|---|---|---|---|---|---|
| **Exam prep / mock testing (Milliy Sertifikat + DTM)** | 4 | 4 | 4 | 5 | 5 | **22** |
| **Labour-migration trust & compliance** | 5 | 4 | 2 | 3 | 2 | **16** |
| **Micro-retail "shop OS" (sub-Billz tier)** | 4 | 2 | 3 | 2 | 3 | **14** |
| Local services marketplace | 3 | 2 | 3 | 3 | 5 | 16 |
| Healthtech (booking / telemedicine) | 3 | 2 | 3 | 3 | 2 | 13 |
| Agritech (prices, inputs) | 3 | 4 | 1 | 2 | 4 | 14 |
| Logistics / last-mile | 4 | 1 | 3 | 1 | 3 | 12 |
| Fintech / micro-lending | 5 | 2 | 5 | 1 | 1 | 14 |

Fintech scores highest on market and monetization and lowest on everything a solo builder actually needs. Logistics is capital-intensive and now directly contested by Yandex. Both are correctly excluded.

## 4. Shortlist — top 3

### #1 — Exam-preparation mock testing for the National Certificate (Milliy Sertifikat) and DTM entrance exams

Uzbekistan has quietly created a recurring, high-stakes, **already-monetised** exam behaviour. The Milliy Sertifikat is a paid subject exam run by the Knowledge and Qualifications Assessment Agency (UzBMB/DTM) in **multiple cycles per year**, registered through my.uzbmb.uz / my.gov.uz, producing an electronic certificate valid three years that exempts a candidate from the corresponding university-entrance subject block. **It costs 556,200 UZS (~$43) per attempt** — 90% of the base calculation amount — and **88,000+ candidates sat a single reported sitting**. Sitting on top of that is the main DTM entrance funnel (three mandatory subjects — native language, mathematics, history of Uzbekistan, 10 questions each at 1.1 points), whose registration closed 25 June for the 2026/27 year. The pain is precise and expensive: a student pays ~$43 and burns a cycle with **no reliable way to know beforehand whether they will pass**. Meanwhile the competitive field is genuinely shallow — only ~29 edtech startups exist in the country with **4 funded**, averaging **2 new companies per year**; Prep.uz is video-lesson-led, Mohirdev is IT bootcamps for adults, Amaya is kids' learning. Nobody owns "exam-accurate timed mock + honest readiness verdict," and the incumbents most able to build it (Uzum, Yandex, TBC) have no reason to enter a content-heavy, seasonal, low-ticket vertical.

### #2 — Labour-migration trust and compliance layer

The largest raw opportunity in the country by economic weight. **~1.4M Uzbeks work abroad across ~40 countries** (~60% in Russia; 1.34M on Russian work patents in Q1 2026), and **remittances hit $18.9B in 2025**, tripling in five years — without them the World Bank puts Uzbek poverty at 16.8% instead of 9.6%. Digital appetite is proven: the state's own `test.xorijda.uz` language/history simulator draws **600,000+ visits a month**, and when the Migration Agency opened UK recruitment with HOPS in Jan 2025, **3 million people applied and crashed the site**. The unsolved half is trust and compliance, not matching: Telegram middlemen recruit without contracts, arrests were made over €1,500 fake Serbia/Bulgaria visas, and migrants have no tool tracking patent renewals, medical certificates and registration deadlines whose lapse means deportation. The reason this ranks second rather than first is monetization and moat: the paying party is the employer or licensed agency, not the cash-poor pre-departure migrant; intermediation itself is a licensed activity; and the incumbent is the government, which is actively shipping.

### #3 — Micro-retail "shop OS" for the sub-Billz tier

**SMEs are >90% of all businesses and >80% still keep accounting and inventory on paper or in Excel**, while the Tax Committee has made **online cash registers mandatory** in trade and services with real liability for non-compliance — a textbook regulatory forcing function pushing hundreds of thousands of outlets toward software they don't have. The catch is that the slot is being closed from both ends simultaneously. Billz already serves 4,000+ businesses at 1.5M transactions a month and, since **TBC Bank took 53% for $9M in June 2025**, now has both capital and bank-branch distribution to move down-market. The informal-credit angle that made Khatabook, OkCredit and BukuWarung work elsewhere is separately taken here by **pDaftar** (offline-first, SMS reminders) and **Nasiya Savdo**. What is left is a real but narrow wedge — the sub-Billz micro-outlet — that requires fiscal-module/OFD integration with the tax authority before it is even usable, which is a disproportionate integration burden for a solo builder and offers no defence when TBC decides to serve that tier.

## 5. Recommendation: build #1

**Build the exam-prep mock-testing product.** The reasoning, in the order that actually matters for a solo builder:

1. **Money is already moving, in the right direction.** Households demonstrably pay **556,200 UZS (~$43)** per Milliy Sertifikat attempt. A product priced at a few percent of that fee, sold to reduce the risk of wasting it, is an easy yes. Most edtech has to create willingness to pay; here it already exists and is denominated against a painful, concrete number.
2. **The behaviour recurs.** Multiple exam cycles per year, three-year certificate validity, retakes, and a fresh 11th-grade cohort every year. This is not a one-shot purchase.
3. **Competition is shallow in the one vertical that matters.** Four funded edtech companies nationally, two new entrants a year. Compare with retail POS, where a bank-owned incumbent already has 4,000 customers.
4. **Regulatory risk is near zero.** No licence. The only personal data is a phone number and score history — which keeps us clear of the categories that remain local-only even after the March 2026 amendments, while still being trivially relocatable to Uzbek hosting.
5. **It is genuinely buildable alone.** The core loop is a timed test, a score, and a breakdown. No fleet, no bank partner, no fiscal-module certification, no two-sided liquidity problem.
6. **The incumbents won't come.** Seasonal, content-heavy, low ticket. Wrong shape for Uzum or Yandex.

**The honest risk:** the moat is the question bank, and question banks are manual labour. This is the one thing to plan for deliberately rather than discover later — v1 ships a small hand-built bank matching the published exam spec, and the content pipeline (AI-assisted item generation, teacher contribution, and bulk licensing to o'quv markazlari) is the actual v2 roadmap, not the video lessons.

## Sources

- [DataReportal — Digital 2026: Uzbekistan](https://datareportal.com/reports/digital-2026-uzbekistan)
- [101 Digital — Uzbekistan Digital Marketing Statistics 2026](https://101digital.uz/en/blog/uzbekistan-digital-marketing-report-2026/)
- [101 Digital — Social Media Strategy for Businesses in Uzbekistan 2026](https://101digital.uz/en/blog/social-media-strategy-uzbekistan-telegram-instagram-facebook/)
- [UzDaily — Banking vs. Non-banking apps: who leads in online payments with Humo cards](https://www.uzdaily.uz/en/banking-vs-non-banking-apps-who-leads-in-online-payments-with-humo-cards/)
- [OneDev — How to Accept Online Payments in Uzbekistan: Click, Payme, Uzum and Cards](https://onedev.uz/en/blog/how-to-accept-online-payments-in-uzbekistan-click-payme-uzum-and-cards)
- [KPMG — B2C Payments, POS financing and BNPL in Uzbekistan](https://assets.kpmg.com/content/dam/kpmg/uz/pdf/2024/Fintech%20UZ_Payments_POS%20Financing_BNPL-final.pdf)
- [Dentons — Uzbekistan dismantles strict data localization regime (March 2026)](https://www.dentons.com/en/insights/articles/2026/march/31/uzbekistan-dismantles-strict-data-localization-regime)
- [Library of Congress — Uzbekistan personal data localization requirements](https://www.loc.gov/item/global-legal-monitor/2021-05-07/uzbekistan-new-requirements-for-uzbek-citizens-personal-data-localization-enter-into-force/)
- [Gazeta.uz — Deputies approve amendments to personal data law](https://www.gazeta.uz/en/2026/01/21/data/)
- [One.uz — Tax Committee: Online cash register usage is mandatory (Jan 2026)](https://one.uz/en/news/uzbekistan/29126-tax-committee-online-cash-register-usage-is-mandatory.html)
- [e-Invoice.app — Uzbekistan e-Invoicing 2026 compliance guide](https://www.e-invoice.app/country/UZ)
- [IT Park — IT Park Ventures](https://www.it-park.uz/en/itpark/news/it-park-ventures-a-new-milestone-in-the-development-of-uzbekistan-s-startup-ecosystem)
- [UzDaily — IT Park Ventures expands fund to US$30 million](https://www.uzdaily.uz/en/it-park-ventures-expands-fund-to-us30-million/)
- [UzDaily — Uzbekistan ranks top 5 globally in startup growth Q1 2026](https://www.uzdaily.uz/en/uzbekistan-ranks-top-5-globally-in-startup-growth-q1-2026/)
- [Startup Genome — Uzbekistan: Central Asia's Fastest-Rising Startup Ecosystem](https://startupgenome.com/report/gser2025/uzbekistan-central-asias-fastest-rising-startup-ecosystem)
- [Tracxn — EdTech startups in Uzbekistan](https://tracxn.com/d/explore/edtech-startups-in-uzbekistan/__YEaOuidqZ_OTRRheNnwe2lkHObTw_FkKh_Y0CoZrbrA/companies)
- [Oliygoh.uz — Milliy sertifikat topshirish narxi (2026)](https://oliygoh.uz/post/milliy-sertifikat-topshirish-narxi-qancha-2026-yangilangan-malumot)
- [Oliygoh.uz — Milliy sertifikat imtihonlari jadvali 2026](https://oliygoh.uz/milliy-sertifikat-2026)
- [Gov.uz / UzBMB — National Certification Exam conducted](https://gov.uz/en/uzbmb/news/view/100788)
- [Kun.uz — Registration begins for Uzbekistan's higher education entry exams](https://kun.uz/en/news/2026/06/05/registration-begins-for-uzbekistans-higher-education-entry-exams-39e760)
- [Wikipedia — The Knowledge and Qualifications Assessment Agency (DTM/UzBMB)](https://en.wikipedia.org/wiki/The_Knowledge_and_Qualifications_Assessment_Agency)
- [Crowdfund Insider — TBC Bank Group acquires majority stake in BILLZ](https://www.crowdfundinsider.com/2025/06/243651-tbc-bank-group-acquires-majority-stake-in-billz-to-expand-sme-reach-in-uzbekistan/)
- [Celion — Choosing an ERP system in Uzbekistan](https://celion.io/en/blog/sap-moysklad-salesdoktor-and-odoo-choosing-an-erp-system-in-uzbekistan)
- [pDaftar — Qarz daftari ilovasi](https://pdaftar.uz/en)
- [Kursiv — More than pricing: Uzbekistan's ride-hailing market gets crowded](https://uz.kursiv.media/en/2026-08-03/more-than-pricing-uzbekistans-ride-hailing-market-gets-crowded/amp/)
- [Kun.uz — Food delivery market deemed monopolized by Yandex Eats and Express24](https://kun.uz/en/news/2024/10/26/uzbekistans-food-delivery-market-deemed-monopolized-by-yandex-eats-and-express24)
- [UzDaily — Yandex Go launches intercity delivery across Uzbekistan](https://www.uzdaily.uz/en/yandex-go-launches-intercity-delivery-across-uzbekistan/)
- [Gazeta.uz — Around 1.4 million citizens of Uzbekistan work abroad](https://www.gazeta.uz/en/2026/08/18/migration/)
- [Kun.uz — Remittances to Uzbekistan exceed $18.9 billion](https://kun.uz/en/news/2026/03/17/remittances-to-uzbekistan-exceed-189-billion-tripling-in-five-years)
- [Gazeta.uz — Without migrant remittances, poverty rate would reach 16.8% (World Bank)](https://www.gazeta.uz/en/2025/03/14/migrants/)
- [CABAR.asia — New mechanisms for regulating external labor migration in Uzbekistan](https://longreads.cabar.asia/labour_m_uz_en)
- [UzDaily — Migration Agency warns about employment scams abroad](https://www.uzdaily.uz/en/uzbekistan-migration-agency-warns-about-employment-scams-abroad/)
- [Balkan Insight — Uzbeks in the Balkans at risk of exploitation](https://balkaninsight.com/2025/04/24/labourers-and-couriers-uzbeks-in-the-balkans-at-risk-of-exploitation/bi/)
- [CABAR.asia — The Agricultural Sector of Uzbekistan](https://cabar.asia/en/the-agricultural-sector-of-uzbekistan-features-key-problems-the-need-for-reforms)
- [Legal500 — Uzbekistan market entry guide: key legal and business insights](https://www.legal500.com/developments/thought-leadership/uzbekistan-market-entry-guide-key-legal-and-business-insights/)
- [YEP.uz — Uzbekistan expands the role of private medicine](https://yep.uz/en/2026/05/uzbekistan-private-medicine-state-funded-2026/)
- [TechCrunch — BukuWarung, the bookkeeping app for Indonesia's micro-merchants](https://techcrunch.com/2020/07/02/meet-bukuwarung-the-bookkeeping-app-built-for-indonesias-60-million-micro-merchants)
- [Modme](https://modme.uz/en) · [EducationCRM.uz](https://educationcrm.uz/) · [EduTizim](https://edutizim.uz/en) · [Zukkoma](https://zukkoma.uz/) — learning-centre CRM incumbents
- [Med24.uz](https://play.google.com/store/apps/details?id=uz.atlasmedia.med24) · [Kliniki.uz](https://kliniki.uz/en) · [Ustabor.uz](https://app.dealroom.co/companies/ustabor_uz) — occupied consumer categories
