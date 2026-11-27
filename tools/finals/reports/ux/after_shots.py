"""w4-ux after-shots: the fixed web build served locally at the preview origin, real staging API.

    VITE_API_BASE=<staging api> VITE_MEDIA_VIDEO=true VITE_DEMO_TEMPLATES=1 pnpm --filter web build
    UX_LOCAL_DIST=apps/web/dist UX_SHOTS=tools/finals/reports/ux/shots/after \
      /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 tools/finals/reports/ux/after_shots.py <fix> [...]

No model calls: it starts the demo, opens the shared demo article and taps prompts only.
"""
import sys

from ux_lib import *  # noqa: F403

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
assert LOCAL_DIST, "set UX_LOCAL_DIST to the local build"
os.makedirs(SHOTS, exist_ok=True)


def served_locally(pg):
    """The page runs the local bundle (its entry script is one of dist/assets)."""
    src = pg.evaluate("() => [...document.scripts].map(s => s.src).find(s => s.includes('/assets/index-')) || ''")
    name = src.rsplit("/", 1)[-1]
    assert name and os.path.exists(os.path.join(LOCAL_DIST, "assets", name)), f"not the local build: {src}"


def reader(pg, persona=None):
    q = f"?persona={persona}" if persona else ""
    pg.goto(URL + f"/read/{ART}{q}", wait_until="domcontentloaded")
    pg.wait_for_selector(".rl-mark", timeout=30000)
    pg.wait_for_timeout(3000)
    served_locally(pg)


def p0_1(b):
    """Coverage line: gone for demo sessions."""
    for width in (390, 1440):
        for theme in ("light", "dark"):
            ctx = context(b, width)
            pg = ctx.new_page()
            start_demo(pg)
            set_theme(pg, theme)
            reader(pg, "policy_student")
            n = pg.locator(".coverage").count()
            print(f"p0-1 {width} {theme}: .coverage elements = {n}")
            assert n == 0
            shot(pg, f"p0-1-reader-full-student-{width}-{theme}", full=True)
            end_demo(pg)
            ctx.close()


def end_demo(pg):
    """End the demo so its staging data is deleted (same as the review's cleanup)."""
    try:
        pg.goto(URL + "/", wait_until="domcontentloaded")
        pg.wait_for_timeout(1500)
        pg.locator(".account__chip").first.click(timeout=5000)
        pg.get_by_role("button", name="End demo").first.click(timeout=5000)
        pg.wait_for_timeout(4000)
    except Exception as e:  # cleanup is best effort; say so
        print("end demo failed:", str(e)[:120])


FIXES = {"p0-1": p0_1}

if __name__ == "__main__":
    with sync_playwright() as p:
        b = launch(p)
        for name in sys.argv[1:]:
            FIXES[name](b)
        b.close()
