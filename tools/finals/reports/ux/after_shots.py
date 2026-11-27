"""w4-ux after-shots: the fixed web build served locally at the preview origin, real staging API.

    VITE_API_BASE=<staging api> VITE_MEDIA_VIDEO=true VITE_DEMO_TEMPLATES=1 pnpm --filter web build
    UX_LOCAL_DIST=apps/web/dist UX_SHOTS=tools/finals/reports/ux/shots/after \
      /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 tools/finals/reports/ux/after_shots.py <fix> [...]

No model calls: it starts the demo, opens the shared demo article and taps prompts only.
"""
import sys

from ux_lib import *  # noqa: F403
from ux_lib import _serve_local

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
os.makedirs(SHOTS, exist_ok=True)


def served_locally(pg):
    """The page runs the local bundle (its entry script is one of dist/assets). Without
    UX_LOCAL_DIST the script measures staging (the 'before')."""
    if not LOCAL_DIST:
        return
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


def start_as(pg, label, theme):
    """Landing → pick the persona (Professional / Student / Explorer) → Try the demo → setup done."""
    pg.goto(URL + "/", wait_until="domcontentloaded")
    pg.wait_for_timeout(1500)
    set_theme(pg, theme)
    pg.locator(".segmented__option", has_text=label).first.click()
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name="Try the demo").first.click()
    pg.wait_for_timeout(8000)


def p0_2(b):
    """Guess first?: no right/wrong wording or tick/cross after a pick."""
    for width in (390, 1440):
        for theme in ("light", "dark"):
            ctx = context(b, width)
            pg = ctx.new_page()
            start_as(pg, "Student", theme)
            reader(pg, "policy_student")
            chip = pg.locator(".rl-guess-chip").first
            assert chip.count(), "no guess chip"
            chip.scroll_into_view_if_needed()
            chip.click()
            pg.wait_for_timeout(1200)
            pg.locator(".rl-guess__option").first.click()  # the first option: a miss on this note
            pg.wait_for_timeout(1500)
            panel = pg.evaluate("() => document.querySelector('.rl-guess').innerText")
            glyphs = pg.evaluate("() => [...document.querySelectorAll('.rl-guess__option')].map(o => getComputedStyle(o, '::before').content)")
            print(f"p0-2 {width} {theme}: {panel!r} ::before={glyphs} forbidden={forbidden_hits(panel)}")
            assert not forbidden_hits(panel) and "Not quite" not in panel
            assert not any(g in ('"✓"', '"✕"') for g in glyphs)
            shot(pg, f"p0-2-guess-answered-student-{width}-{theme}")
            end_demo(pg)
            ctx.close()


def p1_1(b):
    """Phone sheet: Escape closes it after a mouse click, and the resting pointer doesn't reopen it."""
    for theme in ("light", "dark"):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_demo(pg)
        set_theme(pg, theme)
        reader(pg, "policy_student")
        m = pg.locator(".rl-mark:not(.rl-mark--guess)").first
        m.scroll_into_view_if_needed()
        m.click()  # a mouse on a narrow window: the presenter's laptop case
        pg.wait_for_timeout(2000)
        mode = pg.evaluate("() => document.querySelector('.rl-card').dataset.mode")
        shot(pg, f"p1-1-sheet-open-390-{theme}")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(1000)
        hidden = pg.evaluate("() => document.querySelector('.rl-card').hidden")
        focus = pg.evaluate("() => document.activeElement.className")
        print(f"p1-1 390 {theme}: mode={mode} hidden after Esc + 1 s={hidden} focus={focus}")
        assert mode == "sheet" and hidden and "rl-mark" in focus
        shot(pg, f"p1-1-sheet-after-escape-390-{theme}")
        end_demo(pg)
        ctx.close()


WHY_JS = """() => (b => b ? (r => ({top: Math.round(r.top), bottom: Math.round(r.bottom),
  body: (c => Math.round(c.top) + '-' + Math.round(c.bottom))(b.closest('.rl-card__body').getBoundingClientRect())}))(b.getBoundingClientRect())
  : 'no why button')([...document.querySelectorAll('.rl-card button')].find(x => x.innerText.includes('Why would')))"""


def p1_2(b, tag="after"):
    """Desktop sidenote at 1440x800/900 (Professional, demo step 10): is Why would this be true? in view?"""
    for theme in ("light", "dark"):
        ctx = context(b, 1440)
        pg = ctx.new_page()
        start_as(pg, "Professional", theme)
        for h in (800, 900):
            pg.set_viewport_size({"width": 1440, "height": h})
            reader(pg, "trader")
            m = pg.locator(".rl-mark").first
            m.scroll_into_view_if_needed()
            m.click()
            pg.wait_for_timeout(3500)
            why = pg.evaluate(WHY_JS)
            body_end = int(why["body"].split("-")[1]) if isinstance(why, dict) else None
            print(f"p1-2 {tag} 1440x{h} {theme}: why={why} in view={isinstance(why, dict) and why['bottom'] <= body_end}")
            shot(pg, f"p1-2-{tag}-card-pro-1440x{h}-{theme}")
        end_demo(pg)
        ctx.close()


HIT_JS = """sel => { const e = [...document.querySelectorAll(sel)].find(x => x.getBoundingClientRect().height > 0);
  if (!e) return sel + ': none';
  e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  const hit = (x, y) => { const t = document.elementFromPoint(x, y); return !!t && (t === e || e.contains(t)); };
  const probes = {up: hit(cx, cy - 21), down: hit(cx, cy + 21), left: hit(cx - 21, cy), right: hit(cx + 21, cy)};
  return sel + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + ' 44px probes ' + JSON.stringify(probes); }"""


def p1_4(b):
    """Phone touch targets: a tap 21 px from the centre of each small prompt still lands on it."""
    for theme in ("light",):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        reader(pg, "policy_student")
        for sel in (".rl-ask__btn", ".rl-guess-chip", ".rl-pmark"):
            print("p1-4", pg.evaluate(HIT_JS, sel))
        shot(pg, f"p1-4-prompts-student-390-{theme}")
        m = pg.locator(".rl-mark:not(.rl-mark--guess)").first
        m.scroll_into_view_if_needed()
        m.tap()
        pg.wait_for_timeout(3000)
        print("p1-4", pg.evaluate(HIT_JS, ".rl-why-true__chip, .rl-why-true__link"))
        end_demo(pg)
        ctx.close()


CLS_INIT = ("window.__cls = []; new PerformanceObserver(l => l.getEntries().forEach(e => e.hadRecentInput || "
            "window.__cls.push([Math.round(e.startTime), e.value, (e.sources || []).map(s => s.node ? "
            "(s.node.className || s.node.nodeName).toString().slice(0, 30) : '?').join(' | ')])))"
            ".observe({type: 'layout-shift', buffered: true});")


def p1_6(b):
    """Phone library first load: layout shift (Student, 390, three loads)."""
    tag = "after" if LOCAL_DIST else "before"
    ctx = context(b, 390)
    pg = ctx.new_page()
    start_as(pg, "Student", "light")
    state = ctx.storage_state(indexed_db=True)  # Firebase keeps the sign-in in IndexedDB
    for i in range(3):
        c2 = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True, storage_state=state)
        if LOCAL_DIST:
            c2.route(URL + "/**", _serve_local)
        c2.add_init_script(CLS_INIT)

        held = []

        def slow_feed(route):  # a slow feed, as on the reviewer's first load (same in before/after)
            held.append(route.request.url)
            time.sleep(2.5)
            route.continue_()

        c2.route("**/v1/feed*", slow_feed)
        p2 = c2.new_page()
        p2.goto(URL + "/?persona=policy_student", wait_until="domcontentloaded")
        if i == 0:
            p2.wait_for_timeout(1500)
            shot(p2, f"p1-6-{tag}-library-loading-student-390-light")
        p2.wait_for_timeout(7000)
        served_locally(p2)
        shifts = p2.evaluate("() => window.__cls")
        total = sum(s[1] for s in shifts)
        big = [s for s in shifts if s[1] > 0.01]
        print(f"p1-6 {tag} load {i + 1}: CLS={total:.3f} shifts>0.01={big} feed held={len(held)}")
        c2.close()
    end_demo(pg)
    ctx.close()


def p1_7(b):
    """One name per thing: Guess first, Ready to learn, the growth view, band names in This week."""
    for theme in ("light", "dark"):
        ctx = context(b, 1440)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        pg.wait_for_selector(".weekmap__key", timeout=20000)
        print("p1-7 library key:", pg.evaluate("() => document.querySelector('.weekmap__key').innerText.replace(/\\n/g, ' | ')"))
        pg.locator(".weekmap").first.screenshot(path=os.path.join(SHOTS, f"p1-7-library-weekmap-student-1440-{theme}.png"))
        pg.goto(URL + "/profile?persona=policy_student", wait_until="domcontentloaded")
        pg.wait_for_selector(".week", timeout=20000)
        pg.wait_for_timeout(2500)
        served_locally(pg)
        print("p1-7 this week:", pg.evaluate("() => document.querySelector('.week').innerText.slice(0, 200).replace(/\\n/g, ' | ')"))
        print("p1-7 settings:", pg.evaluate("() => [...document.querySelectorAll('body *')].filter(e => e.children.length === 0 && /Guess first|Try first|knowledge has grown|knowledge grew/.test(e.textContent)).map(e => e.textContent.trim()).slice(0, 6)"))
        pg.locator(".week").first.screenshot(path=os.path.join(SHOTS, f"p1-7-profile-week-student-1440-{theme}.png"))
        end_demo(pg)
        ctx.close()


def p1_8(b):
    """Learning settings: one status pattern (switch + word, or a muted pill in the switch's slot)."""
    for width, theme in ((1440, "light"), (1440, "dark"), (390, "light")):
        ctx = context(b, width)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        pg.goto(URL + "/profile?persona=policy_student", wait_until="domcontentloaded")
        pg.wait_for_selector(".learning__list", timeout=20000)
        pg.wait_for_timeout(1500)
        served_locally(pg)
        rows = pg.evaluate("() => [...document.querySelectorAll('.learning__row')].map(r => r.querySelector('.learning__label').textContent + ' = ' + (r.querySelector('[role=switch]') ? 'switch ' : '') + (r.querySelector('.learning__state') || {}).textContent)")
        print(f"p1-8 {width} {theme}:", rows)
        pg.locator(".learning__list").first.screenshot(path=os.path.join(SHOTS, f"p1-8-learning-settings-student-{width}-{theme}.png"))
        end_demo(pg)
        ctx.close()


def p1_9(b):
    """Error copy without 'API': the reader with API calls failing (aborted = offline, 500 = server)."""
    for kind in ("offline", "server"):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_demo(pg)
        api = "https://readlayer-api-finals-d2sfihz3za-el.a.run.app/v1/content/**"
        if kind == "offline":
            pg.route(api, lambda r: r.abort())
        else:
            pg.route(api, lambda r: r.fulfill(status=500, body="{}", headers={"content-type": "application/json"}))
        pg.goto(URL + f"/read/{ART}?persona=newcomer", wait_until="domcontentloaded")
        pg.wait_for_timeout(5000)
        served_locally(pg)
        title = pg.evaluate("() => (e => e ? e.innerText.replace(/\\n/g, ' | ').slice(0, 160) : 'no state view')(document.querySelector('.state, [role=alert]'))")
        print(f"p1-9 {kind}: {title}")
        assert "API" not in pg.evaluate("() => document.body.innerText")
        shot(pg, f"p1-9-error-reader-{kind}-390-light")
        pg.unroute(api)
        end_demo(pg)
        ctx.close()


def p1_11(b):
    """Recheck waiting state: a visible status line. The compare call is HELD and never reaches the
    API (no model call); it is aborted at the end."""
    for theme in ("light", "dark"):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        reader(pg, "policy_student")
        held = []

        def hold(route):
            req = route.request
            if req.method != "POST" or "/offer" in req.url or "/transcribe" in req.url:
                return route.continue_()
            held.append(route)

        pg.route("**/v1/recheck/**", hold)
        pg.evaluate("() => document.querySelector('.reader__end').scrollIntoView()")
        pg.wait_for_timeout(2500)
        start = pg.get_by_role("button", name="Let me try")
        link = pg.get_by_role("button", name="Put it in your own words")
        (start if start.count() else link).first.click()
        pg.wait_for_timeout(600)
        pg.locator("#recheck-text").fill("Markets fell because oil was expensive and prices going up.")
        pg.get_by_role("button", name="Check", exact=True).click()
        pg.wait_for_timeout(2000)
        live = pg.evaluate("() => document.querySelector('.recheck__live').innerText")
        visible = pg.evaluate("() => document.querySelector('.recheck__live').getBoundingClientRect().height")
        print(f"p1-11 390 {theme}: held={len(held)} live={live!r} height={visible:.0f}")
        assert held and live and visible > 10
        pg.locator(".recheck").first.screenshot(path=os.path.join(SHOTS, f"p1-11-recheck-waiting-held-student-390-{theme}.png"))
        for r in held:
            r.abort()
        end_demo(pg)
        ctx.close()


def p1_12(b):
    """Digest headline: lines at 390 (Student) and 1440 (Explorer, the longest)."""
    for label, key, width, theme in (("Student", "policy_student", 390, "light"), ("Student", "policy_student", 390, "dark"),
                                     ("Explorer", "newcomer", 1440, "dark")):
        ctx = context(b, width)
        pg = ctx.new_page()
        start_as(pg, label, theme)
        pg.goto(URL + f"/digest?persona={key}", wait_until="domcontentloaded")
        pg.wait_for_selector(".digest__title", timeout=30000)
        pg.wait_for_timeout(1500)
        served_locally(pg)
        lines = pg.evaluate("() => (e => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight)))(document.querySelector('.digest__title'))")
        size = pg.evaluate("() => getComputedStyle(document.querySelector('.digest__title')).fontSize")
        print(f"p1-12 {label} {width} {theme}: {size}, {lines} lines")
        shot(pg, f"p1-12-digest-{label.lower()}-{width}-{theme}")
        end_demo(pg)
        ctx.close()


def p1_13(b):
    """Library sidebar goals for the Student (1440): the profile's goal, never 'Sign in' first."""
    for theme in ("light",):
        ctx = context(b, 1440)
        pg = ctx.new_page()
        seen = []
        pg.on("response", lambda r: "/v1/me/goals" in r.url and seen.append(f"{r.status} {r.url.split('/v1/')[1]}"))
        start_as(pg, "Student", theme)
        pg.goto(URL + "/?persona=policy_student", wait_until="domcontentloaded")
        early = []
        for _ in range(12):  # what the block says while things load, every 250 ms
            pg.wait_for_timeout(250)
            t = pg.evaluate("() => (h => h ? h.closest('section').innerText.replace(/\\n/g, ' | ') : '')([...document.querySelectorAll('.side__h')].find(h => h.textContent === 'Your goals'))")
            if t and (not early or early[-1] != t):
                early.append(t)
        pg.wait_for_timeout(4000)
        served_locally(pg)
        final = pg.evaluate("() => (h => h ? h.closest('section').innerText.replace(/\\n/g, ' | ') : '')([...document.querySelectorAll('.side__h')].find(h => h.textContent === 'Your goals'))")
        print(f"p1-13 1440 {theme}: sequence={early} final={final!r} goals calls={seen}")
        shot(pg, f"p1-13-library-sidebar-student-1440-{theme}")
        end_demo(pg)
        ctx.close()


ROW_JS = """() => [...document.querySelectorAll('.row')].filter(r => r.querySelector('.row__acts button') && r.querySelector('.row__thumb:not([hidden])')).slice(0, 4).map(r => {
  const a = r.querySelector('.row__acts').getBoundingClientRect(), t = r.querySelector('.row__thumb').getBoundingClientRect();
  const m = r.querySelector('.row__meta').getBoundingClientRect(), b = r.querySelector('.row__body').getBoundingClientRect();
  return {below_thumb: a.top >= t.bottom, clear_of_text: a.left >= b.right, level_with_meta: Math.abs((a.top + a.bottom) / 2 - (m.top + m.bottom) / 2) < 14,
          inside_row: a.bottom <= r.getBoundingClientRect().bottom}; })"""


def p1_14(b):
    """Phone library rows: the action button under the thumbnail, level with the meta line."""
    for label, key, tab, theme in (("Explorer", "newcomer", "foryou", "light"), ("Explorer", "newcomer", "foryou", "dark"),
                                   ("Professional", "trader", "saved", "light")):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_as(pg, label, theme)
        pg.goto(URL + f"/?persona={key}&tab={tab}", wait_until="domcontentloaded")
        pg.wait_for_selector(".row__acts button", timeout=30000)
        pg.wait_for_timeout(1500)
        served_locally(pg)
        print(f"p1-14 {label} {tab} {theme}:", pg.evaluate(ROW_JS))
        pg.evaluate("() => document.querySelector('.row').scrollIntoView({block: 'start'})")
        pg.wait_for_timeout(300)
        shot(pg, f"p1-14-library-{tab}-{label.lower()}-390-{theme}")
        end_demo(pg)
        ctx.close()


def p1_15(b):
    """Self-rating: words only, at least 12.5 px, every word inside its button."""
    for width, theme in ((390, "light"), (390, "dark"), (320, "light")):
        ctx = context(b, width)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        pg.goto(URL + "/?persona=policy_student", wait_until="domcontentloaded")
        pg.wait_for_selector(".selfrate__step", timeout=30000)
        pg.wait_for_timeout(1000)
        served_locally(pg)
        info = pg.evaluate("""() => [...document.querySelectorAll('.selfrate__step')].map(btn => { const w = btn.querySelector('.selfrate__word');
          const r = btn.getBoundingClientRect(), t = w.getBoundingClientRect();
          return btn.textContent + ' ' + getComputedStyle(w).fontSize + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + (t.right <= r.right + 0.5 && t.left >= r.left - 0.5 ? ' fits' : ' OVERFLOWS'); })""")
        print(f"p1-15 {width} {theme}:", info)
        pg.locator(".selfrate").first.screenshot(path=os.path.join(SHOTS, f"p1-15-selfrate-student-{width}-{theme}.png"))
        end_demo(pg)
        ctx.close()


LANDING_JS = """() => { const r = document.querySelector('.lp-hero .lp-ctas__row');
  const q = s => document.querySelector(s);
  return {btnRights: [...r.children].map(c => Math.round(c.getBoundingClientRect().right)),
    fineTop: Math.round(q('.lp-hero .lp-ctas__fine')?.getBoundingClientRect().top ?? -1),
    demoTop: Math.round(q('.lp-hero .lp-demo')?.getBoundingClientRect().top ?? -1),
    para: q('.lp-demo__para') ? getComputedStyle(q('.lp-demo__para')).fontSize : null,
    title: Math.round(q('.lp-hero__title').getBoundingClientRect().right),
    hscroll: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }"""


def p1_5(b):
    """Landing (signed out): hero fits 320/375, unchanged at 390/414 (compare with UX_LOCAL_DIST unset)."""
    tag = "after" if LOCAL_DIST else "staging"
    for width in (320, 375, 390, 414):
        for theme in ("light", "dark"):
            ctx = context(b, width)
            pg = ctx.new_page()
            pg.goto(URL + "/", wait_until="networkidle")
            set_theme(pg, theme)
            pg.wait_for_timeout(600)
            print(f"p1-5 {tag} {width} {theme}:", pg.evaluate(LANDING_JS))
            if LOCAL_DIST:
                shot(pg, f"p1-5-landing-top-{width}-{theme}")
            ctx.close()


POP_JS = """() => { const c = document.querySelector('.rl-card'), m = document.querySelector('.rl-mark[aria-expanded=true]');
  const body = c.querySelector('.rl-card__body').getBoundingClientRect(), bg = c.querySelector('.rl-card__bg');
  const bgr = bg ? bg.getBoundingClientRect() : null, mr = m.getBoundingClientRect();
  return {mode: c.dataset.mode, placement: c.dataset.placement, body: Math.round(body.height),
    bg_visible: !!bgr && bgr.bottom <= body.bottom + 1, mark_at: Math.round(mr.top), vh: innerHeight}; }"""


SIZES = ((768, 1000), (768, 720), (1000, 720))
DWELL = False  # p1-3-hover: rest on the term (the hover peek opens), then click, like a mouse user


def p1_3(b):
    """Popover (mouse or keyboard at 640-1023 px: a half-width laptop window; a tablet tap gets the
    sheet). Pass bar: body >= 200 px and the Background fully visible."""
    for width, height in SIZES:
        ctx = context(b, width)
        pg = ctx.new_page()
        pg.set_viewport_size({"width": width, "height": height})
        start_as(pg, "Professional", "light")
        reader(pg, "trader")
        for frac in (0.3, 0.5, 0.85):
            m = pg.locator(".rl-mark").first
            m.scroll_into_view_if_needed()
            pg.evaluate(f"() => {{ const r = document.querySelector('.rl-mark').getBoundingClientRect(); window.scrollBy(0, r.top - innerHeight * {frac}); }}")
            pg.wait_for_timeout(400)
            if DWELL:
                m.hover()
                pg.wait_for_timeout(300)
            m.click()
            pg.wait_for_timeout(3000)
            r = pg.evaluate(POP_JS)
            ok = r["mode"] != "float" or (r["body"] >= 200 and r["bg_visible"])
            print(f"p1-3{'-hover' if DWELL else ''} {width}x{height} mark at {int(frac * 100)}%: {r} {'PASS' if ok else 'BELOW BAR'}")
            shot(pg, f"p1-3{'-hover' if DWELL else ''}-popover-pro-{width}x{height}-{int(frac * 100)}")
            pg.keyboard.press("Escape")
            pg.mouse.click(5, height - 5)
            pg.wait_for_timeout(500)
        end_demo(pg)
        ctx.close()


def p1_3_demo(b):
    """Demo path unchanged by the make-room fix: at 1440x900 (step 10's size) every note on the demo
    article, per persona, opens as a sidenote and the page doesn't scroll on open."""
    for label, key in (("Explorer", "newcomer"), ("Student", "policy_student"), ("Professional", "trader")):
        ctx = context(b, 1440)
        pg = ctx.new_page()
        pg.set_viewport_size({"width": 1440, "height": 900})
        start_as(pg, label, "light")
        reader(pg, key)
        marks = pg.locator(".rl-mark:not(.rl-mark--guess)")
        rows = []
        for i in range(marks.count()):
            m = marks.nth(i)
            m.scroll_into_view_if_needed()
            pg.wait_for_timeout(300)
            before = pg.evaluate("() => Math.round(scrollY)")
            m.click()
            pg.wait_for_timeout(2500)
            after = pg.evaluate("() => Math.round(scrollY)")
            mode = pg.evaluate("() => document.querySelector('.rl-card').dataset.mode")
            rows.append(f"{m.inner_text().strip()[:24]}: {mode}, scrolled {after - before}px")
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(400)
        print(f"p1-3-demo {label} 1440x900:", rows)
        end_demo(pg)
        ctx.close()


def p1_10(b):
    """Saved tab: the saves call fails (500, routed in the browser) → error + Try again; Try again
    with the route removed → the saves."""
    for width, theme in ((390, "light"), (1440, "dark")):
        ctx = context(b, width)
        pg = ctx.new_page()
        start_as(pg, "Professional", theme)
        fail = lambda r: r.fulfill(status=500, body="{}", headers={"content-type": "application/json"})  # noqa: E731
        pg.route("**/v1/me/saved?*", fail)
        pg.goto(URL + "/?persona=trader&tab=saved", wait_until="domcontentloaded")
        pg.wait_for_selector("#panel-saved .state", timeout=20000)
        served_locally(pg)
        before = pg.evaluate("() => document.querySelector('#panel-saved').innerText.replace(/\\n+/g, ' | ')")
        shot(pg, f"p1-10-saved-failed-pro-{width}-{theme}")
        pg.unroute("**/v1/me/saved?*", fail)
        pg.locator("#panel-saved button", has_text="Try again").first.click()
        pg.wait_for_selector("#panel-saved .row", timeout=20000)
        rows = pg.locator("#panel-saved .row").count()
        print(f"p1-10 {width} {theme}: failed -> {before[:120]!r}; after Try again: {rows} rows")
        shot(pg, f"p1-10-saved-retried-pro-{width}-{theme}")
        end_demo(pg)
        ctx.close()


def p1_11_cancel(b):
    """Recheck Cancel while checking: the compare call is HELD (never sent, no model call)."""
    for theme in ("light", "dark"):
        ctx = context(b, 390)
        pg = ctx.new_page()
        start_as(pg, "Student", theme)
        reader(pg, "policy_student")
        held = []
        pg.route("**/v1/recheck/**", lambda r: r.continue_() if (r.request.method != "POST" or "/offer" in r.request.url or "/transcribe" in r.request.url) else held.append(r))
        pg.evaluate("() => document.querySelector('.reader__end').scrollIntoView()")
        pg.wait_for_timeout(2500)
        start = pg.get_by_role("button", name="Let me try")
        link = pg.get_by_role("button", name="Put it in your own words")
        (start if start.count() else link).first.click()
        pg.wait_for_timeout(600)
        pg.locator("#recheck-text").fill("Markets fell because oil was expensive.")
        pg.get_by_role("button", name="Check", exact=True).click()
        pg.wait_for_timeout(1500)
        cancel = pg.locator(".recheck button", has_text="Cancel").first
        enabled = cancel.is_enabled()
        shot(pg, f"p1-11-recheck-cancel-enabled-student-390-{theme}")
        cancel.click()
        pg.wait_for_timeout(800)
        view = pg.evaluate("() => document.querySelector('.recheck').dataset.view")
        text = pg.locator("#recheck-text").input_value()
        err = pg.locator(".recheck__error").count()
        print(f"p1-11-cancel 390 {theme}: held={len(held)} cancel enabled={enabled} view after={view} text kept={text!r} errors={err}")
        assert enabled and view == "writing" and text and err == 0
        shot(pg, f"p1-11-recheck-after-cancel-student-390-{theme}")
        for r in held:
            try:
                r.abort()
            except Exception:  # already aborted by the page's Cancel
                pass
        end_demo(pg)
        ctx.close()


def p1_3_hover(b):
    global DWELL
    DWELL = True
    p1_3(b)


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


FIXES = {"p0-1": p0_1, "p0-2": p0_2, "p1-1": p1_1, "p1-2": p1_2, "p1-3": p1_3, "p1-3-hover": p1_3_hover, "p1-3-demo": p1_3_demo, "p1-4": p1_4, "p1-5": p1_5, "p1-6": p1_6, "p1-7": p1_7, "p1-8": p1_8, "p1-9": p1_9, "p1-10": p1_10, "p1-11": p1_11, "p1-11-cancel": p1_11_cancel, "p1-12": p1_12, "p1-13": p1_13, "p1-14": p1_14, "p1-15": p1_15}

if __name__ == "__main__":
    with sync_playwright() as p:
        b = launch(p)
        for name in sys.argv[1:]:
            FIXES[name](b)
        b.close()
