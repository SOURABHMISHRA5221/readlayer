"""Palette-compress screenshots in place (256 colours), so the report's PNGs stay small.

    /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 tools/finals/reports/ux/shrink.py <png> [...]
"""
import sys

from PIL import Image

for path in sys.argv[1:]:
    with Image.open(path) as im:
        small = im.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    small.save(path, optimize=True)
