"""Run one turn: provider call → schema/rule validation → retry once → escalate → postprocess."""

from __future__ import annotations

import logging

from app.llm.turn import TurnContext, TurnValidationError, postprocess, validate
from app.providers.base import LLMResult, ProviderError, Providers

log = logging.getLogger("speakmark.llm")


async def run_turn(providers: Providers, ctx: TurnContext) -> LLMResult:
    errors: list[str] = []
    for escalate in (False, False, True):
        try:
            res = await providers.turn(ctx, escalate=escalate)
            validate(res.result)
        except TurnValidationError as e:
            errors.append(str(e))
            log.warning("turn output rejected (escalate=%s): %s", escalate, e)
            continue
        res.result = postprocess(res.result, ctx)
        return res
    raise ProviderError("bad_llm_output", "Could not get usable options: " + "; ".join(errors))
