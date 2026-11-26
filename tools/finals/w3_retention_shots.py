"""w3-retention evidence on a local harness: Still fuzzy, the due Know this? question, a
professional's resurfaced note and the self-rating panel, in headless Chrome. Emulators only: no
production read, no staging write, no model call ($0: every note is seeded into the emulator's
explanation cache, and the API runs with a zero LLM budget so it could not call one anyway).
The web search keys are blanked too: the API reads apps/api/.env, and without that the Up next
row searches Tavily and YouTube for the seeded concept labels (the first run did, 11 calls).

    # 1. emulators (Firestore 8085, Auth 9099)
    JAVA_HOME=~/.sdkman/candidates/java/21.0.12-amzn PATH=$JAVA_HOME/bin:$PATH \
      pnpm exec firebase emulators:start --project demo-readlayer --only firestore,auth
    # 2. graph, articles, cached notes and demo schedules, written to the emulator
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 GCP_PROJECT=demo-readlayer \
      uv run --project apps/api python tools/finals/w3_retention_shots.py seed
    # 3. the API on the emulators with that graph (zero LLM budget), the web app in emulator mode
    (cd apps/api && ENV=dev GCP_PROJECT=demo-readlayer FIRESTORE_PROJECT=demo-readlayer \
      FIREBASE_PROJECT=demo-readlayer FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 \
      FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 CONCEPTS_URI=$SHOTS_OUT/graph.json \
      LLM_DAILY_BUDGET_USD=0 TAVILY_API_KEY= YOUTUBE_API_KEY= CORS_ORIGINS=http://localhost:5173 \
      uv run fastapi dev app/main.py --port 8000)
    VITE_USE_EMULATORS=1 pnpm --filter web dev
    # 4. the pages
    FIRESTORE_EMULATOR_HOST=127.0.0.1:8085 uv run --project apps/api \
      python tools/finals/w3_retention_shots.py pages

SHOTS_OUT (default /tmp/gloss-shots) gets the screenshots and results.json.
"""

import asyncio
import json
import os
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "shots"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
import cdp  # noqa: E402

W = "http://localhost:5173"
PROJECT = "demo-readlayer"
ARTICLE = "w3retentionrbi0000000000000000001"
OTHER = "w3retentionloans00000000000000002"
FRAMES = {"newcomer": "software", "trader": "cricket", "policy_student": "law"}
BANDS = ("unaware", "heard of", "understands", "can explain")

PARAGRAPHS = [
    "The Reserve Bank of India kept the repo rate unchanged at 6.5% on Friday, and its monetary "
    "policy committee said cuts may come later in the year if inflation keeps easing.",
    "Bond yields fell after the decision. Traders said the central bank's tone suggested it could "
    "ease liquidity conditions, though some analysts expected no move before December.",
    "A cut of 25 basis points would lower the cost of home and car loans, but banks may take "
    "months to pass it on, the governor said.",
]
# (demand id, concept, paragraph index, exact text, salience)
DEMANDS = [
    ("d0", "c_repo", 0, "repo rate", 0.9),
    ("d1", "c_mpc", 0, "monetary policy committee", 0.7),
    ("d2", "c_inflation", 0, "inflation", 0.6),
    ("d3", "c_yield", 1, "Bond yields", 0.8),
    ("d4", "c_liquidity", 1, "liquidity", 0.8),
    ("d5", "c_bps", 2, "basis points", 0.8),
]
CONCEPTS = [
    ("c_repo", "Repo rate", "policy", 0.5,
     "The interest rate at which a central bank lends short-term money to commercial banks."),
    ("c_mpc", "Monetary policy committee", "policy", 0.8,
     "The group inside a central bank that votes on interest rates."),
    ("c_inflation", "Inflation", "economics", -1.0,
     "The general rise in prices, which lowers what a unit of money buys."),
    ("c_bond", "Bond", "finance", 1.5, "A loan an investor makes to a borrower for a fixed time."),
    ("c_yield", "Bond yield", "finance", 1.0, "The yearly return a bond pays its holder."),
    ("c_liquidity", "Liquidity", "finance", 1.0,
     "How easily money can be borrowed or assets turned into cash in the financial system."),
    ("c_bps", "Basis points", "finance", 0.0, "Hundredths of a percentage point."),
]  # fmt: skip
# demand → (normal restatement, normal Background, simpler restatement, simpler Background)
NOTES = {
    "d0": (
        "The RBI kept the repo rate at 6.5% on Friday. Its monetary policy committee said cuts "
        "may come later this year if inflation keeps easing.",
        "The repo rate is what the central bank charges banks for short loans. Raising it makes "
        "borrowing dearer across the economy; cutting it does the opposite.",
        "On Friday the RBI did not change the repo rate, so it stays at 6.5%. The committee that "
        "sets rates said it may cut later this year, if price rises keep slowing.",
        "Banks sometimes borrow money from the central bank for a few days. The repo rate is the "
        "price they pay for that loan. When it goes down, loans for people usually get cheaper.",
    ),
    "d3": (
        "Bond yields fell after the decision.",
        "A bond's yield is its yearly return. When investors expect lower rates, they pay more "
        "for existing bonds, which pushes yields down.",
        "After the decision, the return on bonds went down.",
        "A bond is a loan you give to a government or a company. The yield is how much you earn "
        "on it each year. It goes down when people expect interest rates to fall.",
    ),
    "d4": (
        "Traders said the central bank's tone suggested it could ease liquidity conditions, though "
        "some analysts expected no move before December.",
        "Liquidity is how easily banks can get cash. A central bank can add liquidity so banks "
        "lend more freely.",
        "Traders said the central bank sounded like it could make it easier for banks to get "
        "money. Some analysts expected no change before December.",
        "Liquidity means how easy it is for banks to get cash when they need it. When there is "
        "more of it, banks find it easier to lend to people and businesses.",
    ),
    "d5": (
        "The governor said a cut of 25 basis points would lower the cost of home and car loans, "
        "but banks may take months to pass it on.",
        "A basis point is a hundredth of a percentage point, so 25 basis points is 0.25%.",
        "The governor said a cut of 25 basis points would make home and car loans cheaper. But he "
        "said banks may take months to do it.",
        "Basis points are a way to talk about very small changes in interest rates. 100 basis "
        "points make one percentage point, so 25 basis points is a quarter of one percent.",
    ),
}

results: dict[str, object] = {}


def record(key: str, value: object) -> None:
    results[key] = value
    print(f"[{key}]", json.dumps(value, default=str)[:700])


def save_results() -> None:
    path = cdp.OUT / "results.json"
    path.write_text(json.dumps(results, indent=2, default=str) + "\n")


def need_emulator() -> None:
    host = os.environ.get("FIRESTORE_EMULATOR_HOST", "")
    if not host.startswith(("127.0.0.1:", "localhost:")):
        raise SystemExit("FIRESTORE_EMULATOR_HOST must point at a local emulator")


# ---------------------------------------------------------------- seed


def _graph():
    from app.graph.graph import ConceptGraph
    from app.graph.models import Concept, ConceptGraphFile

    concepts = [
        Concept(
            id=cid,
            label=label,
            domain=domain,
            definition=definition,
            base_difficulty=b,
            prerequisites=["c_bond"] if cid == "c_yield" else [],
            aliases=[],
            embedding=[1.0, 0.0],
        )  # fmt: skip
        for cid, label, domain, b, definition in CONCEPTS
    ]
    file = ConceptGraphFile(version="w3-retention-harness", concepts=concepts)
    return file, ConceptGraph(file)


def _docs():
    from app.ingest.models import Anchor, ContentDoc, Demand, StoredParagraph

    paragraphs = [
        StoredParagraph(id=f"p{i}", text=t, structure=0.0) for i, t in enumerate(PARAGRAPHS)
    ]
    demands = []
    for did, cid, pi, exact, salience in DEMANDS:
        start = PARAGRAPHS[pi].index(exact)
        prefix = PARAGRAPHS[pi][max(0, start - 20) : start]
        suffix = PARAGRAPHS[pi][start + len(exact) : start + len(exact) + 20]
        anchor = Anchor(
            exact=exact, prefix=prefix, suffix=suffix, start=start, end=start + len(exact)
        )
        demands.append(Demand(id=did, paragraph_id=f"p{pi}", anchor=anchor, type="concept",
                              label=exact, target_id=cid, salience=salience,
                              explained_in_text=False, zipf=3.0))  # fmt: skip

    def doc(cid, title, paras, ds):
        return ContentDoc(
            content_id=cid, url=f"https://{cid}.example", final_url=f"https://{cid}.example",
            title=title, site="Mint", source="fetch", fetched_at="now", published="2026-11-21",
            paragraphs=paras, demands=ds, demands_dropped=0, llm_calls=[],
        )  # fmt: skip

    main = doc(
        ARTICLE, "RBI holds the repo rate and hints at cuts later this year", paragraphs, demands
    )
    other_text = (
        "Home loan rates are likely to stay where they are until banks see a clearer signal."
    )
    other = doc(OTHER, "What the RBI's pause means for your home loan",
                [StoredParagraph(id="p0", text=other_text, structure=0.0)], [])  # fmt: skip
    return main, other


def _cache_entries(main, graph, now):
    """Both notes for every span demand: the normal one at every band for each persona's frame,
    and the simpler one (band unaware, the persona's frame). Same keys the API computes."""
    from app.explain import service
    from app.explain.inputs import span_inputs
    from app.reader.state import ReaderState

    rv, bv = service.restate_version(), service.background_version()
    out: dict[str, dict] = {}
    for demand in main.demands:
        if demand.id not in NOTES:
            continue
        says, bg, s_says, s_bg = NOTES[demand.id]
        base = span_inputs(main, demand, graph, ReaderState(), now, None, "normal")
        assert base is not None

        def entry(part, inputs, version, text):
            doc = {
                "part": part, "kind": "verified", "reason": "verified_first", "verified": True,
                "mode": "span", "content_id": inputs.content_id, "paragraph_id": inputs.paragraph_id,
                "concept_id": inputs.concept_id, "span_hash": inputs.span_hash, "style": inputs.style,
                "prompt_version": version, "models": {"generate": "harness", "verify": "harness"},
                "attempts": 1, "cost_usd": 0.0, "created_at": now,
            }  # fmt: skip
            if part == "restatement":
                return doc | {"author_says": text}
            return doc | {"background": text, "analogy_domain": None, "band": inputs.band,
                          "thinks_in": inputs.thinks_in}  # fmt: skip

        out[base.restate_key(rv)] = entry("restatement", base, rv, says)
        simpler = replace(base, style="simpler", band="unaware")
        out[simpler.restate_key(rv)] = entry("restatement", simpler, rv, s_says)
        for frame in FRAMES.values():
            for band in BANDS:
                b = replace(base, band=band, thinks_in=frame)
                out[b.background_key(bv)] = entry("background", b, bv, bg)
            s = replace(simpler, thinks_in=frame)
            out[s.background_key(bv)] = entry("background", s, bv, s_bg)
    return out


SCHEDULES = {
    # A student back for the next visit: two ideas from the last session, one older idea due for
    # review (fills the self-rating), and Inflation due, to be asked in the article.
    "policy_student": {
        "c_yield": {"box": 1, "due_in_hours": 20, "touched_hours_ago": 2.5, "fuzzy": True},
        "c_bps": {"box": 1, "due_in_hours": 21, "touched_hours_ago": 2},
        "c_bond": {"box": 3, "due_in_hours": -3, "touched_hours_ago": 170},
        "c_inflation": {"box": 2, "due_in_hours": -2, "touched_hours_ago": 75},
    },
    # A professional who tapped Still fuzzy on Liquidity yesterday: it resurfaces as a note.
    "trader": {
        "c_liquidity": {"box": 1, "due_in_hours": -1, "touched_hours_ago": 26, "fuzzy": True},
    },
}


async def seed() -> None:
    need_emulator()
    from app.store.content_repo import FirestoreContentStore
    from app.store.docstore import FirestoreDocStore
    from app.store.explain_repo import ExplainRepo
    from app.store.schedule_repo import template_path

    now = datetime.now(UTC)
    file, graph = _graph()
    cdp.OUT.mkdir(parents=True, exist_ok=True)
    (cdp.OUT / "graph.json").write_text(file.model_dump_json())
    main, other = _docs()
    store = FirestoreContentStore(PROJECT)
    await store.put(main)
    await store.put(other)
    docs = FirestoreDocStore(PROJECT)
    repo = ExplainRepo(docs)
    entries = _cache_entries(main, graph, now)
    for key, doc in entries.items():
        await repo.put(key, doc)

    async def body(t):
        for persona, schedule in SCHEDULES.items():
            t.set(template_path(persona), {"entries": schedule, "seeded_at": now})

    await docs.run(body)
    record("seeded", {"graph": str(cdp.OUT / "graph.json"), "articles": 2,
                      "cached_note_parts": len(entries), "schedules": list(SCHEDULES)})  # fmt: skip


# ---------------------------------------------------------------- the pages


async def open_note(page: cdp.Page, demand_id: str) -> bool:
    await page.eval(f"document.querySelector('[data-rl-id=\"{demand_id}\"]').click(); 'ok'")
    ok = await page.wait_for(".rl-card:not([hidden]) .rl-card__says .rl-card__text:not(:empty)")
    await asyncio.sleep(1.0)  # let the card's entrance and any rail tooltip settle
    return ok


async def tap_fuzzy(page: cdp.Page) -> bool:
    await page.eval("document.querySelector('[data-action=\"still_fuzzy\"]').click(); 'ok'")
    await asyncio.sleep(1.2)
    return (
        await page.eval(
            "document.querySelector('[data-action=\"still_fuzzy\"]').getAttribute('aria-pressed')"
        )
        == "true"
    )


CARD_TEXT_JS = (
    "({title: document.querySelector('.rl-card__title').textContent,"
    " background: document.querySelector('.rl-card__bg .rl-card__text').textContent,"
    " says: document.querySelector('.rl-card__says .rl-card__text').textContent,"
    " pitch: document.querySelector('.rl-card__pitch')?.hidden ? null :"
    "   document.querySelector('.rl-card__pitch')?.textContent,"
    " simpler_button: !!document.querySelector('.rl-btn--depth:not([hidden])') &&"
    "   [...document.querySelectorAll('.rl-btn--depth')].filter(b => !b.hidden).map(b => b.textContent),"
    " actions: [...document.querySelectorAll('.rl-card__actions button')].filter(b => !b.hidden)"
    "   .map(b => b.textContent.trim())})"
)


async def selfrate_shots(page: cdp.Page) -> None:
    for width, dark in ((1440, False), (390, False), (1440, True), (390, True)):
        theme = "dark" if dark else "light"  # the app's own theme switch, not only the media query
        await page.eval(f"localStorage.setItem('readlayer:theme', '{theme}'); 'ok'")
        await page.viewport(width, 900, dark=dark)
        await page.goto(W + "/?persona=policy_student", wait=2)
        ok = await page.wait_for(".selfrate__idea")
        record(f"selfrate:{width}:{'dark' if dark else 'light'}", {"rendered": ok})
        if width == 1440 and not dark:
            record("audit:selfrate", await page.audit())
            record(
                "selfrate ideas",
                await page.eval(
                    "[...document.querySelectorAll('.selfrate__idea')].map(e => e.textContent)"
                ),
            )
        await page.shot(f"selfrate-{width}-{'dark' if dark else 'light'}")
    await page.eval("localStorage.removeItem('readlayer:theme'); 'ok'")
    await page.viewport(1440, 900)


async def pages() -> None:
    need_emulator()
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await page.reset_auth(W)
        await page.viewport(1440, 900)
        await page.goto(W + "/", wait=2)
        record("demo started", await page.click_text("button", "Try it as a demo consumer", wait=3))
        record("library", await page.wait_for(".topbar"))

        # Delayed self-rating on the library page (student, next visit).
        record("GET rating", await page.api(W, "GET", "/v1/learning/rating?persona=policy_student"))
        await selfrate_shots(page)
        await page.goto(W + "/?persona=policy_student", wait=2)
        await page.wait_for(".selfrate__idea")
        await page.eval("document.querySelectorAll('.selfrate__step')[3].click(); 'ok'")  # Mostly
        await asyncio.sleep(0.8)
        record(
            "after one answer",
            await page.eval("document.querySelector('.selfrate__idea')?.textContent"),
        )
        await page.shot("selfrate-second-idea-1440")
        for _ in range(2):
            await page.eval("document.querySelector('.selfrate__step')?.click(); 'ok'")
            await asyncio.sleep(0.8)
        record(
            "done state", await page.eval("document.querySelector('.selfrate--done')?.textContent")
        )
        await page.shot("selfrate-noted-1440")

        # The article as the student: Inflation is due and asked in place (Know this?).
        await page.goto(W + f"/read/{ARTICLE}?persona=policy_student", wait=3)
        await page.wait_for(".rl-mark")
        annotations = await page.api(
            W, "GET", f"/v1/content/{ARTICLE}/annotations?guess=1&persona=policy_student"
        )
        body = annotations.get("body") or {}
        record(
            "student annotations",
            [(a.get("kind"), a.get("concept_id")) for a in body.get("annotations", [])],
        )
        await page.shot("article-student-due-question-1440", full=True)

        # Still fuzzy on a note (desktop): before and after. The student's template knows the repo
        # rate, so their note in this article is Bond yields (d3).
        record("note opened", await open_note(page, "d3"))
        record("card before", await page.eval(CARD_TEXT_JS))
        await page.shot("card-before-still-fuzzy-1440")
        record("audit:card", await page.audit())
        record("still fuzzy pressed", await tap_fuzzy(page))
        record("card after", await page.eval(CARD_TEXT_JS))
        await page.shot("card-simpler-note-1440")

        # Phone: the bottom sheet.
        await page.viewport(390, 844)
        await page.goto(W + f"/read/{ARTICLE}?persona=policy_student", wait=3)
        await page.wait_for(".rl-mark")
        record("phone note opened", await open_note(page, "d3"))
        await page.shot("sheet-before-still-fuzzy-390")
        record("phone still fuzzy pressed", await tap_fuzzy(page))
        record("phone card after", await page.eval(CARD_TEXT_JS))
        await page.shot("sheet-simpler-note-390")
    finally:
        await ws.close()
        cdp.stop()
        save_results()


async def trader() -> None:
    """A professional: yesterday's fuzzy idea (Liquidity) resurfaces as a note, no question. Its
    own step, run a minute after `pages` (that one spends the demo reader's rate allowance)."""
    need_emulator()
    path = cdp.OUT / "results.json"
    results.update(json.loads(path.read_text()) if path.exists() else {})
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        await page.reset_auth(W)
        await page.viewport(1440, 900)
        await page.goto(W + "/", wait=2)
        await page.click_text("button", "Try it as a demo consumer", wait=3)
        await page.goto(W + f"/read/{ARTICLE}?persona=trader", wait=3)
        await page.wait_for(".rl-mark")
        got = await page.api(W, "GET", f"/v1/content/{ARTICLE}/annotations?guess=1&persona=trader")
        body = got.get("body") or {}
        rows = [(a.get("kind"), a.get("concept_id")) for a in body.get("annotations", [])]
        record("trader annotations", {"status": got.get("status"), "annotations": rows})
        rating = await page.api(W, "GET", "/v1/learning/rating?persona=trader")
        record("trader rating ideas (off by default)", rating)
        record(
            "liquidity marked", await page.eval("!!document.querySelector('[data-rl-id=\"d4\"]')")
        )
        await page.eval(
            "document.querySelector('[data-rl-id=\"d4\"]').scrollIntoView({block: 'center'}); 'ok'"
        )
        await page.shot("article-trader-resurfaced-note-1440")
        record("trader note opened", await open_note(page, "d4"))
        await page.shot("card-trader-resurfaced-note-1440")
    finally:
        await ws.close()
        cdp.stop()
        save_results()


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "seed":
        asyncio.run(seed())
    elif step == "pages":
        asyncio.run(pages())
    elif step == "trader":
        asyncio.run(trader())
    else:
        raise SystemExit("usage: w3_retention_shots.py seed|pages|trader")
