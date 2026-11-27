# w4-ux follow-up plan: P1-3, P1-10, P1-11 (Cancel) and the integrator's cheap notes

Branch `worktree-w4-ux-2` from `finals` at 95aeaf2 (w4-ux merged). Assigned by the integrator on
27 Nov: the three P1s left from w4-ux are in files this stream owns, but are logic, not CSS, so
they get a plan and plan-reviewer this time. Deadline: hand over by 28 Nov 18:00 IST. Cost: $0
(no model calls; checks use held or stubbed API calls).

**Revision 1** (plan-reviewer REVISE, 6 items): P1-10 clears its error when any new load starts
and keeps a failure visible next to optimistic saves; P1-11 aborts on article change and its
tests use a real AbortError; P1-3 re-measured at laptop-window heights, which **changes the
decision** (see §3); §4 bookkeeping updated.

**Revision 2** (plan-reviewer REVISE on §3 only): traced why the make-room scroll didn't
rescue the low cases. It is a bug (the window closes before the card is capped), so §3 now fixes
that instead of switching to the sheet. Sections 1, 2 and 4 unchanged.

**Revision 3** (plan-reviewer REVISE, 3 items in §3): make-room decides exactly once per open,
after the card is placed and capped (never on a later scroll or resize); tests pin the fast and
slow paths; the demo path at 1440x900 is checked for unexpected scrolls.

## 1. P1-10: a failed Saved load shows as an error, not "Nothing saved yet"

Today `LibraryPage` loads saves with `savedApi.list(...).catch(() => setSaved([]))`, so a failure
looks exactly like an empty list, and `SavedTab` shows "Nothing saved yet" (demo step 4 counts on
8 saves; a hiccup would say they're gone, with no retry).

Change:
- `LibraryPage.tsx`: add `savedError: ApiErrorKind | null` and `savedAttempt: number`.
  - **Every run of the saves effect starts clean:** `setSaved(null)` and `setSavedError(null)` at
    the top, before the request (persona changes, the demo session arriving after a 401 on cold
    start, and retries all re-run it; none may show a stale error).
  - On failure (not an abort): `setSaved([])` (so bookmarks on Topics rows still toggle, as today)
    **and** `setSavedError(errorKind(e))`. Success: `setSaved(items)`.
  - Retry: bump `savedAttempt` (a dependency of the effect), which runs the clean start above.
- `SavedTab.tsx`: new props `error: ApiErrorKind | null` and `onRetry: () => void`.
  - `error` and no items: the existing `StateView` with `ERROR_COPY[error]` and a "Try again" button
    (same markup as the For you tab's error state), not "Nothing saved yet".
  - `error` and items (the reader saved something from Topics after the failed load): the rows,
    with a small `role="alert"` line above them, "Some saved articles didn't load." and a
    "Try again" button wired to `onRetry`.
  - No error: unchanged ("Nothing saved yet" when empty, rows otherwise).
- The tab's count badge is unchanged (it counts what is in the list).
- Tests:
  - `apps/web/test/savedTab.test.tsx` (new): error + no items → error title and "Try again" (not
    "Nothing saved yet"), the button calls `onRetry`; error + items → rows **and** the alert line
    with "Try again"; no error + no items → "Nothing saved yet".
  - `LibraryPage` wiring (the `growOnReopen.test.tsx` fetch-stub pattern): `/v1/me/saved` 500 →
    Saved tab shows the error; Try again → 200 with one item → the row, no error. And: first call
    401, then the persona changes and the second call is held → the tab shows the loading line,
    not the error.

## 2. P1-11: Cancel works while the recheck is checking

Today Cancel (and the textarea) are disabled for the 8 to 50 s check, so the reader can't back out
for up to 60 s.

Change:
- `lib/signals.ts` (new): move `withTimeout(reset, ms)` there from `lib/demoTemplate.ts` (it has
  the Safari < 17.4 fallback for `AbortSignal.any`); `demoTemplate.ts` imports and re-exports it,
  so `demoTemplate.test.ts` and other importers are unchanged. (A shared-file touch in
  w3-persona's file: listed in the report.)
- `recheckApi.check(id, text, persona, signal?)`: the request signal is
  `withTimeout(signal, CHECK_TIMEOUT_MS)` when a signal is given, else the timeout as today.
- `Recheck.tsx`:
  - A `useRef<AbortController | null>`. `check()` aborts any previous controller, creates a new
    one, and after the await updates the view **only if that controller is still the current one
    and not aborted** (so a cancelled check never shows the timeout message, and a late reply from
    a cancelled check never overwrites a newer result).
  - Cancel while checking: abort, back to the writing view **with the text kept**, no error line.
    Cancel outside checking: unchanged (back to the quiet link).
  - **Article change:** `App.tsx` renders `ReaderPage` without a `key`, so the same `Recheck`
    instance survives in-app navigation. The existing effect keyed on `[contentId, persona]` gets
    the cleanup: abort the current controller, reset the view to hidden and the text to empty.
    Unmount runs the same cleanup.
  - The textarea and the mic stay disabled while checking (unchanged); only Cancel is enabled.
- What Cancel does not do: the server may still finish the comparison (its model cost is spent,
  and it counts toward the reader's daily recheck limit, 10 for an anonymous reader); the answer
  is dropped. Nothing is stored either way (privacy unchanged). Report: open risks.
- Tests (`apps/web/test/recheck.test.tsx`): its `serve` stub records `init.signal` and the compare
  reply is held; when the signal aborts, the stub rejects with `DOMException("…", "AbortError")`
  like real `fetch`.
  1. During checking Cancel is enabled; pressing it returns to the writing view with the text
     intact, no `.recheck__error`, no timeout copy, and the request's signal is aborted.
  2. Cancel, then the held reply resolves late: nothing changes.
  3. Cancel, Check again, the second reply arrives, then the first reply arrives late: the second
     result stays.
  4. Start a check, re-render with a new `contentId`, resolve the held reply: nothing from the old
     article shows (view reset).
  5. A timeout still shows the timeout message (existing behaviour, kept).

## 3. P1-3: the popover's make-room scroll never fires (a bug) → fix it, no mode change

Who gets the floating popover: `placement()` returns the sheet below 640 px **and for any touch
tap** (`lastPointer === "touch"`), so a real tablet tap already gets the sheet. The popover only
shows for a mouse or keyboard at 640-1023 px without the margin rail: in practice a half-width
laptop window.

Measured on the w4-ux build (Professional, first note, mark at 30/50/85 % of the viewport;
`after_shots.py p1-3`; pass bar: body ≥ 200 px **and** the Background fully visible):

| Window | 30 % | 50 % | 85 % |
|---|---|---|---|
| 768×1000 | body 528, pass | body 328, Background cut: **below bar** | 591, pass |
| 768×720 | 332, Background cut: **below** | **188**, cut: **below** | 353, pass |
| 1000×720 | 332, cut: **below** | **188**, cut: **below** | 353, pass |

In every run the mark stayed where it was placed (`mark_at` = the placed position): the card's
own make-room scroll (`scrollForRoom()`, `card.ts`), which should bring the term up under the top
bar so the card gets most of the screen, **never fired**. Traced at 768×720, mark mid-screen,
first and warm opens (`dbg_room` trace in the report): the explanation is `ready` at the first
probe, the card is `float`, the body overflows by 336-757 px, `scrollY` never changes.

Cause: `maybeMakeRoom()` runs from `setExplanation()` as soon as the note arrives, which is before
`place()` has capped the card's height (`show()` clears `maxHeight`; the `size` middleware sets it
in the async `place()`). At that moment the body doesn't overflow yet, so `scrollForRoom()`
returns, and `maybeMakeRoom()` then sets `makeRoomUntil = 0` anyway. When `place()` caps the card
and it does overflow, the window is already closed. (Revision 1's 3-second-timeout theory is
ruled out: the note was ready at once, warm or not.)

Decision (revision 2): **fix the make-room window; no mode change, no new option.** Per
plan-reviewer's rule, the sheet is dropped: the popover layout is not at fault, the dead scroll is.
- `packages/annotator/src/card.ts`: a private `placedSinceShow` flag. `show()` sets it to false;
  `place()` sets it to true after the `size` step has capped the height (before it calls
  `maybeMakeRoom()`). `maybeMakeRoom()`:
  - not ready, or no open window, or not float: return (window untouched), as today;
  - ready but **not yet placed and capped**: return and keep the window open (the fast path: the
    note arrived before `place()`);
  - ready and placed: **decide once**: if still inside the window, `scrollForRoom()` (which scrolls
    only if the body overflows); then `makeRoomUntil = 0` whatever happened.
  - So a later re-placement (autoUpdate runs `place()` on every page scroll and resize) never
    scrolls the page: the decision was made at the first capped placement. The slow path is as
    today: `place()` runs while the note is loading and returns on the not-ready check without
    closing the window; the late `setExplanation()` (card already placed) makes the one decision.
  - `scrollForRoom()` unchanged (reduced motion respected). About 8 lines.
- Same component in the extension: this restores the intended behaviour there too (no new
  behaviour), noted in the report. Sheet and sidenote modes untouched; hover peeks untouched
  (`makeRoom` is only set for pinned opens).
- Tests (new `packages/annotator/test/room.test.ts`, float mode in jsdom, `window.scrollBy` spied,
  the body's `scrollHeight`/`clientHeight` stubbed, `place()` re-run through a window `resize`
  that `autoUpdate` listens to):
  1. Fast path: the note is ready before the first capped placement, the body overflows at that
     placement → exactly one scroll; a later resize → no second scroll.
  2. Capped placement with no overflow → no scroll; a later re-placement inside 3 s that does
     overflow → still no scroll (decided once).
  3. Slow path: placed and capped while loading, then the note arrives and the body overflows →
     exactly one scroll.
  4. A hover peek (not pinned) → never a scroll.
  If jsdom can't drive `autoUpdate` this way, the tests use the smallest seam that can (the report
  says which), with the Playwright measurement as the end-to-end evidence.
- Evidence: `after_shots.py p1-3` after the fix: the mark moves up under the top bar and the body
  passes the bar at all nine positions, or the report gives the rows that still don't.
- Demo path unchanged: at 1440x900 (step 10's size), for each persona, open the notes of demo
  steps 2, 6 and 10 (`tools/finals/demo_script.md`); record the mode (expected: sidenote) and that
  `scrollY` doesn't change on open. Any float that scrolls goes in the report for the presenter.
- Report: this restores an M5 behaviour in the extension (on a click, the page may scroll so a note
  that doesn't fit gets room), as well as in the web app's float mode.
- Time box: if P1-3 isn't through milestone-reviewer by about 15:00 IST, revert it and report the
  table and the cause to the integrator.

## 4. The integrator's notes (cheap)

- **Done** (7901de5): the `findings-recheck.md` pointer to 7f8c039 and d993c1b;
  `shots/first-load/results.json` removed and `first_load_check.py` no longer writes it (it stays
  in history at 7278073: noted for the prune).
- A unit test for the P0-1 coverage gate (`apps/web/test/coverageGate.test.tsx`, the
  `growOnReopen` harness) with a mutable demo flag via `vi.hoisted`: `useIsDemo` returns the flag
  and `useSession` returns signed-in with `isDemo` = the flag. Demo: no `/v1/explain/coverage`
  request and no `.coverage`; signed-in and notes present: the request is made.
- `packages/annotator/test/guess.test.ts`: the no-right/wrong regex also on the right-pick test.
- Report correction: the "5xx under parallel load" were 429s from the demo rate limit (integrator:
  Cloud Run logs show no 5xx).

## Checks and hand-over

`pnpm -r typecheck`, web and annotator tests (any changed expectation listed in the report), web
and extension builds; the P1-10, P1-11 and P1-3 flows on the local build at the preview origin (`UX_LOCAL_DIST`): saves call failed by routing,
the compare call held (never sent), popover/sheet measurements; before/after shots.
milestone-reviewer until SHIP. One commit per item, `Fw4-ux: …`. Report: a "Follow-up" section in
`tools/finals/reports/w4-ux.md`. Then READY FOR INTEGRATION.

## Out of scope

P1-16 (cold Explorer card) stays with the integrator (likely the 429s); the P2s.
