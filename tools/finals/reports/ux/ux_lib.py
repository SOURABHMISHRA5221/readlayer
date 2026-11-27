"""Shared helpers for the w4-ux review (staging only). Run with the system Python 3.13 Playwright.
No model calls: these helpers only open pages, tap notes and read state."""
import json
import os
import time

from playwright.sync_api import sync_playwright

URL = "https://readlayer-sourabh-26--finals-z8iq0tdm.web.app"
HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
EXE = os.path.expanduser(
    "~/Library/Caches/ms-playwright/chromium_headless_shell-1208/chrome-headless-shell-mac-arm64/chrome-headless-shell"
)
STATE = os.path.join(HERE, ".state.json")  # gitignored-style scratch: demo session storage
CONTROLS = open(os.path.join(HERE, "controls.js")).read()
WIDTHS = [390, 768, 1440]
FORBIDDEN = ["score", "streak", "percent", "%", "right", "wrong", "correct", "incorrect"]


def launch(p, reduced=False):
    return p.chromium.launch(executable_path=EXE)


def context(browser, width, state=None, reduced=False):
    kw = dict(viewport=dict(width=width, height=844 if width < 700 else 1000), device_scale_factor=2)
    if width < 700:
        kw["has_touch"] = True
    if state and os.path.exists(state):
        kw["storage_state"] = state
    if reduced:
        kw["reduced_motion"] = "reduce"
    return browser.new_context(**kw)


def set_theme(page, theme):
    page.evaluate(
        "t => (localStorage.setItem('readlayer:theme', t), document.documentElement.dataset.theme = t, window.dispatchEvent(new Event('rl:theme')))",
        theme,
    )
    page.wait_for_timeout(400)


def shot(page, name, full=False):
    path = os.path.join(SHOTS, name + ".png")
    page.screenshot(path=path, full_page=full)
    return path


def controls(page):
    return page.evaluate(CONTROLS)


def hscroll(page):
    return page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")


def start_demo(page):
    page.goto(URL + "/", wait_until="networkidle")
    page.get_by_role("button", name="Try the demo").first.click()
    page.wait_for_timeout(6000)


def text(page):
    return page.evaluate("() => document.body.innerText")


def forbidden_hits(t):
    import re
    hits = []
    for w in ["score", "streak", "percent", "wrong", "correct", "incorrect", "right"]:
        for m in re.finditer(r"\b" + w + r"\w*", t, re.I):
            s = max(0, m.start() - 40)
            hits.append(t[s:m.end() + 40].replace("\n", " "))
    for m in re.finditer(r"\d+\s?%", t):
        s = max(0, m.start() - 40)
        hits.append(t[s:m.end() + 20].replace("\n", " "))
    return hits
