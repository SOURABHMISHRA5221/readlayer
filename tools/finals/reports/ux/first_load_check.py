"""w4-ux: first-load check of the demo article on staging, per persona, width and theme.

No model calls: it starts the demo (anonymous sign-in + template copy on the staging `finals`
database) and opens an article that is already in the library.

    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 tools/finals/reports/ux/first_load_check.py
"""

import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "https://readlayer-sourabh-26--finals-z8iq0tdm.web.app"
ARTICLE = "25e4b7ff272b0f77e88b456eef49aa1d"
PERSONAS = ["trader", "policy_student", "newcomer"]
COMBOS = [(390, "light"), (390, "dark"), (1440, "light"), (1440, "dark")]
OUT = Path(__file__).parent / "shots" / "first-load"
NOISE = ("favicon", "google-analytics", "googletagmanager")


def watch(page, log):
    page.on("console", lambda m: m.type in ("error", "warning") and log.append(f"console.{m.type}: {m.text[:300]}"))
    page.on("pageerror", lambda e: log.append(f"pageerror: {str(e)[:300]}"))
    page.on("requestfailed", lambda r: not any(n in r.url for n in NOISE)
            and log.append(f"requestfailed: {r.method} {r.url[:160]} {r.failure}"))
    page.on("response", lambda r: r.status >= 400 and not any(n in r.url for n in NOISE)
            and log.append(f"http {r.status}: {r.request.method} {r.url[:160]}"))


async def state(page):
    return await page.evaluate("""() => {
      const main = document.querySelector('main') || document.body;
      const err = document.querySelector('[role=alert], .state-view, .state, .error');
      return {
        url: location.pathname + location.search,
        title: (document.querySelector('h1') || {}).textContent || null,
        marks: document.querySelectorAll('mark, [data-annotation], .rl-mark, .gloss-mark').length,
        alert: err ? err.textContent.trim().slice(0, 200) : null,
        text: main.innerText.trim().slice(0, 160),
      };
    }""")


async def run_persona(browser, key, results):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, color_scheme="light")
    page = await ctx.new_page()
    log = []
    watch(page, log)
    await page.goto(f"{WEB}/?persona={key}", wait_until="networkidle")
    await page.get_by_role("button", name="Try the demo").first.click()
    try:
        await page.wait_for_url(lambda u: "/?" not in u and not u.rstrip("/").endswith(".web.app"), timeout=45000)
    except Exception:
        pass
    await page.wait_for_timeout(6000)
    after_demo = {"url": page.url, "log": list(log)}
    log.clear()
    for width, theme in COMBOS:
        await page.set_viewport_size({"width": width, "height": 900 if width > 400 else 844})
        await page.emulate_media(color_scheme=theme)
        try:
            await page.goto(f"{WEB}/read/{ARTICLE}?persona={key}", wait_until="load", timeout=45000)
        except Exception as e:  # a failed navigation is itself the finding
            log.append(f"goto failed: {str(e)[:200]}")
        await page.wait_for_timeout(8000)
        shot = OUT / f"reader-{key}-{width}-{theme}.png"
        await page.screenshot(path=str(shot))
        results.append({"persona": key, "width": width, "theme": theme, "shot": str(shot),
                        "state": await state(page), "log": list(log)})
        log.clear()
    results.append({"persona": key, "demo_start": after_demo})
    await ctx.close()


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        # Cold: no session at all, straight to the article.
        ctx = await browser.new_context(viewport={"width": 390, "height": 844})
        page = await ctx.new_page()
        log = []
        watch(page, log)
        await page.goto(f"{WEB}/read/{ARTICLE}", wait_until="load")
        await page.wait_for_timeout(8000)
        shot = OUT / "reader-cold-390-light.png"
        await page.screenshot(path=str(shot))
        results.append({"persona": "cold (no session)", "width": 390, "theme": "light", "shot": str(shot),
                        "state": await state(page), "log": log})
        await ctx.close()
        for key in PERSONAS:
            await run_persona(browser, key, results)
        await browser.close()
    (OUT / "results.json").write_text(json.dumps(results, indent=2))
    json.dump(results, sys.stdout, indent=1)


asyncio.run(main())
