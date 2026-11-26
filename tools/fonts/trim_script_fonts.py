"""Self-hosted, trimmed fonts for notes in Hindi and Tamil (finals w2-languages; decision 47's way).

    uv run --with fonttools==4.60.1 --with brotli==1.1.0 python tools/fonts/trim_script_fonts.py

Downloads the pinned Fontsource variable packages for Noto Sans Devanagari and Noto Sans Tamil
(npm registry tarballs), takes each script's own `wght` file, limits the weight axis to 400-600 and
writes WOFF2 files to apps/web/public/fonts/scripts/ with the OFL. A separate folder: trim_fonts.py
replaces every .woff2 in public/fonts/ when it runs. The web app loads these only when a note in
that language arrives (apps/web/src/lib/noteFonts.ts), so English readers never fetch them.
Simplified Chinese uses system fonts (a CJK file is several MB). No third party sees the choice.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from trim_fonts import ROOT, fetch, trimmed  # noqa: E402

OUT = ROOT / "apps/web/public/fonts/scripts"
PACKAGES = {
    "@fontsource-variable/noto-sans-devanagari": "5.3.0",
    "@fontsource-variable/noto-sans-tamil": "5.3.0",
}
VERSION = "v1"  # bump when the files change (the URLs are cached as immutable)
WEIGHTS = (400, 600)
# (package, file in the package's files/, output stem)
FACES = (
    ("@fontsource-variable/noto-sans-devanagari", "noto-sans-devanagari-devanagari-wght-normal",
     "noto-sans-devanagari"),
    ("@fontsource-variable/noto-sans-tamil", "noto-sans-tamil-tamil-wght-normal", "noto-sans-tamil"),
)  # fmt: skip


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {"packages": PACKAGES, "files": {}}
    with tempfile.TemporaryDirectory() as tmp:
        roots = {p: fetch(p, v, Path(tmp)) for p, v in PACKAGES.items()}
        for package, stem, out_stem in FACES:
            src = roots[package] / "files" / f"{stem}.woff2"
            data = trimmed(src, *WEIGHTS)
            name = f"{out_stem}-{VERSION}.woff2"
            (OUT / name).write_bytes(data)
            report["files"][name] = {
                "from": f"{package}/files/{src.name}",
                "wght": list(WEIGHTS),
                "in_bytes": src.stat().st_size,
                "out_bytes": len(data),
            }
        licence = roots["@fontsource-variable/noto-sans-devanagari"] / "LICENSE"
        (OUT / "OFL.txt").write_text(
            "Noto Sans Devanagari and Noto Sans Tamil, via Fontsource. Both under the SIL Open Font "
            "License 1.1:\n\n" + licence.read_text()
        )
    (OUT / "fonts.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
