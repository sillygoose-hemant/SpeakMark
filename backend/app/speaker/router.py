"""Who spoke? Owner verification + clustering of everyone else (brief §9.2, §10).

Runs entirely on the backend; embeddings and scores are never sent to OpenRouter.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import numpy as np

from app.schemas import ws
from app.speaker.cluster import OnlineClusterer
from app.speaker.embed import Embedder, cosine
from app.speaker.enroll import VoiceModel

if TYPE_CHECKING:
    from app.session.conversation import Conversation, Route

REVERIFY_UTTERANCES = 4
REVERIFY_WINDOW_S = 15.0


class VoiceRouter:
    def __init__(
        self,
        model: VoiceModel | None,
        embedder: Embedder,
        *,
        cluster_sim: float = 0.6,
        max_clusters: int = 6,
    ) -> None:
        self.model = model
        self.embedder = embedder
        self.clusterer = OnlineClusterer(
            threshold=embedder.cluster_sim or cluster_sim, max_clusters=max_clusters
        )
        self.reverify_scores: list[float] | None = None
        self.reverify_until = 0.0

    def reset(self) -> None:
        self.clusterer.reset()

    async def start_reverify(self, conv: Conversation) -> None:
        if self.model is None:
            conv.status.reverify([])
            await conv.send(ws.ReverifyState(active=False, passed=False))
            await conv.send_status()
            return
        self.reverify_scores = []
        self.reverify_until = time.monotonic() + REVERIFY_WINDOW_S
        await conv.send(ws.ReverifyState(active=True))
        conv.spawn(self._reverify_timeout(conv))

    async def _reverify_timeout(self, conv: Conversation) -> None:
        await asyncio.sleep(REVERIFY_WINDOW_S)
        if self.reverify_scores is not None:
            await self._finish_reverify(conv)

    async def _finish_reverify(self, conv: Conversation) -> None:
        scores = self.reverify_scores or []
        self.reverify_scores = None
        passed = conv.status.reverify(scores)
        await conv.send(ws.ReverifyState(active=False, passed=passed))
        await conv.send_status()

    async def __call__(self, conv: Conversation, audio: np.ndarray, duration: float) -> Route:
        from app.session.conversation import Route

        t0 = time.perf_counter()
        emb = await asyncio.to_thread(self.embedder.embed, audio)
        score = cosine(emb, self.model.voiceprint) if self.model is not None else 0.0
        ms = (time.perf_counter() - t0) * 1e3

        if self.reverify_scores is not None:
            self.reverify_scores.append(score)
            if len(self.reverify_scores) >= REVERIFY_UTTERANCES:
                await self._finish_reverify(conv)
            return Route("owner", False, score, ms, embedding=emb, ignore=True)

        if self.model is not None:
            is_owner = conv.status.observe(score, duration, conv.options_showing)
            await conv.send_status()
            if is_owner:
                return Route("owner", True, score, ms, embedding=emb)

        idx, _, _ = self.clusterer.assign(emb)
        speaker_id = f"p{idx}"
        conv.speaker(speaker_id)
        return Route(speaker_id, False, score, ms, embedding=emb)
