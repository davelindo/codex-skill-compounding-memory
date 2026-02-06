from __future__ import annotations

import base64
import collections
import hashlib
import math
import re
import struct
from dataclasses import dataclass


def _l2_normalize(vec: list[float]) -> list[float]:
    norm_sq = 0.0
    for x in vec:
        norm_sq += x * x
    if norm_sq <= 0.0:
        return vec
    inv = 1.0 / math.sqrt(norm_sq)
    return [x * inv for x in vec]


@dataclass
class EmbedInfo:
    backend: str
    model: str
    dim: int


class Embedder:
    def info(self) -> EmbedInfo:
        raise NotImplementedError

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class DeterministicTestEmbedder(Embedder):
    """Deterministic embeddings for tests (no downloads, no heavy deps)."""

    def __init__(self, *, dim: int = 384, model: str = "deterministic-test") -> None:
        self._dim = dim
        self._model = model

    def info(self) -> EmbedInfo:
        return EmbedInfo(backend="test", model=self._model, dim=self._dim)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            # Hash -> pseudo-random floats in [-1, 1], then normalize.
            seed = hashlib.sha256(t.encode("utf-8", errors="replace")).digest()
            needed = self._dim * 4
            buf = bytearray()
            counter = 0
            while len(buf) < needed:
                h = hashlib.sha256(seed + struct.pack("<I", counter)).digest()
                buf.extend(h)
                counter += 1
            ints = struct.unpack("<" + ("I" * self._dim), bytes(buf[:needed]))
            vec = [((i / 2**32) * 2.0) - 1.0 for i in ints]
            out.append(_l2_normalize(vec))
        return out


class FastembedEmbedder(Embedder):
    def __init__(self, *, model: str, batch_size: int = 32) -> None:
        self._model_name = model
        self._batch_size = batch_size
        self._embedder = None
        self._dim: int = 0

    def _ensure(self) -> None:
        if self._embedder is not None:
            return
        # Import lazily so help/other commands are fast.
        from fastembed import TextEmbedding  # type: ignore

        self._embedder = TextEmbedding(model_name=self._model_name)

    def info(self) -> EmbedInfo:
        return EmbedInfo(backend="fastembed", model=self._model_name, dim=self._dim)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self._ensure()
        assert self._embedder is not None

        # Avoid empty strings (some embedders treat them specially).
        inputs = [t if t.strip() else "(empty)" for t in texts]
        try:
            gen = self._embedder.embed(inputs, batch_size=self._batch_size)
        except TypeError:
            gen = self._embedder.embed(inputs)

        out: list[list[float]] = []
        for v in gen:
            # v is typically a numpy array(dtype=float32); coerce to python floats.
            vec = [float(x) for x in v]
            vec = _l2_normalize(vec)
            out.append(vec)

        if out and self._dim == 0:
            self._dim = len(out[0])
        return out


class HashingEmbedder(Embedder):
    """Stdlib-only fallback embedder.

    Uses a simple feature hashing trick over sanitized tokens.
    """

    _RE_TOKEN = re.compile(r"<[A-Z_]+>|[a-z0-9][a-z0-9_./:-]{1,50}", re.IGNORECASE)

    def __init__(self, *, dim: int = 384, model: str = "hashing-v1") -> None:
        self._dim = dim
        self._model = model

    def info(self) -> EmbedInfo:
        return EmbedInfo(backend="hash", model=self._model, dim=self._dim)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        dim = self._dim

        for t in texts:
            vec = [0.0] * dim
            if t:
                tokens = [m.group(0).lower() for m in self._RE_TOKEN.finditer(t)]
                counts = collections.Counter(tokens)
                for tok, count in counts.items():
                    # 64-bit stable hash; use low bits for index, next bit for sign.
                    h = hashlib.blake2b(tok.encode("utf-8", errors="replace"), digest_size=8).digest()
                    idx = int.from_bytes(h[:4], "little") % dim
                    sign = 1.0 if (h[4] & 1) == 0 else -1.0
                    weight = 1.0 + math.log1p(count)
                    vec[idx] += sign * weight
            out.append(_l2_normalize(vec))

        return out


def encode_f32(vec: list[float]) -> str:
    """Encode float32 vector as base64 for compact JSON state."""

    data = struct.pack("<" + ("f" * len(vec)), *vec)
    return base64.b64encode(data).decode("ascii")


def decode_f32(data_b64: str, *, dim: int) -> list[float]:
    raw = base64.b64decode(data_b64.encode("ascii"))
    vals = struct.unpack("<" + ("f" * dim), raw)
    return list(vals)
