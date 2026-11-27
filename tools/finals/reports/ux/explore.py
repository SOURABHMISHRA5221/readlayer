import sys
from playwright.sync_api import sync_playwright
URL = "https://readlayer-sourabh-26--finals-z8iq0tdm.web.app"
HERE = __file__.rsplit("/", 1)[0]
JS = open(HERE + "/controls.js").read()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="<home>/Library/Caches/ms-playwright/chromium_headless_shell-1208/chrome-headless-shell-mac-arm64/chrome-headless-shell")
    ctx = b.new_context(viewport=dict(width=390, height=844), device_scale_factor=2)
    pg = ctx.new_page()
    pg.goto(URL + (sys.argv[1] if len(sys.argv) > 1 else "/"), wait_until="networkidle")
    pg.wait_for_timeout(1500)
    print(pg.title(), pg.url)
    for e in pg.evaluate(JS):
        print(e)
    pg.screenshot(path=HERE + "/shots/_explore.png", full_page=True)
    b.close()
