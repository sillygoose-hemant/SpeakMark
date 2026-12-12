"""Evaluate the A/K/M/U trigger matcher on a folder of labelled clips (brief §20 Phase 4).

Layout: DIR/A/*.wav, DIR/K/*.wav, DIR/M/*.wav, DIR/U/*.wav (one speaker per folder tree),
optionally DIR/none/*.wav for words or noises that must NOT select anything.
Leave-one-out: each clip is matched against templates built from all the other clips.

    uv run python scripts/eval_letters.py path/to/clips [--json] [--no-embeddings]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.session.audio import decode, resample  # noqa: E402
from app.triggers.features import mfcc_features  # noqa: E402
from app.triggers.matcher import LetterMatcher  # noqa: E402

SLOTS = ("A", "K", "M", "U")


def load(path: Path) -> np.ndarray:
    audio, sr = decode(path.read_bytes(), "wav")
    return resample(audio, sr)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-embeddings", action="store_true")
    args = ap.parse_args()

    embedder = None
    if not args.no_embeddings:
        from app.speaker.embed import get_embedder

        embedder = get_embedder()

    clips = []
    for label in (*SLOTS, "none"):
        for f in sorted((args.folder / label).glob("*.wav")):
            a = load(f)
            clips.append((label, f.name, mfcc_features(a), embedder.embed(a) if embedder else None))
    letters = [c for c in clips if c[0] in SLOTS]
    cols = [*SLOTS, "confirm", "-"]
    confusion = {lab: dict.fromkeys(cols, 0) for lab in (*SLOTS, "none")}
    correct = 0
    for i, (label, _name, feats, emb) in enumerate(clips):
        others = [c for j, c in enumerate(letters) if c is not clips[i]]
        templates = {s: [c[2] for c in others if c[0] == s] for s in SLOTS}
        embs = (
            {s: np.mean([c[3] for c in others if c[0] == s], axis=0) for s in SLOTS}
            if embedder
            else {}
        )
        m = LetterMatcher(templates, embs).match_features(feats, emb)
        outcome = m.best_key if m.select else ("confirm" if m.plausible else "-")
        confusion[label][outcome] += 1
        correct += outcome == label or (label == "none" and outcome == "-")
    n = len(clips)
    acc = correct / n if n else 0.0
    if not args.json:
        print(f"clips: {n}   accuracy (selected correctly / rejected): {acc:.1%}")
        print("truth \\ outcome " + " ".join(f"{c:>8}" for c in cols))
        for lab, row in confusion.items():
            if sum(row.values()):
                print(f"{lab:>15} " + " ".join(f"{row[c]:>8}" for c in cols))
    if args.json:
        print(
            json.dumps(
                {
                    "n": n,
                    "accuracy": acc,
                    "confusion": {k: v for k, v in confusion.items() if sum(v.values())},
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
