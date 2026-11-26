"""w3-persona acceptance shots on a local harness: the onboarding purpose question, the profile's
Learning section, the digest flavours and the reader-page disclaimer, in headless Chrome.
Emulators only: no production read, no staging write, no model call ($0; the API runs with
LLM_DAILY_BUDGET_USD=0 so llm.py refuses any call before it leaves the process). Own ports.

    # 1. emulators (Firestore 8085, Auth 9099; the web app expects 9099)
    JAVA_HOME=~/.sdkman/candidates/java/21.0.12-amzn PATH=$JAVA_HOME/bin:$PATH \
      pnpm exec firebase emulators:start --project demo-readlayer --only firestore,auth
    # 2. the small graph (to $SHOTS_GRAPH) and library articles (to the emulator)
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api python tools/finals/w3_persona_shots.py seed
    # 3. the API on the emulators (8020) and the web app (5193) pointed straight at it
    (cd apps/api && ENV=dev GCP_PROJECT=demo-readlayer FIRESTORE_PROJECT=demo-readlayer \
      FIREBASE_PROJECT=demo-readlayer FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 \
      FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 CONCEPTS_URI=$SHOTS_GRAPH \
      LLM_DAILY_BUDGET_USD=0 DEMO_GOALS_ENABLED=true RATE_GENERAL_ANON_PER_MIN=600 \
      CORS_ORIGINS=http://localhost:5193 uv run fastapi dev app/main.py --port 8020)
    (cd apps/web && VITE_USE_EMULATORS=1 VITE_API_BASE=http://localhost:8020 pnpm exec vite --port 5193)
    # 4. the pages (Chrome debug port 9353)
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 SHOTS_CHROME_PORT=9353 \
      uv run --project apps/api python tools/finals/w3_persona_shots.py pages

    # only the Learning section shots again, merged into results.json: `pages learning`
    # only the three digest shots again, merged the same way: `pages digest`
    # only the demo template picker (web started with VITE_DEMO_TEMPLATES=1): `pages picker`

SHOTS_OUT gets the screenshots and results.json; SHOTS_PROFILE is the throwaway Chrome profile.
"""

import asyncio
import base64
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "shots"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
import cdp  # noqa: E402

cdp.PORT = int(os.environ.get("SHOTS_CHROME_PORT", "9353"))
W = os.environ.get("SHOTS_WEB", "http://localhost:5193")
API = os.environ.get("SHOTS_API", "http://localhost:8020")
GRAPH = Path(os.environ.get("SHOTS_GRAPH", str(cdp.OUT / "graph.json")))
PROJECT = "demo-readlayer"
WIDTHS = (1440, 375)
DISCLAIMER = (
    "Gloss helps you understand what the author is saying. It doesn't determine whether the "
    "information is true or false. Form your own opinions."
)
READER_TEXT = [
    "The Reserve Bank of India held its repo rate on Friday, saying inflation had cooled for a "
    "third month but food prices were still volatile.",
    "Economists polled before the meeting had expected the pause. Several said a cut could come "
    "in February if the monsoon harvest keeps vegetable prices down.",
    "Bond yields eased after the decision, and the rupee was little changed against the dollar.",
]
ARTICLES = [
    # (url, title, site, concept ids, paragraphs or None); the content id is the url's hash
    ("https://mint.example/w3p-rbi-hold", "RBI holds the repo rate as inflation cools", "Mint",
     ["c_repo", "c_inflation"], READER_TEXT),
    ("https://hindu.example/w3p-prices", "Why prices keep rising faster than wages", "The Hindu", ["c_inflation"], None),
    ("https://et.example/w3p-deficit", "Centre holds its fiscal deficit target for the year", "The Economic Times",
     ["c_deficit"], None),
    ("https://guardian.example/w3p-curve", "The yield curve inverts again. Should you worry?", "The Guardian",
     ["c_curve"], None),
]  # fmt: skip
STICKY = ".topbar"
PERSONAS = (("trader", "professional"), ("policy_student", "student"),
            ("newcomer", "self_directed"))  # fmt: skip
# Collects console errors and uncaught exceptions on every page this tab loads.
ERRORS_JS = """window.__errs = []; const _e = console.error.bind(console);
console.error = (...a) => { window.__errs.push(a.map(String).join(' ').slice(0, 300)); _e(...a); };
addEventListener('error', (e) => window.__errs.push('error: ' + e.message));
addEventListener('unhandledrejection', (e) => window.__errs.push('rejection: ' + String(e.reason).slice(0, 300)));"""
# `pages learning` reruns only the Learning section shots, merged into the existing results.
LEARNING_ONLY = sys.argv[2:3] == ["learning"]
# `pages digest` reruns only the three digest shots, the same way.
DIGEST_ONLY = sys.argv[2:3] == ["digest"]
# How the Learning chips are drawn: native inputs hidden, no fieldset border, a check on the
# chosen chip (the welcome page's chip look).
CHIP_STYLE_JS = """(() => { const sec = document.querySelector('.learning'); if (!sec) return null;
  const inputs = [...sec.querySelectorAll('.chip input')];
  const fields = [...sec.querySelectorAll('fieldset')];
  const on = [...sec.querySelectorAll('.chip[data-on=true]')];
  return {chips: inputs.length,
    native_inputs_visible: inputs.filter(i => getComputedStyle(i).opacity !== '0').length,
    fieldset_borders: fields.map(f => getComputedStyle(f).borderTopWidth),
    chosen: on.map(c => c.innerText.trim()),
    chosen_check: on.map(c => getComputedStyle(c, '::before').content),
    chip_radius: inputs[0] ? getComputedStyle(inputs[0].parentElement).borderRadius : null}; })()"""
results: dict[str, object] = {}


def record(key: str, value: object) -> None:
    results[key] = value
    print(f"[{key}]", json.dumps(value, default=str)[:700])


def need_emulator() -> None:
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    if not host.startswith(("127.0.0.1:", "localhost:")):
        raise SystemExit("FIRESTORE_EMULATOR_HOST must point at a local emulator")


# ---------------------------------------------------------------- seed


async def seed() -> None:
    need_emulator()
    from app.graph.models import ConceptGraphFile
    from app.ingest.models import StoredParagraph
    from app.ingest.urls import url_hash
    from app.store.content_repo import FirestoreContentStore
    from tests.test_recs_library import concept, demand, doc

    concepts = [
        concept("c_inflation", "Inflation", "economics", b=-1.0),
        concept("c_deficit", "Fiscal deficit", "policy", b=0.5),
        concept("c_repo", "Repo rate", "policy", b=0.5),
        concept("c_bond", "Bond", "finance", b=1.5),
        concept("c_yield", "Bond yield", "finance", b=1.0, prereqs=["c_bond"]),
        concept("c_curve", "Yield curve", "finance", b=1.5, prereqs=["c_yield"]),
    ]
    GRAPH.parent.mkdir(parents=True, exist_ok=True)
    GRAPH.write_text(
        ConceptGraphFile(version="w3-persona-harness", concepts=concepts).model_dump_json()
    )
    store = FirestoreContentStore(PROJECT)
    for url, title, site, ideas, paragraphs in ARTICLES:
        demands = [demand(str(i), c) for i, c in enumerate(ideas)]
        d = doc(url_hash(url), title, site, demands, url=url)
        if paragraphs:
            # No demands on the reader article: nothing to annotate, so no note is ever asked for.
            d = d.model_copy(update={
                "paragraphs": [StoredParagraph(id=f"p{i}", text=t, structure=0.0)
                               for i, t in enumerate(paragraphs)],
                "demands": [],
            })  # fmt: skip
        await store.put(d)
    record("seeded", {"graph": str(GRAPH), "articles": [url_hash(a[0]) for a in ARTICLES]})


# ---------------------------------------------------------------- helpers


def uid_of(token: str) -> str:
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["user_id"]


async def write_doc(path: str, data: dict, merge: bool = True) -> None:
    from app.store.docstore import FirestoreDocStore

    async def body(t):
        old = (await t.get(path) or {}) if merge else {}
        t.set(path, old | data)

    await FirestoreDocStore(PROJECT).run(body)


async def errors(page: cdp.Page) -> list[str]:
    return await page.eval("window.__errs || []")


async def shot_region(page: cdp.Page, name: str, top_sel: str, bottom_sel: str | None = None,
                      pad: int = 24) -> dict | None:  # fmt: skip
    """Full-width clip from `top_sel`'s top to `bottom_sel`'s (default the same element) bottom,
    at each width; plus axe, horizontal overflow and console errors."""
    out = {}
    for width in WIDTHS:
        await page.viewport(width, 900)
        await asyncio.sleep(0.8)
        rect = await page.eval(f"""(() => {{
          const a = document.querySelector({json.dumps(top_sel)});
          const b = document.querySelector({json.dumps(bottom_sel or top_sel)});
          if (!a || !b) return null;
          const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
          const y = Math.max(0, ra.top + scrollY - {pad});
          return {{x: 0, y, width: document.documentElement.clientWidth,
                   height: rb.bottom + scrollY + {pad} - y}}; }})()""")
        if not rect:
            out[width] = "element missing"
            continue
        # A clip taller than the viewport would paint the sticky top bar mid-image: hide it.
        await page.eval(
            f"document.querySelectorAll({json.dumps(STICKY)}).forEach(e => e.style.visibility = 'hidden'); 'ok'"
        )
        r = await page.send("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                            clip=rect | {"scale": 1})  # fmt: skip
        await page.eval(
            f"document.querySelectorAll({json.dumps(STICKY)}).forEach(e => e.style.visibility = ''); 'ok'"
        )
        cdp.OUT.mkdir(parents=True, exist_ok=True)
        (cdp.OUT / f"{name}-{width}.png").write_bytes(base64.b64decode(r["data"]))
        found = await page.audit()
        out[width] = {"png": f"{name}-{width}.png", "height": round(rect["height"]),
                      "hscroll": found["hscroll"], "axe": found["axe"],
                      "console_errors": await errors(page)}  # fmt: skip
    record(f"shot:{name}", out)
    return out


async def full_shots(page: cdp.Page, name: str, url: str, ready: str) -> None:
    out = {}
    for width in WIDTHS:
        await page.viewport(width, 900)
        await page.goto(url, wait=1.5)
        ok = await page.wait_for(ready)
        await asyncio.sleep(1.0)
        await page.shot(f"{name}-{width}", full=True)
        found = await page.audit()
        out[width] = {"png": f"{name}-{width}.png", "rendered": ok, "hscroll": found["hscroll"],
                      "axe": found["axe"], "console_errors": await errors(page)}  # fmt: skip
    record(f"shot:{name}", out)


# ---------------------------------------------------------------- 1. onboarding


async def onboarding(page: cdp.Page) -> None:
    await page.reset_auth(W)
    await page.viewport(1440, 900)
    await page.goto(W + "/", wait=2)
    await page.eval("window.__rlEmulatorSignIn('w3p-exam@example.test', 'Exam Student'); 'ok'")
    landed = await page.wait_for(".purpose", timeout=25)
    record(
        "onboarding: welcome rendered",
        {"purpose": landed, "path": await page.eval("location.pathname")},
    )
    if not landed:
        record("onboarding: page text", await page.eval("document.body.innerText.slice(0, 500)"))
        return
    record(
        "onboarding: picked exam",
        await page.click_text(".purpose label.chip", "Preparing for an exam", 0.8),
    )
    legends = await page.eval(
        "[...document.querySelectorAll('.purpose legend')].map(l => l.innerText)"
    )
    record("onboarding: purpose legends", legends)
    checked = await page.eval(
        "[...document.querySelectorAll('.purpose input:checked')].map(i => i.parentElement.innerText)"
    )
    record("onboarding: checked", checked)
    await shot_region(page, "onboarding-purpose-exam", ".welcome__panel", ".purpose")

    # Finish screen 1 through the real routes, so the purpose answer is saved and the finish
    # screen's disclaimer shows.
    await page.viewport(1440, 900)
    await page.click_text(".purpose label.chip", "I'm a beginner", 0.4)
    await page.click_text("label.chip", "Finance", 0.3)
    await page.click_text("label.chip", "Read", 0.3)
    await page.click_text("label.chip", "Economics", 0.3)
    await page.eval("document.querySelector('.consent__check input')?.click(); 'ok'")
    await asyncio.sleep(0.3)
    record("onboarding: continue", await page.click_text("button", "Continue", 3))
    learning = await page.api(API, "GET", "/v1/me/learning")
    body = learning["body"] or {}
    record("onboarding: GET /v1/me/learning after screen 1", {
        "status": learning["status"], "persona": body.get("persona"),
        "persona_source": body.get("persona_source"), "student_subtype": body.get("student_subtype"),
        "digest_flavour": body.get("digest_flavour")})  # fmt: skip
    if await page.wait_for(".welcome__disclaimer", timeout=20):
        await shot_region(page, "onboarding-finish-disclaimer", ".welcome__disclaimer", pad=160)
        record(
            "onboarding: finish disclaimer text matches",
            await page.eval("document.querySelector('.welcome__disclaimer').innerText")
            == DISCLAIMER,
        )
    else:
        record(
            "onboarding: finish screen", await page.eval("document.body.innerText.slice(0, 500)")
        )
    record("onboarding: delete reader", (await page.api(API, "DELETE", "/v1/me"))["status"])


# ---------------------------------------------------------------- 2-4. demo reader


async def seed_week(uid: str) -> None:
    """What only time or another stream can produce: last week's totals and a wrong guess."""
    from app.reader.profile import iso_week

    now = datetime.now(UTC)
    await write_doc(
        f"users/{uid}/weekly/{iso_week(now)}", {"words_read": 6200, "annotations_shown": 26}
    )
    await write_doc(f"users/{uid}/weekly/{iso_week(now - timedelta(days=7))}",
                    {"words_read": 4800, "annotations_shown": 41})  # fmt: skip
    await write_doc(f"users/{uid}/events/harness-guess-1",
                    {"type": "guess", "correct": False, "concept_id": "c_yield", "received_at": now})  # fmt: skip


async def demo_reader(page: cdp.Page) -> None:
    await page.reset_auth(W)
    await page.viewport(1440, 900)
    await page.goto(W + "/", wait=2)
    record("demo started", await page.click_text("button", "Try it as a demo consumer", wait=3))
    uid = uid_of(await page.token())
    from app.ingest.urls import url_hash

    saves = [
        (await page.api(API, "PUT", f"/v1/me/saved/{url_hash(a[0])}"))["status"] for a in ARTICLES
    ]
    record("saved (PUT /v1/me/saved)", saves)
    await seed_week(uid)

    for key, intent in PERSONAS:
        fuzzy = await page.api(
            API, "PATCH", f"/v1/me/graph/c_repo?persona={key}", {"state": "unknown"}
        )
        record(f"{key}: not really on c_repo", fuzzy["status"])
        if not DIGEST_ONLY:
            await learning_section(page, key, intent)
        if LEARNING_ONLY:
            continue

        # 3. the digest (a student also gets one idea due on their schedule: "Coming back")
        if intent == "student":
            await seed_due(uid, key)
        digest = await page.api(API, "GET", f"/v1/me/digest?persona={key}")
        b = digest["body"] or {}
        record(f"{key}: GET /v1/me/digest", {
            "status": digest["status"], "flavour": b.get("flavour"), "sections": b.get("sections"),
            "headline": b.get("headline"), "saved_count": (b.get("saved_ready") or {}).get("count"),
            "revisit": b.get("revisit"), "due": b.get("due")})  # fmt: skip
        await full_shots(page, f"digest-{intent}", W + f"/digest?persona={key}", ".digest__title")
        order = await page.eval(
            "[...document.querySelectorAll('.digest__grid .digest__h')].map(h => h.innerText)"
        )
        flavour = await page.eval("document.querySelector('.digest__flavour')?.innerText")
        text = await page.eval("document.body.innerText")
        record(f"{key}: digest page", {
            "flavour_line": flavour, "headings": order,
            "wrong_anywhere": "wrong" in text.lower(),
            "revisit_sub": await page.eval(
                "document.querySelector('#digest-revisit')?.parentElement"
                ".querySelector('.digest__sub')?.innerText ?? null"),
            "idea_meta": await page.eval(
                "[...document.querySelectorAll('.digest__idea')].map(i => i.innerText)")})  # fmt: skip

    # 4. the reader footer
    if LEARNING_ONLY or DIGEST_ONLY:
        record("end demo", (await page.api(API, "DELETE", "/v1/me"))["status"])
        return
    cid = url_hash(ARTICLES[0][0])
    await page.viewport(1440, 900)
    await page.goto(W + f"/read/{cid}?persona=trader", wait=3)
    ok = await page.wait_for(".reader__disclaimer", timeout=30)
    record("reader: disclaimer rendered", ok)
    if ok:
        text = await page.eval("document.querySelector('.reader__disclaimer').innerText")
        count = await page.eval("document.querySelectorAll('[data-testid=disclaimer]').length")
        record("reader: disclaimer", {"matches": text == DISCLAIMER, "count_on_page": count})
        await page.eval("window.scrollTo(0, document.body.scrollHeight); 'ok'")
        await full_shots(
            page, "reader-disclaimer", W + f"/read/{cid}?persona=trader", ".reader__disclaimer"
        )
    else:
        record("reader: page text", await page.eval("document.body.innerText.slice(0, 500)"))
    record("end demo", (await page.api(API, "DELETE", "/v1/me"))["status"])


async def seed_due(uid: str, key: str) -> None:
    """One idea due today on the demo persona's schedule (w3-retention): "still fuzzy" on
    Inflation three days ago puts it in box 1, due a day later."""
    from app.learning import schedule

    then = datetime.now(UTC) - timedelta(days=3)
    state = schedule.record({}, "c_inflation", "still_fuzzy", then)
    await write_doc(f"users/{uid}/schedule/{key}", {"entries": schedule.to_doc(state)},
                    merge=False)  # fmt: skip


async def learning_section(page: cdp.Page, key: str, intent: str) -> None:
    # 2. the Learning section
    await page.viewport(1440, 900)
    await page.goto(W + f"/profile?persona={key}", wait=2.5)
    ok = await page.wait_for(".learning")
    learning = (await page.api(API, "GET", f"/v1/me/learning?persona={key}"))["body"] or {}
    record(f"{key}: GET /v1/me/learning", {
            "rendered": ok, "persona": learning.get("persona"), "source": learning.get("persona_source"),
            "features": [(f["feature"], f["mode"], f["on"]) for f in learning.get("features", [])],
            "exploring_topics": learning.get("exploring_topics"),
            "digest_flavour": learning.get("digest_flavour")})  # fmt: skip
    if intent == "self_directed":
        await page.click_text(".learning__explore label.chip", "Science", 1.0)
        topics = (await page.api(API, "GET", f"/v1/me/learning?persona={key}"))["body"]
        record(f"{key}: picked Science topic", topics.get("exploring_topics"))
    await page.eval("document.querySelector('.learning').scrollIntoView({block: 'start'}); 'ok'")
    await shot_region(page, f"learning-{intent}", ".learning")
    record(f"{key}: chip style", await page.eval(CHIP_STYLE_JS))
    text = await page.eval("document.querySelector('.learning').innerText")
    banned = [
        w for w in ("score", "streak", "mastery", "%", "correct", "wrong") if w in text.lower()
    ]
    record(f"{key}: learning text", {"banned": banned, "head": text[:300]})


# ---------------------------------------------------------------- 2b. drift card


async def drift(page: cdp.Page) -> None:
    await page.reset_auth(W)
    await page.viewport(1440, 900)
    await page.goto(W + "/", wait=2)
    await page.eval("window.__rlEmulatorSignIn('w3p-pro@example.test', 'Pro Reader'); 'ok'")
    await asyncio.sleep(2.5)
    uid = uid_of(await page.token())
    now = datetime.now(UTC)
    await write_doc(f"users/{uid}", {"onboarding_done": True, "field": "finance",
                                     "consent": {"version": "consent-v2", "at": now}})  # fmt: skip
    record(
        "drift: persona professional",
        (await page.api(API, "PATCH", "/v1/me/learning", {"intent_persona": "professional"}))[
            "status"
        ],
    )
    record(
        "drift: know_this on",
        (await page.api(API, "PATCH", "/v1/me/learning", {"overrides": {"know_this": True}}))[
            "status"
        ],
    )
    goal = {"type": "learning", "kind": "concept", "label": "Bond yield", "concept_id": "c_yield",
            "topic": None, "targets": [{"concept_id": "c_yield", "label": "Bond yield"}],
            "created_at": now.isoformat()}  # fmt: skip
    await write_doc(f"users/{uid}/goals/abcdef123456", goal, merge=False)
    learning = (await page.api(API, "GET", "/v1/me/learning"))["body"] or {}
    record("drift: GET /v1/me/learning", {"persona": learning.get("persona"),
                                          "drift_offer": learning.get("drift_offer")})  # fmt: skip
    await page.goto(W + "/profile", wait=3)
    if await page.wait_for(".learning__drift", timeout=20):
        await page.eval(
            "document.querySelector('.learning').scrollIntoView({block: 'start'}); 'ok'"
        )
        await shot_region(page, "learning-drift-professional", ".learning", ".learning__why")
        record("drift: chip style", await page.eval(CHIP_STYLE_JS))
    else:
        record("drift: no card", await page.eval("document.body.innerText.slice(0, 400)"))
    record("drift: delete reader", (await page.api(API, "DELETE", "/v1/me"))["status"])


# ---------------------------------------------------------------- 5. demo template picker


async def overlay_shots(page: cdp.Page, name: str) -> None:
    """The viewport (the overlay is fixed) at each width, light, plus dark at phone width."""
    out = {}
    for width, dark in [(1440, False), (375, False), (375, True)]:
        await page.viewport(width, 900, dark=dark)
        # The app's theme is an attribute (lib/theme.ts), not only the media query.
        theme = json.dumps("dark" if dark else "light")
        await page.eval(f"document.documentElement.dataset.theme = {theme}; 'ok'")
        await asyncio.sleep(0.5)
        png = f"{name}-{width}{'-dark' if dark else ''}"
        await page.shot(png)
        found = await page.audit()
        out[png] = {"hscroll": found["hscroll"], "axe": found["axe"],
                    "console_errors": await errors(page)}  # fmt: skip
    await page.eval("document.documentElement.dataset.theme = 'light'; 'ok'")
    await page.viewport(1440, 900)
    record(f"shot:{name}", out)


LABEL = {"professional": "Professional", "student": "Student", "self_directed": "Explorer"}


async def text_of(page: cdp.Page, selector: str) -> str | None:
    return await page.eval(f"document.querySelector({json.dumps(selector)})?.innerText ?? null")


async def copy_answer(page: cdp.Page, status: int, body: object, hold: bool = False,
                      headers: dict | None = None) -> None:  # fmt: skip
    answer = {"status": status, "body": body, "hold": hold, "headers": headers or {}}
    await page.eval(f"window.__copy = {json.dumps(answer)}; 'ok'")


async def picker(page: cdp.Page) -> None:
    """Landing "View as", Try the demo through the setup overlay (held, slow, landed), the header
    menu, a failed switch and a rate-limited one. The copy route is answered in the page."""
    await page.reset_auth(W)
    await page.viewport(1440, 900)
    await page.goto(W + "/", wait=2)
    await page.wait_for(".lp-side__cols")
    for _, intent in PERSONAS:
        label = LABEL[intent]
        await page.click_text(".lp-demo__toggle [role=radio]", label, wait=0.8)
        record(f"landing why ({label})", await text_of(page, ".lp-demo__why"))
        await shot_region(page, f"picker-landing-{intent}", ".lp-demo__toggle", ".lp-demo__sheet")
    await page.viewport(1440, 900)
    await page.click_text(".lp-demo__toggle [role=radio]", "Professional", wait=0.5)

    # Try the demo as Professional: the copy is held, so the overlay stays up.
    pro = {"template": "professional", "persona": "trader", "intent_persona": "professional",
           "purpose": "keep_up_field"}  # fmt: skip
    await copy_answer(page, 200, pro, hold=True)
    await page.click_text("button", "Try it as a demo consumer", wait=1.5)
    await page.wait_for(".demo-setup[data-visible=true]", timeout=10)
    record("landing: copy request bodies", await page.eval("window.__copyCalls"))
    record("landing: page inert under the overlay",
           await page.eval("document.querySelector('.demo-setup-host').inert"))  # fmt: skip
    await overlay_shots(page, "picker-copying")
    await asyncio.sleep(6.5)
    record("landing: slow line", await text_of(page, ".demo-setup [role=status]"))
    await overlay_shots(page, "picker-slow")
    await page.eval("window.__release(); 'ok'")
    await asyncio.sleep(2)
    record("landing: after the copy", await page.eval(
        "({url: location.search, overlay: !!document.querySelector('.demo-setup'),"
        " inert: document.querySelector('.demo-setup-host').inert})"))  # fmt: skip

    # The header menu, opened fresh at each width (the viewport; the menu hangs off the top bar).
    await page.wait_for("[data-persona-chip]")
    menu = {}
    for width in WIDTHS:
        await page.viewport(width, 900)
        await asyncio.sleep(0.5)
        await page.eval("document.querySelector('[data-persona-chip]').click(); 'ok'")
        await asyncio.sleep(0.6)
        await page.shot(f"picker-menu-{width}")
        found = await page.audit()
        box = await page.eval(
            "(() => { const r = document.querySelector('.persona__menu').getBoundingClientRect();"
            " return [Math.round(r.left), Math.round(r.right)]; })()"
        )
        menu[width] = {"png": f"picker-menu-{width}.png", "menu_left_right": box,
                       "hscroll": found["hscroll"], "axe": found["axe"]}  # fmt: skip
        await page.eval("document.querySelector('[data-persona-chip]').click(); 'ok'")
        await asyncio.sleep(0.3)
    record("shot:picker-menu", menu)
    await page.viewport(1440, 900)
    await page.eval("document.querySelector('[data-persona-chip]').click(); 'ok'")
    await asyncio.sleep(0.5)

    # Switch to Student: the server fails. The URL stays on Professional.
    await copy_answer(page, 503, {"detail": "copy_failed"})
    await page.click_text(".persona__option", "Student", wait=1.5)
    record("switch failed: url", await page.eval("location.search"))
    await overlay_shots(page, "picker-failed")
    await page.click_text(".demo-setup button", "Continue without it", wait=1)
    record("switch failed then Continue: url", await page.eval("location.search"))

    # Switch to Explorer: rate limited.
    await copy_answer(page, 429, {"detail": "too_many"}, headers={"Retry-After": "20"})
    await page.eval("document.querySelector('[data-persona-chip]').click(); 'ok'")
    await asyncio.sleep(0.5)
    await page.click_text(".persona__option", "Explorer", wait=1.5)
    record("switch busy: line", await text_of(page, ".demo-setup [role=alert]"))
    await overlay_shots(page, "picker-busy")
    await page.click_text(".demo-setup button", "Continue without it", wait=1)

    # Switch to Student, landing this time: the page refetches as the Student.
    student = {"template": "student", "persona": "policy_student", "purpose": "studying"}
    await copy_answer(page, 200, student)
    await page.eval("document.querySelector('[data-persona-chip]').click(); 'ok'")
    await asyncio.sleep(0.5)
    await page.click_text(".persona__option", "Student", wait=2)
    record("switch landed", await page.eval(
        "({url: location.search,"
        " chip: document.querySelector('[data-persona-chip]').getAttribute('aria-label'),"
        " focused: document.activeElement?.hasAttribute('data-persona-chip')})"))  # fmt: skip
    await full_shots(page, "picker-after-switch", W + "/?persona=policy_student", ".topbar")
    record("picker: end demo", (await page.api(API, "DELETE", "/v1/me"))["status"])


# Answers the copy route inside the page (local harness only): window.__copy sets the status,
# body and headers; `hold` waits for window.__release(). Everything else goes to the network.
COPY_ROUTE_JS = """(() => { const real = window.fetch.bind(window); window.__copyCalls = [];
  window.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    if (!url.includes('/v1/demo/template')) return real(input, init);
    window.__copyCalls.push(init && init.body);
    if ((window.__copy || {}).hold) await new Promise((r) => { window.__release = r; });
    const c = window.__copy || {status: 404, body: {detail: 'Not Found'}, headers: {}};
    return new Response(JSON.stringify(c.body), {status: c.status,
      headers: Object.assign({'Content-Type': 'application/json'}, c.headers || {})});
  }; })();"""
PICKER_ONLY = sys.argv[2:3] == ["picker"]


async def pages() -> None:
    need_emulator()
    cdp.launch()
    page, ws = await cdp.open_page()
    await page.send("Page.addScriptToEvaluateOnNewDocument", source=ERRORS_JS)
    await page.send("Page.addScriptToEvaluateOnNewDocument", source=COPY_ROUTE_JS)
    try:
        steps = (
            (picker,)
            if PICKER_ONLY
            else (demo_reader, drift)
            if LEARNING_ONLY
            else (demo_reader,)
            if DIGEST_ONLY
            else (onboarding, demo_reader, drift)
        )
        for step in steps:
            try:
                await step(page)
            except Exception as e:  # keep going: one broken step shouldn't lose the others
                record(f"FAILED {step.__name__}", repr(e)[:500])
    finally:
        cdp.OUT.mkdir(parents=True, exist_ok=True)
        path = cdp.OUT / "results.json"
        partial = LEARNING_ONLY or DIGEST_ONLY or PICKER_ONLY
        old = json.loads(path.read_text()) if partial and path.exists() else {}
        path.write_text(json.dumps(old | results, indent=2, default=str) + "\n")
        await ws.close()
        cdp.stop()


if __name__ == "__main__":
    {"seed": lambda: asyncio.run(seed()), "pages": lambda: asyncio.run(pages())}[sys.argv[1]]()
