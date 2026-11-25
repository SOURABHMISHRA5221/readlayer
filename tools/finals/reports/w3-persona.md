# w3-persona report (in progress)

Plan and reviewer rounds: `tools/finals/reports/w3-persona-plan.md`.

## Questions for Sourabh
1. **Pause.** "Pause all learning prompts" is a NEW field `prompts_paused` (stops prompts, reading
   still counts). The existing `learning_paused` (also stops recording) is unchanged.
   `persona_policy.policy_inputs` treats either as pause. Easy to fold into one if you prefer.
2. **Caps not in the spec** (chosen by w3-persona, all in `persona_policy._CAPS`): know_this
   professional 1 (when switched on), try_first self-directed 2 (deeper exploration),
   preread_questions 3, why_true suggestion chips 2 (professional 0), recheck 1, self_rating 3 per
   visit.
3. **Know this? cap.** The scorer shows at most one Know this? per article view (DESIGN §6.5), so
   the student cap of 3 is effectively 1 until the scorer and reader UI take several prompts.

## Commits
- 9087f0f `Fw3-persona: policy module` and 7545c8c `policy_inputs helper` (merged as abc57c7;
  w3-reasoning merged both by SHA: never rewrite them).
- 2c2608c `profile fields and learning settings API`.

## What changed
### Milestone 0: `app/reader/persona_policy.py` (pure)
The matrix, `mode`, `enabled`, `may_prompt`, `cap`, `default_on`, `digest_flavour`,
`settings_features`, `coerce_persona`, `policy_inputs(user, demo_persona, domain)`, `DEMO_INTENT`
(trader professional, policy_student student, newcomer self_directed), gate constants.

### Milestone 1: profile fields and `/v1/me/learning`
- `UserProfile` (store/reader_repo.py, one additive block + two tolerant validators):
  `intent_persona`, `student_subtype`, `learning_overrides`, `prompts_paused`, `exploring_topics`,
  `persona_drift_asked`. Junk stored values read as unanswered, never a failed load.
- `app/store/learning_repo.py`: `update_learning`, `set_override` (the one write path).
- `app/reader/onboarding_purpose.py`: six purpose answers -> persona, subtypes, patch validation,
  drift rule.
- `app/me/learning.py`: GET/PATCH `/v1/me/learning`.
- Settings toggles: `on` = the reader's choice, else `default_on` (default and on_demand are on:
  "available"). Growth's own "open by default" is a separate idea and reads only the override.

## Outside-file edits (one-liners)
- `app/main.py`: import + include of the learning router (2 lines).
- `tests/test_recheck_api.py`: two tests store `intent_persona`/`learning_overrides` on the profile
  doc instead of monkeypatching class attributes the real fields shadow. w3-recheck's d340ea6
  rewrites the same tests; it resolves on its merge.

## Tests and evidence
- M1: pytest 2201 passed / 10 skipped; ruff clean; `make test-emulator` 9 passed (incl.
  `test_learning_emulator.py`).

## Cost
$0 (no model calls).
