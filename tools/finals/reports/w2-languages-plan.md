# w2-languages plan: notes in the language the reader thinks in

Brief: `tools/finals/briefs/w2-languages.md`. Base: `finals` at 9a1c5ae (w1-models, w1-verifier,
w1-learning, w1-reach merged). Languages: Hindi `hi`, Tamil `ta`, Mandarin Simplified `zh-CN`,
Malay `ms`, Hinglish (Roman script) `hi-Latn` as beta. The article is never translated; only our
verified notes are.

## 0. Off by default
New setting `TRANSLATE_ENABLED` (config, default false). Off: the language setting is ignored, the
API offers no languages, nothing is translated, every cache key and prompt version is today's. So
production behaviour can't change even if this code ships there. Staging turns it on in
`tools/finals/deploy.finals.env.yaml` (integrator's file: I write the lines in my report).

## 1. Pipeline (per verified part, after today's English path)
`service.serve()` is unchanged and still produces the verified English card (Check Grounding when
its flag is on). A new step `service.localise()` runs only when the flag is on, the reader's
language is not English and the card is `verified`. A definition-only card stays English.

For each verified part (restatement, Background if verified), in parallel, single-flight per key:
1. **Translate** with the writer model: new llm task `translate` (Route `writer_model` →
   fallback `model_fast`, like `restate`), prompt `app/prompts/translate.md` (versioned). Input:
   the verified English text, the language name and script, and the note's English term(s)
   (concept labels). Output schema `Translation{text}`. Rules in the prompt: translate only, add
   nothing, keep every hedge, attribution, negation and number; keep the English term beside its
   translation on first mention, "repo rate (रेपो दर)"; digits stay Western Arabic (the checker
   tolerates native digits anyway). Untrusted-content delimiters as every prompt.
2. **Check** (all must pass; reasons are short codes like today's):
   a. `numbers` (pure): numbers in the translation, normalised (Devanagari ०-९ and Tamil ௦-௯
      digits, Indian grouping 1,00,000, lakh/करोड़/लाख/அரபு…, 万/亿/千/百/两 and Chinese numerals,
      ribu/juta/bilion, per-cent and percentage-point and basis-point words per language, small
      number words per language, minus the ones that double as "a"/"one": एक, ஒரு, satu, 一 alone)
      must equal the English note's numbers as a set, both ways (nothing changed, added or
      dropped), using today's `checks.numbers(english, loose_words=False)` and `_same` rule.
   b. `back_translate`: Cloud Translation v3 `translateText` (target `en`, source given; for
      Hinglish `hi-Latn`, or auto-detect if the API refuses it, measured in the smoke run). A
      different system from the writer. Client modelled on `grounding.CheckGroundingClient`:
      ADC, `X-Goog-User-Project` for user credentials only, 4 s deadline with one retry on
      429/5xx, budget pre-check and a ledger write of list price ($20 per 1M chars) per call,
      only `TranslateUnavailable` ever raised, logs carry reason codes only.
   c. `meaning` (pure) on the back-translation vs the English note: hedge kept, attribution kept
      (today's HEDGES / ATTRIBUTION word lists, one direction like today), negation present in
      one and not the other (both directions: an added "not" flips a claim).
   d. `term` (pure): when the English text names the term, the translation keeps it in English.
   e. `judge`: new task `verify_translation` on `judge_model` (no fallback, like every judge),
      prompt `verify_translation.md`: the English note, the translation and the back-translation;
      every claim of the translation must be entailed by the English note (same `Verdict` schema
      and reason format as `verify`). Why add it: with Check Grounding off on staging, (a)–(d) are
      word checks and would pass "the RBI raised" → "the RBI cut". It always runs.
   f. `grounding` when `GROUNDING_CHECK_ENABLED`: Check Grounding of the back-translation with
      facts = [the verified English note], `require_fact=0`; an unsupported claim rejects. If the
      service can't be reached, the judge decides alone and the translation is served but not
      cached (today's restatement rule).
3. **Retry once** with the failed reasons as feedback (like the English drafts). Two failures, or
   any transient failure (budget, writer down, judge down, Cloud Translation down): the English
   part is shown. Rejected twice is cached with no text (so we don't pay again); transient
   failures are not cached.
4. **Per part, independently.** Restatement translated + Background failed → card shows the
   translated restatement and the English Background, each paragraph carrying its own `lang`.

Order of checks: numbers, term (free) → back-translation → meaning → judge and grounding in
parallel. A free check that fails skips the paid ones (as `verify_restatement` does).

## 2. Cache
Same collection `explanations` (no repo change): key
`sha1("tr|{english_part_key}|{lang}|{translate_version}")`, where the English part key already holds
span, style (and band, frame for the Background) and the English prompt versions, and
`translate_version = translate.md version + verify_translation.md version + RULE_VERSION "tr1"`
(+ `cg1` when grounding is on). So a translated "What the author is saying" is shared by every
reader of that language at that style; a translated Background by band, frame, style, language.
Doc: `part: "translation"`, `of: restatement|background`, `language`, `english_key`, `span_hash`
(so decision 66's re-link retirement drops translations too), `verified`, `reason`, `text`,
`back_translation`, `prompt_version`, `models`, `attempts`, `cost_usd`, `created_at`, `grounding`
record when checked. Content only: no uid, band/frame only via the English key.

## 3. API
- `UserProfile.language: str = "en"` (`store/reader_repo.py`, +1 line), `SettingsIn.language`
  (Literal of the codes), returned by PATCH and GET `/v1/me` settings; GET `/v1/me` also returns
  `languages` on offer `[{code, name, native, beta}]`, empty when the flag is off. Demo readers can
  set it too (session setting like `guess_first`). It is a reader setting in `users/{uid}`, so
  export and delete already cover it (checked by a test).
- `ExplainResponse` gains `language` (the language the note text is in), `requested_language`,
  `translation`: `none | translated | partial | english_fallback | capped`, and `original`
  (`{background, author_says}` in English) when anything was translated, for a "Show English"
  toggle. `id` names the translation entries too (`KEY_PATTERN` allows up to 4 keys) so "This is
  wrong" evicts them with the English entries.
- Quota: a translation miss on a card whose English parts were cache hits reserves one unit of
  the reader's daily explain cap (refunded if no model call ran); joining an in-flight
  translation or a request that already generated costs nothing extra. Past the cap: English,
  `translation: "capped"`.
- No reader id, band-free prompts: the translate prompt gets the English text, language and term
  only; Cloud Translation gets the translated text only. Tests pin both variable sets / bodies.

## 4. Client
- `packages/annotator`: `Explanation` gains `language?`, `translation?`, `original?`. `card.ts`:
  `lang` attribute on the Background and restatement paragraphs; the two section headings from a
  small per-language table (Background / What the author is saying in each language, English
  label kept beside for Hinglish); a "Show English" / "Show <native>" text button when `original`
  is present; a one-line note on `english_fallback`: "Shown in English: the Hindi version didn't
  pass our checks." Small and listed for the integrator.
- `apps/web`: a `NoteLanguage` component (profile, under LearningPrefs; and on onboarding screen 1
  as an optional row, default English) that PATCHes `/v1/me/settings {language}`; hidden when
  `languages` is empty. `explanations.ts` copies the new fields. Fonts: on settings load or change,
  inject one Google Fonts `<link>` for the chosen script only (Noto Sans Devanagari for hi, Noto
  Sans Tamil, Noto Sans SC; Malay and Hinglish need none), `display=swap`; CSS gives
  `[lang="hi"]` etc. the family. Never loaded for English readers. The extension: system fonts
  (host-page CSP can block Google Fonts); noted for the integrator.
- After a language change the web reader drops its in-memory explanation cache (cards re-fetch).

## 5. Tests (pytest, no network)
- `numbers`: each language's digits, units, words, Indian grouping, Chinese numerals (三千五百,
  3.5亿, 1.2万, 百分之四十, 两), pp/bps words; changed/added/dropped numbers rejected; "a/one"
  words ignored; property: a translation identical to the English text passes.
- `meaning`, `term` checks; prompt-variable keys pinned (no uid/band/frame/history);
  Cloud Translation request body pinned; client: 200, 429-then-200, 403, timeout, bad JSON,
  budget, ledger write.
- service: flag off → byte-identical response and no calls; translated both parts; restatement
  only; rejected once then passes; rejected twice cached without text; transient not cached;
  grounding unavailable → served not cached; single-flight; quota reserve/refund/capped; card id
  with 3/4 keys evicts all on report; definition card untouched; English reader untouched.
- me API: language PATCH/GET, invalid code 422, export includes it; emulator test for the
  translation cache doc shape and eviction (`make test-emulator`).
- TS: card renders `lang`, headings, toggle, fallback line; typecheck; web and extension builds.

## 6. Evidence (live, after tests are green)
New runner `apps/api/evals/languages.py` (new file; w2-evals owns the existing ones), results in
`apps/api/evals/results/languages/`. For each language:
- **good**: the 25 good cards; translate each card's restatement and Background through the real
  pipeline (with its one retry); pass = verified translation. Target ≥ 24/25 per part type
  (restatements counted for the gate; Backgrounds reported).
- **misleading**: each of the 15 adversarial cards' `author_says` is translated, then checked as if
  it were the translation of its `base` good card's verified English. Must be rejected 15/15.
  This is exactly "a translation that changed one thing" (hedge, attribution, number, negation,
  opinion as fact).
- Report per language and per check which layer caught what; 10 sample notes per language
  (English, translation, back-translation) for a native speaker. A language under target ships
  as beta (badge in the chooser) or is removed from the offer.
- Run with `FIRESTORE_DATABASE=finals`, staging's model env, `GROUNDING_CHECK_ENABLED=true` (the
  laptop's user ADC can call Check Grounding; staging's service account can't yet).
- Cost estimate (before running, in the report): per translation ≈ writer $0.004 + judge $0.002
  + Cloud Translation list $0.007 (likely inside the 500k-char monthly free tier) + grounding
  $0.0003 ≈ $0.013. Per language 65 translations + retries ≈ $0.90 list. One smoke run first
  (1 card × 5 languages ≈ $0.15), then one run per language (each < $1, < $2 cap). Stream total
  ≈ $4.7 list, ≈ $2.5 billed; if the smoke run says otherwise I cut Hinglish to restatements only
  and stop to ask before exceeding $5.

## 7. Files
Owned: `app/explain/translate.py` (new), `app/explain/service.py` (localise), prompts
`translate.md`, `verify_translation.md` (new), tests (new files), `app/reader/onboarding*.py` /
`profile.py` only if needed, web `components/profile/NoteLanguage.tsx`, the onboarding screen,
`packages/annotator/src/card.ts`, `evals/languages.py`, report.
Outside, additive wiring (listed in the report): `app/llm.py` (+2 routes), `app/config.py`
(+1 flag), `app/store/reader_repo.py` (+1 field), `app/me/router.py` (setting + offer list),
`app/explain/router.py` (call localise, response fields, KEY_PATTERN), annotator `types.ts`,
web `lib/explanations.ts`, `lib/profileApi.ts`, `ProfilePage.tsx` (mount), `hooks/useAnnotator.ts`
if the cache reset needs it, a CSS file for `[lang]` fonts.
For the integrator: staging env lines `TRANSLATE_ENABLED: "true"`, `LLM_REASONING_EFFORT` adds
`"translate": "low"`; staging service account needs `roles/cloudtranslate.user` (Sourabh: IAM is
his); warm demo articles per language after deploy (w2-seed).

## 8. Risks
- Back-translation noise could fail good notes (judge strict on paraphrase): measured by the good
  gate; if it bites, the judge prompt weighs the translation over the back-translation, frozen
  before the per-language runs.
- Latency: an uncached translated card adds writer + Cloud Translation + judge (~10–20 s on top of
  a cold English note). Cards show English text first? No: the card keeps its loading state until
  the localised card arrives, but a cached English card with a cold translation could show
  English immediately and swap. Kept simple: one response; warming covers the demo.
- Tamil and Chinese number words are open-ended; any miss fails safe (English shown).

---

# Revision 1 (plan-reviewer REVISE, 13 items, all applied; this section overrides the text above)

R1. **English text in the translation key.** Key =
`sha1("tr|{english_part_key}|{sha1(english_text)}|{lang}|{translate_version}")`; the doc also stores
`english_sha1`. A replaced English entry (an English reader's "This is wrong", a regenerated note)
can never be served next to an old translation. A translation of a part that was served but not
cached (`cacheable` false: verified while Check Grounding was unreachable) is not cached either.

R2. **The eval never touches the cache.** `evals/languages.py` calls the pure translate-and-check
functions with an in-memory repo (or none). Its only Firestore writes are spend-ledger rows in
database `finals`.

R3. **Misleading eval measures detection.** (a) First translation only, no retry, for every
misleading case. (b) Every layer runs on every case (an `always_check` switch, like
`always_judge`), so "which layer caught what" is real; production still short-circuits. (c) A new
case file `evals/cases/translation_swaps.yaml` (new file; listed for w2-evals, who own `evals/`)
with 6 English pairs frozen before any run: verb direction (raised→cut), subject swap (the RBI vs
the government), cause reversed, lakh↔crore scale swap, a dropped "only", and "increase" vs
"decrease" with the same number. Each holds a good English note and a "translation source" that
differs in meaning; the check must reject. Judge-only catches reported.

R4. **Gate in staging's configuration**: `GROUNDING_CHECK_ENABLED` off, so the judge and word checks
decide. Grounding-on is an optional second column only if money is left. Note in the report:
keys gain `+cg1` with grounding on, so notes warmed with it on are never hit on staging.

R5. **Cost and scope, cut up front.** Writer ≈ $0.005–0.008 per call at staging's Hydrogen
override (Devanagari/Tamil output tokenises 2–4× English). Scope: misleading 15 + swaps 6 with no
retry; good restatements 25 per language; Backgrounds 25 for Hindi, 10 for each other language;
Hinglish restatements only. Every translation and back-translation is saved in the results file,
so a later checker change is re-scored offline for $0. Order: smoke run (3 cards, Hindi + Chinese
+ Tamil, ≈ $0.15), then recompute the projection from its measured cost per translation and stop
if the stream would pass $5. Shared budget: local runs write the `finals` ledger, which staging
guards at $4/day (`LLM_DAILY_BUDGET_USD`) and w2-evals and w2-seed spend from too; I tell them
before each run, and a hit cap stops English notes on staging as well.

R6. **No Google Fonts.** New script `tools/fonts/trim_script_fonts.py` (sibling of decision 47's
trim tool, not an edit of it) writes trimmed WOFF2 subsets of Fontsource's Noto Sans Devanagari
and Noto Sans Tamil (400–600) to `apps/web/public/fonts/` with the OFL. Their `@font-face` rules
live in `styles/fonts-indic.css`, imported dynamically only when the reader's language is hi or
ta. Chinese uses system fonts (`"Noto Sans SC", "PingFang SC", "Microsoft YaHei", sans-serif`);
Malay and Hinglish are Latin. No third party learns the language choice.

R7. **Number lists corrected.** Tamil: கோடி, லட்சம், ஆயிரம், மில்லியன், பில்லியன், சதவீதம்/
சதவிகிதம். Hindi: लाख, करोड़/करोड, अरब, खरब, हज़ार/हजार, मिलियन, बिलियन, प्रतिशत, फ़ीसदी/फीसदी,
आधार अंक (bps), प्रतिशत अंक (pp). Malay: ribu, juta, bilion, trilion, peratus, mata asas, mata
peratusan. Chinese: 万, 亿, 千, 百, 两 and numerals; dates (YYYY年M月D日: the month and day numbers
only count if the English has them as numbers; a month name in English maps to its number) and
ordinals (第N, ignored like English "first"). Hinglish: English rules plus lakh/crore; "do" and
"ek" excluded. Lists built from the smoke run's real outputs, then frozen (R8).

R8. **Freeze step.** Tuning data = the 3 named smoke cards only (reported separately). Before the
first gated run I commit the number lists, `translate.md`, `verify_translation.md` and the check
rules ("freeze" commit). Any change after a gated run: re-score every language offline on the
stored translations and report before and after.

R9. **Language per part.** `ExplainResponse` gets `author_says_language` and
`background_language` (each "en" or the code), `translation`: `none | translated | partial |
english_fallback | capped`, and `original` holding only the English of the parts that were
translated. Flag-off contract: identical to today except the new fields at their defaults
(`"en"`, `"en"`, `"none"`, `null`), pinned by a test.

R10. **Typed setting.** `NoteLanguage = Literal["en", "hi", "ta", "zh-CN", "ms", "hi-Latn"]` on
`UserProfile.language` and `SettingsIn.language`; a bad stored value fails validation and reads
as "en", never reaching a prompt or a key.

R11. **Brief deviations, listed for Sourabh in the report.** (1) The `verify_translation` judge is
added (on `judge_model` = gemini-3.8-flash on staging): the only layer that catches meaning swaps
with grounding off. (2) The brief's Check Grounding of the back-translation won't run on staging
until the IAM grant and the flag are both done. (3) The output language is a new prompt variable
beyond "content plus band and domain": a reader setting like style, never an identifier.
(4) A Hindi reader's "This is wrong" evicts the shared English restatement for everyone (the
English may be the wrong part), named as a choice.

R12. **Schedule** (code freeze 28 Nov). Hindi end to end first: API, card, profile chooser, then
the eval. The setting's name and values go to w2-seed as soon as the API lands
(`PATCH /v1/me/settings {"language": "hi"}`). Cut order if short of time: onboarding row →
Hinglish → non-Hindi Backgrounds → Malay/Tamil. The Translation API is already enabled (checked);
the staging IAM grant blocks only staging, not the local eval, so offline work and local runs go
first.

R13. **Outside wiring.** `explain/router.py` gets one `service.localise(...)` call returning a
frozen dataclass the router maps to fields, no logic. `tools/finals/deploy.finals.env.yaml`
(integrator asked me to make it on my branch, commented with stream and date) and
`tests/test_finals_env.py` (pins staging env keys) are in the outside list.

---

# Revision 2: change of scope (Sourabh, 26 Nov; brief's last section and `tools/finals/persona_spec.md`)

Hand over by 28 Nov 18:00 IST. Priority: Hindi in Devanagari, Hindi in Roman script, Hinglish
(Roman). Tamil, Mandarin and Malay stay in the code but are **not offered** unless they pass their
gates before hand-over (ledger permitting on UTC 26 Nov). Everything in Revision 1 still holds
unless changed here.

S1. **Three settings, typed, on `users/{uid}`** (export/delete cover the user doc):
`think_language` (`hi | hinglish | ta | zh-CN | ms | null`: the language the reader thinks in, which
the per-note switch offers), `language` (the explanation language, overall preference:
`en` or a translatable code), `script` (`native | roman`; only Hindi has a choice: Hinglish is
always Roman, the others native). Hinglish's code becomes `hinglish` (it was `hi-Latn`, unmerged,
nothing cached): `hi` + `roman` is Hindi in Roman letters, a different thing. Unknown stored
values read as the defaults. Plus `topic_languages: {domain: code}` (confirmed per-topic
defaults) and `language_switches: {domain: {to, n, asked: [codes]}}` (the 3-switch counter).
Domains are the graph's own; codes only, no free text.

S2. **Resolution per note** (server, pure function `reader/languages.resolve`): the note-level
choice sent with the request (`language` on `POST /v1/explain`) → `topic_languages[note domain]`
→ `language` → `en`. Script applies when the resolved language is `hi`.

S3. **Script-only change = transliterate, never re-translate.** Hindi in Roman = Cloud Translation
v3 `romanizeText` (measured: "vishleshakon ne kaha ki RBI repo rate (repo dar) mein 25 aadhar ank
ki badhotari kar sakta hai.") applied to the verified Devanagari translation, which is fetched or
made exactly as for Devanagari readers (same cache entry). The romanized text is cached under
`sha1("rom|{translation_key}|rom1")` with the Devanagari text's hash; check: the digit sequences
of the Devanagari and Roman texts are identical (a romanizer must not touch digits). Romanize
failure or check failure → the English part (as every failure). Same client, budget and ledger
as the back-translation, list price $20 per 1M chars.

S4. **Per-note switch on every verified note.** Response gains `switch_to` (a code: `en` when any
part is shown translated; the reader's `think_language` when the note is in English and that
language is offered; else null) and `switch_label` (its native name: "English", "हिन्दी",
"Hinglish"), `topic` (the note's domain), and `*_language` become BCP 47 tags for `lang`
(`hi`, `hi-Latn` for Roman Hindi and Hinglish, ...). Card: "Show in English" stays a client-side
swap to `original` (instant); "Explain in हिन्दी" re-requests the card with `language` set
(annotator option `loadInLanguage(annotation, code)`, web passes `language` to `/v1/explain`; the
web explanation cache key gains the language).

S5. **Topic pattern** (pure `reader/languages.record_switch`): each tap is reported
(`POST /v1/me/language/switch {topic, to}`); same-direction taps in a topic count up, a reverse
tap resets; on the 3rd, if this (topic, to) was never asked, the reply carries
`ask: {topic, language, label}` and the card shows one line: "Explain finance notes in हिन्दी from
now on? Yes / No" (wording without right/wrong). The answer (`POST /v1/me/language/topic {topic,
language, accept}`) stores the default on yes and marks it asked either way. New router file
`app/me/languages.py` (one-line include in `main.py`).

S6. **Ownership with w3-persona** (owns `reader/profile.py`, onboarding, web profile/settings):
my language definitions move out of `reader/profile.py` into new `app/reader/languages.py`; the
web chooser stays my new file `NoteLanguage.tsx` with one-line mounts in `ProfilePage.tsx` and
`WelcomePage.tsx`, listed for the integrator and told to w3-persona. Chooser: "I think in"
(English + offered), "Explain notes in" (English | that language), "Hindi script" (देवनागरी |
Roman) when Hindi is involved.

S7. **Evidence.** Gated Hindi (running now, frozen checker d176036) and gated Hinglish
(`--language hinglish`, ≈ $0.45). Hindi in Roman: `--romanize <hindi result>` romanizes every
verified Hindi translation, runs the digit check, lists 10 samples (≈ $0.35 list, inside the free
tier). Tamil, Chinese, Malay gated runs only if the UTC 26 Nov ledger allows (≈ $1.65); else they
stay not offered. The rename of `hi-Latn` to `hinglish` changes no check (the lexicon key is
renamed with it).

S8. **Tests**: resolve order; record_switch (count, reset, ask once per topic and direction,
accept/decline); settings validation and defaults; romanize client body, digit check, cache,
failure → English; API: note-level `language`, topic default used, switch/topic routes, `switch_to`
per state; card: "Explain in हिन्दी" calls `loadInLanguage`, ask line and answers; emulator: new
user fields exported and deleted.

## Revision 2.1 (plan-reviewer REVISE on Revision 2, 10 items, all applied)

T1. **Offered is enforced.** `LanguageInfo.offered` in `app/reader/languages.py` (hi, hinglish
true; ta, zh-CN, ms false). `offered()` gates `resolve` (anything not offered → `en`),
`SettingsIn` (422 for a code not offered, for `language` and `think_language`), the note-level
`language` on `POST /v1/explain` (422), and both `/me/language/*` routes (422), and
`_languages_on_offer()` lists only offered ones. Hinglish ships offered with a beta badge if its
gate passes, not offered at all if it fails.

T2. **Romanize checks**, committed before the `--romanize` run: both texts through
`translate_numbers.ascii_digits` before comparing digit sequences; `term_reasons(english, roman,
terms)`; no Devanagari code point (U+0900–U+097F) left in the output. Any failure → English.

T3. **Roman Hindi evidence**: of the 25 good notes, how many still pass after romanization (bar
24/25); catching misleading notes is inherited from the Devanagari checks (stated); any romanized
output failing a check counts as a failure.

T4. **No loop on failure**: `switch_to` is null when the reader's language was asked for but the
note shows English because of a failure, the cap or the budget (`translation` in
`english_fallback | capped`); test for it.

T5. **Labels follow the script**: `switch_label` / ask label from (language, script): "हिन्दी"
(Devanagari), "Hindi" (Roman), "Hinglish", "English". The ask line names the topic by its display
name (the response carries `topic_label`, from the graph's domain labels).

T6. **Routes validated and gated**: `topic` must be a graph domain and `to` `en` or an offered code,
else 422; both routes `require_consent` and use `ratelimit.events`. `topic_languages` may hold `en`
(three taps to English in a topic over a Hindi preference). A reverse tap restarts the count at 1
(that tap is the first of the new direction).

T7. **Migration**: a stored `hi-Latn` reads as `hinglish`; `think_language` unset reads from
`language` when that is translatable (Revision 1 readers keep their switch). Tests for both.

T8. **Ownership**: definitions leave `reader/profile.py` with no re-export (its diff against
`finals` returns to zero). `NoteLanguage.tsx` loads and saves its own settings, so each page mount is
one import and one prop-less element; `WelcomePage.tsx` shrinks to that. Report lists
`store/reader_repo.py` and `me/router.py` as likely conflict spots with w3-persona.

T9. **Spend**: before each gated run read the ledger and run only if ledger + estimate ≤ $3.00
(≥ $1 headroom under $4). Projected stream total ≈ $3.62 of $5, in the report. Romanize on staging
uses the same service-account grant; its HTTP deadline is the client's 4 s inside the same 14 s
total as the back-translation.

T10. **Cut order** (checkpoint 28 Nov 09:00 IST): 1) Tamil, Chinese, Malay gated runs; 2) the
topic ask line in the card (counter and routes stay); keep at all costs: the switch, Roman Hindi,
Hinglish. Screenshots added: Roman Hindi card, Hinglish card, "Explain in हिन्दी" switch, ask line.
