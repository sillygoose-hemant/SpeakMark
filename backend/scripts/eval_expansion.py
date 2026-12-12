"""Run the 30-case expansion check per locale against real OpenRouter (needs a key).

    uv run python scripts/eval_expansion.py                # all four locales
    uv run python scripts/eval_expansion.py --locale de-DE
Exit code 0 when every locale passes ≥ 90%.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import LOCALES, get_models_config, get_settings  # noqa: E402
from app.llm.expansion_eval import load_cases, run_case  # noqa: E402
from app.providers.openrouter import OpenRouterProviders  # noqa: E402

TARGET = 0.9


async def main(locales: list[str]) -> int:
    settings = get_settings()
    if not settings.openrouter_api_key:
        print("Set OPENROUTER_API_KEY first.")
        return 2
    p = OpenRouterProviders(settings, get_models_config())
    await p.discover()
    ok = True
    for loc in locales:
        cases = load_cases(loc)
        results = []
        for case in cases:
            try:
                results.append(await run_case(p, case, loc))
            except Exception as e:  # count provider failures as failures
                print(f"  ! {case['words']}: {e}")
        passed = sum(r.passed for r in results)
        rate = passed / len(cases)
        print(
            f"{loc}: {passed}/{len(cases)} = {rate:.0%}",
            "OK" if rate >= TARGET else "BELOW TARGET",
        )
        for r in results:
            if not r.passed:
                print(f"  ✗ {r.asked!r} / {r.words!r}: {r.failures}")
        ok &= rate >= TARGET
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--locale", choices=LOCALES, action="append")
    sys.exit(asyncio.run(main(ap.parse_args().locale or list(LOCALES))))
