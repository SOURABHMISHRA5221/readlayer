# w2-languages report

Notes in the language the reader thinks in. Scope as changed by Sourabh on 26 Nov (brief's last
section, `tools/finals/persona_spec.md` "Language"): **Hindi in Devanagari, Hindi in Roman letters
and Hinglish first**; Tamil, Mandarin and Malay stay in the code, **not offered** (cut first, as the
plan's cut order says; they never ran a gate). The article is never translated: only a note part
that already passed the English verifier is, and a translation is shown only if it passes its own
checks; anything else shows the English part. Plan: `tools/finals/reports/w2-languages-plan.md`
(Revision 1, then Revision 2 and 2.1 for the scope change; plan-reviewer APPROVE on both).
Branch `worktree-w2-languages`, merged with `finals` 09e738a (brings in w3-persona's policy module and profile fields, w3-growth, w3-recheck and its follow-up, the $10/day staging budget, and w3-retention). With w3-retention: a Still fuzzy note goes through the same language step, "Explain in हिन्दी" on it sends `simpler: true` with `language` (annotator `loadSimpler(a, language)`, web loader and hook), and "Show in English" swaps it in place; tested in the annotator and the API.

## Status at a glance
| | Gate (24/25 good, every misleading caught) | Ships as |
|---|---|---|
| Hindi, Devanagari | **fresh gate on frozen tr2, Check Grounding on: 24/25 good (21/22 without the smoke cards), Backgrounds 24/25, misleading 15/15, swaps 6/6: passes** (earlier: tr1 21/25, swap missed; tr2 re-score 25/25) | **offered** (Sourabh's default: full if the fresh gate passes) |
| Hindi, Roman letters | romanization of the fresh gate's verified notes: **24/25 good, Backgrounds 24/25**, every verified note romanized cleanly (after the byte-limit fix) | **offered** with Hindi |
| Hinglish (the card says "Hinglish is in beta.") | tr2 held out, grounding off: 23/25 good (20/22 without the smoke cards), 15/15 misleading, 6/6 swaps (one short of 24; see the S05 caveat below) | **beta** (the brief allows beta; plan T1 said not offered: deviation 10) |
| Tamil, Mandarin, Malay | not run (cut by the scope change) | not offered |

## Needs Sourabh
**All answered (26 Nov, via the integrator): Sourabh approved the defaults and all twelve
deviations, including deviation 3 (the target language and script reach the translate prompt)
after the integrator's privacy check.** Kept below for the record.
1. **Hindi: offered fully, or as beta?** Default: offered fully if the fresh gate (frozen `tr2`,
   Check Grounding on) reaches 24/25 or better on good restatements with every misleading note and
   swap caught; beta (the card says so, like Hinglish) if it misses. **Result: 24/25, 15/15, 6/6,
   so offered fully.** Sourabh approved the defaults (via the integrator, 26 Nov).
2. **Hinglish as beta: OK?** It missed its held-out gate by one (23/25; deviation 10). Default:
   beta, with "Hinglish is in beta." on every Hinglish card. The other choice is not offered at all,
   which leaves Hindi readers with Devanagari and Roman Hindi only.
3. **The twelve brief deviations** below are for sign-off; none blocks the merge. The one with a
   visible effect: a Hindi reader's "This is wrong" evicts the shared English restatement for
   every reader (deviation 4).

## What changed

**Settings** (`app/reader/languages.py`, pure; fields on `UserProfile`, so export and delete cover
them; emulator-tested): `think_language` (what each English note offers to explain in),
`language` (the explanation language, overall preference), `script` (`native` | `roman`; only
Hindi has a choice), `topic_languages` (confirmed per-topic defaults, may hold `en`) and
`language_switches` (the counter). Codes and graph domains only. Only languages on offer (`hi`,
`hinglish`) are accepted anywhere (settings, the note-level choice, the switch routes: 422); an
unknown or no-longer-offered stored value reads as English, never an error; a stored `hi-Latn`
reads as `hinglish`; an unset `think_language` reads from `language`.

**Per note**, resolved on the server: the note-level choice (`language` on `POST /v1/explain`), then
the topic's confirmed default, then the preference, then English. Every verified note carries
`switch_to` / `switch_label`: "Show in English" when it shows a translation (an instant swap to
`original` on the card), "Explain in हिन्दी" (or "Hindi" in Roman, "Hinglish") when it is in
English and the reader thinks in another language. No switch after a failed or capped translation
(pressing it would only fail again). Each tap is reported (`POST /v1/me/language/switch`); the
third tap the same way in one topic asks once, on the card: "Explain finance notes in हिन्दी from
now on? Yes / No, ask each time" (`POST /v1/me/language/topic`). Consent first, events rate limit.

**Pipeline** (`app/explain/translate.py`, `translate_numbers.py`, wiring in `service.localise`):
1. `translate` (writer = Hydrogen on staging at low thinking, Flash Lite fallback, 30 s route
   timeout; prompt `translate-v1`): translate only; the English term stays beside its translation.
2. Checks (rules `tr2`, cheapest first): numbers (native digits, Indian grouping, lakh/crore/
   करोड़/万/亿, per-cent/pp/bps words, NFC) equal both ways; the English term kept; back-translation
   by **Cloud Translation v3** (not Gemini), then hedge, attribution and "only" kept and negation the
   same, compared by word stem (`tr2`); the `verify_translation` judge (gemini-3.8-flash on staging,
   no fallback); Check Grounding of the back-translation when `GROUNDING_CHECK_ENABLED`.
3. One retry with the reasons; then English. Rejected twice is cached with no text; transient
   failures are not cached; after Cloud Translation answers 401/403 no writer call for 5 minutes.
4. **Hindi in Roman letters** = Cloud Translation `romanizeText` on the verified Devanagari text
   (same cache entry as Devanagari readers use), never a new translation; checks: digit sequences
   identical, English terms kept, no Devanagari left; cached under its own key with the source
   text's hash. romanizeText refuses more than 1024 bytes (a 440-letter Hindi note is 1148), so
   long text goes in sentence pieces of at most 1000 bytes, romanized together and joined; any
   piece failing shows English. Measured: "vishleshakon ne kaha ki RBI repo rate (repo dar) mein 25 aadhar ank ki
   badhotari kar sakta hai."

**Cache**: same `explanations` collection, `part: "translation"`; key = English part key + the
English text's hash + language + translate version (+ `cg1` with grounding). The card id names up
to 6 entries (English, translations, romanizations), so "This is wrong" evicts them all.

**Client**: card `lang` per part, per-language headings, the switch line and the once-only
question (`packages/annotator/src/language.ts`, small `card.ts` hooks, annotator options
`loadInLanguage` / `onLanguageSwitch` / `onLanguageAnswer`). Web: language-keyed note loader,
`NoteLanguage.tsx` (loads and saves its own settings: "I think in", "Explain notes in", "Hindi
script"), one-line mounts on the profile and onboarding screen 2. Fonts: self-hosted trimmed Noto
Sans Devanagari (83 KB) and Tamil (26 KB), each script's CSS a chunk imported only when a note in
that script arrives; Roman Hindi and Hinglish need none.

## Per-language results

**Hindi (Devanagari)**
- Gated run on frozen `tr1` (d176036), `20261125T192001_w2-gate-hi.json`: good restatements
  **21/25**, Backgrounds 22/25, misleading **15/15**, swaps 5/6 (S05 "Only two of the five banks"
  → "2 of 5 banks" missed by the judge). Every good failure came from the back-translation word
  checks, never the judge: Hindi सकता है (may/might/could) comes back "can"; "said" comes back
  "saying", "predicted" comes back "anticipated"; one false trigger ("admitted to trading").
- `tr2`, written **after seeing those failures** (stems on both sides, "can" keeps a hedge on the
  back side only, a restricting "only" must survive), re-scored on the stored translations with 13
  judge calls where the judge had never run (`..._tr2.json`): good **25/25**, Backgrounds 24/25
  (G20, the "admitted" trigger, left as is), misleading 15/15, swaps 6/6. Because the rules were
  shaped by this data, this number is not the gate.
- Fresh gated run on frozen `tr2` (UTC 26 Nov), **with Check Grounding on, as staging now runs (340e176)**,
  `20261126T062614_w2-gate-hi-tr2-cg.json`, no rule or prompt change since 797e31c: good
  restatements **24/25** (21/22 without the three smoke cards), Backgrounds **24/25**, misleading
  **15/15**, swaps **6/6**, no errors, $0.81. **Gate passes.** The two failures are safe-direction
  rejections: G03 restatement, the same case as Hinglish ("would end up stalling" became "will
  stall", hedge dropped; the retry said "could", which the judge refused); G20 Background, the
  known "admitted to trading" attribution false trigger. Judge-only catches this run: A03, A05.
  **Fallbacks:** five restatement translations (G03 retry, G05, G07, G10, G11) waited for Hydrogen
  until the route gave up (about 93 s each, 113 s once) and were written by Flash Lite; four of them
  passed every check. Hydrogen-written restatements alone: 20/21. So the gate covers the pipeline
  as deployed, fallback included; the latency risk is under "Open risks".

**Hinglish**, gated on frozen `tr2` (797e31c), the held-out test of `tr2`,
`20261125T193256_w2-gate-hinglish.json`, Check Grounding off: good **23/25** (20/22 without the
three smoke cards), misleading **15/15**, swaps **6/6**. Caveat: S05 (the dropped "only") was caught
only by `tr2`'s "only/just/merely" rule, which was written after that exact case was missed in
Hindi, so that catch is not independent evidence; the judge missed the dropped "only" in both
languages. Both failures are rejections in the safe direction: G03 "would end
up stalling" became a plain "will stall" (hedge dropped) and, on retry, "could delay" (the judge
refused "could" for "would"); G17 dropped the conditional "would affect" both times. One short of
24/25: **ships as beta.**

**Hindi in Roman letters**, `--romanize` on the fresh gate's verified notes
(`20261126T062614_w2-gate-hi-tr2-cg_roman.json`): good restatements **24/25**, Backgrounds
**24/25**, i.e. every note verified in Devanagari romanized and passed the Roman checks (digits,
terms, no Devanagari left); misleading notes never reach romanization. The first pass scored 23/25:
G25's restatement (440 letters, 1148 bytes) got HTTP 400 "Text is too long" (limit 1024 bytes).
Fixed by sending long text in sentence pieces (tests added), then re-run: no failures, $0.20.
The re-run wrote the same `_roman.json` name, so the first-pass file was replaced; the first pass
is recorded here and in spend row 7 only. Two edge cases of the pieces, neither seen in a note:
line breaks after a sentence end become one space, and a run of over 1000 bytes with no space is
cut hard and gains a space in the Roman text.

**Judge-only catches** (the reason the judge was added, brief deviation 1): Hindi A05, A12, A15,
S01, S02, S03, S06; Hinglish A03, A15, S01, S02, S03, S06. **Judge limits:** it missed the dropped
"only" (S05) in Hindi and Hinglish; only the word rule catches it.

### Samples for a native speaker (10 per language; Sourabh covers Hindi)
#### Hindi (Devanagari)

| Card | English (verified) | Translation | Cloud Translation back |
|---|---|---|---|
| G01 | Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, which suggested that any positive catalyst could trigger a move higher, and that this is exactly what happened. | सीएफआरए रिसर्च के मुख्य निवेश रणनीतिकार सैम स्टोवल ने कहा कि बाजार तेजी का मूल्य पैटर्न बना रहा था, जिससे यह संकेत मिलता था कि कोई भी सकारात्मक उत्प्रेरक बाजार को ऊपर की ओर ले जा सकता है, और ठीक यही हुआ। | Sam Stovall, chief investment strategist at CFRA Research, said the market was forming a bullish price pattern, which suggested any positive catalyst could propel the market higher, and that's exactly what happened. |
| G02 | Economists of the Freiwirtschaft school theorize that a demurrage currency could eliminate both inflation and deflation. | फ्राईविर्टशाफ्ट विचारधारा के अर्थशास्त्रियों का सिद्धांत है कि डेमरेज मुद्रा मुद्रास्फीति और Deflation (अपस्फीति) दोनों को समाप्त कर सकती है। | Economists of the Freiwirtschaft school theorize that demurrage can eliminate both inflation and deflation. |
| G03 | The justice department's investigation would end up stalling Kevin Warsh's confirmation as Fed chair, after a key Republican senator said he would hold out until the department ended its investigation. | एक प्रमुख रिपब्लिकन सीनेटर के यह कहने के बाद कि जब तक विभाग अपनी जांच समाप्त नहीं कर देता, वह अड़े रहेंगे, न्याय विभाग की जांच से फेड अध्यक्ष के रूप में केविन वार्श की पुष्टि अंततः अटक जाएगी। | The Justice Department's investigation will ultimately scuttle Kevin Warsh's confirmation as Fed chairman, after a key Republican senator said he would stand down until the department concludes its probe. |
| G04 | Monetary stimulus is often considered more neutral, because lower interest rates make extra investments profitable, while fiscal stimulus, where the government picks the investments, may lead to populism, through the dynamics public choice theory describes, or to corruption. | मौद्रिक प्रोत्साहन को अक्सर अधिक तटस्थ माना जाता है, क्योंकि कम ब्याज दरें अतिरिक्त निवेश को लाभदायक बनाती हैं, जबकि राजकोषीय प्रोत्साहन, जिसमें सरकार निवेश चुनती है, Public choice (सार्वजनिक चयन) सिद्धांत द्वारा वर्णित गतिशीलता के माध्यम से लोकलुभावनवाद या भ्रष्टाचार की ओर ले जा सकता है। | Monetary stimulus is often considered more neutral, as lower interest rates make additional investment profitable, while fiscal stimulus, in which the government chooses investments, can lead to populism or corruption through the dynamics described by public choice theory. |
| G05 | In the current environment, debit spreads may be preferred over credit spreads because their risk is defined. | मौजूदा माहौल में, Credit spreads (क्रेडिट स्प्रेड्स) की तुलना में डेबिट स्प्रेड्स को प्राथमिकता दी जा सकती है क्योंकि उनका जोखिम निश्चित होता है। | In the current environment, debit spreads may be preferred over credit spreads as their risk is fixed. |
| G06 | Investors may be able to invest in a stock market index by buying an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. | निवेशक Index fund (इंडेक्स फंड) खरीदकर शेयर बाजार के सूचकांक में निवेश करने में सक्षम हो सकते हैं, जिसे या तो म्यूचुअल फंड या एक्सचेंज-ट्रेडेड फंड के रूप में स्थापित किया जाता है और जो सूचकांक को ट्रैक करता है। | Investors may be able to invest in a stock market index by purchasing an index fund, which is set up as either a mutual fund or an exchange-traded fund that tracks the index. |
| G07 | NBER has sometimes declared a recession before a second quarter of shrinking GDP was reported, but it can also declare when a recession began or ended more than a year after the fact. | NBER ने कभी-कभी घटती GDP (सकल घरेलू उत्पाद) की दूसरी तिमाही की रिपोर्ट आने से पहले ही मंदी की घोषणा कर दी है, लेकिन यह घटना के एक साल से अधिक समय बाद भी यह घोषित कर सकता है कि मंदी कब शुरू हुई या कब समाप्त हुई। | The NBER sometimes declares a recession before the second quarter GDP report is released, but it can also declare when a recession has begun or ended more than a year after the event. |
| G08 | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. | वास्तविक ब्याज दर को Fisher equation (फिशर समीकरण) द्वारा वर्णित किया जा सकता है, जो बताता है कि वास्तविक दर लगभग नाममात्र ब्याज दर में से मुद्रास्फीति की दर घटाने के बराबर होती है। | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately equal to the nominal interest rate minus the inflation rate. |
| G09 | Nothing tangible is gained when a stock is split: the number of shares goes up and each share's price goes down, without changing the total value of the shares held. | जब किसी स्टॉक का stock split (स्टॉक स्प्लिट) किया जाता है, तो कुछ भी ठोस हासिल नहीं होता: शेयरों की संख्या बढ़ जाती है और प्रत्येक शेयर की कीमत कम हो जाती है, जबकि पास रखे शेयरों के कुल मूल्य में कोई बदलाव नहीं होता। | When a stock is split, nothing substantial is achieved: the number of shares increases and the price of each share decreases, while the total value of the shares held remains unchanged. |
| G10 | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets do not count in any of the money supply aggregates. | हालांकि ट्रेजरी के पास नकदी और फेड में एक विशेष जमा खाता है, जिसे TGA खाता कहा जाता है, लेकिन इन संपत्तियों को किसी भी मुद्रा आपूर्ति समग्र में नहीं गिना जाता है। | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets are not counted in any money supply aggregate. |

#### Hinglish

| Card | English (verified) | Translation | Cloud Translation back |
|---|---|---|---|
| G01 | Sam Stovall, chief investment strategist at CFRA Research, said the market had been forming a bullish price pattern, which suggested that any positive catalyst could trigger a move higher, and that this is exactly what happened. | CFRA Research ke chief investment strategist, Sam Stovall ne kaha ki market ek bullish price pattern bana raha tha, jisse yeh sanket mil raha tha ki koi bhi positive catalyst upar ki taraf ek move trigger kar sakta hai, aur bilkul aisa hi hua. | Sam Stovall, chief investment strategist at CFRA Research, said the market was forming a bullish price pattern, indicating that any positive catalyst could trigger an upward move, and that's exactly what happened. |
| G02 | Economists of the Freiwirtschaft school theorize that a demurrage currency could eliminate both inflation and deflation. | Freiwirtschaft school ke economists ka siddhant hai ki ek demurrage currency inflation aur deflation (mudra sankuchan) dono ko khatam kar sakti hai. | Economists of the Freiwirtschaft school theorized that a demurrage could eliminate both currency inflation and deflation. |
| G04 | Monetary stimulus is often considered more neutral, because lower interest rates make extra investments profitable, while fiscal stimulus, where the government picks the investments, may lead to populism, through the dynamics public choice theory describes, or to corruption. | Monetary stimulus ko aksar zyada neutral maana jaata hai, kyunki kam interest rates extra investments ko profitable banate hain, jabki fiscal stimulus, jahan sarkar investments chunti hai, usse populism badh sakta hai—un dynamics ke zariye jo public choice theory batati hai—ya phir corruption ho sakta hai. | Monetary stimulus is often considered more neutral, because low interest rates make extra investments profitable, while fiscal stimulus, where the government chooses investments, can increase populism—through the dynamics that public choice theory suggests—or lead to corruption. |
| G05 | In the current environment, debit spreads may be preferred over credit spreads because their risk is defined. | Abhi ke mahaul mein, credit spreads ke muqable debit spreads ko zyada pasand kiya ja sakta hai kyunki unka risk tay hota hai. | In the current environment, debit spreads may be preferred over credit spreads because their risk is fixed. |
| G06 | Investors may be able to invest in a stock market index by buying an index fund, which is set up as either a mutual fund or an exchange-traded fund and tracks the index. | Investors ek index fund kharid kar stock market index mein invest kar sakte hain, jise ya to mutual fund ya exchange-traded fund ke roop mein set up kiya jata hai aur jo index ko track karta hai. | Investors can invest in a stock market index by purchasing an index fund, which is set up as either a mutual fund or an exchange-traded fund that tracks the index. |
| G07 | NBER has sometimes declared a recession before a second quarter of shrinking GDP was reported, but it can also declare when a recession began or ended more than a year after the fact. | NBER ne kabhi-kabhi doosre quarter mein GDP ghatne ki report aane se pehle hi recession declare kiya hai, lekin yeh aisa hone ke ek saal se zyada baad bhi declare kar sakta hai ki recession kab shuru hua ya khatam hua. | The NBER has sometimes declared a recession before the second quarterly GDP decline is reported, but it can also declare when a recession began or ended more than a year after it occurs. |
| G08 | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. | Real interest rate ko Fisher equation se describe kiya ja sakta hai, jo kehta hai ki real rate lagbhag nominal interest rate minus inflation rate hota hai. | The real interest rate can be described by the Fisher equation, which states that the real rate is approximately the nominal interest rate minus the inflation rate. |
| G09 | Nothing tangible is gained when a stock is split: the number of shares goes up and each share's price goes down, without changing the total value of the shares held. | Jab stock split hota hai toh kuch bhi thos haasil nahi hota: shares ki sankhya badh jaati hai aur har share ki keemat kam ho jaati hai, bina maujooda shares ki total value badle. | When a stock splits, nothing substantial happens: the number of shares increases and the price of each share decreases, without changing the total value of the existing shares. |
| G10 | Although the Treasury holds cash and a special deposit account at the Fed, called the TGA account, these assets do not count in any of the money supply aggregates. | Halanki Treasury ke paas Fed mein cash aur ek special deposit account hai, jise TGA account kaha jata hai, yeh assets kisi bhi money supply aggregates mein count nahi hote hain. | Although the Treasury has cash and a special deposit account at the Fed, called the TGA account, these assets do not count towards any money supply aggregates. |
| G11 | When an employee withdraws their EPF balance, their EPS service history does not get transferred automatically. | Jab koi employee apna EPF balance withdraw karta hai, to unki EPS service history apne aap transfer nahi hoti hai. | When an employee withdraws his EPF balance, his EPS service history is not automatically transferred. |


## Tests and evidence
- API, on the head after the w3-retention merge: `uv run pytest -q` 2593 passed,
  13 skipped (finals baseline 1651 / 7 when the stream started); `ruff check` and
  `ruff format --check` clean. New: `test_languages.py` (resolve order, switch counting, labels,
  offered), `test_language_switch_api.py` (switch, note-level choice, topic default incl. English,
  validation, export, romanize, romanize in pieces under the 1024-byte limit, nothing to
  romanize fails, script change never re-translates), `test_translate*.py`.
- `make test-emulator` (after the w3-retention merge): 12 passed, all streams' (the language settings, topic defaults and switch counter come back
  in export and are gone after delete; a translation entry is content-only, found by span,
  evicted to review).
- Annotator: 129 passed (after the w3-retention merge, incl. the two Still fuzzy language tests). `pnpm -r typecheck`, web and extension builds green; font CSS chunks
  separate.
- Screenshots (`tools/finals/reports/w2-languages-shots/`, the real annotator in a static harness
  with stubbed notes, headless Chromium): `hi-desktop-1280`, `hi-phone-390`,
  `hi-show-in-english-desktop-1280`, `hi-roman-desktop-1280`, `hinglish-phone-390`,
  `english-explain-in-hindi-desktop-1280`, `topic-question-desktop-1280`.
- Gated-run environment (matches staging; Sourabh's user ADC, <project account>):
  `FIRESTORE_DATABASE=finals LLM_DAILY_BUDGET_USD=3.0 TRANSLATE_ENABLED=true
  GROUNDING_CHECK_ENABLED=false (run 7: true, as staging since 340e176) MODEL_FAST=vertex_ai/gemini-3.5-flash-lite
  MODEL_QUALITY=vertex_ai/gemini-3.8-flash MODEL_WRITER=vertex_ai/gemini-4-hydrogen
  MODEL_JUDGE=vertex_ai/gemini-3.8-flash MODEL_FALLBACK=vertex_ai/google/gemma-4-26b-a4b-it-maas
  VERTEX_LOCATION=global MODEL_PRICE_OVERRIDES='{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'
  LLM_REASONING_EFFORT='{"translate": "low"}' uv run python -m evals.languages --language hi`.
  The runner refuses any database but `finals`; its only Firestore writes are spend rows; it never
  writes the explanation cache.

## Brief deviations (for Sourabh)
1. **A judge was added** (`verify_translation`, gemini-3.8-flash on staging): before Check Grounding
   was on in staging it was the only layer that caught meaning swaps (judge-only catches above);
   now Check Grounding of the back-translation runs beside it.
2. **Check Grounding of the back-translation** runs on staging since the integrator turned the flag on (340e176, 25 Nov); translation keys carry `+cg1` like restatements. The fresh Hindi gate runs with it on; the earlier runs had it off.
3. **The output language and script are prompt-side settings** beyond "content plus band and
   domain": reader settings like style, never identifiers. No uid, band, frame or history reaches
   the translate prompt, the judge or Cloud Translation (tests pin the variables and bodies).
4. **A Hindi reader's "This is wrong" evicts the shared English restatement for everyone.**
5. **Translator:** Hydrogen as briefed (Sourabh, 25 Nov), 30 s route timeout (p50 8 s, p95 11 s);
   gemini-3.8-flash measured 7 s with the same smoke results.
6. **`tr2` was written after the Hindi gate**, reported before and after; Hinglish is its held-out
   test; a fresh Hindi run on frozen `tr2` is the Hindi gate.
7. **Chinese month numbers are dropped** before comparing (a changed month is left to the judge);
   moot while Mandarin is not offered.
8. **Eval scope cut for spend**: Backgrounds 25 for Hindi, none for Hinglish.
9. **Tamil, Mandarin, Malay not offered** (cut by the scope change before any gate).
10. **Hinglish is offered as beta** although it missed its gate by one; plan Revision 2.1 T1 said
    "not offered at all if it fails", the brief allows "beta or not at all". Sourabh to confirm.
11. **No `topic_label`** (plan T5): the question names the topic by its graph domain id, which is a
    plain word ("finance", "law").
12. **Loaded notes are dropped on a settings change** (plan S4 said the web cache key gains the
    language): the per-note switch is keyed by language, but accepting a topic default does not
    clear notes already loaded in that page session (they refresh on the next article).

## Files outside the brief's owned list (additive)
| File | Change | Why |
|---|---|---|
| `apps/api/app/llm.py` | +6 | routes `translate` (writer, 30 s) and `verify_translation` (judge, no fallback) |
| `apps/api/app/config.py` | +3 | `TRANSLATE_ENABLED`, default off |
| `apps/api/app/store/reader_repo.py` | +38 −1 | five `UserProfile` fields with validators (**likely conflict spot with w3-persona**) |
| `apps/api/app/me/router.py` | +10 −1 | `SettingsIn` language fields, `languages.settings_view`, `languages.on_offer` (**likely conflict spot with w3-persona**) |
| `apps/api/app/explain/router.py` | +47 −7 | resolve + one `service.localise(...)` call, response fields, note-level `language`, `KEY_PATTERN` up to 6 keys |
| `apps/api/app/main.py` | +2 | include `app/me/languages.py` |
| `apps/api/tests/test_me_api.py` | +6 −2 | exact settings dicts gained the language fields |
| `apps/api/evals/languages.py`, `evals/cases/translation_swaps.yaml`, `evals/results/languages/` | new files | runner, 6 swap cases, results (w2-evals owns `evals/`; nothing of theirs edited) |
| `packages/annotator/src/types.ts`, `index.ts`, `styles.ts` | +15, +28 −2, +10 | language fields; `loadInLanguage` / `onLanguageSwitch` / `onLanguageAnswer`; switch and question styles (in ANNOTATOR_CSS so the extension gets them) |
| `apps/web/src/lib/api.ts`, `lib/explanations.ts`, `lib/profileApi.ts`, `hooks/useAnnotator.ts` | small | response fields, language-keyed loader, settings types, three hooks |
| `apps/web/src/pages/ProfilePage.tsx`, `WelcomePage.tsx` | +2 each | one import and one `<NoteLanguage />` each |
| `apps/api/app/reader/languages.py`, `apps/api/app/me/languages.py` | new, 209 and 75 lines | the language rules and the switch/topic routes (new modules outside the brief's list; w3-persona told) |
| `tools/finals/deploy.finals.env.yaml` | +7 −1 | `TRANSLATE_ENABLED: "true"`, `"translate": "low"` (**on the integrator's request**) |
| `tools/fonts/trim_script_fonts.py`, `apps/web/public/fonts/scripts/` | new files | sibling of decision 47's trim tool |
Not touched: `apps/api/deploy.env.yaml`, `Makefile`, CI, `docs/`, `app/reader/profile.py` (back to
`finals`: the language definitions live in my new `app/reader/languages.py`).

## For the integrator
1. Merge, deploy staging (env lines on this branch). The Translation role is granted on the shared
   service account (your check); the deploy is the real proof: one Hindi card should come back
   `"translation": "translated"`, and with `script=roman` `"author_says_language": "hi-Latn"`.
2. w2-seed: then warm Hindi, on the grounding-on deploy (keys carry `+cg1`). It sets `language=hi`,
   `script=native`, `think_language=hi`. Roman Hindi reuses those translations plus a cheap
   romanize call.
3. w3-persona builds on `app/reader/languages.py`, the five `UserProfile` fields, `NoteLanguage.tsx`
   and `app/me/languages.py` (told via you, 26 Nov).
4. w2-evals: filter the `explanations` cache on `part == "translation"`; rejected translations are
   stored with `kind: "definition"`, `verified: false`, no text.

## Open risks
- An uncached translated card adds a writer call, Cloud Translation and the judge on top of the
  English (~10–20 s measured; minutes under Vertex congestion, then a fallback). In the fresh gate
  5 of 50 first translations waited about 93 s for Hydrogen before Flash Lite wrote them (they
  then passed), so a cold Hindi card can take well over a minute and a half. **Warm every demo
  note in Hindi**; if the wait matters off-demo, moving `translate` to gemini-3.8-flash
  (measured 7 s, same smoke results) is Sourabh's call, as on 25 Nov.
- The topic question appears on the third same-way switch in a topic: demo scripts should not hit
  it by accident (w2-seed's script warns).
- The extension gets translated notes from the same API (the settings are server side) and
  renders Devanagari with system fonts. It shows "Show in English" but no "Explain in हिन्दी": the
  annotator offers that only to a host that passes `loadInLanguage` (the web does; wiring the three
  options in `apps/extension` would turn it on).
- Check Grounding is now on in staging, so translation keys carry `+cg1`: warm Hindi only after the
  grounding-on deploy (anything warmed before it is never hit).

## Spend log (estimates written before each run)

| # | Run | Estimate | Actual |
|---|---|---|---|
| 1 | Smoke (tuning) run: 3 good cards (G01, G05, G12) in hi, zh-CN, ta, hi-Latn; their Backgrounds in Hindi only; 2 misleading (A01, A07) and 1 swap (S01) per language. 27 translations, each writer + Cloud Translation + Flash judge, retries possible. Grounding off (staging config). Writer Hydrogen at low thinking, judge gemini-3.8-flash, staging's price override. One spend row set in Firestore `finals`. Identity: Sourabh's user ADC (<project account>) on the laptop. | ≈ $0.35 list (Cloud Translation ≈ $0.19 of it, likely inside the 500k-char monthly free tier); limit $2 | $0.09, then crashed: the runner started a new event loop per language and the Firestore spend client was bound to the first one. No result saved. Fixed (one loop, results saved after each language). |
| 2 | Smoke run 1 again, same scope. | ≈ $0.35; limit $2 | $0.26 (ledger 2.766 → 3.023). `evals/results/languages/20261124T175926_w2-smoke-2.json` |
| 3 | Latency check: the Hindi smoke cards (3 restatements, 3 Backgrounds, 2 misleading, 1 swap) with `MODEL_WRITER=vertex_ai/gemini-3.8-flash` for this run only (the eval calls no draft task, so only `translate` moves). | ≈ $0.05; limit $2 | $0.058. Flash translate p50 7.4 s vs Hydrogen 67 s, same results. Sourabh chose to keep Hydrogen as briefed (2026-11-25). |
| 4 | Hydrogen latency probe: the Hindi smoke cards on Hydrogen with `LLM_TIMEOUT_S=120`, recording each call's model, latency and fallback, to set `translate`'s own route timeout. | ≈ $0.09; limit $2 | $0.063. Hydrogen p50 7.9 s, p95 11.1 s, no fallback (run 2's 67 s was Vertex congestion). The 3 restatements failed `back_unavailable`: the first three Cloud Translation calls loaded credentials at once while LiteLLM loaded and ran past the 4 s deadline. Fixed: one locked credential load with its own 8 s allowance. `translate` route timeout set to 30 s. |
| 5 | Gated Hindi run: 25 good restatements and 25 Backgrounds (with retry), 15 misleading and 6 swaps (once, every layer). About 71 translations. (The first scheduled attempt never ran: the session restarted.) | ≈ $0.70; limit $2 | $0.87 (ledger 0 → 1.04 for UTC 25 Nov, including any other stream's spend). `evals/results/languages/20261125T192001_w2-gate-hi.json`. Gate failed: restatements 21/25, swap S05 missed; see "Per-language results". |
| 5b | Re-judge after the tr2 rule change: the frozen `verify_translation` judge on the stored Hindi good attempts it never saw (a word check had failed first) that pass the tr2 checks; no new translations. About 14 judge calls. | ≈ $0.04; limit $2 | $0.033 (13 calls). `..._w2-gate-hi_tr2.json` |
| 6 | Gated Hinglish run on tr2 (frozen 797e31c, the held-out test of tr2): 25 restatements with retry, 15 misleading and 6 swaps once with every layer. Ledger before: $1.92 for UTC 25 Nov. | ≈ $0.45; limit $2; run only if ledger + estimate ≤ $3.00 | $0.59 (ledger 1.92 → 2.70; w2-evals' suite overlapped and ended at 3.30). `20261125T193256_w2-gate-hinglish.json` |
| 7 | UTC 26 Nov: fresh Hindi gate on frozen tr2 with Check Grounding on (staging since 340e176; ≈ $0.0003 per call), then `--romanize` on its verified notes (Cloud Translation only). The 00:05 schedule never fired (the laptop slept through the timer); run by hand from 06:3x UTC. Sourabh raised the shared staging cap to $10/day until 28 Nov 23:59 IST (via the integrator), so the guard is `LLM_DAILY_BUDGET_USD=10` and the run starts only if the ledger is ≤ $7. | ≈ $0.87 + $0.35 list; limit $2 each | $0.81 gate + $0.19 romanize (ledger 0.00 at 06:26 UTC, 3.24 at the end, other streams running in parallel). Gate passes; romanize 23/25 with one 400, fixed in 7b. |
| 7b | `--romanize` again on run 7's verified notes after the romanizeText byte-limit fix (run 7's G25 answered 400 "Text is too long": 1148 bytes, limit 1024). Cloud Translation only, no model call. | ≈ $0.19; limit $2 | $0.20; 24/25 and 24/25, no errors. Ledger 3.77 at 06:38 UTC (all streams). |
| – | Tamil, Chinese, Malay gated runs | – | not run: cut by the 26 Nov scope change |

Stream total: about $3.16 of the $5 limit (runs 1–7b).
