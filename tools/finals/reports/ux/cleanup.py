"""End the review's demo sessions (deletes their staging data), then the caller removes the state files."""
import glob
from ux_lib import *
with sync_playwright() as p:
    b = launch(p)
    for st in sorted(glob.glob(os.path.join(HERE, ".state*.json"))):
        ctx = context(b, 1440, st)
        pg = ctx.new_page()
        pg.goto(URL + "/", wait_until="networkidle")
        pg.wait_for_timeout(2500)
        chip = pg.locator(".account__chip")
        if chip.count():
            chip.click()
            pg.wait_for_timeout(400)
            pg.get_by_role("button", name="End demo").click()
            pg.wait_for_timeout(5000)
        print(os.path.basename(st), "->", pg.url, "landing" if pg.locator(".lp").count() else "?")
        ctx.close()
    b.close()
