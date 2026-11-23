"""Chrome Web Store images for the Gloss extension (finals w1-reach), made from captures that
already exist in the repo: the extension on a live page and its popup (the landing's shots,
tools/shots/landing_extension.py), the popup refusing private pages and the Connect page (M8
evidence). No browser session against any server, no model call: local files only.

    uv run --project apps/api python tools/finals/webstore/make_assets.py

Writes tools/finals/webstore/assets/: four 1280x800 screenshots and the 440x280 small promo tile
as JPEG (the store takes JPEG or 24-bit PNG without alpha), and the 128px icon.
"""

import asyncio
import base64
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "shots"))
import cdp  # noqa: E402

OUT = Path(__file__).resolve().parent / "assets"
LANDING = ROOT / "apps" / "web" / "public" / "landing"
M8 = ROOT / "docs" / "evidence" / "m8"
FONTS = ROOT / "apps" / "web" / "public" / "fonts"
ICON = ROOT / "apps" / "extension" / "public" / "icons" / "margo-128.png"

CSS = f"""
@font-face {{ font-family: Grotesk; src: url('{(FONTS / "schibsted-grotesk-latin-v1.woff2").as_uri()}'); font-weight: 400 900; }}
@font-face {{ font-family: Serif4; src: url('{(FONTS / "source-serif-4-latin-v1.woff2").as_uri()}'); font-weight: 400 700; }}
* {{ box-sizing: border-box; margin: 0; }}
html, body {{ width: 100%; height: 100%; overflow: hidden; background: #f7f7f5; color: #1c1c1c; }}
body {{ font-family: Grotesk, system-ui, sans-serif; }}
.full {{ width: 100vw; height: 100vh; object-fit: cover; object-position: top left; display: block; }}
.split {{ display: grid; grid-template-columns: 5fr 6fr; align-items: center; gap: 56px; height: 100vh; padding: 0 88px; }}
.eyebrow {{ font: 600 15px/1 Grotesk; letter-spacing: 0.08em; text-transform: uppercase; color: #0a5a52; }}
h1 {{ margin-top: 18px; font: 800 58px/1.04 Grotesk; letter-spacing: -0.03em; text-wrap: balance; }}
p.lede {{ margin-top: 22px; font: 400 24px/1.45 Serif4, Georgia, serif; color: #3a3a3a; max-width: 22ch; }}
.stage {{ display: flex; justify-content: center; align-items: center; gap: 20px; }}
.stage img {{ display: block; border-radius: 14px; box-shadow: 0 1px 2px rgb(28 27 25 / 0.08), 0 28px 60px -18px rgb(28 27 25 / 0.35); }}
.stage img.tilt-l {{ transform: translateY(18px) rotate(-2deg); }}
.stage img.tilt-r {{ transform: translateY(18px) rotate(2deg); }}
.tile {{ display: grid; align-content: center; gap: 14px; height: 100vh; padding: 0 36px; background: #ffffff; border-bottom: 10px solid #0d6b62; }}
.tile .brand {{ display: flex; align-items: center; gap: 12px; font: 800 40px/1 Grotesk; letter-spacing: -0.03em; }}
.tile .brand img {{ width: 52px; height: 52px; }}
.tile p {{ font: 400 21px/1.3 Serif4, Georgia, serif; color: #3a3a3a; }}
"""


def page_html(body: str) -> str:
    return f"<!doctype html><meta charset='utf-8'><style>{CSS}</style>{body}"


def split(eyebrow: str, title: str, lede: str, stage: str) -> str:
    return page_html(
        f"<main class='split'><div><p class='eyebrow'>{eyebrow}</p><h1>{title}</h1>"
        f"<p class='lede'>{lede}</p></div><div class='stage'>{stage}</div></main>"
    )


def img(path: Path, width: int, cls: str = "") -> str:
    return f"<img src='{path.as_uri()}' width='{width}' class='{cls}' alt=''>"


SHOTS: dict[str, tuple[int, int, str]] = {
    "screenshot-1-notes-on-the-page": (1280, 800, page_html(
        f"<img class='full' src='{(LANDING / 'shot-extension@2x.webp').as_uri()}' alt=''>")),
    "screenshot-2-runs-when-you-click": (1280, 800, split(
        "One click, one page", "Nothing runs until you press the button",
        "No background access, no reading along as you browse. Gloss sees a page only when you ask it to.",
        img(LANDING / "shot-popup@2x.webp", 560))),
    "screenshot-3-refuses-private-pages": (1280, 800, split(
        "Private stays private", "It won't read mail, banking or password pages",
        "On pages like these the popup says no and sends nothing.",
        img(M8 / "popup-refused-gmail-tab.png", 270, "tilt-l")
        + img(M8 / "popup-refused-bank-login.png", 270, "tilt-r"))),
    "screenshot-4-what-it-can-see": (1280, 800, page_html(
        f"<img class='full' src='{(M8 / 'connect-google-1440-light.png').as_uri()}' alt=''>")),
    "promo-small": (440, 280, page_html(
        f"<main class='tile'><div class='brand'><img src='{ICON.as_uri()}' alt=''>gloss</div>"
        "<p>Notes on the ideas you'd miss, explained your way.</p></main>")),
}  # fmt: skip


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    work = cdp.OUT / "webstore-html"
    work.mkdir(parents=True, exist_ok=True)
    cdp.launch()
    page, ws = await cdp.open_page()
    try:
        for name, (width, height, html) in SHOTS.items():
            source = work / f"{name}.html"
            source.write_text(html)
            await page.send("Emulation.setDeviceMetricsOverride", width=width, height=height,
                            deviceScaleFactor=1, mobile=False)  # fmt: skip
            await page.goto(source.as_uri(), wait=0.8)
            await page.eval("document.fonts.ready.then(() => 'ok')")
            shot = await page.send("Page.captureScreenshot", format="jpeg", quality=94)
            target = OUT / f"{name}-{width}x{height}.jpg"
            target.write_bytes(base64.b64decode(shot["data"]))
            print("wrote", target.relative_to(ROOT))
    finally:
        await ws.close()
        cdp.stop()
    shutil.copyfile(ICON, OUT / "icon-128.png")
    print("wrote", (OUT / "icon-128.png").relative_to(ROOT))


if __name__ == "__main__":
    asyncio.run(main())
