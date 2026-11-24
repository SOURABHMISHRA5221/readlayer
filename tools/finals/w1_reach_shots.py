"""w1-reach evidence on a local harness: the digest and share pages in headless Chrome, and
Chrome's own installability verdict for the production build. Emulators only: no production
read, no staging write, no model call ($0).

    # 1. emulators (Firestore 8085, Auth 9099)
    JAVA_HOME=~/.sdkman/candidates/java/21.0.12-amzn PATH=$JAVA_HOME/bin:$PATH \
      pnpm exec firebase emulators:start --project demo-readlayer --only firestore,auth
    # 2. a small graph file and four library articles, written to the emulator
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api python tools/finals/w1_reach_shots.py seed
    # 3. the API on the emulators with that graph, and the web app in emulator mode
    (cd apps/api && ENV=dev GCP_PROJECT=demo-readlayer FIRESTORE_PROJECT=demo-readlayer \
      FIREBASE_PROJECT=demo-readlayer FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 \
      FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 CONCEPTS_URI=$SHOTS_OUT/graph.json \
      CORS_ORIGINS=http://localhost:5173 uv run fastapi dev app/main.py --port 8000)
    VITE_USE_EMULATORS=1 pnpm --filter web dev
    # 4. the pages
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api python tools/finals/w1_reach_shots.py pages
    # 5. installability, against `pnpm --filter web build && pnpm --filter web preview` (4173)
    uv run --project apps/api python tools/finals/w1_reach_shots.py install

SHOTS_OUT (default /tmp/gloss-shots) gets the screenshots and results.json.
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

W = "http://localhost:5173"
PREVIEW = "http://localhost:4173"
PROJECT = "demo-readlayer"
WIDTHS = (320, 768, 1024, 1440)
IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
ARTICLES = [
    # (url, title, site, concept ids)
    ("https://mint.example/why-prices-rise", "Why prices keep rising faster than wages", "Mint",
     ["c_inflation"]),
    ("https://hindu.example/what-25-bps-means", "What a 25 basis point cut means for your loan",
     "The Hindu", ["c_bps", "c_inflation"]),
    ("https://et.example/deficit-target", "Centre holds its fiscal deficit target for the year",
     "The Economic Times", ["c_deficit"]),
    ("https://guardian.example/curve-inverts", "The yield curve inverts again. Should you worry?",
     "The Guardian", ["c_curve"]),
]  # fmt: skip

results: dict[str, object] = {}


def record(key: str, value: object) -> None:
    results[key] = value
    print(f"[{key}]", json.dumps(value, default=str)[:700])


def save_results() -> None:
    path = cdp.OUT / "results.json"
    merged = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps(merged | results, indent=2, default=str) + "\n")


def need_emulator() -> None:
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    if not host.startswith(("127.0.0.1:", "localhost:")):
        raise SystemExit("FIRESTORE_EMULATOR_HOST must point at a local emulator")


# ---------------------------------------------------------------- seed


async def seed() -> None:
    need_emulator()
    from app.graph.models import ConceptGraphFile
    from app.ingest.urls import url_hash
    from app.store.content_repo import FirestoreContentStore
    from tests.test_recs_library import concept, demand, doc

    concepts = [
        concept("c_inflation", "Inflation", "economics", b=-1.0),
        concept("c_bps", "Basis points", "finance", b=0.0),
        concept("c_deficit", "Fiscal deficit", "policy", b=0.5),
        concept("c_repo", "Repo rate", "policy", b=0.5),
        concept("c_bond", "Bond", "finance", b=1.5),
        concept("c_yield", "Bond yield", "finance", b=1.0, prereqs=["c_bond"]),
        concept("c_curve", "Yield curve", "finance", b=1.5, prereqs=["c_yield"]),
    ]
    cdp.OUT.mkdir(parents=True, exist_ok=True)
    graph = ConceptGraphFile(version="w1-reach-harness", concepts=concepts)
    (cdp.OUT / "graph.json").write_text(graph.model_dump_json())
    store = FirestoreContentStore(PROJECT)
    for url, title, site, ideas in ARTICLES:
        demands = [demand(str(i), cid) for i, cid in enumerate(ideas)]
        await store.put(doc(url_hash(url), title, site, demands, url=url))
    record("seeded", {"graph": str(cdp.OUT / "graph.json"), "articles": len(ARTICLES)})


# ---------------------------------------------------------------- the pages


def uid_of(token: str) -> str:
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["user_id"]


async def seed_reader(uid: str) -> None:
    """What only time or the unmerged guess-first stream can produce: last week's totals and a
    wrong guess (w1-learning's contract: an event with type "guess" and correct false)."""
    from app.reader.profile import iso_week
    from app.store.docstore import FirestoreDocStore

    now = datetime.now(UTC)

    async def body(t):
        t.set(f"users/{uid}/weekly/{iso_week(now)}", {"words_read": 6200, "annotations_shown": 26})
        last = {"words_read": 4800, "annotations_shown": 41}
        t.set(f"users/{uid}/weekly/{iso_week(now - timedelta(days=7))}", last)
        guess = {"type": "guess", "correct": False, "concept_id": "c_yield", "received_at": now}
        t.set(f"users/{uid}/events/harness-guess-1", guess)

    await FirestoreDocStore(PROJECT).run(body)


async def audit(page: cdp.Page, name: str) -> None:
    found = await page.audit()
    record(f"audit:{name}", found)


async def digest_shots(page: cdp.Page) -> None:
    for dark in (False, True):
        theme = "dark" if dark else "light"
        await page.eval(f"localStorage.setItem('readlayer:theme', '{theme}'); 'ok'")
        for width in WIDTHS:
            await page.viewport(width, 900, dark=dark)
            await page.goto(W + "/digest", wait=0.6)
            ok = await page.wait_for(".digest__title")
            record(f"digest:{theme}:{width}", {"rendered": ok})
            await asyncio.sleep(0.4)
            await audit(page, f"digest:{theme}:{width}")
            await page.shot(f"digest-{theme}-{width}", full=True)
    await page.eval("localStorage.removeItem('readlayer:theme'); 'ok'")


async def pages() -> None:
    need_emulator()
    from app.ingest.urls import url_hash

    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await page.reset_auth(W)
        await page.viewport(1440, 900)
        await page.goto(W + "/", wait=2)
        record("demo started", await page.click_text("button", "Try it as a demo consumer", wait=3))
        record("library", await page.wait_for(".topbar"))
        uid = uid_of(await page.token())

        # The real routes: save four pieces, and say "Not really" to one idea.
        saves = [
            (await page.api(W, "PUT", f"/v1/me/saved/{url_hash(url)}"))["status"]
            for url, *_ in ARTICLES
        ]
        record("saved", saves)
        fuzzy = await page.api(W, "PATCH", "/v1/me/graph/c_repo", {"state": "unknown"})
        record("not really", fuzzy["status"])
        await seed_reader(uid)

        digest = await page.api(W, "GET", "/v1/me/digest")
        record("GET /v1/me/digest", digest)
        record("GET /v1/me/push", await page.api(W, "GET", "/v1/me/push"))
        # Baseline for the 320px check: pages this stream didn't touch, same shared top bar.
        overflow = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        await page.viewport(320, 900)
        for path in ("/", "/profile"):
            await page.goto(W + path, wait=2)
            record(f"hscroll at 320 on {path} (not this stream's page)", await page.eval(overflow))
        await page.goto(W + "/digest", wait=2)
        widest = await page.eval(
            "Math.max(...[...document.querySelectorAll('.digest__main, .digest__main *')]"
            ".map(e => Math.round(e.getBoundingClientRect().right)))"
        )
        record("digest content right edge at 320", widest)
        await digest_shots(page)

        # Keyboard: the first Tab stops inside the page reach "Build it again".
        await page.viewport(1440, 900)
        await page.goto(W + "/digest", wait=1.5)
        focusable = await page.eval(
            "[...document.querySelectorAll('.digest__main button, .digest__main a')]"
            ".map(e => e.textContent.trim().slice(0, 40) + ':' + e.tabIndex)"
        )
        record("digest focus order", focusable)

        # /share with nothing shared, on Android and with an iPhone's user agent.
        await page.viewport(390, 844)
        await page.goto(W + "/share", wait=1.5)
        record("share empty", await page.eval("document.querySelector('.share__title')?.textContent"))
        await audit(page, "share:390")
        await page.shot("share-empty-390", full=True)
        await page.send("Emulation.setUserAgentOverride", userAgent=IPHONE_UA, platform="iPhone")
        await page.goto(W + "/share", wait=1.5)
        record("share iphone", await page.eval("document.querySelector('.share__note')?.textContent"))
        await page.shot("share-iphone-390", full=True)
        await page.goto(W + "/digest", wait=1.5)
        await page.wait_for(".digest__notify")
        record("digest iphone", await page.eval("document.querySelector('.digest__notify')?.textContent"))
        await page.shot("digest-iphone-390", full=True)
        await page.send("Emulation.setUserAgentOverride", userAgent="")

        # A shared link Gloss already holds: the whole route, share sheet to reader. The other
        # app's title and text ride along and must not survive in the address.
        url, title, *_ = ARTICLES[0]
        query = f"?title=My%20private%20note&text=Look%20at%20this%20{url}"
        await page.goto(W + "/share" + query, wait=3)
        landed = await page.eval("location.pathname + location.search")
        record("share opens", {"landed": landed, "expected": f"/read/{url_hash(url)}", "title": title})
        await page.shot("share-landed-390")
        record("end demo", (await page.api(W, "DELETE", "/v1/me"))["status"])
    finally:
        save_results()
        await ws.close()
        cdp.stop()


# ---------------------------------------------------------------- installability


async def install() -> None:
    """Chrome's own answer for the production build: the manifest it parsed, the errors that
    would stop "Install app" (none expected) and the registered service worker."""
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await page.viewport(390, 844)
        await page.goto(PREVIEW + "/", wait=4)
        manifest = await page.send("Page.getAppManifest")
        record("manifest url", manifest.get("url"))
        record("manifest errors", manifest.get("errors"))
        parsed = json.loads(manifest.get("data") or "{}")
        record("manifest share_target", parsed.get("share_target"))
        errors = await page.send("Page.getInstallabilityErrors")
        record("installability errors", errors.get("installabilityErrors"))
        worker = await page.eval(
            "navigator.serviceWorker.getRegistration().then(r => r ? "
            "{scope: r.scope, script: (r.active || r.waiting || r.installing).scriptURL, "
            "state: (r.active || r.waiting || r.installing).state} : null)"
        )
        record("service worker", worker)
        record("controlled fetch still works", await page.eval(
            "fetch('/manifest.webmanifest').then(r => r.status)"))
    finally:
        save_results()
        await ws.close()
        cdp.stop()


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    steps = {"seed": seed, "pages": pages, "install": install}
    if step not in steps:
        raise SystemExit(f"usage: w1_reach_shots.py {'|'.join(steps)}")
    asyncio.run(steps[step]())
