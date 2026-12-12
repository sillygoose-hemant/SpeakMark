"""A small dynamic time warping implementation for short trigger sounds."""

from __future__ import annotations

import numpy as np


def dtw_distance(a: np.ndarray, b: np.ndarray, band: float = 0.5) -> float:
    """Average per-step Euclidean distance along the best warping path.

    `a`, `b`: (frames, dims). A Sakoe-Chiba band (fraction of the longer length) keeps the
    path near the diagonal.
    """
    n, m = len(a), len(b)
    if n == 0 or m == 0:
        return float("inf")
    cost = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(axis=2))
    w = max(int(band * max(n, m)), abs(n - m) + 1)
    inf = np.inf
    acc = np.full((n + 1, m + 1), inf)
    steps = np.zeros((n + 1, m + 1))
    acc[0, 0] = 0.0
    for i in range(1, n + 1):
        lo, hi = max(1, i - w), min(m, i + w)
        for j in range(lo, hi + 1):
            prev = (acc[i - 1, j - 1], acc[i - 1, j], acc[i, j - 1])
            k = int(np.argmin(prev))
            pi, pj = ((i - 1, j - 1), (i - 1, j), (i, j - 1))[k]
            acc[i, j] = cost[i - 1, j - 1] + prev[k]
            steps[i, j] = steps[pi, pj] + 1
    if not np.isfinite(acc[n, m]):
        return float("inf")
    return float(acc[n, m] / steps[n, m])
