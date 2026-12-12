"""Speakable forms for TTS: card endings, codes and postcodes are read digit by digit.

On screen the option keeps its normal form ("4821"); TTS gets "four, eight, two, one".
"""

from __future__ import annotations

import re

DIGITS = {
    "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
    "de": ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun"],
}

# Three or more digits, optionally grouped by spaces or dashes (card numbers, PINs, phone).
_DIGIT_RUN = re.compile(r"(?<![\w.,:])\d(?:[ -]?\d){2,}(?![\w.,:]?\d)")
# UK postcodes, e.g. "SW1A 1AA", "M1 1AE".
_UK_POSTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?) ?(\d[A-Z]{2})\b")
# German postcodes are 5 digits; they are covered by the digit run rule.


def _lang(locale: str) -> str:
    return "de" if locale.startswith("de") else "en"


def spell_digits(run: str, locale: str) -> str:
    words = DIGITS[_lang(locale)]
    return ", ".join(words[int(c)] for c in run if c.isdigit())


def _spell_code(code: str, locale: str) -> str:
    words = DIGITS[_lang(locale)]
    return " ".join(words[int(c)] if c.isdigit() else c for c in code)


def to_speakable(text: str, locale: str) -> str:
    out = _UK_POSTCODE.sub(
        lambda m: f"{_spell_code(m.group(1), locale)}, {_spell_code(m.group(2), locale)}", text
    )
    return _DIGIT_RUN.sub(lambda m: spell_digits(m.group(0), locale), out)
