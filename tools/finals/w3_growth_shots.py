"""w3-growth evidence on a local harness: the knowledge growth layer under the map for all three
intent personas, in headless Chrome. Emulators only: no production read, no staging write, no
model call ($0). Own ports so it can run beside other streams' harnesses.

    # 1. emulators (Firestore 8085, Auth 9099; the web app expects 9099)
    JAVA_HOME=~/.sdkman/candidates/java/21.0.12-amzn PATH=$JAVA_HOME/bin:$PATH \
      pnpm exec firebase emulators:start --project demo-readlayer --only firestore,auth
    # 2. the small graph
    uv run --project apps/api python tools/finals/w3_growth_shots.py seed
    # 3. the API on the emulators (port 8010) and the web app (5183) pointed straight at it
    (cd apps/api && ENV=dev GCP_PROJECT=demo-readlayer FIRESTORE_PROJECT=demo-readlayer \
      FIREBASE_PROJECT=demo-readlayer FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 \
      FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 CONCEPTS_URI=$SHOTS_OUT/graph.json \
      CORS_ORIGINS=http://localhost:5183 uv run fastapi dev app/main.py --port 8010)
    VITE_USE_EMULATORS=1 VITE_API_BASE=http://localhost:8010 pnpm --filter web exec vite --port 5183
    # 4. the pages
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 \
      uv run --project apps/api python tools/finals/w3_growth_shots.py pages

SHOTS_OUT gets the screenshots and results.json.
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

cdp.PORT = int(os.environ.get("SHOTS_CHROME_PORT", "9343"))  # not the shared 9333
W = os.environ.get("SHOTS_WEB", "http://localhost:5183")
API = os.environ.get("SHOTS_API", "http://localhost:8010")
PROJECT = "demo-readlayer"
WIDTHS = (1440, 375)
results: dict[str, object] = {}

# (id, label, domain, prerequisites): cross-subject links like the real graph's
# (economics→policy 175, economics→finance 184, science→health 56).
CONCEPTS = [
    ("c_inflation", "Inflation", "economics", []),
    ("c_gdp", "GDP", "economics", []),
    ("c_interest_rate", "Interest rate", "economics", []),
    ("c_tariff", "Tariff", "policy", ["c_inflation"]),
    ("c_trade_policy", "Trade policy", "policy", ["c_gdp"]),
    ("c_fiscal_deficit", "Fiscal deficit", "policy", []),
    ("c_bond", "Bond", "finance", ["c_interest_rate"]),
    ("c_bond_yield", "Bond yield", "finance", ["c_bond"]),
    ("c_peer_review", "Peer review", "science", []),
    ("c_clinical_trial", "Clinical trial", "health", ["c_peer_review"]),
]
# (weeks ago, day offset in that week, event type, concept or None, content id)
HISTORY = [
    (7, 1, "explain_opened", "c_inflation", "a1"),
    (7, 1, "explain_opened", "c_gdp", "a1"),
    (7, 2, "paragraph_dwell", None, "a2"),
    (6, 0, "explain_opened", "c_interest_rate", "a3"),
    (6, 2, "knew_this", "c_inflation", "a3"),
    (3, 0, "explain_opened", "c_trade_policy", "a4"),
    (3, 1, "explain_opened", "c_tariff", "a4"),
    (3, 1, "still_fuzzy", "c_tariff", "a4"),
    (2, 0, "explain_opened", "c_bond", "a5"),
    (2, 1, "explain_opened", "c_fiscal_deficit", "a6"),
    (1, 0, "explain_opened", "c_peer_review", "a7"),
    (1, 1, "explain_opened", "c_clinical_trial", "a7"),
    (1, 2, "knew_this", "c_tariff", "a8"),
    (0, 0, "explain_opened", "c_bond_yield", "a9"),
    (0, 0, "still_fuzzy", "c_bond_yield", "a9"),
    (0, 0, "explain_helpful", "c_gdp", "a9"),
]


def record(key: str, value: object) -> None:
    results[key] = value
    print(f"[{key}]", json.dumps(value, default=str)[:700])


def need_emulator() -> None:
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    if not host.startswith(("127.0.0.1:", "localhost:")):
        raise SystemExit("FIRESTORE_EMULATOR_HOST must point at a local emulator")


def seed() -> None:
    from app.graph.models import Concept, ConceptGraphFile

    concepts = [
        Concept(
            id=cid,
            label=label,
            domain=dom,
            definition=f"{label}.",
            base_difficulty=1.0,
            prerequisites=pre,
            embedding=[1.0, 0.0],
            doc_freq=5,
        )  # fmt: skip
        for cid, label, dom, pre in CONCEPTS
    ]
    cdp.OUT.mkdir(parents=True, exist_ok=True)
    graph = ConceptGraphFile(version="w3-growth-harness", concepts=concepts)
    (cdp.OUT / "graph.json").write_text(graph.model_dump_json())
    print("graph:", cdp.OUT / "graph.json")


def uid_of(token: str) -> str:
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["user_id"]


async def write_reader(uid: str, profile: dict, persona: str | None, goal: dict | None = None):
    """What only weeks of reading (and w3-persona's unmerged field) can produce: past events,
    stamped as the integrator's hook will stamp a demo reader's, and the intent persona."""
    from app.store.docstore import FirestoreDocStore

    now = datetime.now(UTC)
    monday = (now - timedelta(days=now.weekday())).replace(hour=9, minute=0, second=0)

    async def body(t):
        doc = await t.get(f"users/{uid}") or {}
        t.set(f"users/{uid}", doc | profile)
        for i, (ago, day, kind, cid, content) in enumerate(HISTORY):
            at = min(monday - timedelta(weeks=ago) + timedelta(days=day, minutes=i), now)
            ev = {"type": kind, "concept_id": cid, "content_id": content, "received_at": at,
                  "at": at, "expire_at": at + timedelta(days=90)}  # fmt: skip
            if persona:
                ev["persona"] = persona
            t.set(f"users/{uid}/events/harness-{persona or 'me'}-{i:02d}", ev)
        if goal:
            t.set(f"users/{uid}/goals/abcdef123456", goal)

    await FirestoreDocStore(PROJECT).run(body)


async def shot_layer(page: cdp.Page, name: str) -> None:
    """The growth layer and a little of the map above it, at each width."""
    for width in WIDTHS:
        await page.viewport(width, 900)
        await asyncio.sleep(0.6)
        rect = await page.eval(
            "(() => { const g = document.querySelector('.growth'); if (!g) return null;"
            " const r = g.getBoundingClientRect(); return {x: 0, y: r.top + scrollY - 24,"
            " width: document.documentElement.clientWidth, height: r.height + 48}; })()"
        )
        if not rect:
            record(f"{name}:{width}", "no growth layer")
            continue
        r = await page.send("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                            clip=rect | {"scale": 1})  # fmt: skip
        cdp.OUT.mkdir(parents=True, exist_ok=True)
        (cdp.OUT / f"{name}-{width}.png").write_bytes(base64.b64decode(r["data"]))
        found = await page.audit()
        record(f"{name}:{width}", {"height": round(rect["height"]), "hscroll": found["hscroll"],
                                   "axe": found["axe"]})  # fmt: skip


async def layer_text(page: cdp.Page) -> str:
    return await page.eval("document.querySelector('.growth')?.innerText ?? ''")


async def demo_reader(page: cdp.Page) -> None:
    await page.reset_auth(W)
    await page.viewport(1440, 900)
    await page.goto(W + "/", wait=2)
    record("demo started", await page.click_text("button", "Try it as a demo consumer", wait=3))
    uid = uid_of(await page.token())
    # A demo reader's intent is their demo persona's (persona_policy.DEMO_INTENT).
    for intent, key in (("self_directed", "newcomer"), ("student", "policy_student"),
                        ("professional", "trader")):  # fmt: skip
        await write_reader(uid, {}, persona=key)
        await page.goto(W + f"/profile?persona={key}", wait=3)
        await page.wait_for(".growth")
        await asyncio.sleep(1.2)
        mode = await page.api(API, "GET", f"/v1/me/growth?part=mode&persona={key}")
        record(f"demo {key} ({intent}) mode", mode["body"])
        if intent == "professional":
            await shot_layer(page, "professional-closed")
            await page.eval("document.querySelector('.growth__summary').click(); 'ok'")
            await page.wait_for(".growth__weeks")
            await asyncio.sleep(0.8)
            await shot_layer(page, "professional-opened")
        else:
            await page.wait_for(".growth__weeks")
            await shot_layer(page, f"demo-{intent}")
        if intent == "self_directed":
            for width in WIDTHS:  # the whole page: the layer sits under the knowledge map
                await page.viewport(width, 900)
                await asyncio.sleep(0.8)
                await page.shot(f"page-self_directed-{width}", full=True)
            await page.eval("localStorage.setItem('readlayer:theme', 'dark'); 'ok'")
            await page.goto(W + "/profile?persona=newcomer", wait=3)
            await page.wait_for(".growth__weeks")
            await asyncio.sleep(1)
            await shot_layer(page, "demo-self_directed-dark")
            await page.eval("localStorage.removeItem('readlayer:theme'); 'ok'")
        text = await layer_text(page)
        banned = [w for w in ("score", "streak", "mastery", "%", "in a row") if w in text.lower()]
        record(f"demo {intent} text", {"chars": len(text), "banned": banned, "head": text[:400]})
    record("end demo", (await page.api(API, "DELETE", "/v1/me"))["status"])


async def signed_in_student(page: cdp.Page) -> None:
    await page.reset_auth(W)
    await page.goto(W + "/", wait=2)
    await page.eval("window.__rlEmulatorSignIn('student@example.test', 'Student'); 'ok'")
    await asyncio.sleep(2.5)
    uid = uid_of(await page.token())
    targets = ["c_gdp", "c_trade_policy", "c_tariff", "c_fiscal_deficit"]
    labels = {cid: label for cid, label, *_ in CONCEPTS}
    goal = {"type": "learning", "kind": "concept", "label": "Trade policy",
            "concept_id": "c_trade_policy", "topic": None,
            "targets": [{"concept_id": c, "label": labels[c]} for c in targets],
            "created_at": datetime.now(UTC).isoformat()}  # fmt: skip
    profile = {"intent_persona": "student", "onboarding_done": True,
               "consent": {"version": "consent-v1", "at": datetime.now(UTC)}}  # fmt: skip
    await write_reader(uid, {"consent": profile["consent"], "onboarding_done": True}, persona=None,
                       goal=goal)  # fmt: skip
    # Two answers through the real route, so the knows edges move as they do in use.
    now = datetime.now(UTC).isoformat()
    events = [{"id": f"harness-knew-{c}", "type": "knew_this", "at": now, "concept_id": c,
               "content_id": "a9"} for c in ("c_gdp", "c_tariff")]  # fmt: skip
    posted = await page.api(API, "POST", "/v1/events", {"events": events})
    record("POST /v1/events knew_this", posted)
    # After the events: until w3-persona adds `intent_persona` to UserProfile, every profile
    # rewrite (an event batch included) drops it. Integration dependency, see the report.
    await write_reader(uid, profile, persona=None, goal=goal)
    await page.goto(W + "/profile", wait=3)
    ok = await page.wait_for(".growth__weeks")
    record("signed-in student layer", ok)
    await asyncio.sleep(1)
    await shot_layer(page, "student-goal")
    record("signed-in student text", (await layer_text(page))[:500])
    record("end signed-in", (await page.api(API, "DELETE", "/v1/me"))["status"])


async def pages() -> None:
    need_emulator()
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await demo_reader(page)
        await signed_in_student(page)
    finally:
        cdp.OUT.mkdir(parents=True, exist_ok=True)
        (cdp.OUT / "results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
        await ws.close()
        cdp.stop()


if __name__ == "__main__":
    {"seed": lambda: seed(), "pages": lambda: asyncio.run(pages())}[sys.argv[1]]()
