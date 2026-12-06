"""Render a listening-only remix from a day's original ElevenLabs files.

Run from the production PC: python scripts/remix-preview.py --date 2026-12-06
Never generates voices, publishes, replaces a feed entry, or overwrites the original episode.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import brief


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=dt.date.fromisoformat)
    args = parser.parse_args()
    day = args.date.isoformat()
    source = ROOT / "out" / "days" / day
    script_path = source / "script.json"
    if not script_path.is_file():
        raise SystemExit(f"Missing original production script: {script_path}")
    script = json.loads(script_path.read_text(encoding="utf-8"))
    turns = script["turns"]
    # Mirror speak_eleven/remix section grouping strictly (no single-WAV fallback).
    has_jingle = any(turn.get("cue") == "jingle" for turn in turns)
    cues = []
    for turn in turns:
        if turn.get("cue") or not cues:
            cues.append(turn.get("cue") or (None if has_jingle else "jingle"))
    if not cues:
        raise SystemExit("Empty script; nothing to remix.")
    expected = [source / f"eleven-{n:02d}.wav" for n in range(1, len(cues) + 1)]
    actual = set(source.glob("eleven-*.wav"))
    missing = [str(path) for path in expected if not path.is_file()]
    unexpected = sorted(str(path) for path in actual.difference(expected))
    if missing or unexpected:
        raise SystemExit(f"Original ElevenLabs sections do not match the original script. Missing: {missing}; unexpected: {unexpected}.")
    # Use a new output path, separate from the production folder and public feed.
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = ROOT / "out" / "previews" / f"{day}-v3.3-{stamp}"
    destination.mkdir(parents=True, exist_ok=False)
    audio = brief.load_yaml(ROOT / "config.yaml")["audio"]
    if audio.get("intro_max_s") != 8 or "music_under_db" not in audio:
        raise SystemExit("Expected V3.3 config. Update the local checkout before remixing.")
    preview = brief.mix_episode(destination, list(zip(cues, expected)), audio.get("mp3_bitrate", "128k"))
    print(f"\nPreview only: {preview.resolve()}")
    print("The existing published episode, feed, and original recordings were not changed.")


if __name__ == "__main__":
    main()
