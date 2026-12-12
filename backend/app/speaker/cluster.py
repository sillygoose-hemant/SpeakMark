"""Online clustering of other people's voices into Person 1, Person 2… (brief §9.2)."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.speaker.embed import normalize


@dataclass
class Cluster:
    index: int
    centroid: np.ndarray
    count: int = 1


@dataclass
class OnlineClusterer:
    threshold: float = 0.6
    max_clusters: int = 6
    clusters: list[Cluster] = field(default_factory=list)

    def assign(self, emb: np.ndarray) -> tuple[int, float, bool]:
        """Returns (cluster index starting at 1, similarity, is_new)."""
        emb = normalize(emb)
        best, best_sim = None, -1.0
        for c in self.clusters:
            sim = float(np.dot(c.centroid, emb))
            if sim > best_sim:
                best, best_sim = c, sim
        if best is not None and (
            best_sim >= self.threshold or len(self.clusters) >= self.max_clusters
        ):
            best.centroid = normalize(best.centroid * best.count + emb)
            best.count += 1
            return best.index, best_sim, False
        c = Cluster(index=len(self.clusters) + 1, centroid=emb)
        self.clusters.append(c)
        return c.index, best_sim if best is not None else 0.0, True

    def reset(self) -> None:
        self.clusters.clear()
