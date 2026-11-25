# w3-persona: the persona layer every other wave 3 stream builds on

Read `tools/finals/persona_spec.md` first; it is the product spec. Deadline: hand over by
28 Nov 18:00 IST. Model calls: none expected.

## Milestone 0 (first, within about 2 hours): the policy module
Commit it alone as `Fw3-persona: policy module`, then say "POLICY READY" so the integrator can
merge it early; every other wave 3 stream codes against it.
`apps/api/app/reader/persona_policy.py` (pure, no I/O):
```python
Persona = Literal["professional", "student", "self_directed"]
Feature = Literal["still_fuzzy", "preread_questions", "try_first", "why_true", "recheck",
                  "self_rating", "spaced_repetition", "know_this", "goal_suggestions",
                  "growth_view", "digest"]
Mode = Literal["default", "optional", "on_demand", "not_relevant"]
DEFAULT_PERSONA: Persona = "self_directed"
def mode(persona: Persona, feature: Feature) -> Mode
def enabled(persona: Persona, feature: Feature, overrides: Mapping[str, bool] | None = None,
            exploring: bool = False) -> bool   # overrides = the reader's own on/off choices
def cap(persona: Persona, feature: Feature) -> int   # per article; 0 = none
def digest_flavour(persona: Persona) -> Literal["catch_up", "revision", "exploration"]
```
The matrix in the spec is the truth table; test every cell.

## Then
- Purpose question in onboarding (web and extension popup if it has onboarding), student
  familiarity follow-up, stored as `intent_persona` and `student_subtype` on the reader profile.
  Changeable from the profile. Covered by export and delete.
- One "Learning" settings page: every feature from the matrix that is not "everyone", with its
  on/off for this reader, plus "Pause all learning prompts". Overrides stored per reader.
- Deeper exploration mode: a per-topic toggle for self-directed readers.
- Persona drift suggestion: a professional who switches on Know this? and accepts a goal is asked
  once whether to use the self-directed layer. Never switch silently.
- Weekly digest by persona: order and sections from `digest_flavour` (catch-up has no revision
  items). Read due ideas from w3-retention's `app.learning.schedule.due(...)` when present; until it
  merges, leave the revision section empty.
- The disclaimer, exact copy from the spec, once per article view (reader page footer) and on the
  onboarding finish screen.
- Wire the existing features to the policy: guess-first (`scoring/guess.py`) and Know this? use
  `enabled` and `cap`.

## You own
`persona_policy.py`, `reader/onboarding*.py`, `reader/profile.py`, `digest/build.py`, the web
onboarding, profile and settings components, and tests. One-line hooks elsewhere; list them.

## Acceptance
Unit tests for the whole matrix, caps and overrides; API tests for purpose, settings and export or
delete; screenshots of onboarding, the settings page and the three digest flavours.
