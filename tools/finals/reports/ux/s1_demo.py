"""Step 1: landing -> Try the demo -> overlay -> library; dump controls and text."""
import sys
from ux_lib import *

with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, 390)
    pg = ctx.new_page()
    pg.goto(URL + "/", wait_until="networkidle")
    pg.get_by_role("button", name="Try the demo").first.click()
    for i in range(12):
        pg.wait_for_timeout(500)
        if pg.locator(".demo-setup[data-visible=true]").count():
            shot(pg, "_overlay-390-light")
            print("overlay seen at", i)
            break
    pg.wait_for_timeout(8000)
    print(pg.url)
    shot(pg, "_lib-390-light", full=True)
    for c in controls(pg):
        print(c)
    print(text(pg)[:3000])
    ctx.storage_state(path=STATE, indexed_db=True)
    b.close()
