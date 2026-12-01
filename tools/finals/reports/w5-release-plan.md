# w5-release plan: code and config for promoting finals to production

Stream: w5-release (worktree branch). Source: w5-prod-plan.md §2, §7 and §12 item 10, with
Sourabh's approved settings (2 Dec). No cloud commands, no deploys, no push, no remotes. No model
calls: cost $0.

## Approved settings (Sourabh)
MODEL_WRITER Hydrogen; MODEL_JUDGE 3.8 Flash, explicit; MODEL_PRICE_OVERRIDES same as staging;
GROUNDING_CHECK_ENABLED, TRANSLATE_ENABLED, RECHECK_ENABLED on; LLM_REASONING_EFFORT gains
`"translate": "low"`; DEMO_TEMPLATES_ENABLED and DEMO_GOALS_ENABLED on (templates seeded into prod);
no FIRESTORE_DATABASE and no RATE_* lines; LLM_DAILY_BUDGET_USD 8, MEDIA_DAILY_BUDGET_USD 3; min
instances 1.

## Changes

1. **`apps/api/deploy.env.yaml`** (names from `app/config.py`, `app/recheck/config.py`).
   FINALS MODE (CLAUDE.local.md) says this file "stays exactly as production has it"; Sourabh
   approved changing it for the release on 2 Dec (w5-prod-plan §7, "Edit" = this file on
   release/finals). From this commit on the file no longer matches live revision 00044-j7z: a
   `make deploy-api` from this tree would ship the new env, templates on, before seeding. The
   report says so (see Hand-over).
   - add `MODEL_WRITER: vertex_ai/gemini-4-hydrogen` and `MODEL_JUDGE: vertex_ai/gemini-3.8-flash`
     after MODEL_QUALITY (same values as staging);
   - add `MODEL_PRICE_OVERRIDES: '{"vertex_ai/gemini-4-hydrogen": [1.5e-6, 7.5e-6]}'`, marked
     UNCONFIRMED for Vertex as on staging;
   - `LLM_REASONING_EFFORT` gains `"translate": "low"`; the existing comment stays, one line added;
   - add `TRANSLATE_ENABLED`, `GROUNDING_CHECK_ENABLED`, `RECHECK_ENABLED`, `DEMO_GOALS_ENABLED`,
     `DEMO_TEMPLATES_ENABLED` = `"true"`, each with a one-line comment;
   - every other key byte-identical (CORS_ORIGINS, budgets 8 and 3, growth caps, FEED_JOB_*, media).
   - no FIRESTORE_DATABASE, no RATE_*. Min instances already 1 in `make deploy-api`: no change.
2. **`apps/api/evals/report.py`**: `SERVED_EFFORT` gains `"translate": "low"` so
   `test_served_thinking_levels_are_valid_and_match_the_eval_report` holds. `experimental()` only
   compares tasks present in a run's meta, so old runs (no translate key) stay non-experimental.
3. **Guard test** in `apps/api/tests/test_deploy_env.py`, reusing `_settings` and `MODEL_KEYS`
   from `test_finals_env.py` (factored to take an env dict; imported, not copied): the production
   env (a) prices every Gemini 4 model it names, (b) routes restate, explain and translate to
   `[Hydrogen, MODEL_FAST]` at effort "low", and verify, verify_background, verify_translation,
   link_confirm and transcribe to 3.8 Flash first, with MODEL_JUDGE pinned to 3.8 Flash, (c) sets no
   FIRESTORE_DATABASE and no RATE_* key, (d) keeps LLM_DAILY_BUDGET_USD 8 and
   MEDIA_DAILY_BUDGET_USD 3, (e) turns the five feature flags on.
4. **`.gitignore`**: add `tools/finals/reports/ux/shots/` with a comment. (Does not remove the
   tracked files; the history-rewrite step does that.)
5. **Web prod build carries VITE_DEMO_TEMPLATES=1.** Web has no tracked `.env.production`
   (`.gitignore` ignores `.env.*`; only the extension has an exception), and `make deploy-web`
   already derives VITE_MEDIA_VIDEO from `deploy.env.yaml`. Same pattern: `deploy-web` reads
   `DEMO_TEMPLATES_ENABLED` from `apps/api/deploy.env.yaml` and always passes
   `VITE_DEMO_TEMPLATES="$$tpl"` (`1` when "true", empty otherwise), echoed next to
   VITE_MEDIA_VIDEO. Process env beats `.env*` files in Vite, so the explicit empty value also stops
   a stray value in a gitignored `.env*.local` from overriding it. One source of truth, so the web never offers
   templates the API refuses. `.env.production.local` and secrets untouched.
   The rollout in w5-prod-plan §10 builds with explicit commands, not `make deploy-web`: the
   report tells the integrator to pass `VITE_DEMO_TEMPLATES=1` there (already in §10 as `[…]`).
6. **Docs drift (factual lines only):**
   - CLAUDE.md Stack bullet: add `MODEL_WRITER` (explanation drafts, Gemini 4 Hydrogen in prod) and
     `MODEL_JUDGE` (verifier, Gemini 3.8 Flash), and narrow MODEL_QUALITY's description
     accordingly. No rule or process text changes.
   - README env table: Models row gains `MODEL_WRITER` and `LLM_REASONING_EFFORT`; a Features row
     lists `TRANSLATE_ENABLED`, `GROUNDING_CHECK_ENABLED`, `RECHECK_ENABLED`, `DEMO_TEMPLATES_ENABLED`,
     `DEMO_GOALS_ENABLED`; Web row gains `VITE_DEMO_TEMPLATES` (from `make deploy-web`). README model
     table: the `explain`/`restate` row says Gemini 4 Hydrogen (low thinking, Flash-Lite fallback);
     a new row covers `translate`, `preread_questions` and `why_followup` (the writer model,
     Hydrogen, Flash-Lite fallback; translate at low thinking); the judge row says MODEL_JUDGE is
     set explicitly to 3.8 Flash and adds `verify_translation`, `question_check`, `why_select`.
   - `apps/api/.env.example`: add `MODEL_WRITER=` with a placeholder comment (empty =
     MODEL_QUALITY; production uses Hydrogen); give MODEL_JUDGE's comment the production value;
     the five feature flags as commented lines (default off locally; production turns them on).
   - Stale code comments, comment-only: `app/config.py` (demo goals/templates "never in production"),
     `app/recheck/config.py` docstring, `apps/web/src/lib/demoTemplate.ts` ("only on staging").
   - The staging env file (`tools/finals/deploy.finals.env.yaml`) has the same stale "production
     never sets it" comments on TRANSLATE, RECHECK, DEMO_GOALS and DEMO_TEMPLATES. That file is the
     integrator's (FINALS MODE), so it is NOT edited here; the report lists the four lines.
7. Not done here (separate history-rewrite step): trimming eval data, redacting emails, removing
   screenshots.

## Acceptance checks (run from the worktree)
- `cd apps/api && uv run pytest -q` all pass, except the known weekday-dependent
  `test_demo_templates.py::test_a_copy_replaces_the_visitors_session_and_end_demo_removes_it`;
  `test_deploy_env.py` and `test_finals_env.py` pass. `uv run ruff check .` and
  `uv run ruff format --check` on changed files clean.
- `pnpm -r typecheck`, `pnpm --filter web test -- --run`, `pnpm --filter web build`.
- `make -n deploy-web` is not run (deploy-guard calls gcloud); instead the shell that derives the
  flag is run alone against deploy.env.yaml (prints `1`) and a copy with the line removed (prints
  an empty string).
- `yaml.safe_load(deploy.env.yaml)` diffed against `git show HEAD:apps/api/deploy.env.yaml`: only
  the 8 added keys and the changed LLM_REASONING_EFFORT differ.

## Hand-over
Commit `Fw5-release: <summary>`; report `tools/finals/reports/w5-release.md` with the final prod
env table, diff summary, tests, and the integrator's deploy-time items (explicit
VITE_DEMO_TEMPLATES=1 in the §10 builds; seed templates before traffic; scratch CORS copy for the
tagged revision; price override still UNCONFIRMED). It also says: (a) don't run `make deploy-api`
or `make deploy-web` from this tree until w5-prod-plan §10 steps 2 and 6 are done; (b) rolling the
API back to 00044 also means reverting this commit's deploy.env.yaml change so main matches prod.
