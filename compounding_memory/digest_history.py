#!/usr/bin/env python3
"""Create a sanitized, aggregate digest from CODEX_HOME/history.jsonl.

This digest is designed to generalize beyond hardcoded "themes" by:
- Segmenting history into time-bounded episodes
- Computing CPU embeddings (fastembed) for each episode
- Clustering episodes by cosine similarity

Important safety property:
- No raw history lines are written to disk (aggregate-only output)
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from .clustering import (
    Cluster,
    OnlineCosineClusterer,
    bounded_counter,
    next_cluster_id,
    rrf_fuse,
    update_cluster_centroid,
    utc_now_iso,
)
from .embedding import (
    DeterministicTestEmbedder,
    FastembedEmbedder,
    HashingEmbedder,
    decode_f32,
    encode_f32,
)
from .onboarding import maybe_seed_from_history
from .paths import resolve_codex_home
from .sanitize import sanitize_for_embedding


def _iso(ts_seconds: int) -> str:
    return dt.datetime.fromtimestamp(ts_seconds, tz=dt.timezone.utc).isoformat(timespec="seconds")


def _read_state(state_path: Path) -> dict:
    try:
        with state_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"version": 1, "last_history_ts": 0, "last_digest_at": None, "digests": []}


def _write_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(state_path)


@dataclass
class Episode:
    ts_min: int
    ts_max: int
    lines: int
    errors: collections.Counter[str]
    tools: collections.Counter[str]
    missing: collections.Counter[str]
    file_exts: collections.Counter[str]
    error_mentions: int
    embed_text: str
    vector: list[float] | None = None
    cluster_id: str | None = None


_RE_ERROR_CLASS = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]{0,60}(?:Error|Exception))\b")
_RE_PY_MISSING = re.compile(r"ModuleNotFoundError: No module named '([^']+)'")
_RE_NODE_MISSING = re.compile(r"Cannot find module ['\"]([^'\"]+)['\"]")
_RE_FILE_EXT = re.compile(r"\.([A-Za-z0-9]{1,6})\b")


_SAFE_FILE_EXTS = {
    "py",
    "ts",
    "tsx",
    "js",
    "jsx",
    "go",
    "rs",
    "swift",
    "java",
    "kt",
    "rb",
    "php",
    "cs",
    "cpp",
    "c",
    "h",
    "hpp",
    "yml",
    "yaml",
    "toml",
    "json",
    "jsonl",
    "md",
    "sh",
    "zsh",
    "bash",
    "ps1",
    "sql",
    "dockerfile",
}


_SAFE_TOOLS = {
    "python",
    "pip",
    "uv",
    "poetry",
    "pytest",
    "ruff",
    "mypy",
    "node",
    "npm",
    "pnpm",
    "yarn",
    "bun",
    "docker",
    "compose",
    "kubectl",
    "helm",
    "terraform",
    "gcloud",
    "aws",
    "az",
    "xcodebuild",
    "swift",
    "swiftui",
    "go",
    "rust",
    "cargo",
    "git",
    "github",
}


def _is_safe_module_name(name: str) -> bool:
    if not (1 <= len(name) <= 60):
        return False
    if any(c.isupper() for c in name):
        return False
    return bool(re.fullmatch(r"[a-z0-9_.-]+", name))


def _extract_episode_signals(text: str) -> tuple[list[str], list[str], list[str], list[str], int]:
    # Returns (errors, tools, missing_modules, file_exts, error_mentions)
    errors = []
    tools = []
    missing = []
    file_exts = []
    error_mentions = 0

    lower_words = set(re.findall(r"[a-z][a-z0-9_-]{1,30}", text.lower()))
    for w in lower_words:
        if w in _SAFE_TOOLS:
            tools.append(w)

    for m in _RE_ERROR_CLASS.finditer(text):
        errors.append(m.group(1))
    error_mentions += len(set(errors))

    for mm in _RE_PY_MISSING.finditer(text):
        name = mm.group(1)
        if _is_safe_module_name(name):
            missing.append(name)

    for mm in _RE_NODE_MISSING.finditer(text):
        name = mm.group(1)
        # Node module names often include @scope/pkg
        # Avoid printing org/project names; only keep common-ish shapes.
        if (
            1 <= len(name) <= 80
            and not any(c.isspace() for c in name)
            and re.fullmatch(r"[@a-z0-9_./-]+", name)
            and name.lower() == name
        ):
            missing.append(name)

    for fm in _RE_FILE_EXT.finditer(text):
        ext = fm.group(1).lower()
        if ext in _SAFE_FILE_EXTS:
            file_exts.append("." + ext)

    return errors, tools, missing, file_exts, error_mentions


class EpisodeBuilder:
    def __init__(self, *, gap_secs: int, max_text_chars: int, max_line_chars: int) -> None:
        self.gap_secs = gap_secs
        self.max_text_chars = max_text_chars
        self.max_line_chars = max_line_chars
        self._reset()

    def _reset(self) -> None:
        self.ts_min: int | None = None
        self.ts_max: int | None = None
        self.prev_ts: int | None = None
        self.lines = 0
        self.errors: collections.Counter[str] = collections.Counter()
        self.tools: collections.Counter[str] = collections.Counter()
        self.missing: collections.Counter[str] = collections.Counter()
        self.file_exts: collections.Counter[str] = collections.Counter()
        self.error_mentions = 0
        self._chunks: list[str] = []
        self._chunk_chars = 0

    def add(self, *, ts: int, text: str) -> Episode | None:
        if self.prev_ts is not None and ts - self.prev_ts > self.gap_secs and self.lines > 0:
            ep = self.finish()
            self._reset()
            # fallthrough: start new episode with current line
            assert ep is not None
            flushed = ep
        else:
            flushed = None

        self.prev_ts = ts
        self.ts_min = ts if self.ts_min is None else min(self.ts_min, ts)
        self.ts_max = ts if self.ts_max is None else max(self.ts_max, ts)
        self.lines += 1

        errs, tools, missing, exts, err_mentions = _extract_episode_signals(text)
        self.errors.update(errs)
        self.tools.update(tools)
        self.missing.update(missing)
        self.file_exts.update(exts)
        self.error_mentions += err_mentions

        if self._chunk_chars < self.max_text_chars:
            snippet = sanitize_for_embedding(text, max_len=self.max_line_chars)
            if snippet:
                remaining = self.max_text_chars - self._chunk_chars
                snippet = snippet[:remaining]
                self._chunks.append(snippet)
                self._chunk_chars += len(snippet)

        return flushed

    def finish(self) -> Episode | None:
        if self.lines <= 0 or self.ts_min is None or self.ts_max is None:
            return None

        top_errors = ", ".join([k for k, _ in self.errors.most_common(3)])
        top_tools = ", ".join([k for k, _ in self.tools.most_common(5)])
        top_missing = ", ".join([k for k, _ in self.missing.most_common(3)])
        top_exts = ", ".join([k for k, _ in self.file_exts.most_common(6)])

        header_lines = [
            f"errors: {top_errors or 'none'}",
            f"tools: {top_tools or 'none'}",
            f"missing: {top_missing or 'none'}",
            f"files: {top_exts or 'none'}",
            "",
        ]
        body = "\n".join(self._chunks)
        embed_text = "\n".join(header_lines) + body
        embed_text = sanitize_for_embedding(embed_text, max_len=4000)

        return Episode(
            ts_min=self.ts_min,
            ts_max=self.ts_max,
            lines=self.lines,
            errors=self.errors,
            tools=self.tools,
            missing=self.missing,
            file_exts=self.file_exts,
            error_mentions=self.error_mentions,
            embed_text=embed_text,
        )


def _safe_markdown_table(rows: list[list[str]], headers: list[str]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out) + "\n"


def _cluster_label(c: Cluster) -> str:
    parts: list[str] = []
    if c.errors:
        parts.append(next(iter(c.errors.most_common(1)))[0])
    if c.missing:
        parts.append("missing " + next(iter(c.missing.most_common(1)))[0])
    if not parts and c.tools:
        parts.append("tool " + next(iter(c.tools.most_common(1)))[0])
    if not parts and c.file_exts:
        parts.append("files " + next(iter(c.file_exts.most_common(1)))[0])
    if not parts:
        return "cluster"
    return " + ".join(parts[:2])


def _load_clusters_from_state(state: dict) -> tuple[list[Cluster], int, int]:
    embed = state.get("embed") or {}
    dim = int(embed.get("dim") or 0)
    next_id = int(state.get("cluster_next_id") or 1)
    clusters_obj = state.get("clusters") or {}

    clusters: list[Cluster] = []
    if isinstance(clusters_obj, dict) and dim > 0:
        for cid, raw in clusters_obj.items():
            if not isinstance(raw, dict):
                continue
            centroid_b64 = raw.get("centroid_b64")
            if not isinstance(centroid_b64, str):
                continue
            try:
                centroid = decode_f32(centroid_b64, dim=dim)
            except Exception:
                continue
            clusters.append(
                Cluster(
                    id=str(cid),
                    centroid=centroid,
                    created_at=str(raw.get("created_at") or utc_now_iso()),
                    updated_at=str(raw.get("updated_at") or utc_now_iso()),
                    last_ts=int(raw.get("last_ts") or 0),
                    episodes=int(raw.get("episodes") or 0),
                    lines=int(raw.get("lines") or 0),
                    errors=collections.Counter(raw.get("errors") or {}),
                    tools=collections.Counter(raw.get("tools") or {}),
                    missing=collections.Counter(raw.get("missing") or {}),
                    file_exts=collections.Counter(raw.get("file_exts") or {}),
                    error_mentions=int(raw.get("error_mentions") or 0),
                )
            )

    return clusters, next_id, dim


def _store_clusters_to_state(state: dict, *, clusters: list[Cluster], next_id: int, dim: int) -> None:
    state["cluster_next_id"] = next_id
    state["embed"] = state.get("embed") or {}
    state["embed"]["dim"] = dim
    state.setdefault("clusters", {})
    clusters_out: dict[str, dict] = {}
    for c in clusters:
        clusters_out[c.id] = {
            "centroid_b64": encode_f32(c.centroid),
            "created_at": c.created_at,
            "updated_at": c.updated_at,
            "last_ts": c.last_ts,
            "episodes": c.episodes,
            "lines": c.lines,
            "error_mentions": c.error_mentions,
            "errors": bounded_counter(c.errors or collections.Counter(), 20),
            "tools": bounded_counter(c.tools or collections.Counter(), 30),
            "missing": bounded_counter(c.missing or collections.Counter(), 20),
            "file_exts": bounded_counter(c.file_exts or collections.Counter(), 20),
        }
    state["clusters"] = clusters_out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a sanitized digest from Codex history.jsonl.")
    parser.add_argument("--codex-home", default="", help="Override CODEX_HOME.")
    parser.add_argument(
        "--history",
        default="",
        help="Path to history.jsonl (default: CODEX_HOME/history.jsonl).",
    )
    parser.add_argument(
        "--state",
        default="",
        help="Path to _state.json (default: CODEX_HOME/memories/_state.json).",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="Output directory (default: CODEX_HOME/memories/_ingest).",
    )
    parser.add_argument(
        "--since-ts",
        type=int,
        default=-1,
        help="Only process lines with ts > since-ts (default: last_history_ts from state).",
    )
    parser.add_argument(
        "--episode-gap-secs",
        type=int,
        default=600,
        help="New episode if time gap exceeds this many seconds.",
    )
    parser.add_argument(
        "--embed-backend",
        default=os.environ.get("COMPOUNDING_MEMORY_EMBED_BACKEND", "auto"),
        choices=["auto", "fastembed", "hash", "test"],
        help="Embedding backend (default: auto).",
    )
    parser.add_argument(
        "--embed-model",
        default="BAAI/bge-small-en-v1.5",
        help="Embedding model name (fastembed).",
    )
    parser.add_argument(
        "--embed-batch-size",
        type=int,
        default=32,
        help="Embedding batch size.",
    )
    parser.add_argument(
        "--cluster-threshold",
        type=float,
        default=0.80,
        help="Cosine similarity threshold for cluster assignment.",
    )
    parser.add_argument(
        "--max-clusters",
        type=int,
        default=200,
        help="Maximum number of clusters to retain in state.",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=12,
        help="Number of clusters to show in the digest.",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Rebuild clusters from scratch (ignores existing cluster state).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    codex_home = resolve_codex_home(args.codex_home or None)
    history_path = (
        Path(args.history).expanduser().resolve()
        if args.history
        else (codex_home / "history.jsonl")
    )
    state_path = (
        Path(args.state).expanduser().resolve()
        if args.state
        else (codex_home / "memories" / "_state.json")
    )
    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else (codex_home / "memories" / "_ingest")
    )

    if not history_path.exists():
        print(f"history.jsonl not found: {history_path}", file=sys.stderr)
        return 2

    state = _read_state(state_path)
    state.setdefault("digests", [])

    if args.rebuild:
        state.pop("clusters", None)
        state.pop("cluster_next_id", None)
        state.pop("embed", None)
        state.pop("history", None)
        state["last_history_ts"] = 0

    last_ts = int(state.get("last_history_ts") or 0)
    since_ts = args.since_ts if args.since_ts >= 0 else last_ts

    # Load cluster state.
    clusters, next_id, state_dim = _load_clusters_from_state(state)

    embed_backend_requested = str(args.embed_backend)
    embed_backend_effective = embed_backend_requested
    fallback_allowed = embed_backend_requested == "auto"

    # Embedder selection. Default is "auto" (semantic if available, else fallback).
    if embed_backend_requested == "test":
        embedder = DeterministicTestEmbedder(dim=384)
        embed_backend_effective = "test"
        embed_model_name = embedder.info().model
    elif embed_backend_requested == "hash":
        embedder = HashingEmbedder(dim=384)
        embed_backend_effective = "hash"
        embed_model_name = embedder.info().model
    else:
        # "auto" or "fastembed"
        embedder = FastembedEmbedder(model=args.embed_model, batch_size=args.embed_batch_size)
        embed_backend_effective = "fastembed"
        embed_model_name = args.embed_model

    processed_lines = 0
    processed_episodes = 0
    created_clusters = 0
    updated_clusters = 0
    min_ts: int | None = None
    max_ts: int | None = None

    builder = EpisodeBuilder(gap_secs=args.episode_gap_secs, max_text_chars=4000, max_line_chars=500)
    episodes: list[Episode] = []

    # Incremental scan: if we have a prior byte offset and the file only grew,
    # seek to that offset and process just appended lines.
    start_offset = 0
    history_state = state.get("history")
    if (
        not args.rebuild
        and args.since_ts < 0
        and isinstance(history_state, dict)
        and history_state.get("path") == str(history_path)
    ):
        try:
            prev_offset = int(history_state.get("offset") or 0)
        except Exception:
            prev_offset = 0
        try:
            size_now = history_path.stat().st_size
        except FileNotFoundError:
            size_now = 0
        if 0 < prev_offset <= size_now:
            start_offset = prev_offset

    final_offset = 0
    with history_path.open("rb") as f:
        if start_offset:
            f.seek(start_offset)
        final_offset = f.tell()
        for raw_line in f:
            final_offset = f.tell()
            line = raw_line.decode("utf-8", errors="replace")
            try:
                obj = json.loads(line)
            except Exception:
                continue
            ts = obj.get("ts")
            text = obj.get("text", "")
            if not isinstance(ts, int):
                continue
            if ts <= since_ts:
                continue
            if not isinstance(text, str):
                continue

            processed_lines += 1
            min_ts = ts if min_ts is None else min(min_ts, ts)
            max_ts = ts if max_ts is None else max(max_ts, ts)

            flushed = builder.add(ts=ts, text=text)
            if flushed is not None:
                episodes.append(flushed)

    tail = builder.finish()
    if tail is not None:
        episodes.append(tail)

    processed_episodes = len(episodes)

    # Embed episodes (batch). Even though output is aggregate-only, embeddings are computed
    # from a sanitized representation.
    if episodes:
        texts = [e.embed_text for e in episodes]
        vectors: list[list[float]] = []
        bs = max(1, int(args.embed_batch_size))

        try:
            for i in range(0, len(texts), bs):
                vectors.extend(embedder.embed_texts(texts[i : i + bs]))
        except Exception as exc:
            if fallback_allowed:
                print(
                    "compounding-memory: semantic embeddings unavailable; using hash clustering.",
                    file=sys.stderr,
                )
                embedder = HashingEmbedder(dim=384)
                embed_backend_effective = "hash"
                embed_model_name = embedder.info().model
                vectors = embedder.embed_texts(texts)
            else:
                print(f"Embedding failed ({exc.__class__.__name__}).", file=sys.stderr)
                return 2

        for e, v in zip(episodes, vectors, strict=False):
            e.vector = v

    # Determine embedding dimension.
    dim = state_dim
    for e in episodes:
        if e.vector is not None:
            dim = len(e.vector)
            break
    if dim <= 0 and clusters:
        dim = len(clusters[0].centroid)

    # Cluster assignment (online). If max_clusters reached, force-assign to best cluster.
    clusterer = OnlineCosineClusterer(clusters=clusters, threshold=float(args.cluster_threshold))
    now_iso = utc_now_iso()

    for e in episodes:
        if e.vector is None or dim <= 0:
            continue
        vec = e.vector
        best, sim = clusterer.best_match(vec)

        force_assign = best is not None and len(clusters) >= int(args.max_clusters)
        if best is not None and (sim >= clusterer.threshold or force_assign):
            c = best
            created = False
        else:
            cid = next_cluster_id(next_id)
            next_id += 1
            c = Cluster(id=cid, centroid=vec, created_at=now_iso, updated_at=now_iso, last_ts=e.ts_max)
            clusters.append(c)
            created = True

        # Update cluster.
        if not created:
            update_cluster_centroid(c, vec)
        c.updated_at = now_iso
        c.last_ts = max(c.last_ts, e.ts_max)
        c.lines += e.lines
        c.errors.update(e.errors)
        c.tools.update(e.tools)
        c.missing.update(e.missing)
        c.file_exts.update(e.file_exts)
        c.error_mentions += e.error_mentions
        c.episodes += 1
        e.cluster_id = c.id

        if created:
            created_clusters += 1
        else:
            updated_clusters += 1

    # Rank clusters using RRF (frequency + recency + severity).
    by_freq = [c.id for c in sorted(clusters, key=lambda c: (-c.episodes, c.id))]
    by_recent = [c.id for c in sorted(clusters, key=lambda c: (-c.last_ts, c.id))]
    by_sev = [c.id for c in sorted(clusters, key=lambda c: (-c.error_mentions, c.id))]
    fused = rrf_fuse([by_freq, by_recent, by_sev])
    fused_ids = [cid for cid, _ in fused]
    top_ids = fused_ids[: max(0, int(args.top_n))]
    clusters_by_id = {c.id: c for c in clusters}

    now_utc = dt.datetime.now(tz=dt.timezone.utc)
    out_dir.mkdir(parents=True, exist_ok=True)
    digest_path = out_dir / f"history-digest-{now_utc.strftime('%Y%m%d-%H%M%SZ')}.md"

    digest_lines: list[str] = []
    digest_lines.append("# Codex History Digest (Semantic Clusters)\n")
    digest_lines.append(f"Created: `{now_utc.isoformat(timespec='seconds')}`\n")
    digest_lines.append(f"Since ts: `{since_ts}`\n")
    digest_lines.append(f"Processed lines: **{processed_lines}**\n")
    digest_lines.append(f"Processed episodes: **{processed_episodes}**\n")
    if min_ts is not None and max_ts is not None:
        digest_lines.append(f"Range: `{min_ts}` ({_iso(min_ts)}) -> `{max_ts}` ({_iso(max_ts)})\n")
    digest_lines.append(f"Embedding backend: `{embed_backend_effective}`\n")
    digest_lines.append(f"Embedding model: `{embed_model_name}`\n")
    if dim > 0:
        digest_lines.append(f"Embedding dim: `{dim}`\n")
    digest_lines.append(f"Clusters (state): **{len(clusters)}**\n")
    digest_lines.append(f"Clusters created this run: **{created_clusters}**\n")
    digest_lines.append("\n## Top clusters (RRF: frequency + recency + severity)\n\n")

    if top_ids:
        rows: list[list[str]] = []
        for cid in top_ids:
            c = clusters_by_id.get(cid)
            if not c:
                continue
            label = _cluster_label(c)
            last_seen = _iso(c.last_ts) if c.last_ts else ""
            top_err = ", ".join([k for k, _ in c.errors.most_common(2)])
            top_tools = ", ".join([k for k, _ in c.tools.most_common(3)])
            signal = "; ".join([s for s in [top_err, top_tools] if s])
            rows.append(
                [
                    f"`{cid}`",
                    label,
                    str(c.episodes),
                    last_seen,
                    signal or "(no signals)",
                ]
            )
        table = _safe_markdown_table(
            rows,
            ["Cluster", "Label", "Episodes", "Last seen", "Signals"],
        )
        digest_lines.append(table.rstrip() + "\n")
    else:
        digest_lines.append("(No clusters yet.)\n")

    # Global aggregate signals.
    all_errors: collections.Counter[str] = collections.Counter()
    all_tools: collections.Counter[str] = collections.Counter()
    all_missing: collections.Counter[str] = collections.Counter()
    all_exts: collections.Counter[str] = collections.Counter()
    for c in clusters:
        all_errors.update(c.errors)
        all_tools.update(c.tools)
        all_missing.update(c.missing)
        all_exts.update(c.file_exts)

    digest_lines.append("\n## Global signals (from clustered episodes)\n\n")
    digest_lines.append("**Top errors**\n\n")
    err_rows = [[f"`{k}`", str(v)] for k, v in all_errors.most_common(15)]
    digest_lines.append(_safe_markdown_table(err_rows, ["Error", "Count"]).rstrip() + "\n")
    digest_lines.append("\n**Top tools**\n\n")
    tool_rows = [[f"`{k}`", str(v)] for k, v in all_tools.most_common(20)]
    digest_lines.append(_safe_markdown_table(tool_rows, ["Tool", "Count"]).rstrip() + "\n")
    if all_missing:
        digest_lines.append("\n**Top missing deps**\n\n")
        digest_lines.append(
            _safe_markdown_table(
                [[f"`{k}`", str(v)] for k, v in all_missing.most_common(20)],
                ["Dependency", "Count"],
            ).rstrip()
            + "\n"
        )
    digest_lines.append("\n**Top file types**\n\n")
    ext_rows = [[f"`{k}`", str(v)] for k, v in all_exts.most_common(15)]
    digest_lines.append(_safe_markdown_table(ext_rows, ["Ext", "Count"]).rstrip() + "\n")

    digest_lines.append(
        "\n## Notes\n\n"
        "- This digest is aggregate-only: it does not copy raw history lines into durable memory.\n"
        "- Episode clustering uses embeddings computed from a sanitized representation of history text.\n"
        "- Use this output to decide what to promote into CODEX_HOME/memory.md and themed files under "
        "CODEX_HOME/memories/.\n"
    )

    digest = "".join(digest_lines)
    digest_path.write_text(digest, encoding="utf-8")

    # Update state
    state["version"] = 3
    state["last_digest_at"] = now_utc.isoformat(timespec="seconds")
    state.setdefault("digests", [])
    state["digests"] = list(state["digests"])[-50:]

    state.setdefault("embed", {})
    state["embed"]["backend"] = embed_backend_effective
    state["embed"]["model"] = embed_model_name
    state["embed"]["dim"] = dim

    # Track history.jsonl tail position for incremental runs.
    try:
        st = history_path.stat()
        state["history"] = {
            "path": str(history_path),
            "offset": int(final_offset),
            "size": int(st.st_size),
            "mtime_ns": int(st.st_mtime_ns),
        }
    except FileNotFoundError:
        pass

    _store_clusters_to_state(state, clusters=clusters, next_id=next_id, dim=dim)

    # Onboarding (zero-touch): if the curated store is empty, seed a baseline
    # memory + a couple of curated theme files using aggregate signals.
    maybe_seed_from_history(
        codex_home=codex_home,
        state=state,
        digest_path=digest_path,
        clusters=clusters,
        top_cluster_ids=top_ids,
        embed_backend=embed_backend_effective,
        embed_model=embed_model_name,
    )

    digest_meta = {
        "created_at": now_utc.isoformat(timespec="seconds"),
        "path": str(digest_path),
        "since_ts": since_ts,
        "processed_lines": processed_lines,
        "processed_episodes": processed_episodes,
        "range_min_ts": min_ts,
        "range_max_ts": max_ts,
        "embed_backend": embed_backend_effective,
        "embed_model": embed_model_name,
        "embed_dim": dim,
        "clusters_created": created_clusters,
        "clusters_updated": updated_clusters,
    }
    state["digests"].append(digest_meta)

    if max_ts is not None:
        state["last_history_ts"] = max_ts

    _write_state(state_path, state)

    print(str(digest_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
