"""The landing's first paint (index.html's static hero, no JavaScript) at 390 and 414, fixed build vs staging."""
from ux_lib import *
from ux_lib import _serve_local

with sync_playwright() as p:
    b = launch(p)
    for which in ["staging", "fixed"]:
        for w in [390, 414]:
            ctx = b.new_context(viewport=dict(width=w, height=844), device_scale_factor=2, java_script_enabled=False)
            if which == "fixed":
                ctx.route(URL + "/**", _serve_local)
            pg = ctx.new_page()
            pg.goto(URL + "/", wait_until="load")
            pg.wait_for_timeout(800)
            info = pg.evaluate("() => [document.querySelector('.lp-note-static__pitch') ? getComputedStyle(document.querySelector('.lp-note-static__pitch')).display : 'none-el', document.querySelector('.lp-demo__para') ? getComputedStyle(document.querySelector('.lp-demo__para')).fontSize : '-', document.querySelector('.lp-ctas__fine') ? Math.round(document.querySelector('.lp-ctas__fine').getBoundingClientRect().top) : '-', document.querySelector('.lp-demo') ? Math.round(document.querySelector('.lp-demo').getBoundingClientRect().top) : '-']")
            print(which, w, "pitch display, para size, fine-print top, demo top:", info)
            shot(pg, "static-hero-" + which + "-" + str(w))
            ctx.close()
    b.close()
