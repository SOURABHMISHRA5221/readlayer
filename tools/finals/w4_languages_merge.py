"""w4-languages (plan R2): merge one `--ids` re-run into its gated run. $0, offline.

    uv run --project apps/api python tools/finals/w4_languages_merge.py <gate.json> <rerun.json>

Rows of the re-run replace the gate's rows with the same (language, kind, id, part); everything
else is kept. The summary is recomputed with the runner's own `summarise` and written, with both
source names, to `<gate>_merged.json`. Rows the re-run did not cover stay as they were.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "api"))
from evals.languages import summarise


def key(r: dict) -> tuple:
    return (r["language"], r["kind"], r["id"], r.get("part"))


def merge(gate: dict, rerun: dict) -> dict:
    new = {key(r): r for r in rerun["rows"]}
    rows = [new.pop(key(r), r) for r in gate["rows"]]
    if new:
        raise SystemExit(f"re-run rows not in the gate: {sorted(new)}")
    return {**gate, "rows": rows, "summary": summarise(rows)}


def main() -> int:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    gate_path, rerun_path = Path(sys.argv[1]), Path(sys.argv[2])
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    rerun = json.loads(rerun_path.read_text(encoding="utf-8"))
    out = merge(gate, rerun) | {"merged_from": [gate_path.name, rerun_path.name]}
    path = gate_path.with_name(gate_path.stem + "_merged.json")
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n")
    print(
        json.dumps(
            {"summary": out["summary"], "saved": str(path)},
            indent=1,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
