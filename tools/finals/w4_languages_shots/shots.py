"""w4-languages rendering check (brief step 5, plan R6/R7). Dev tooling, not shipped. $0: no API,
no model call, no network beyond 127.0.0.1. The notes are verified translations from the gate
results files; the card and chooser are the real annotator and the real NoteLanguage component.

    uv run --project apps/api python tools/finals/w4_languages_shots/shots.py \
        zh-CN=<results.json> ms=<results.json> ta=<results.json>

Per language: the card at 390 and 1440 px, light and dark, in the web app's tokens (the note's
font CSS added only when the note arrives, as noteFonts.ts does), "Show in English" once, and the
card with ANNOTATOR_CSS + the extension's tokens only (what the extension injects; no web font).
Plus the chooser (profile and onboarding variants) at 390 and 1440, light and dark, and a Tamil
glyph line (two-part vowels and conjuncts) through the trimmed font. SHOTS_OUT gets the PNGs and
results.json with: clipping, line height, the fonts Chrome actually used
(CSS.getPlatformFontsForNode) and the page's resource list.
"""

import asyncio
import html
import json
import os
import shutil
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools" / "shots"))
sys.path.insert(0, str(ROOT / "apps" / "api"))
import cdp
from app.reader import languages

PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
# The built pages, bundles and fonts: never inside SHOTS_OUT (that folder is committed evidence).
SITE = Path(os.environ.get("SHOTS_SITE", "/tmp/gloss-w4-languages-site"))
WIDTHS = (390, 1440)
FONT_CSS = {
    "ta": "css/note-font-ta.css",
    "zh-CN": "css/note-font-zh.css",
}  # Malay: Latin, none
# Harness-only line (not a note): vowel signs ி ீ ு ூ, two-part vowels ொ ோ ௌ, conjuncts க்ஷ ஸ்ரீ.
TAMIL_GLYPHS = "க்ஷேமம், ஸ்ரீ, கொடு, கோடி, கௌரவம், கிளி, கீழே, குடை, கூடு."

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>if (location.search.includes("dark")) document.documentElement.dataset.theme = "dark";</script>
<link rel="stylesheet" href="css/{tokens}.css">{extra}
<style>body {{ margin: 0; background: var(--rl-paper, #fff); color: var(--rl-ink, #1c1b19);
font: 18px/1.6 Georgia, serif; }} main {{ max-width: 680px; margin: 40px auto; padding: 0 16px; }}</style>
<script>{data}</script></head><body><main id="root">{body}</main><script src="{js}"></script></body></html>
"""


def build_site() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", str(HERE / "build.mjs"), str(SITE)], check=True, cwd=ROOT)
    css = SITE / "css"
    css.mkdir(exist_ok=True)
    for name in ("note-font-ta.css", "note-font-zh.css"):
        shutil.copy(ROOT / "apps/web/src/styles" / name, css / name)
    shutil.copy(ROOT / "apps/web/src/styles/tokens.css", css / "web-tokens.css")
    shutil.copy(ROOT / "apps/extension/src/tokens.css", css / "ext-tokens.css")
    shutil.copytree(
        ROOT / "apps/web/public/fonts/scripts",
        SITE / "fonts/scripts",
        dirs_exist_ok=True,
    )


def serve() -> None:
    handler = partial(SimpleHTTPRequestHandler, directory=str(SITE))
    handler.log_message = lambda *a, **k: None  # type: ignore[method-assign]
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever,
                     daemon=True).start()  # fmt: skip


# ---------------------------------------------------------------- fixtures from gate results


def pick(rows: list[dict], lang: str) -> tuple[str, dict, dict]:
    """The first good case with both its restatement and its Background verified."""
    by = {
        (r["id"], r["part"]): r
        for r in rows
        if r["kind"] == "good" and r["language"] == lang
    }
    for (cid, part), r in sorted(by.items()):
        bg = by.get((cid, "background"))
        if part == "restatement" and r["verified"] and bg and bg["verified"]:
            return cid, r, bg
    raise SystemExit(f"{lang}: no case with both parts verified")


def note(lang: str, say: dict, bg: dict) -> dict:
    info = languages.LANGUAGES[lang]  # type: ignore[index]
    return {
        "id": "x", "kind": "verified", "author_says": say["text"], "background": bg["text"],
        "author_says_language": info.tag, "background_language": info.tag, "translation": "translated",
        "original": {"author_says": say["english"], "background": bg["english"]},
        "language_label": info.native, "language_code": lang, "language_beta": info.beta,
        "switch_to": "en", "switch_label": "English",
    }  # fmt: skip


def card_page(name: str, case: dict, n: dict, font: str | None, tokens: str) -> str:
    fixture = {
        "note": n, "span": case["span"], "label": case["concept"]["label"],
        "definition": case["concept"]["definition"], "fontCss": font,
    }  # fmt: skip
    body = f'<p data-rl-paragraph="p0">{html.escape(case["paragraph"])}</p>'
    data = "window.__FIXTURE = " + json.dumps(fixture, ensure_ascii=False) + ";"
    (SITE / f"{name}.html").write_text(
        PAGE.format(tokens=tokens, extra="", data=data, body=body, js="card.js"),
        encoding="utf-8",
    )
    return name


def chooser_page(name: str, compact: bool, think: str) -> str:
    offer = languages.on_offer(True)
    data = (f"window.__OFFER = {json.dumps(offer, ensure_ascii=False)}; window.__THINK = "
            f"{json.dumps(think)}; window.__COMPACT = {json.dumps(compact)};")  # fmt: skip
    extra = '<link rel="stylesheet" href="chooser.css">'
    (SITE / f"{name}.html").write_text(
        PAGE.format(
            tokens="web-tokens", extra=extra, data=data, body="", js="chooser.js"
        ),
        encoding="utf-8",
    )
    return name


# ---------------------------------------------------------------- measuring

MEASURE = """(() => {
  const texts = [...document.querySelectorAll('.rl-card__text')].map((el) => {
    const cs = getComputedStyle(el);
    return { lang: el.lang || el.closest('[lang]')?.lang, chars: el.textContent.length,
      clippedY: el.scrollHeight > el.clientHeight + 1, clippedX: el.scrollWidth > el.clientWidth + 1,
      lineHeight: cs.lineHeight, fontSize: cs.fontSize, fontStyle: cs.fontStyle, family: cs.fontFamily };
  });
  const card = document.querySelector('.rl-card, .note-language');
  const r = card.getBoundingClientRect();
  return { texts, box: { w: Math.round(r.width), h: Math.round(r.height), left: Math.round(r.left),
      right: Math.round(r.right) }, offscreenX: r.left < 0 || r.right > innerWidth + 1,
    pageOverflowX: document.documentElement.scrollWidth > innerWidth,
    langLine: document.querySelector('.rl-card__lang')?.innerText ?? null,
    resources: performance.getEntriesByType('resource').map((e) => ({
      url: e.name.replace(location.origin, ''), start: Math.round(e.startTime) })) };
})()"""


async def platform_fonts(page: cdp.Page, selector: str) -> list[dict]:
    doc = await page.send("DOM.getDocument", depth=-1)
    found = await page.send(
        "DOM.querySelector", nodeId=doc["root"]["nodeId"], selector=selector
    )
    if not found.get("nodeId"):
        return []
    fonts = await page.send("CSS.getPlatformFontsForNode", nodeId=found["nodeId"])
    return fonts.get("fonts", [])


async def visit(page: cdp.Page, name: str, width: int, dark: bool, wait: str, lang: str | None,
                click_english: bool = False) -> dict:  # fmt: skip
    await page.viewport(width, 900, dark=dark)
    await page.goto(f"{BASE}/{name}.html{'?dark' if dark else ''}", wait=0.4)
    if not await page.wait_for(wait):
        return {"name": name, "error": f"{wait} never appeared"}
    await page.eval("document.fonts.ready.then(() => true)")
    await asyncio.sleep(0.6)
    if click_english:
        await page.eval("document.querySelector('.rl-card__lang-toggle').click()")
        await asyncio.sleep(0.4)
    out = {"name": name, "width": width, "dark": dark, **(await page.eval(MEASURE))}
    if lang:
        out["platform_fonts"] = await platform_fonts(
            page, f'.rl-card__text[lang="{lang}"]'
        )
    shot = f"{name}-{width}-{'dark' if dark else 'light'}{'-english' if click_english else ''}"
    out["shot"] = await page.shot(shot)
    return out


async def run(results: dict[str, Path]) -> list[dict]:
    out: list[dict] = []
    cases = {c["id"]: c for c in _load_good()}
    pages: list[tuple] = []
    for lang, path in results.items():
        rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
        cid, say, bg = pick(rows, lang)
        n = note(lang, say, bg)
        tag = languages.LANGUAGES[lang].tag  # type: ignore[index]
        web = card_page(f"card-{lang}", cases[cid], n, FONT_CSS.get(lang), "web-tokens")
        ext = card_page(f"ext-{lang}", cases[cid], n, None, "ext-tokens")
        pages += [(web, w, d, ".rl-card .rl-card__text", tag, False) for w in WIDTHS
                  for d in (False, True)]  # fmt: skip
        pages.append((web, 1440, False, ".rl-card .rl-card__text", tag, True))
        pages += [
            (ext, w, w == 390, ".rl-card .rl-card__text", tag, False) for w in WIDTHS
        ]
        out.append({"language": lang, "case": cid, "source": path.name})
        if lang == "ta":
            glyph = card_page("card-ta-glyphs", cases[cid], {**n, "background": TAMIL_GLYPHS},
                              FONT_CSS["ta"], "web-tokens")  # fmt: skip
            pages.append((glyph, 390, False, ".rl-card .rl-card__text", tag, False))
    english = card_page("card-en", cases["G05"], {
        "id": "x", "kind": "verified", "author_says": cases["G05"]["card"]["author_says"],
        "background": cases["G05"]["card"]["background"]}, None, "web-tokens")  # fmt: skip
    pages.append((english, 1440, False, ".rl-card .rl-card__text", None, False))
    for compact in (False, True):
        name = chooser_page(f"chooser{'-onboarding' if compact else ''}", compact, "ta")
        pages += [(name, w, d, ".note-language__chip", None, False) for w in WIDTHS
                  for d in (False, True)]  # fmt: skip
    cdp.launch()
    try:
        page, ws = await cdp.open_page()
        await page.send("DOM.enable")
        await page.send("CSS.enable")
        for name, w, d, wait, lang, eng in pages:
            out.append(await visit(page, name, w, d, wait, lang, eng))
        await ws.close()
    finally:
        cdp.stop()
    return out


def _load_good() -> list[dict]:
    import yaml

    return yaml.safe_load(
        (ROOT / "apps/api/evals/cases/faithfulness_good.yaml").read_text("utf-8")
    )


def main() -> int:
    results = {k: Path(v) for k, v in (a.split("=", 1) for a in sys.argv[1:])}
    if not results or any(k not in languages.LANGUAGES for k in results):
        raise SystemExit(__doc__)
    build_site()
    serve()
    out = asyncio.run(run(results))
    (cdp.OUT / "results.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    )
    print(json.dumps([{k: v for k, v in r.items() if k != "resources"} for r in out], indent=1,
                     ensure_ascii=False)[:6000])  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
