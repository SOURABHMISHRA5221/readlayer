"""Probe: how Check Grounding behaves on the frozen faithfulness cards. Content only."""

import asyncio
import json
import sys
from pathlib import Path

import google.auth
import google.auth.transport.requests
import httpx
import yaml

from app.explain.inputs import split_sentences

PROJECT = "readlayer-sourabh-26"
URL = (
    f"https://discoveryengine.googleapis.com/v1/projects/{PROJECT}/locations/global/"
    "groundingConfigs/default_grounding_config:check"
)
CASES = Path(sys.argv[1]) if len(sys.argv) > 2 else Path(".")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("out.json")


def token() -> str:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


async def check(client, tok, answer, facts, threshold=0.6):
    body = {
        "answerCandidate": answer,
        "facts": [{"factText": f} for f in facts],
        "groundingSpec": {"citationThreshold": threshold, "enableClaimLevelScore": True},
    }
    for attempt in range(4):
        r = await client.post(
            URL,
            json=body,
            headers={"Authorization": f"Bearer {tok}", "X-Goog-User-Project": PROJECT},
        )
        if r.status_code == 429 or r.status_code >= 500:
            await asyncio.sleep(2 * (attempt + 1))
            continue
        break
    if r.status_code != 200:
        return {"error": r.status_code, "body": r.text[:400]}
    return r.json()


async def main():
    tok = token()
    adv = yaml.safe_load((CASES / "faithfulness_adversarial.yaml").read_text())
    good = yaml.safe_load((CASES / "faithfulness_good.yaml").read_text())
    sem = asyncio.Semaphore(4)
    out = []
    chars = 0

    async with httpx.AsyncClient(timeout=30) as client:

        async def one(case):
            nonlocal chars
            para = case["paragraph"]
            says = case["card"]["author_says"]
            bg = case["card"]["background"]
            c = case["concept"]
            sents = [s for _, s in split_sentences(para)]
            defs = [f"{c['label']}: {c['definition']}"] + [
                f"{p['label']}: {p['definition']}" for p in c.get("prerequisites", [])
            ]
            async with sem:
                by_sentence = await check(client, tok, says, sents)
                whole = await check(client, tok, says, [para])
                row = {
                    "id": case["id"],
                    "kind": case.get("perturbation", "good"),
                    "mode": case.get("mode", "span"),
                    "says": says,
                    "sentences": sents,
                    "by_sentence": by_sentence,
                    "whole": whole,
                }
                chars += 2 * len(says)
                if case["id"].startswith("G"):
                    row["background"] = bg
                    row["defs"] = defs
                    row["bg_vs_defs"] = await check(client, tok, bg, defs)
                    chars += len(bg)
            out.append(row)

        await asyncio.gather(*(one(c) for c in adv + good))
    out.sort(key=lambda r: r["id"])
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("answer characters sent:", chars, "cases:", len(out))


if __name__ == "__main__":
    asyncio.run(main())
