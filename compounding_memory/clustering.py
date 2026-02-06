from __future__ import annotations

import collections
import datetime as dt
import math
from collections.abc import Callable
from dataclasses import dataclass, field


def _dot(a: list[float], b: list[float]) -> float:
    s = 0.0
    for x, y in zip(a, b, strict=False):
        s += x * y
    return s


def _l2_normalize(vec: list[float]) -> list[float]:
    norm_sq = 0.0
    for x in vec:
        norm_sq += x * x
    if norm_sq <= 0.0:
        return vec
    inv = 1.0 / math.sqrt(norm_sq)
    return [x * inv for x in vec]


@dataclass
class Cluster:
    id: str
    centroid: list[float]
    created_at: str
    updated_at: str
    last_ts: int
    episodes: int = 0
    lines: int = 0
    errors: collections.Counter[str] = field(default_factory=collections.Counter)
    tools: collections.Counter[str] = field(default_factory=collections.Counter)
    missing: collections.Counter[str] = field(default_factory=collections.Counter)
    file_exts: collections.Counter[str] = field(default_factory=collections.Counter)
    error_mentions: int = 0


def utc_now_iso() -> str:
    return dt.datetime.now(tz=dt.timezone.utc).isoformat(timespec="seconds")


def next_cluster_id(n: int) -> str:
    return f"c{n:04d}"


class OnlineCosineClusterer:
    def __init__(self, *, clusters: list[Cluster], threshold: float) -> None:
        self.clusters = clusters
        self.threshold = threshold

    def best_match(self, vec: list[float]) -> tuple[Cluster | None, float]:
        best: Cluster | None = None
        best_sim = -1.0
        for c in self.clusters:
            sim = _dot(vec, c.centroid)
            if sim > best_sim:
                best_sim = sim
                best = c
        return best, best_sim

    def assign_or_create(
        self,
        *,
        vec: list[float],
        ts: int,
        make_new: Callable[[], Cluster],
    ) -> tuple[Cluster, bool, float]:
        best, sim = self.best_match(vec)
        if best is not None and sim >= self.threshold:
            return best, False, sim
        created = make_new()
        self.clusters.append(created)
        return created, True, 1.0


def update_cluster_centroid(cluster: Cluster, vec: list[float]) -> None:
    # Running mean centroid, then normalize.
    n = max(cluster.episodes, 0)
    if n <= 0:
        cluster.centroid = vec
        return
    mean = [(cluster.centroid[i] * n + vec[i]) / (n + 1) for i in range(len(vec))]
    cluster.centroid = _l2_normalize(mean)


def bounded_counter(counter: collections.Counter[str], n: int) -> dict[str, int]:
    return {k: int(v) for k, v in counter.most_common(n)}


def rrf_fuse(
    ranked_lists: list[list[str]],
    *,
    k: int = 60,
    weights: list[float] | None = None,
) -> list[tuple[str, float]]:
    weights = weights or [1.0] * len(ranked_lists)
    scores: dict[str, float] = {}
    for list_idx, items in enumerate(ranked_lists):
        w = weights[list_idx] if list_idx < len(weights) else 1.0
        for rank, item in enumerate(items):
            scores[item] = scores.get(item, 0.0) + w / (k + rank + 1)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
