"""w3-recheck evidence on a local harness: the end-of-article recheck in headless Chrome.

Emulators for Firestore and Auth (no real account, no staging or production write). The key
points and the comparison are LIVE model calls on staging routing (about $0.01 a run; the spend
ledger lands in the emulator, so the cost is read from the API's log lines).

Two stand-ins, both for things this stream doesn't own, applied only inside `api` below:
  - the reader's intent persona is "student" (w3-persona's `intent_persona` field isn't merged);
  - the reader is past their first article and this article is in a goal subject (a fresh
    harness reader has no history, and demo readers can't hold goals).
Everything else is the real code path: the flag, the routes, the policy for a student, the
caches, Check Grounding, the model calls, the web component.

    # 1. emulators (Firestore 8085, Auth 9099)
    JAVA_HOME=~/.sdkman/candidates/java/21.0.12-amzn PATH=$JAVA_HOME/bin:$PATH \
      pnpm exec firebase emulators:start --project demo-readlayer --only firestore,auth
    # 2. graph file + the RBI article (from apps/api/evals/recheck/articles.json)
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api python tools/finals/w3_recheck_shots.py seed
    # 3. the API (live models, emulators) and the web app in emulator mode
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 \
      uv run --project apps/api python tools/finals/w3_recheck_shots.py api
    VITE_USE_EMULATORS=1 pnpm --filter web dev
    # 4. the shots
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api python tools/finals/w3_recheck_shots.py pages
"""

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "shots"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
import cdp  # noqa: E402

W = "http://localhost:5173"
PROJECT = "demo-readlayer"
ARTICLE = "rbi_rates"
TERMS = [("inflation", "c_inflation", "economics"), ("repo rate", "c_repo", "policy")]
SUMMARY = (
    "Economists polled expect the RBI to raise rates, reversing the 2025 cuts. Most expect a "
    "hawkish tone. Inflation forecast upar jayega because crude prices are high. They also "
    "think the RBI will cut its GDP growth forecast."
)
results: dict[str, object] = {}


def record(key: str, value: object) -> None:
    results[key] = value
    print(key, json.dumps(value, default=str)[:300])


def need_emulator() -> None:
    if not os.environ.get("FIRESTORE_EMULATOR_HOST", "").startswith(("127.0.0.1:", "localhost:")):
        raise SystemExit("FIRESTORE_EMULATOR_HOST must point at a local emulator")


def _article() -> dict:
    data = json.loads((ROOT / "apps/api/evals/recheck/articles.json").read_text())
    return next(a for a in data if a["slug"] == ARTICLE)


async def seed() -> None:
    need_emulator()
    from app.graph.models import ConceptGraphFile
    from app.ingest.models import Anchor, ContentDoc, Demand, StoredParagraph
    from app.store.content_repo import FirestoreContentStore
    from tests.test_recs_library import concept

    a = _article()
    concepts = [concept(cid, label.capitalize(), domain) for label, cid, domain in TERMS]
    cdp.OUT.mkdir(parents=True, exist_ok=True)
    graph = ConceptGraphFile(version="w3-recheck-harness", concepts=concepts)
    (cdp.OUT / "graph.json").write_text(graph.model_dump_json())
    paragraphs = [StoredParagraph(id=p["id"], text=p["text"], structure=0.0) for p in a["paragraphs"]]
    demands = []
    for i, (label, cid, _) in enumerate(TERMS):
        for p in paragraphs:
            at = p.text.lower().find(label)
            if at >= 0:
                exact = p.text[at : at + len(label)]
                anchor = Anchor(exact=exact, prefix=p.text[max(0, at - 20) : at],
                                suffix=p.text[at + len(label) : at + len(label) + 20],
                                start=at, end=at + len(label))  # fmt: skip
                demands.append(Demand(id=f"d{i}", paragraph_id=p.id, anchor=anchor, type="concept",
                                      label=exact, target_id=cid, salience=0.9,
                                      explained_in_text=False, zipf=3.0))  # fmt: skip
                break
    doc = ContentDoc(content_id=a["content_id"], url=a["url"], final_url=a["url"], title=a["title"],
                     site=a["site"], source="fetch", fetched_at="2026-11-26T00:00:00Z",
                     published="2026-10-03", paragraphs=paragraphs, demands=demands,
                     demands_dropped=0, llm_calls=[])  # fmt: skip
    await FirestoreContentStore(PROJECT).put(doc)
    record("seeded", {"graph": str(cdp.OUT / "graph.json"), "content_id": a["content_id"], "demands": len(demands)})


def api() -> None:
    """The API on the emulators with live models; the two stand-ins described above."""
    need_emulator()
    env = {
        "ENV": "dev", "GCP_PROJECT": "readlayer-sourabh-26", "FIRESTORE_PROJECT": PROJECT,
        "FIREBASE_PROJECT": PROJECT, "CONCEPTS_URI": str(cdp.OUT / "graph.json"),
        "CORS_ORIGINS": "http://localhost:5173", "VERTEX_LOCATION": "global",
        "MODEL_FAST": "vertex_ai/gemini-3.5-flash-lite", "MODEL_QUALITY": "vertex_ai/gemini-3.8-flash",
        "GROUNDING_CHECK_ENABLED": "true", "RECHECK_ENABLED": "true", "LLM_DAILY_BUDGET_USD": "1",
        "LITELLM_MODE": "PRODUCTION",
    }  # fmt: skip
    os.environ.update(env)
    os.chdir(ROOT / "apps" / "api")
    from dataclasses import replace

    import uvicorn

    from app.recheck import router
    from app.store import reader_repo

    reader_repo.UserProfile.intent_persona = "student"  # stand-in 1
    real = router._reading

    async def reading(doc, ctx):  # stand-in 2
        return replace(await real(doc, ctx), goal_subject=True, first_article=False)

    router._reading = reading
    from app.main import app

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


async def pages() -> None:
    need_emulator()
    a = _article()
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await page.reset_auth(W)
        await page.viewport(1440, 900)
        await page.goto(W + "/", wait=2)
        record("demo started", await page.click_text("button", "Try it as a demo consumer", wait=3))
        for width, dark in ((1440, False), (375, False), (1440, True)):
            theme = "dark" if dark else "light"
            await page.eval(f"localStorage.setItem('readlayer:theme', '{theme}'); 'ok'")
            await page.viewport(width, 900, dark=dark)
            for _ in range(2):  # notes can take a while on a cold harness
                await page.goto(f"{W}/read/{a['content_id']}?persona=newcomer", wait=3)
                if await page.wait_for(".reader__end", timeout=60):
                    break
            else:
                body = await page.eval("document.body.innerText.slice(0, 400)")
                raise SystemExit(f"article end never rendered: {body}")
            await page.eval("document.querySelector('.reader__end').scrollIntoView(); 'ok'")
            got = await page.wait_for(".recheck[data-view=prompt]", timeout=20)
            record(f"prompt:{theme}:{width}", got)
            await page.eval("document.querySelector('.recheck').scrollIntoView({block: 'start'}); 'ok'")
            await asyncio.sleep(0.5)
            await page.shot(f"recheck-prompt-{theme}-{width}")
            await audit(page, f"prompt:{theme}:{width}")
            if (width, dark) != (1440, False) and (width, dark) != (375, False):
                continue
            await page.click_text("button", "Let me try", wait=0.5)
            await page.eval(
                "(() => { const t = document.querySelector('#recheck-text');"
                "const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;"
                f"set.call(t, {json.dumps(SUMMARY)}); t.dispatchEvent(new Event('input', {{bubbles: true}}));"
                " return 'ok'; })()"
            )
            await page.shot(f"recheck-writing-{theme}-{width}")
            await page.click_text("button", "Check", wait=1)
            done = await page.wait_for(".recheck[data-view=result]", timeout=90)
            record(f"result:{theme}:{width}", done)
            text = await page.eval("document.querySelector('.recheck').innerText")
            record(f"result-text:{theme}:{width}", text)
            await page.eval("document.querySelector('.recheck').scrollIntoView({block: 'start'}); 'ok'")
            await asyncio.sleep(0.5)
            await page.shot(f"recheck-result-{theme}-{width}", full=True)
            await audit(page, f"result:{theme}:{width}")
        await page.eval("localStorage.removeItem('readlayer:theme'); 'ok'")
    finally:
        await ws.close()
        cdp.stop()
        (cdp.OUT / "w3-recheck-results.json").write_text(json.dumps(results, indent=1, default=str))


async def audit(page: cdp.Page, name: str) -> None:
    record(f"audit:{name}", await page.audit())


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "seed":
        asyncio.run(seed())
    elif step == "api":
        api()
    elif step == "pages":
        asyncio.run(pages())
    else:
        raise SystemExit(__doc__)
