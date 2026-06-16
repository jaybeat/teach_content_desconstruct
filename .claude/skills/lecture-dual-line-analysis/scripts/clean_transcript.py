#!/usr/bin/env python3
"""Clean a subtitle/transcript file into plain text and a timestamped table.

Both analysis methods start from the same cleaned input:
- Method 1 (concept/proposition line) reads the plain prose.
- Method 2 (problem-driven spiral) quotes original lines WITH timestamps.

Supports .srt and .vtt (strips indices + time axis). Any other text/markdown
file is passed through as-is (treated as a transcript with no timestamps).

Usage:
    python clean_transcript.py INPUT [--mode {table,plain,json}] [--out PATH]

Modes:
    table  (default)  one line per cue:  [HH:MM:SS] text
    plain             cleaned prose, cues joined with spaces (no timestamps)
    json              JSON list of {"index", "start", "end", "text"}

If --out is omitted the result is printed to stdout (UTF-8).
"""
import argparse
import json
import re
import sys
from pathlib import Path

# 00:00:03,800  or  00:00:03.800  (SRT uses comma, VTT uses dot)
TS = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
ARROW = re.compile(r"-->")


def _norm(ts: str) -> str:
    """Return HH:MM:SS from an SRT/VTT timestamp token."""
    m = TS.search(ts)
    if not m:
        return ts.strip()
    h, mnt, s, _ms = m.groups()
    return f"{int(h):02d}:{int(mnt):02d}:{int(s):02d}"


def parse_cues(text: str):
    """Parse SRT/VTT content into a list of cue dicts.

    A cue is delimited by an arrow line (start --> end). Index lines and the
    WEBVTT header are ignored. Lines that are neither become cue text.
    """
    cues = []
    start = end = None
    buf = []

    def flush():
        nonlocal start, end, buf
        if buf:
            cues.append(
                {"start": start, "end": end, "text": " ".join(buf).strip()}
            )
        start = end = None
        buf = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
            continue
        if line.upper().startswith("WEBVTT"):
            continue
        if ARROW.search(line) and TS.search(line):
            flush()
            parts = ARROW.split(line, 1)
            start = _norm(parts[0])
            end = _norm(parts[1]) if len(parts) > 1 else None
            continue
        # Pure index line (a bare integer) between cues -> skip
        if line.isdigit() and not buf:
            continue
        buf.append(line)
    flush()

    # Re-index sequentially and drop empty cues
    out = []
    for i, c in enumerate(cues, 1):
        if c["text"]:
            c["index"] = i
            out.append(c)
    return out


def load(path: Path):
    """Return (cues, had_timestamps). Non-subtitle files yield one big cue."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".srt", ".vtt") or TS.search(text):
        cues = parse_cues(text)
        if cues:
            return cues, True
    # Plain transcript: one cue per non-empty line, no timestamps
    cues = [
        {"index": i, "start": None, "end": None, "text": ln.strip()}
        for i, ln in enumerate(
            (l for l in text.splitlines() if l.strip()), 1
        )
    ]
    return cues, False


def render(cues, mode: str) -> str:
    if mode == "json":
        return json.dumps(cues, ensure_ascii=False, indent=2)
    if mode == "plain":
        return " ".join(c["text"] for c in cues)
    # table
    lines = []
    for c in cues:
        ts = f"[{c['start']}] " if c["start"] else ""
        lines.append(f"{ts}{c['text']}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument(
        "--mode", choices=["table", "plain", "json"], default="table"
    )
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    if not args.input.exists():
        print(f"error: file not found: {args.input}", file=sys.stderr)
        return 2

    cues, had_ts = load(args.input)
    result = render(cues, args.mode)

    if args.out:
        args.out.write_text(result, encoding="utf-8")
        print(
            f"wrote {len(cues)} cues -> {args.out} "
            f"(timestamps: {'yes' if had_ts else 'no'})",
            file=sys.stderr,
        )
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
