"""Which elements stick out past the viewport at narrow widths (landing signed out; app pages with a state)."""
import sys
from ux_lib import *

OVER = "() => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1 && e.getBoundingClientRect().width > 0 && getComputedStyle(e).position !== 'fixed').slice(0, 400).map(e => e.tagName + '.' + e.className.toString().slice(0, 40) + ' r=' + Math.round(e.getBoundingClientRect().right) + ' w=' + Math.round(e.getBoundingClientRect().width))"
CLIP = "() => [document.documentElement, document.body, document.getElementById('root')].map(e => e ? getComputedStyle(e).overflowX : '-')"
path = sys.argv[1]
state = os.path.join(HERE, sys.argv[2]) if len(sys.argv) > 2 else None
with sync_playwright() as p:
    b = launch(p)
    for w in [320, 360, 375]:
        ctx = context(b, w, state)
        pg = ctx.new_page()
        pg.goto(URL + path, wait_until="networkidle")
        pg.wait_for_timeout(3000)
        res = pg.evaluate(OVER)
        print("==", w, path, "overflowX", pg.evaluate(CLIP), "count", len(res))
        seen = set()
        for r in res:
            k = r.split(" r=")[0]
            if k in seen:
                continue
            seen.add(k)
            print("   ", r)
            if len(seen) > 25:
                break
        shot(pg, "narrow-" + path.strip("/").replace("/", "_").split("?")[0] + "-" + str(w) or "root")
        ctx.close()
    b.close()
