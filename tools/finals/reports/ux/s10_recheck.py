"""Second pass on the fixed build (UX_LOCAL_DIST): one function per check, all read-only, $0.
    UX_LOCAL_DIST=.../apps/web/dist UX_SHOTS=.../shots/recheck python3 s10_recheck.py <check> [...]"""
import json
import sys
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
KEY = dict(pro="trader", student="policy_student", explorer="newcomer")
CARD = "() => (c => c ? [c.hidden, c.getAttribute('data-mode')] : 'none')(document.querySelector('.rl-card'))"
OVERLAP = open(os.path.join(HERE, "overlap.js")).read()


def ST(slug):
    return os.path.join(HERE, ".state-" + slug + ".json")


def local_check(pg):
    src = pg.evaluate("() => ([...document.scripts].map(s => s.src).find(s => s.includes('/assets/index-')) || '')")
    name = src.rsplit("/", 1)[-1]
    ok = bool(LOCAL_DIST) and os.path.exists(os.path.join(LOCAL_DIST, "assets", name))
    print("   local build:", ok, name)


def open_reader(b, slug, w, theme, h=None):
    ctx = context(b, w, ST(slug))
    pg = ctx.new_page()
    if h:
        pg.set_viewport_size(dict(width=w, height=h))
    pg.goto(URL + "/read/" + ART + "?persona=" + KEY[slug], wait_until="domcontentloaded")
    set_theme(pg, theme)
    try:
        pg.wait_for_selector(".rl-mark", timeout=30000)
    except Exception:
        shot(pg, "no-marks-" + slug + "-" + str(w) + "-" + theme)
        print("   NO MARKS:", slug, w, theme, text(pg).replace("\n", " / ")[:300])
    pg.wait_for_timeout(2500)
    return ctx, pg


SHEET_SLUGS = os.environ.get("SHEET_SLUGS", "student,pro").split(",")


def sheet(b):
    for slug in SHEET_SLUGS:
        for theme in ["light", "dark"]:
            ctx, pg = open_reader(b, slug, 390, theme)
            local_check(pg)
            print(slug, theme, "coverage elements:", pg.locator(".coverage").count())
            m = pg.locator(".rl-mark").first
            m.scroll_into_view_if_needed()
            m.click()
            pg.wait_for_timeout(2500)
            shot(pg, "sheet-open-" + slug + "-390-" + theme)
            print("  open:", pg.evaluate(CARD))
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(1500)
            print("  after Escape (1.5 s):", pg.evaluate(CARD), "focus:", pg.evaluate("() => document.activeElement.className"))
            pg.mouse.move(195, 400)
            pg.wait_for_timeout(1200)
            print("  after a pointer move:", pg.evaluate(CARD))
            shot(pg, "sheet-after-escape-" + slug + "-390-" + theme)
            pg.locator(".rl-mark").nth(1).focus()
            pg.keyboard.press("Enter")
            pg.wait_for_timeout(2000)
            print("  keyboard open:", pg.evaluate(CARD))
            for i in range(3):
                pg.keyboard.press("Tab")
            print("  focus inside card after 3 Tabs:", pg.evaluate("() => !!document.activeElement.closest('.rl-card')"))
            pg.keyboard.press("Escape")
            pg.wait_for_timeout(1200)
            print("  keyboard Escape:", pg.evaluate(CARD), "focus back on mark:", pg.evaluate("() => document.activeElement.classList.contains('rl-mark')"))
            last = pg.locator(".rl-mark").nth(min(2, pg.locator(".rl-mark").count() - 1)); last.scroll_into_view_if_needed()
            last.click()
            pg.wait_for_timeout(1500)
            pg.mouse.click(195, 20)
            pg.wait_for_timeout(800)
            print("  scrim tap:", pg.evaluate(CARD))
            ctx.close()


WHY = "() => (x => x ? (r => [Math.round(r.top), Math.round(r.bottom), Math.round(x.closest('.rl-card__body').getBoundingClientRect().bottom)])(x.getBoundingClientRect()) : 'none')([...document.querySelectorAll('.rl-card button')].find(e => e.innerText.includes('Why would')))"
ACTS = "() => [...document.querySelectorAll('.rl-card__actions button')].filter(e => e.offsetParent).map(e => e.innerText.trim() + '@' + Math.round(e.getBoundingClientRect().top) + ',' + Math.round(e.getBoundingClientRect().left) + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))"


def sidenote(b):
    for slug in ["pro", "student", "explorer"]:
        for w, h, theme in [(1440, 800, "light"), (1440, 900, "light"), (1440, 900, "dark"), (1280, 800, "light"), (768, 1000, "light"), (768, 1000, "dark")]:
            if slug != "pro" and (w, h) not in [(1440, 900), (768, 1000)]:
                continue
            ctx, pg = open_reader(b, slug, w, theme, h)
            m = pg.locator(".rl-mark").first
            m.scroll_into_view_if_needed()
            pg.wait_for_timeout(300)
            m.click()
            pg.wait_for_timeout(3000)
            tag = slug + "-" + str(w) + "x" + str(h) + "-" + theme
            shot(pg, "card-" + tag)
            print(tag, "mode", pg.evaluate(CARD), "why [top,bottom,bodyBottom]:", pg.evaluate(WHY))
            print("   actions:", pg.evaluate(ACTS))
            print("   body scroll:", pg.evaluate("() => (e => e ? e.scrollHeight + '/' + e.clientHeight : 'none')(document.querySelector('.rl-card__body'))"))
            ctx.close()


def guess(b):
    for w in [390, 1440]:
        for theme in ["light", "dark"]:
            ctx, pg = open_reader(b, "student", w, theme)
            chip = pg.locator(".rl-guess-chip").first
            if not chip.count():
                print("no guess chip", w, theme)
                ctx.close()
                continue
            chip.scroll_into_view_if_needed()
            chip.click()
            pg.wait_for_timeout(1200)
            pg.locator(".rl-guess button").nth(0).click()
            pg.wait_for_timeout(1500)
            tag = "student-" + str(w) + "-" + theme
            shot(pg, "guess-answered-" + tag)
            t = pg.evaluate("() => (e => e ? e.innerText : 'none')(document.querySelector('.rl-guess'))")
            print(tag, t.replace("\n", " / ")[:500])
            print("   forbidden:", forbidden_hits(t), "::before contents:", pg.evaluate("() => [...document.querySelectorAll('.rl-guess__option')].map(o => getComputedStyle(o, '::before').content).join(' ')"))
            ctx.close()


def prompts(b):
    ctx, pg = open_reader(b, "student", 390, "light")
    for sel in [".rl-ask__btn", ".rl-guess-chip", ".rl-pmark"]:
        print(sel, pg.evaluate("s => [...document.querySelectorAll(s)].slice(0, 3).map(e => Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height) + ' after:' + getComputedStyle(e, '::after').content + ' ' + getComputedStyle(e, '::after').width + 'x' + getComputedStyle(e, '::after').height)", sel))
    k = pg.locator(".rl-ask").first
    if k.count():
        k.scroll_into_view_if_needed()
        pg.wait_for_timeout(300)
        shot(pg, "knowthis-student-390-light")
    m = pg.locator(".rl-mark").first
    m.scroll_into_view_if_needed()
    m.click()
    pg.wait_for_timeout(2500)
    print("why chip:", pg.evaluate("() => (e => e ? Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height) + ' after ' + getComputedStyle(e, '::after').height : 'none')([...document.querySelectorAll('.rl-card button')].find(x => x.innerText.includes('Why would')))"))
    shot(pg, "sheet-why-student-390-light")
    pg.locator(".rl-card__body").evaluate("e => e.scrollTo(0, 400)")
    pg.wait_for_timeout(400)
    shot(pg, "sheet-why-student-390-light-scrolled")
    ctx.close()


def end_and_recheck(b):
    pending = []
    body = json.dumps(dict(points=[dict(id="p1", text="Sensex and Nifty fell as crude oil stayed high.", state="captured", quote="markets fell", sources=[])], caught=["p1"], look_at=[], differently=[]))

    def mock(route):
        r = route.request
        if r.method != "POST" or "/offer" in r.url or "/transcribe" in r.url:
            return route.continue_()
        pending.append(route)

    for w, theme in [(390, "light"), (390, "dark"), (1440, "light")]:
        ctx, pg = open_reader(b, "student", w, theme)
        pg.route("**/v1/recheck/**", mock)
        pg.evaluate("() => document.querySelector('.reader__end').scrollIntoView()")
        pg.wait_for_timeout(2500)
        btn = pg.get_by_role("button", name="Let me try")
        link = pg.get_by_role("button", name="Put it in your own words")
        if not (btn.count() or link.count()):
            shot(pg, "no-recheck-offer-student-" + str(w) + "-" + theme)
            print("no recheck offer", w, theme, "| end:", pg.evaluate("() => (e => e ? e.innerText.slice(0, 300).replace(/\\n/g, ' / ') : 'no end')(document.querySelector('.reader__end'))"))
            ctx.close()
            continue
        (btn if btn.count() else link).first.click()
        pg.wait_for_timeout(500)
        pg.locator("#recheck-text").fill("Markets fell because oil was expensive.")
        pg.get_by_role("button", name="Check", exact=True).click()
        pg.wait_for_timeout(2500)
        pg.locator(".recheck").scroll_into_view_if_needed()
        shot(pg, "recheck-waiting-mock-student-" + str(w) + "-" + theme)
        print(w, theme, "live line:", pg.evaluate("() => (e => e ? [e.innerText, getComputedStyle(e).display] : 'none')(document.querySelector('.recheck__live'))"), "cancel disabled:", pg.evaluate("() => [...document.querySelectorAll('.recheck button')].filter(x => x.innerText.trim() === 'Cancel').map(x => x.disabled)"))
        while pending:
            pending.pop().fulfill(status=200, content_type="application/json", body=body)
        pg.wait_for_timeout(1500)
        print("   result:", pg.evaluate("() => document.querySelector('.recheck').innerText.slice(0, 200).replace(/\\n/g, ' / ')"))
        ctx.close()


GOALS = "() => (e => e ? e.innerText.replace(/\\n/g, ' / ') : '')([...document.querySelectorAll('.side__block')].find(x => x.innerText.includes('Your goals')))"


def library(b):
    for slug in ["student", "pro", "explorer"]:
        for w in [390, 1440]:
            for theme in ["light", "dark"]:
                if slug != "student" and theme == "dark":
                    continue
                ctx = context(b, w, ST(slug))
                pg = ctx.new_page()
                pg.goto(URL + "/?persona=" + KEY[slug], wait_until="domcontentloaded")
                set_theme(pg, theme)
                early = []
                for i in range(16):
                    pg.wait_for_timeout(250)
                    t = pg.evaluate(GOALS)
                    if t and (not early or early[-1] != t):
                        early.append(t)
                pg.wait_for_timeout(3500)
                t = pg.evaluate(GOALS)
                if t and early[-1:] != [t]:
                    early.append(t)
                tag = slug + "-" + str(w) + "-" + theme
                shot(pg, "library-foryou-" + tag)
                print(tag, "goals block over time:", early[:5])
                sr = pg.locator(".selfrate")
                if sr.count():
                    sr.first.scroll_into_view_if_needed()
                    shot(pg, "selfrate-" + tag)
                    print("   selfrate:", pg.evaluate("() => document.querySelector('.selfrate').innerText.replace(/\\n/g, ' / ')"), pg.evaluate("() => [...document.querySelectorAll('.selfrate__step')].map(e => Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height)).join(' ')"))
                if w == 390:
                    for tab in ["foryou", "topics", "saved"]:
                        pg.goto(URL + "/?persona=" + KEY[slug] + ("" if tab == "foryou" else "&tab=" + tab), wait_until="domcontentloaded")
                        pg.wait_for_timeout(5000)
                        res = pg.evaluate(OVERLAP)
                        print("   rows", tab, "checked", res[0], "overlaps:", res[1][:6])
                        shot(pg, "library-" + tab + "-" + tag)
                        if theme == "light":
                            shot(pg, "library-" + tab + "-" + tag + "-full", full=True)
                ctx.close()


STATES = "() => [...document.querySelectorAll('.learning__row')].map(r => r.innerText.split('\\n')[0].slice(0, 28) + '=' + (r.querySelector('.learning__state')?.innerText || '') + (r.querySelector('input[role=switch]') ? '[sw]' : '')).join(' | ')"
LANGS = "() => [...document.querySelectorAll('button, [role=radio]')].filter(e => /English|हिन्दी|Hinglish|தமிழ்|Melayu|Tamil|Malay/.test(e.innerText)).map(e => e.innerText.replace(/\\n/g, ' ') + (e.getAttribute('aria-pressed') === 'true' || e.getAttribute('aria-checked') === 'true' ? '*' : '') + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height) + ' lang=' + (e.getAttribute('lang') || e.querySelector('[lang]')?.lang || '-')).join(' | ')"


def profile(b):
    for slug in ["student", "explorer"]:
        for w in [390, 1440]:
            for theme in ["light", "dark"]:
                ctx = context(b, w, ST(slug))
                pg = ctx.new_page()
                pg.goto(URL + "/profile?persona=" + KEY[slug], wait_until="domcontentloaded")
                set_theme(pg, theme)
                pg.wait_for_timeout(5000)
                tag = slug + "-" + str(w) + "-" + theme
                ls = pg.locator(".learning").first
                if ls.count():
                    ls.scroll_into_view_if_needed()
                    pg.wait_for_timeout(300)
                    shot(pg, "learning-" + tag)
                print(tag, "states:", pg.evaluate(STATES))
                print("   week:", pg.evaluate("() => (e => e ? e.innerText.replace(/\\n/g, ' / ').slice(0, 200) : 'none')(document.querySelector('.week'))"))
                print("   languages:", pg.evaluate(LANGS))
                print("   hscroll", hscroll(pg))
                langs = pg.get_by_text("I think in").first
                if langs.count():
                    langs.scroll_into_view_if_needed()
                    pg.wait_for_timeout(300)
                    shot(pg, "languages-" + tag)
                if w == 1440 and theme == "light":
                    shot(pg, "profile-full-" + tag, full=True)
                ctx.close()


def digest(b):
    for slug in ["student", "pro", "explorer"]:
        for w in [390, 1440]:
            for theme in ["light", "dark"]:
                if slug != "student" and theme == "dark" and w == 390:
                    continue
                ctx = context(b, w, ST(slug))
                pg = ctx.new_page()
                pg.goto(URL + "/digest?persona=" + KEY[slug], wait_until="domcontentloaded")
                set_theme(pg, theme)
                pg.wait_for_timeout(4500)
                tag = slug + "-" + str(w) + "-" + theme
                shot(pg, "digest-" + tag)
                print(tag, "title:", pg.evaluate("() => (e => e ? [Math.round(e.getBoundingClientRect().height), getComputedStyle(e).fontSize, e.innerText.slice(0, 120)] : 'none')(document.querySelector('.digest__title'))"))
                ctx.close()


def errors(b):
    api = "**/readlayer-api-finals-*.run.app/**"
    for mode, path, name in [("abort", "/read/" + ART + "?persona=policy_student", "error-reader-offline"), ("500", "/read/" + ART + "?persona=policy_student", "error-reader-500"), ("abort", "/?persona=policy_student", "error-library-offline"), ("abort", "/digest?persona=policy_student", "error-digest-offline")]:
        for theme in ["light", "dark"]:
            ctx = context(b, 390, ST("student"))
            pg = ctx.new_page()
            pg.goto(URL + "/?persona=policy_student", wait_until="domcontentloaded")
            set_theme(pg, theme)
            if mode == "abort":
                pg.route(api, lambda r: r.abort())
            else:
                pg.route(api, lambda r: r.fulfill(status=500, content_type="application/json", body="null"))
            pg.goto(URL + path, wait_until="domcontentloaded")
            pg.wait_for_timeout(4500)
            shot(pg, name + "-390-" + theme)
            print(name, theme, "|", text(pg).replace("\n", " / ")[:260])
            ctx.unroute_all(behavior="ignoreErrors")
            ctx.close()


CLS_INIT = "window.__cls = []; new PerformanceObserver(l => l.getEntries().forEach(e => e.hadRecentInput || window.__cls.push([Math.round(e.startTime), e.value.toFixed(3), e.sources ? e.sources.map(s => s.node ? (s.node.className || s.node.nodeName).toString().slice(0, 40) : '?').join(' | ') : '']))).observe(Object.fromEntries([['type', 'layout-shift'], ['buffered', true]]));"


def cls(b):
    for slug in ["student", "explorer", "pro"]:
        for w in [390, 1440]:
            for path in ["/", "/read/" + ART]:
                ctx = context(b, w, ST(slug))
                ctx.add_init_script(CLS_INIT)
                pg = ctx.new_page()
                pg.goto(URL + path + "?persona=" + KEY[slug], wait_until="domcontentloaded")
                pg.wait_for_timeout(7000)
                s = pg.evaluate("() => window.__cls")
                print(slug, w, path[:6], "CLS", round(sum(float(x[1]) for x in s), 3), [x for x in s if float(x[1]) > 0.01][:5])
                ctx.close()


AXE_RUN = "o => axe.run(document, o).then(r => r.violations.map(v => [v.id, v.impact, v.nodes.length, v.nodes.slice(0, 4).map(n => n.target.join(' ') + ' :: ' + (n.any[0] ? n.any[0].message.slice(0, 140) : '')).join(' || ')]))"


def axe(b):
    src = open(os.path.join(HERE, "../../../../node_modules/.pnpm/axe-core@4.10.3/node_modules/axe-core/axe.min.js")).read()
    for w in [390, 1440]:
        for theme in ["light", "dark"]:
            for name, path, extra in [("library", "/?persona=policy_student", None), ("reader-card", "/read/" + ART + "?persona=policy_student", "card"), ("guess", "/read/" + ART + "?persona=policy_student", "guess"), ("profile", "/profile?persona=policy_student", None), ("digest", "/digest?persona=policy_student", None)]:
                ctx = context(b, w, ST("student"))
                pg = ctx.new_page()
                pg.goto(URL + path, wait_until="domcontentloaded")
                set_theme(pg, theme)
                pg.wait_for_timeout(5500)
                if extra == "card":
                    pg.locator(".rl-mark").first.click()
                    pg.wait_for_timeout(2500)
                if extra == "guess" and pg.locator(".rl-guess-chip").count():
                    pg.locator(".rl-guess-chip").first.click()
                    pg.wait_for_timeout(1000)
                    pg.locator(".rl-guess button").nth(0).click()
                    pg.wait_for_timeout(1200)
                pg.add_script_tag(content=src)
                res = pg.evaluate(AXE_RUN, dict(runOnly=["wcag2a", "wcag2aa"]))
                print("AXE", name, w, theme, len(res), [v[:3] for v in res], [v[3][:300] for v in res][:2])
                ctx.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        br = launch(p)
        os.makedirs(SHOTS, exist_ok=True)
        for fn in sys.argv[1:]:
            print("####", fn)
            globals()[fn](br)
        br.close()
