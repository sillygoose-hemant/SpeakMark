"""Phase 2 acceptance against real OpenRouter (needs OPENROUTER_API_KEY).

For each fixture: STT → turn LLM → validation; repeats N times and reports p50/p95 latency
from the end of the utterance to 4 valid options, plus one TTS call.

    uv run python scripts/live_check.py --runs 5
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_models_config, get_settings  # noqa: E402
from app.llm.service import run_turn  # noqa: E402
from app.llm.turn import TurnContext  # noqa: E402
from app.providers.openrouter import OpenRouterProviders  # noqa: E402
from app.schemas.ws import Style  # noqa: E402

FIX = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
CASES = [
    ("ivr_en.wav", "en-GB", "automated_system"),
    ("how_are_you_en.wav", "en-GB", "people"),
    ("ivr_de.wav", "de-DE", "automated_system"),
    ("wie_geht_de.wav", "de-DE", "people"),
]


async def main(runs: int) -> int:
    settings = get_settings()
    if not settings.openrouter_api_key:
        print("Set OPENROUTER_API_KEY first.")
        return 2
    p = OpenRouterProviders(settings, get_models_config())
    await p.discover()
    for task, missing in p.missing().items():
        print(f"{task:10} active={p.chain(task)} missing={missing}")
    ok = True
    for name, locale, mode in CASES:
        times = []
        for _ in range(runs):
            t0 = time.perf_counter()
            stt = await p.transcribe((FIX / name).read_bytes(), locale, [])
            ctx = TurnContext(
                event="other_turn", mode=mode, locale=locale, style=Style(), turns=[],
                latest=stt.text, latest_speaker="Person 1",
            )  # fmt: skip
            res = await run_turn(p, ctx)
            times.append(time.perf_counter() - t0)
            assert len(res.result.options) in (0, 4)
        p50 = statistics.median(times)
        p95 = sorted(times)[max(0, int(0.95 * len(times)) - 1)]
        print(f"{name:22} '{stt.text[:40]}' → {[o.text for o in res.result.options]}")
        print(f"{'':22} p50={p50:.2f}s p95={p95:.2f}s {'OK' if p50 < 2 else 'SLOW'}")
        ok &= p50 < 2
    t0 = time.perf_counter()
    audio = b"".join([c async for c in p.tts("I'm well, thank you.", "en-GB", None)])
    print(f"tts: {len(audio)} bytes in {time.perf_counter() - t0:.2f}s")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    sys.exit(asyncio.run(main(ap.parse_args().runs)))
