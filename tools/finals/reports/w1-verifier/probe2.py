"""Probe 2: facts = [whole paragraph, sentence 1..n]. Which facts get cited? Content only."""

import asyncio
import json
import sys
from pathlib import Path

import httpx
import yaml
from probe_grounding import check, token

from app.explain.inputs import split_sentences

CASES = Path(sys.argv[1])
OUT = Path(sys.argv[2])


async def main():
    tok = token()
    adv = yaml.safe_load((CASES / "faithfulness_adversarial.yaml").read_text())
    good = yaml.safe_load((CASES / "faithfulness_good.yaml").read_text())
    sem = asyncio.Semaphore(4)
    out = []
    async with httpx.AsyncClient(timeout=30) as client:

        async def one(case):
            para = case["paragraph"]
            says = case["card"]["author_says"]
            sents = [s for _, s in split_sentences(para)]
            async with sem:
                res = await check(client, tok, says, [para] + sents)
            out.append({"id": case["id"], "n_sent": len(sents), "says": says, "res": res})

        await asyncio.gather(*(one(c) for c in adv + good))
    out.sort(key=lambda r: r["id"])
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for r in out:
        res = r["res"]
        if "error" in res:
            print(r["id"], "ERR", res)
            continue
        chunks = res.get("citedChunks", [])
        line = []
        for c in res.get("claims", []):
            srcs = [chunks[i].get("source") for i in c.get("citationIndices", [])]
            line.append(f"{c.get('score', -1):.2f}->{srcs}")
        print(r["id"], f"sup={res.get('supportScore', -1):.2f}", f"n_sent={r['n_sent']}", line)
    first = next(r for r in out if r["id"] == "G23")
    print(json.dumps(first["res"], indent=1)[:1800])


asyncio.run(main())
