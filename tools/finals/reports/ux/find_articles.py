"""List /read/ ids for a search on the Topics tab (no model calls)."""
import sys
from ux_lib import *

q = sys.argv[1]
with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, 1440, os.path.join(HERE, ".state-pro.json"))
    pg = ctx.new_page()
    pg.goto(URL + "/?persona=trader&tab=topics&q=" + q, wait_until="networkidle")
    pg.wait_for_timeout(3000)
    for a in pg.evaluate("() => [...document.querySelectorAll('a[href^=\"/read/\"]')].map(a => a.getAttribute('href') + ' | ' + a.innerText.slice(0, 90))"):
        print(a)
    b.close()
