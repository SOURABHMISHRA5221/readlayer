"""w4-languages (plan R6d): an English reader's pages fetch no script font. $0, no API.

    pnpm --filter web build && (cd apps/web && pnpm exec vite preview --port 4173 --strictPort) &
    uv run --project apps/api python tools/finals/w4_languages_shots/english_pages.py

Chrome runs with every host but 127.0.0.1 unresolvable, so the built app reaches no API (staging or
production) and no third party; pages render their shell and empty/error states. For each route the
page's resource list is checked for `/fonts/scripts/` and the `note-font-*` CSS chunks.
"""

import asyncio
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shots"))
import cdp

PREVIEW = "http://127.0.0.1:4173"
ROUTES = ("/", "/welcome", "/profile", "/privacy", "/for-you")
RESOURCES = "performance.getEntriesByType('resource').map((e) => e.name.replace(location.origin, ''))"


def launch() -> None:
    cdp.OUT.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([cdp.CHROME, "--headless=new", f"--remote-debugging-port={cdp.PORT}",
                      f"--user-data-dir={cdp.PROFILE}", "--no-first-run", "--window-size=1440,900",
                      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "about:blank"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    for _ in range(50):
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{cdp.PORT}/json/version", timeout=1
            )
            return
        except OSError:
            import time

            time.sleep(0.2)
    raise SystemExit("Chrome did not start")


async def run() -> list[dict]:
    launch()
    out = []
    try:
        page, ws = await cdp.open_page()
        await page.viewport(1440)
        for route in ROUTES:
            await page.goto(PREVIEW + route, wait=2.5)
            urls = await page.eval(RESOURCES)
            fonts = [u for u in urls if "/fonts/scripts/" in u or "note-font-" in u]
            out.append({"route": route, "resources": len(urls), "script_fonts": fonts,
                        "shot": await page.shot(f"english{route.replace('/', '-') or '-root'}")})  # fmt: skip
        await ws.close()
    finally:
        cdp.stop()
    return out


def main() -> int:
    out = asyncio.run(run())
    (cdp.OUT / "english_pages.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0 if all(not r["script_fonts"] and r["resources"] for r in out) else 1


if __name__ == "__main__":
    sys.exit(main())
