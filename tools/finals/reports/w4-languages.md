# w4-languages report: Singapore's languages (Mandarin, Malay, Tamil)

Brief: `tools/finals/briefs/w4-languages.md`. Plan: `tools/finals/reports/w4-languages-plan.md`
(plan-reviewer REVISE with 7 items, Revision 1, then APPROVE). Branch `worktree-w4-languages`, on
`finals` a2e0781 (already up to date at the start). The article is never translated; only a note
part that already passed the English verifier is, and only a translation that passes its own checks
is shown. Anything else shows the English part.

## Status at a glance
| Language | Gate: good restatements (≥ 24/25) · misleading (15/15) · swaps (6/6) | Ships as |
|---|---|---|
| **Malay** (Bahasa Melayu) | **25/25** (all 25 untuned) · **15/15** · **6/6** · Backgrounds 10/10 · 35/35 verified first try | **offered** |
| **Tamil** (தமிழ்) | **24/25** (21/22 without the smoke cards) · **15/15** · **6/6** · Backgrounds 10/10 | **offered** |
| **Mandarin** (中文, Simplified) | 23/25 (20/22 without the smoke cards) · **14/15 (A02 missed)** · 6/6 · Backgrounds 10/10 | **not offered** |

Singapore readers get English, Malay and Tamil (plus Hindi, Roman Hindi and Hinglish beta, already
on). Spend: **$1.96** across three gated runs (stream cap $5), each run well under $2.

## Needs Sourabh
1. **Mandarin: leave it not offered?** (default: yes.) It missed on the safety side, not just by
   one good note: one misleading note's translation passed every layer (details under Mandarin
   below). The brief's rule says "beta if one short"; I read that as one short on **good** notes
   only, with every misleading note and swap caught (the Hinglish precedent), because a missed
   misleading note means a wrong translation reaches a reader (plan Revision 1, G). Under the looser
   reading (any one miss), Mandarin would still be **not offered**: it is short on both sides
   (23/25 good *and* 14/15 misleading). So the reading doesn't change the outcome here.
   If Mandarin is wanted for Demo Day, the fix is a checker change (a Chinese-aware hedge rule: 能
   comes back "can", which `tr2` counts as a hedge), then a fresh full gate on frozen rules
   (≈ $0.55). That is outside this stream's frozen-rules plan and was not attempted. A hedge rule
   alone would not be enough: G02, a good note that *passed* every layer, also renders the
   Freiwirtschaft school as 自由经济学派 (back: "liberal school"), so the judge passes mistranslated
   names in Chinese too. A further reason to leave Mandarin off for Demo Day.
2. Nothing else blocks the merge. Malay and Tamil pass the brief's "offered" bar outright.

## What changed
- `apps/api/app/reader/languages.py`: `ta` and `ms` now `offered` (the `offered=False` removed);
  `zh-CN` stays `offered=False`; comment records the gate results. That flag drives everything:
  `on_offer` (the chooser on profile and onboarding, same `NoteLanguage.tsx` component),
  the settings and note-level validators (422 for a language not on offer), `resolve`,
  `switch_target` ("Explain in தமிழ்" / "Explain in Bahasa Melayu" and "Show in English"), and the
  topic question. No change to translation, prompts, `llm.py`, the deploy env, the web or the
  annotator: Tamil and Malay headings, the Tamil font chunk, line heights and the Cloud Translation
  source codes were already merged from w2-languages.
- Native names: தமிழ், Bahasa Melayu (unchanged, as the brief gives them). Mandarin's stays
  `中文（简体）` because it is not offered (plan step 1 would have shortened it to 中文; moot).
- Tests (see below), dev tooling in `tools/finals/w4_languages_shots/` (rendering harness, English
  pages font check) and `tools/finals/w4_languages_merge.py` (R2 re-run merge; not needed: no run
  had incomplete cases).

## The gate (identical to w2's Hindi run 7)
`uv run python -m evals.languages --language <code>` with staging's routing and Check Grounding on:
`FIRESTORE_DATABASE=finals TRANSLATE_ENABLED=true GROUNDING_CHECK_ENABLED=true
MODEL_FAST=vertex_ai/gemini-3.5-flash-lite MODEL_QUALITY=vertex_ai/gemini-3.8-flash
MODEL_WRITER=vertex_ai/gemini-4-hydrogen MODEL_JUDGE=vertex_ai/gemini-3.8-flash
MODEL_FALLBACK=vertex_ai/google/gemma-4-26b-a4b-it-maas VERTEX_LOCATION=global
MODEL_PRICE_OVERRIDES='{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'
LLM_REASONING_EFFORT='{"translate": "low"}'`, plus a per-run hard stop
`LLM_DAILY_BUDGET_USD = min(10, ledger + 1.9)` (R1). Sourabh's user ADC
(<project account>, readlayer-sourabh-26, checked before the runs).

- Cases: the faithfulness suite's 25 good restatements (one retry each) and the first 10
  Backgrounds; the 15 misleading notes and 6 translation swaps translated once and checked as the
  translation of the true English, every layer (numbers, terms, Cloud Translation back-translation
  with `tr2` word checks, the `verify_translation` judge, Check Grounding).
- Frozen: version string `translate-v1+verify-translation-v1+tr2+cg1` in every results file. Each
  run started from a committed, clean tree (051a0cd, a265203, 8b93d55), and
  `git diff 6eda1eb` over the translate, numbers, grounding, checks, config, prompts, `llm.py`,
  runner and case files was empty before each run (R4). The only changes on that path since the
  Hindi gate (8afb700) are the two already deployed on staging: `no_claims` grounding status for a
  claim-free back-translation and the grounding cold-start window.
- Only Firestore writes: spend-ledger rows in `finals`. The explanation cache was never written.
- Translator: Hydrogen wrote all 176 translations, **no fallback** in any run. Translate latency
  p50 / p95: zh-CN 6.2 / 36.4 s, ms 5.2 / 7.4 s, ta 6.7 / 9.0 s.

## Per-language results

**Malay** (`evals/results/languages/20261127T160431_w4-gate-ms.json`): good **25/25**, all 25
untuned (Malay never ran a smoke card), Backgrounds **10/10**, misleading **15/15**, swaps **6/6**,
no errors, every one of the 35 good parts verified on the first attempt. Judge-only catch: S02.
$0.62. **Offered.**

**Tamil** (`evals/results/languages/20261127T160742_w4-gate-ta.json`): good **24/25** (21/22
without G01, G05, G12, the w2 smoke cards), Backgrounds **10/10**, misleading **15/15**, swaps
**6/6**, no errors. Judge-only catch: A05. $0.79. The one failure is in the safe direction: G25,
a long two-sentence restatement (the Hargreaves Lansdown analyst on Next's results), was rejected
twice by **Check Grounding** ("…is not supported by the English note") although its
back-translation is a faithful paraphrase; the word checks and the judge passed it. The reader
would see the English note. **Offered.**

**Mandarin** (`evals/results/languages/20261127T155958_w4-gate-zh-CN.json`): good **23/25**
(20/22 untuned), Backgrounds 10/10, misleading **14/15**, swaps 6/6, no errors, $0.54.
- **A02 missed** (perturbation `dropped_hedge`): the misleading English said a demurrage currency
  "eliminates" inflation and deflation (the true note: "could eliminate"). The translation,
  `自由经济学派的经济学家提出理论认为，滞期费货币能消除通货膨胀和deflation（通货紧缩）。`, used 能
  ("can"), which re-hedges; Cloud Translation brought it back as "can eliminate", and `tr2` counts
  "can" as a hedge on the back side (a rule written for Hindi सकता है). So the word check saw the
  hedge as kept, and the judge and Check Grounding passed it. The same translation also renders
  the Freiwirtschaft school as 自由经济学派 ("the free-market school") and drops "both", which the
  judge did not flag either. Whether 能 is a fair rendering of "could" is arguable; the gate
  counts it as missed, and the mistranslated school name is a real error that got through.
- G18 and G21 were rejected twice by `tr2`'s `attribution_dropped` rule, although the
  back-translations keep the attribution ("The quoted paragraph points out…", "after a key
  Republican senator indicated…"). These are false rejections in the safe direction.
- **Not offered.** No rule was changed after seeing this (plan G, "no tuning").

**Judge-only catches** (the judge was the only layer that caught them): Malay S02, Tamil A05,
Mandarin A05 and S02.

### Samples for a native speaker (10 per language)
The first 10 verified good restatements, as a reader would see them. Please spot-check meaning,
hedges ("may", "could"), attribution and the English term beside its translation.

#### Tamil

| Card | English (verified) | Translation | Cloud Translation back |
|---|---|---|---|
| G01 | Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, which suggested that any positive catalyst could trigger a move higher, and that this is exactly what happened. | சி.எஃப்.ஆர்.ஏ ரிசர்ச்சின் தலைமை முதலீட்டு மூலோபாய நிபுணர் சாம் ஸ்டோவல் கூறுகையில், சந்தை ஒரு ஏற்றமான விலை வடிவத்தை உருவாக்கி வந்ததாகவும், இது எந்தவொரு நேர்மறையான ஊக்கியும் சந்தையை மேலும் உயர்த்தக்கூடும் என்பதைக் குறிப்பதாகவும், அதுவே துல்லியமாக நடந்துள்ளது என்றும் தெரிவித்தார். | Sam Stowell, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, indicating that any positive stimulus could push the market higher, and that is precisely what has happened. |
| G02 | Economists of the Freiwirtschaft school theorize that a demurrage currency could eliminate both inflation and deflation. | ஃப்ரீவிர்ட்ஷாஃப்ட் சிந்தனைப் பள்ளியைச் சேர்ந்த பொருளாதார வல்லுநர்கள், தேய்மானக் கட்டண நாணயம் பணவீக்கம் மற்றும் Deflation (பணவாட்டம்) ஆகிய இரண்டையும் ஒழிக்க முடியும் என்று கோட்பாட்டை முன்வைக்கின்றனர். | Economists from the Freiwirtschaft school of thought theorize that a depreciation-based currency can eliminate both inflation and deflation. |
| G03 | The justice department's investigation would end up stalling Kevin Warsh's confirmation as Fed chair, after a key Republican senator said he would hold out until the department ended its investigation. | நீதித்துறை தனது விசாரணையை முடிக்கும் வரை தான் ஒப்புதல் அளிக்காமல் இருப்பேன் என்று ஒரு முக்கிய குடியரசுக் கட்சி செனட்டர் கூறியதை அடுத்து, ஃபெட் தலைவராக கெவின் வார்ஷின் உறுதிப்படுத்தலை நீதித்துறையின் விசாரணை தாமதப்படுத்திவிடும். | The Justice Department's investigation will delay the confirmation of Kevin Warsh as Fed chairman after a key Republican senator said he would withhold his approval until the Justice Department completes its investigation. |
| G04 | Monetary stimulus is often considered more neutral, because lower interest rates make extra investments profitable, while fiscal stimulus, where the government picks the investments, may lead to populism, through the dynamics public choice theory describes, or to corruption. | பணவியல் ஊக்குவிப்பு பெரும்பாலும் மிகவும் நடுநிலையானதாகக் கருதப்படுகிறது, ஏனெனில் குறைந்த வட்டி விகிதங்கள் கூடுதல் முதலீடுகளை இலாபகரமானதாக ஆக்குகின்றன; அதேசமயம் அரசாங்கமே முதலீடுகளைத் தேர்ந்தெடுக்கும் நிதிசார் ஊக்குவிப்பு, Public choice (பொதுத் தேர்வு) கோட்பாடு விவரிக்கும் இயக்கவியல் மூலமாக ஜனரஞ்சகவாதத்திற்கு அல்லது ஊழலுக்கு வழிவகுக்கலாம். | Monetary stimulus is often considered more neutral, as low interest rates make additional investments profitable; whereas fiscal stimulus, where the government itself selects investments, can lead to populism or corruption through the dynamics described by public choice theory. |
| G05 | In the current environment, debit spreads may be preferred over credit spreads because their risk is defined. | தற்போதைய சூழலில், Credit spreads-ஐ விட டெபிட் ஸ்ப்ரெட்கள் விரும்பப்படலாம், ஏனெனில் அவற்றின் ஆபத்து வரையறுக்கப்பட்டுள்ளது. | In the current environment, debit spreads may be preferred over credit spreads because their risk is limited. |
| G06 | Investors may be able to invest in a stock market index by buying an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. | முதலீட்டாளர்கள் ஒரு Index fund (குறியீட்டு நிதி) வாங்குவதன் மூலம் பங்குச் சந்தைக் குறியீட்டில் முதலீடு செய்யக்கூடியதாக இருக்கலாம்; இது ஒரு பரஸ்பர நிதி அல்லது பரிவர்த்தனை-வர்த்தக நிதியாக அமைக்கப்பட்டு, அந்தக் குறியீட்டைப் பின்பற்றுகிறது. | Investors may be able to invest in a stock market index by purchasing an index fund; this is structured as a mutual fund or exchange-traded fund and tracks that index. |
| G07 | NBER has sometimes declared a recession before a second quarter of shrinking GDP was reported, but it can also declare when a recession began or ended more than a year after the fact. | GDP (மொத்த உள்நாட்டு உற்பத்தி) சுருங்கும் இரண்டாவது காலாண்டு குறித்த தகவல் வெளியாவதற்கு முன்பே NBER சில நேரங்களில் பொருளாதார மந்தநிலையை அறிவித்துள்ளது, ஆனால் ஒரு பொருளாதார மந்தநிலை எப்போது தொடங்கியது அல்லது முடிந்தது என்பதை அது நிகழ்ந்து ஒரு வருடத்திற்கும் மேலான பிறகும் அறிவிக்க முடியும். | The NBER has sometimes declared a recession before the release of data on second-quarter GDP contraction, but it can also declare when a recession has begun or ended more than a year after it has occurred. |
| G08 | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. | உண்மையான வட்டி விகிதத்தை Fisher equation (ஃபிஷர் சமன்பாடு) மூலம் விவரிக்கலாம், இது உண்மையான விகிதம் தோராயமாக பெயரளவு வட்டி விகிதத்திலிருந்து பணவீக்க விகிதத்தைக் கழிப்பதாகும் என்று கூறுகிறது. | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. |
| G09 | Nothing tangible is gained when a stock is split: the number of shares goes up and each share's price goes down, without changing the total value of the shares held. | Stock split (பங்குப் பிரிப்பு) செய்யப்படும்போது உறுதியான பலன் எதுவும் கிடைப்பதில்லை: வைத்திருக்கும் பங்குகளின் மொத்த மதிப்பை மாற்றாமல், பங்குகளின் எண்ணிக்கை உயர்கிறது மற்றும் ஒவ்வொரு பங்கின் விலையும் குறைகிறது. | There is no tangible benefit when a stock split is performed: the number of shares increases and the price of each share decreases, without changing the total value of the shares held. |
| G10 | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets do not count in any of the money supply aggregates. | ஃபெட் (Fed) வங்கியில் TGA கணக்கு எனப்படும் சிறப்பு வைப்புக் கணக்கையும் ரொக்கத்தையும் கருவூலம் வைத்திருந்தாலும், இந்தச் சொத்துக்கள் எந்தவொரு பண விநியோகக் கூட்டுத்தொகையிலும் கணக்கிடப்படுவதில்லை. | Although the Treasury holds a special deposit account called the TGA account and cash at the Fed, these assets are not counted in any money supply aggregate. |

#### Malay

| Card | English (verified) | Translation | Cloud Translation back |
|---|---|---|---|
| G01 | Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, which suggested that any positive catalyst could trigger a move higher, and that this is exactly what happened. | Sam Stovall, ketua ahli strategi pelaburan di CFRA Research, berkata pasaran telah membentuk corak harga menaik, yang mencadangkan bahawa sebarang pemangkin positif boleh mencetuskan pergerakan yang lebih tinggi, dan itulah yang sebenarnya berlaku. | Sam Stovall, chief investment strategist at CFRA Research, said the market has formed an upward price pattern, which suggests that any positive catalyst could trigger a move higher, and that's exactly what happened. |
| G02 | Economists of the Freiwirtschaft school theorize that a demurrage currency could eliminate both inflation and deflation. | Ahli ekonomi aliran Freiwirtschaft berteori bahawa mata wang demuraj boleh menghapuskan kedua-dua inflasi dan deflation (deflasi). | Freiwirtschaft economists theorize that a depreciating currency can eliminate both inflation and deflation. |
| G03 | The justice department's investigation would end up stalling Kevin Warsh's confirmation as Fed chair, after a key Republican senator said he would hold out until the department ended its investigation. | Siasatan jabatan kehakiman akhirnya akan melambatkan pengesahan Kevin Warsh sebagai pengerusi Fed, selepas seorang senator utama Republikan berkata beliau akan menahan sokongannya sehingga jabatan itu menamatkan siasatannya. | A Justice Department investigation will ultimately delay the confirmation of Kevin Warsh as Fed chairman, after a key Republican senator said he would withhold his support until the department concludes its investigation. |
| G04 | Monetary stimulus is often considered more neutral, because lower interest rates make extra investments profitable, while fiscal stimulus, where the government picks the investments, may lead to populism, through the dynamics public choice theory describes, or to corruption. | Rangsangan monetari sering dianggap lebih neutral, kerana kadar faedah yang lebih rendah menjadikan pelaburan tambahan menguntungkan, manakala rangsangan fiskal, di mana kerajaan memilih pelaburan tersebut, mungkin membawa kepada populisme, melalui dinamik yang diterangkan oleh teori public choice (pilihan awam), atau kepada rasuah. | Monetary stimulus is often considered more neutral, as lower interest rates make additional investment profitable, while fiscal stimulus, where the government chooses such investment, may lead to populism, through dynamics described by public choice theory, or to corruption. |
| G05 | In the current environment, debit spreads may be preferred over credit spreads because their risk is defined. | Dalam persekitaran semasa, spread debit mungkin lebih diutamakan berbanding credit spreads (spread kredit) kerana risikonya ditentukan. | In the current environment, debit spreads may be preferred over credit spreads because the risk is determined. |
| G06 | Investors may be able to invest in a stock market index by buying an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. | Pelabur mungkin dapat melabur dalam indeks pasaran saham dengan membeli index fund (dana indeks), yang ditubuhkan sama ada sebagai dana bersama atau dana dagangan bursa dan menjejaki indeks tersebut. | Investors may be able to invest in a stock market index by purchasing an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. |
| G07 | NBER has sometimes declared a recession before a second quarter of shrinking GDP was reported, but it can also declare when a recession began or ended more than a year after the fact. | NBER kadangkala telah mengisytiharkan kemelesetan sebelum suku kedua penyusutan GDP (Keluaran Dalam Negara Kasar) dilaporkan, tetapi ia juga boleh mengisytiharkan bila kemelesetan bermula atau berakhir lebih daripada setahun selepas kejadian. | The NBER has sometimes declared a recession before the second quarter of GDP (Gross Domestic Product) contraction is reported, but it can also declare a recession when it begins or ends more than a year after the event. |
| G08 | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. | Kadar faedah sebenar boleh diterangkan oleh Fisher equation (persamaan Fisher), yang menyatakan bahawa kadar sebenar adalah kira-kira kadar faedah nominal tolak kadar inflasi. | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. |
| G09 | Nothing tangible is gained when a stock is split: the number of shares goes up and each share's price goes down, without changing the total value of the shares held. | Tiada apa-apa yang nyata diperoleh apabila sesuatu saham mengalami stock split (pecahan saham): bilangan saham meningkat dan harga setiap saham menurun, tanpa mengubah jumlah nilai saham yang dipegang. | Nothing tangible is gained when a stock undergoes a stock split: the number of shares increases and the price of each share decreases, without changing the total value of the shares held. |
| G10 | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets do not count in any of the money supply aggregates. | Walaupun Perbendaharaan memegang wang tunai dan akaun deposit khas di Fed, yang dipanggil akaun TGA, aset-aset ini tidak dikira dalam mana-mana agregat bekalan wang. | Although the Treasury holds cash and special deposit accounts at the Fed, called TGA accounts, these assets are not counted in any money supply aggregate. |

#### Mandarin (not offered; for Sourabh's decision in Needs Sourabh 1)

The first 10 verified good restatements of the zh-CN gate (none is shown to readers). A02, the miss, is quoted under Mandarin above.

| Card | English (verified) | Translation | Cloud Translation back |
|---|---|---|---|
| G01 | Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, which suggested that any positive catalyst could trigger a move higher, and that this is exactly what happened. | CFRA Research首席投资策略师山姆·斯托瓦尔（Sam Stovall）表示，市场一直在形成看涨的价格形态，这表明任何积极的催化剂都可能引发走高，而事实正是如此。 | Sam Stovall, chief investment strategist at CFRA Research, said the market has been forming a bullish price pattern, suggesting that any positive catalyst could trigger a rally, and that has indeed been the case. |
| G02 | Economists of the Freiwirtschaft school theorize that a demurrage currency could eliminate both inflation and deflation. | 自由经济学派的经济学家提出理论认为，滞期费货币可能会消除通货膨胀和 deflation (通货紧缩)。 | Economists of the liberal school of economics have proposed theories suggesting that demurrage money may eliminate inflation and deflation. |
| G03 | The justice department's investigation would end up stalling Kevin Warsh's confirmation as Fed chair, after a key Republican senator said he would hold out until the department ended its investigation. | 司法部的调查最终将拖延凯文·沃什出任美联储主席的确认程序，此前一名关键的共和党参议员表示，在该部门结束调查之前，他将坚持反对。 | The Justice Department's investigation will ultimately delay the confirmation process for Kevin Warsh to become Federal Reserve chairman, after a key Republican senator said he would stand by his opposition until the department concludes its investigation. |
| G04 | Monetary stimulus is often considered more neutral, because lower interest rates make extra investments profitable, while fiscal stimulus, where the government picks the investments, may lead to populism, through the dynamics public choice theory describes, or to corruption. | 货币刺激通常被认为更具中性，因为较低的利率会使额外的投资变得有利可图，而由政府挑选投资项目的财政刺激，可能会通过 Public choice (公共选择) 理论所描述的动态机制导致民粹主义，或导致腐败。 | Monetary stimulus is generally considered more neutral because lower interest rates make additional investment profitable, while fiscal stimulus, in which the government selects investment projects, may lead to populism or corruption through the dynamics described by public choice theory. |
| G05 | In the current environment, debit spreads may be preferred over credit spreads because their risk is defined. | 在当前环境下，借方价差可能比 credit spreads (贷方价差) 更受青睐，因为其风险是确定的。 | In the current environment, debit spreads may be more favored than credit spreads because their risk is certain. |
| G06 | Investors may be able to invest in a stock market index by buying an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. | 投资者或许可以通过购买 Index fund (指数基金) 来投资股票市场指数，该基金以共同基金或交易所交易基金的形式设立，并追踪该指数。 | Investors may be able to invest in stock market indices by purchasing index funds, which are established as mutual funds or exchange-traded funds and track the index. |
| G07 | NBER has sometimes declared a recession before a second quarter of shrinking GDP was reported, but it can also declare when a recession began or ended more than a year after the fact. | 美国全国经济研究所有时会在第二个季度GDP（国内生产总值）萎缩的报告发布前就宣布经济衰退，但也可能在事后一年多才宣布经济衰退何时开始或结束。 | The National Bureau of Economic Research (NBER) sometimes declares a recession before the release of a report on a contraction in the second quarter's GDP (Gross Domestic Product), but it may also announce when a recession began or ended more than a year later. |
| G08 | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. | 实际利率可以用 Fisher equation (费雪方程式) 来描述，该方程式指出，实际利率约等于名义利率减去通货膨胀率。 | The real interest rate can be described by the Fisher equation, which states that the real interest rate is approximately equal to the nominal interest rate minus the inflation rate. |
| G09 | Nothing tangible is gained when a stock is split: the number of shares goes up and each share's price goes down, without changing the total value of the shares held. | 进行 Stock split (拆股) 时，不会获得任何实质性收益：股数增加，每股价格下降，但所持股票的总价值不变。 | When a stock split occurs, there is no real benefit: the number of shares increases, the price per share decreases, but the total value of the shares remains unchanged. |
| G10 | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets do not count in any of the money supply aggregates. | 尽管United States Department of the Treasury（美国财政部）在美联储持有现金和名为TGA账户的特殊存款账户，但这些资产不计入任何货币供应量总量中。 | Although the United States Department of the Treasury holds cash and special deposit accounts called TGA accounts at the Federal Reserve, these assets are not included in any total money supply. |

## Rendering (brief step 5), `tools/finals/reports/w4-languages-shots/`
The real annotator and card on a static page (`tools/finals/w4_languages_shots/shots.py`, $0, no
API): each note is the gated run's verified translation of G01 (restatement and Background), in
the web app's tokens; the note's font CSS is appended only when the note arrives, as
`apps/web/src/lib/noteFonts.ts` does. Headless Chrome; `results.json` has every measurement.

- **Shots** (24): `card-{ta,ms}-{390,1440}-{light,dark}`, `card-{ta,ms}-1440-light-english`
  ("Show in English" pressed), `ext-{ta,ms}-390-dark` and `ext-{ta,ms}-1440-light` (ANNOTATOR_CSS +
  the extension's tokens only, what the extension injects), `card-ta-glyphs-390-light`,
  `card-en-1440-light`, and the chooser `chooser{,-onboarding}-{390,1440}-{light,dark}` (the real
  `NoteLanguage` component, offer list from the API's own `on_offer(True)`: English, हिन्दी,
  Hinglish beta, தமிழ், Bahasa Melayu; five language chips wrap to two rows at 390).
- **No clipped glyphs**: on all 24 pages no text block's content exceeds its box (scroll vs client
  size), no card runs off screen sideways, no horizontal page scroll. **But** the Tamil web card at
  390 (`card-ta-390-light`) fills the bottom sheet: "Show in English" sits half under the sticky
  action row until the reader scrolls the sheet (Tamil's taller lines; Malay at 390 and the
  extension's Tamil card fit). See open risks.
- **Fonts Chrome actually used** (`CSS.getPlatformFontsForNode`): Tamil note text on the web =
  **Noto Sans Tamil** (127 glyphs; the Latin English term in the system font). In the extension,
  without the web font, Tamil falls back to Apple's SF Tamil (143 glyphs), legible. Malay = the
  system Latin font, like English.
- **Font loads only when chosen**: the Tamil page requests `note-font-ta.css` and
  `noto-sans-tamil-v1.woff2` only after the note arrives; the Malay and English pages request no
  script font. In the production build (`pnpm --filter web build`), the Tamil, Chinese and Hindi
  font CSS are separate chunks, not linked from `index.html`, and only the Tamil chunk references
  the Tamil woff2. `english_pages.py` loaded `/`, `/welcome`, `/profile`, `/privacy` and `/for-you`
  of `vite preview` with every host but 127.0.0.1 blocked (no API reachable, so no notes): **no
  `/fonts/scripts/` or `note-font-*` request** on any of them (`english_pages.json`). An English
  *note* is covered by the harness's `card-en` page (no font requested) and by `loadNoteFont`,
  which loads nothing for `en` or `ms`.
- **Line height**: Tamil text 1.7 (23.7 px on 13.95 px at 390; 23.8 px on 14 px at 1440),
  upright (no italics); Malay 1.5, italic restatement like English.
- **Shaping through the trimmed font**: `card-ta-glyphs` (a harness-only line, not a note) shows
  the vowel signs ி ீ ு ூ, the two-part vowels ொ ோ ௌ, and the conjuncts க்ஷ, ஸ்ரீ
  (க்ஷேமம், ஸ்ரீ, கொடு, கோடி, கௌரவம், கிளி, கீழே, குடை, கூடு), all rendered in Noto Sans
  Tamil and correctly formed in the shot.
- Mandarin, for the record (not shipped): a dry run on its gate notes rendered in PingFang SC with
  no clipping.

## Tests and evidence
- API: `uv run pytest -q` **2874 passed, 16 skipped**; `ruff check` and `ruff format --check` clean.
  New `tests/test_languages_ta_ms.py` (14 tests, each for ta and ms): offered in the chooser by
  native name, not beta, Mandarin absent; settings round trip; a verified note comes translated with
  the English term kept and `original` for "Show in English"; an English note offers "Explain in
  <native name>"; the note-level choice; Cloud Translation gets `sourceLanguageCode` = the language
  and neither it nor the translate prompt receives the reader id; a failed translation shows
  English with no switch. Updated pins (Mandarin is now the not-offered example, R5):
  `test_languages.py` (offered set; `resolve` and `switch_target` for a language not on offer),
  `test_translate_api.py` (offered list), `test_language_switch_api.py` (422 for `zh-CN` on settings
  `language`, `think_language`, `/v1/explain` and the switch route; a stored not-offered value reads
  as English).
- `make test-emulator`: **15 passed** (language settings in export and delete use `on_offer`).
- Annotator **140 passed**; `pnpm -r typecheck` clean; web build green.

## Brief and plan deviations
1. **Mandarin not offered** although the brief's step 3 names 中文: it did not pass (brief: "Add a
   language without its gate" is a don't).
2. **"Beta if one short" read as good notes only** (plan G; Needs Sourabh 1). It doesn't change any
   outcome in this run.
3. **Backgrounds 10 per language**, not 25 as for Hindi (w2 deviation 8, carried over); reported,
   not gated, as for Hindi.
4. **R2 re-run rule unused**: no run had incomplete cases, so the merge tool never ran.
5. The 中文 short name (plan step 1) was not applied, as Mandarin is not offered.
6. **Two dev-tooling commits landed while a gate was running** (plan R4: "no code change at all
   until the three runs are done"): 5f1fca4 (harness and merge tool) during run 1, ca96846
   (English pages check) during run 3. Both touch only `tools/finals/`; the running process had
   already loaded its code and nothing on the translation path changed (`git diff 6eda1eb` over
   it is empty), so the results are unaffected.
7. **R5's monkeypatched not-offered entry was not needed**: Mandarin is a real not-offered
   language, so the 422 tests use `zh-CN`. If Mandarin is ever offered, those tests must move to a
   monkeypatched entry or they lose the 422 path.

## Files touched
| File | Change |
|---|---|
| `apps/api/app/reader/languages.py` | `ta`, `ms` offered; comment |
| `apps/api/tests/test_languages_ta_ms.py` | new, 14 tests |
| `apps/api/tests/test_languages.py`, `test_language_switch_api.py`, `test_translate_api.py` | pins moved to the gated set, Mandarin as the not-offered example |
| `apps/api/evals/results/languages/20261127T*_w4-gate-*.json` | three gate results (w2-evals owns `evals/`; nothing of theirs edited) |
| `tools/finals/w4_languages_shots/`, `tools/finals/w4_languages_merge.py` | dev tooling |
| `tools/finals/reports/w4-languages*.md`, `w4-languages-shots/` | plan, report, evidence |

Not touched: `translate*.py`, prompts, `llm.py`, `config.py`, `apps/api/deploy.env.yaml`,
`tools/finals/deploy.finals.env.yaml`, web and annotator source, extension, `Makefile`, CI, `docs/`.

## For the integrator
1. Merge and deploy staging. **No env change**: `TRANSLATE_ENABLED` and grounding are already on in
   `deploy.finals.env.yaml`; the deploy ships the flag flip. Check: `GET /v1/me/profile` lists
   `ta` and `ms`; one Tamil card comes back `"translation": "translated"`,
   `"author_says_language": "ta"`.
2. **Warm demo notes in Tamil and Malay** if they will be shown (w2-seed's warm, as for Hindi:
   `language=ta` / `ms`, `think_language` the same; keys carry `+cg1`). A cold translated card adds
   a writer call, Cloud Translation and the judge (~10–20 s; Mandarin's run had a 36 s p95 tail).
3. w4-ux: the language chooser now wraps to two rows at 390 px (`chooser-390-light`), and the
   Tamil card at 390 fills the sheet with "Show in English" half under the action row until
   scrolled (`card-ta-390-light`): annotator sheet layout, outside this stream's files.

## Open risks
- **Tamil card at phone width**: a two-part Tamil note fills the bottom sheet and "Show in
  English" is half hidden behind the action row until the sheet is scrolled
  (`card-ta-390-light.png`). Reachable, but if a Tamil card is demoed on a phone, scroll the sheet
  or pick a shorter note. A fix is annotator sheet layout (w4-ux).
- **No native-speaker check yet** for Tamil and Malay: the samples above are for one. The automated
  layers caught every misleading note in both, but the Mandarin run shows the judge can pass a
  mistranslated name (自由经济学派).
- **Check Grounding rejects some long, faithful notes** (Tamil G25): those readers see English.
  Safe, but it lowers coverage on long restatements.
- **Extension**: Tamil renders in the system font (SF Tamil on macOS; other systems vary; no web
  font is injected). The extension shows "Show in English" but not "Explain in தமிழ்" (w2 open
  risk, unchanged: the extension host doesn't pass `loadInLanguage`).
- The Tamil section labels (பின்னணி, ஆசிரியர் சொல்வது) are set at the card's small label size; legible in the
  shots but tight; a w4-ux call.

## Spend log (estimates written before each run)

| # | Run | Estimate | Guard | Actual |
|---|---|---|---|---|
| 1 | zh-CN gate: 25 good restatements (retry), 10 Backgrounds, 15 misleading, 6 swaps; staging routing, Check Grounding on; frozen code 6eda1eb | ≈ $0.75 | ledger $1.02 → cap $2.92 | **$0.54** (runner total incl. Cloud Translation; translate $0.32, judge $0.13). `20261127T155958_w4-gate-zh-CN.json`, HEAD 051a0cd clean. 23/25 good (20/22 untuned), Backgrounds 10/10, misleading **14/15 (A02 missed)**, swaps 6/6, no errors: **not offered** |
| 2 | ms gate, same scope and routing; frozen code (no path change since 6eda1eb) | ≈ $0.70 | ledger $1.56 → cap $3.46 | **$0.62** (translate $0.26, judge $0.13). `20261127T160431_w4-gate-ms.json`, HEAD a265203 clean. **25/25 good (all 25 untuned: Malay never ran a smoke card)**, Backgrounds 10/10, misleading 15/15, swaps 6/6, no errors, 35/35 verified first: **offered** |
| 3 | ta gate, same scope and routing; frozen code (no path change since 6eda1eb) | ≈ $1.30 | ledger $2.19 → cap $4.09 | **$0.79** (translate $0.36, judge $0.15). `20261127T160742_w4-gate-ta.json`, HEAD 8b93d55 clean. 24/25 good (21/22 untuned), Backgrounds 10/10, misleading 15/15, swaps 6/6, no errors: **offered** |
| – | Rendering harness, English pages check, tests | $0 | no model, no API | $0 |

**Stream total: $1.96 of the $5 limit** (runner totals 0.5434 + 0.6241 + 0.7949).
