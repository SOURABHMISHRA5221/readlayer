# w5-release: code and config for promoting finals to production

Stream w5-release, 2 Dec 2026. Plan: `tools/finals/reports/w5-release-plan.md` (plan-reviewer:
REVISE ×5 applied, then APPROVE; milestone-reviewer: SHIP, two wording nits applied). Settings are the ones Sourabh approved for the release
(w5-prod-plan §7). No cloud commands, deploys, pushes or remotes. No model calls: **cost $0**.

FINALS MODE says `apps/api/deploy.env.yaml` "stays exactly as production has it". This commit
changes it on purpose, with Sourabh's approval of 2 Dec ("Edit" in w5-prod-plan §7 means this file
on release/finals). **From this commit on, the file no longer matches live revision 00044-j7z.**

## Final production env (`apps/api/deploy.env.yaml`)

| Key | Before (= rev 00044-j7z) | After | Note |
|---|---|---|---|
| MODEL_WRITER | unset (→ MODEL_QUALITY) | `vertex_ai/gemini-4-hydrogen` | restate, explain, translate, preread_questions, why_followup; MODEL_FAST fallback |
| MODEL_JUDGE | unset (→ MODEL_QUALITY) | `vertex_ai/gemini-3.8-flash` | explicit; verify, verify_background, verify_translation, question_check, why_select |
| MODEL_PRICE_OVERRIDES | unset | `'{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'` | same as staging; **UNCONFIRMED** for Vertex |
| LLM_REASONING_EFFORT | restate, explain, link_confirm: low | the same + `"translate": "low"` | matches evals/report.py SERVED_EFFORT |
| TRANSLATE_ENABLED | unset (off) | `"true"` | |
| GROUNDING_CHECK_ENABLED | unset (off) | `"true"` | restatement keys gain `+cg1` |
| RECHECK_ENABLED | unset (off) | `"true"` | name from app/recheck/config.py |
| DEMO_GOALS_ENABLED | unset (off) | `"true"` | |
| DEMO_TEMPLATES_ENABLED | unset (off) | `"true"` | needs demo_templates seeded into `(default)` first |
| FIRESTORE_DATABASE | unset | **unset** | prod is `(default)` |
| RATE_* | unset | **unset** | code defaults |
| LLM_DAILY_BUDGET_USD | "8" | "8" | unchanged |
| MEDIA_DAILY_BUDGET_USD | "3" | "3" | unchanged |
| CORS_ORIGINS, growth caps, FEED_JOB_*, MEDIA_*, MODEL_FAST/QUALITY/FALLBACK/EMBED, EMBED_DIM, CONCEPTS_URI, LINK_THRESHOLD, ENV, LOG_LEVEL, GCP_PROJECT, VERTEX_LOCATION, MODEL_AUDIO_PRICE_OVERRIDES | – | byte-identical | |
| min / max instances | 1 / 3 | 1 / 3 | already in `make deploy-api`; no change |

I parsed both versions with `yaml.safe_load` and diffed them. Added: the 8 keys above. Removed:
none. Changed: LLM_REASONING_EFFORT only.

## Diff summary (11 tracked files, +117 / −16, plus this report and the plan)

- `apps/api/deploy.env.yaml`: the env above, one short comment per new line.
- `apps/api/evals/report.py`: `SERVED_EFFORT` gains `"translate": "low"`. No run in
  `evals/results` carries a translate effort key, so no run gets reclassified as experimental.
- `apps/api/tests/test_deploy_env.py`: three guards on the production env:
  - every Gemini 4 model it names has a price;
  - routing: restate, explain and translate go to [Hydrogen, MODEL_FAST] at low thinking; the
    judges, link_confirm and transcribe start on 3.8 Flash; MODEL_JUDGE is pinned;
  - the five flags are on, there is no FIRESTORE_DATABASE and no RATE_* key, and the budgets are
    8 and 3.

  The guards reuse `MODEL_KEYS` and `_settings` from `test_finals_env.py`, the repo's existing
  pattern of importing from one test module into another.
- `Makefile` `deploy-web`: reads DEMO_TEMPLATES_ENABLED from `deploy.env.yaml`, like
  MEDIA_VIDEO_ENABLED, and always passes `VITE_DEMO_TEMPLATES="$tpl"` (`1` when "true", otherwise
  empty), echoed in the build line.
  - Web has no tracked `.env.production`; `.gitignore` ignores `.env.*`, and only the extension
    has an exception. So the Makefile is the pattern, and one switch drives both API and web.
  - Process env beats `.env` files in Vite, so a stray value in a gitignored `.env*.local` can't
    override it.
  - `.env.production.local` and secrets are untouched.
- `.gitignore`: `tools/finals/reports/ux/shots/`. This doesn't untrack the existing files; the
  history-rewrite step removes them.
- Docs drift (factual lines only):
  - CLAUDE.md: the Stack bullet's model list adds MODEL_WRITER (Hydrogen in prod) and MODEL_JUDGE
    (3.8 Flash in prod), and narrows MODEL_QUALITY's description. No rule or process text changed.
  - README model table: explain/restate on Hydrogen at low thinking; a new writer row for
    translate, preread_questions and why_followup (translate at low, the other two at model
    default); the judge row lists all five judge tasks and says the judge is set explicitly.
  - README env table: the Models row adds MODEL_WRITER and LLM_REASONING_EFFORT; new Features and
    Web build rows.
  - `apps/api/.env.example`: MODEL_WRITER (placeholder, with the production value in a comment),
    MODEL_JUDGE's comment updated, and the five flags as commented lines.
- Stale comments, comment-only: `app/config.py` (demo goals and templates "never in production"),
  the `app/recheck/config.py` docstring, `apps/web/src/lib/demoTemplate.ts` ("only on staging").
- Not done here, by design: eval-data trimming, email redaction, screenshot removal. Those belong
  to the separate history-rewrite step.

## Tests and evidence (run from the worktree)

- `cd apps/api && uv run pytest -q`: **2876 passed, 16 skipped, 1 failed**. The failure is the
  known weekday-dependent
  `test_demo_templates.py::test_a_copy_replaces_the_visitors_session_and_end_demo_removes_it`,
  which also fails on the untouched baseline (2873 passed + that failure). `test_deploy_env.py` and
  `test_finals_env.py`: 10/10.
- `uv run ruff check .`: clean. `ruff format --check` on the changed Python files: clean.
- `pnpm -r typecheck`: clean (annotator, extension, web).
- `pnpm --filter web test -- --run`: 58 files, 520 tests passed.
- `pnpm --filter web build`: built.
- Makefile flag:
  - The `tpl=` line, run through make from a scratch makefile with the same escaping: `[1]` on
    `deploy.env.yaml`, `[]` on a copy without the line, and `[]` on a copy with "false".
  - `vite build` with `VITE_DEMO_TEMPLATES=1` gives a different main bundle from the one built
    with it empty.
  - The empty build is byte-identical (same hash) to the default `pnpm --filter web build`, so
    nothing local turns the flag on.

## Integrator: at deploy time

1. **Don't run `make deploy-api` or `make deploy-web` from this tree** until w5-prod-plan §10
   step 2 (tagged revision, no traffic) and step 6 (demo_templates seeded into `(default)` and
   smoked) are done. Either target ships templates on, and the picker would call a route whose data
   isn't in prod yet.
2. **The §10 rollout builds web with explicit commands, not `make deploy-web`.** Pass
   `VITE_DEMO_TEMPLATES=1` (and `VITE_MEDIA_VIDEO=true`) on both `pnpm --filter web build` lines
   (steps 4 and 8). The `[…]` brackets there are now required, not optional.
3. Step 2's env file is a scratch copy of this `deploy.env.yaml`, with the prodcheck preview
   origin added to CORS_ORIGINS for the tagged revision only. Don't commit that origin:
   `test_deploy_env.py` pins CORS to the hosting sites plus the extension.
4. **Rollback:** sending traffic back to `readlayer-api-00044-j7z` should come with a revert of
   this commit's `deploy.env.yaml` change (and the Makefile flag line, if web is rolled back too),
   so main matches prod again.
5. MODEL_PRICE_OVERRIDES for Hydrogen is still **UNCONFIRMED**. Check it against the Vertex SKU on
   the first bill; if the real price is higher, the $8 guard undercounts.
6. Stale comments in the staging env file `tools/finals/deploy.finals.env.yaml`. Not edited here,
   because the file is the integrator's; comment-only, values unchanged:
   - TRANSLATE_ENABLED: "Production: unset, so off."
   - RECHECK_ENABLED: "Production never sets it."
   - DEMO_GOALS_ENABLED: "Production never sets it."
   - DEMO_TEMPLATES_ENABLED: "Staging only."
7. Also stale: the Makefile comment above `deploy-api` ("Back to 0 after judging"). Min instances
   stays 1 by Sourabh's decision, so it's unchanged here; reword it if wanted.

## Open risks

- From this commit on, `deploy.env.yaml` describes the release, not live prod (item 1 above).
- Restatement keys gain `+cg1` with grounding on, so cold notes regenerate on first view unless
  the warm caches are copied (w5-prod-plan §12 item 2).
- Known gaps going to prod (w5-prod-plan §12 item 11) are unchanged by this stream.
- The README model table still leaves out recheck_points and recheck_compare (MODEL_QUALITY, on in
  prod after this release) and Google Check Grounding. The gap predates this stream; add a row if
  judges will read it.
- Scope note: besides the listed docs, this stream also edited the README model table and three
  stale "never in production" code comments (config.py, recheck/config.py, demoTemplate.ts),
  comment-only and listed in the plan. Revert those hunks if the scope must be strict.
