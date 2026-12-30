"""Morning brief: fetch sources, speak a two-host script, publish a private feed.

  python brief.py fetch
  python brief.py speak --date 2026-12-02
  python brief.py speak-sesame --date 2026-12-02
  python brief.py publish
  python brief.py serve

The script is out/days/<date>/script.json. This file does not write the dialogue.
speak uses Kokoro. speak-sesame uses Sesame CSM for conversational delivery.
speak-eleven uses the ElevenLabs text-to-dialogue API; eleven-voices lists voice ids.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import html
import hashlib
import tempfile
import xml.etree.ElementTree as ET
from contextlib import contextmanager
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import xml.sax.saxutils as xml_escape
from email.utils import format_datetime
from pathlib import Path

import feedparser
import yaml

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
LOCAL = ROOT / "local.yaml"
WINDOWLESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise SystemExit(f"{path.name} must be a mapping")
    return data


def local_settings() -> dict:
    if LOCAL.exists():
        data = load_yaml(LOCAL)
    else:
        data = {}
    if not data.get("token"):
        data["token"] = secrets.token_urlsafe(18)
        LOCAL.write_text(yaml.safe_dump(data), encoding="utf-8")
    return data


def today() -> str:
    return dt.date.today().isoformat()


def day_dir(day: str) -> Path:
    path = OUT / "days" / day
    path.mkdir(parents=True, exist_ok=True)
    return path


def _article_text(url: str) -> str:
    """Plain text of a story page, capped. Empty when the site refuses or times out."""
    import urllib.request

    try:
        request = urllib.request.Request(url, headers={"User-Agent": "morning-brief/1.0"})
        with urllib.request.urlopen(request, timeout=20) as response:
            page = response.read(1_500_000).decode("utf-8", "replace")
    except Exception:
        return ""
    page = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", page)
    text = re.sub(r"(?s)<[^>]+>", " ", page)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text[:6000]


def fetch(limit: int) -> Path:
    feeds = load_yaml(ROOT / "feeds.yaml")
    stories = []
    for lane, items in feeds.items():
        for feed in items or []:
            parsed = feedparser.parse(feed["url"])
            if getattr(parsed, "bozo", False) and not parsed.entries:
                print(f"skip {feed['name']}: {parsed.bozo_exception}", file=sys.stderr)
                continue
            for entry in parsed.entries[:limit]:
                stories.append(
                    {
                        "lane": lane,
                        "source": feed["name"],
                        "title": (entry.get("title") or "").strip(),
                        "url": (entry.get("link") or "").strip(),
                        "summary": (entry.get("summary") or entry.get("description") or "").strip()[:700],
                        "text": _article_text((entry.get("link") or "").strip()),
                        "published": (entry.get("published") or entry.get("updated") or "").strip(),
                    }
                )
            print(f"{feed['name']}: {min(limit, len(parsed.entries))} items")
    payload = {"fetched": dt.datetime.now().isoformat(timespec="minutes"), "stories": stories}
    path = day_dir(today()) / "candidates.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(path)
    return path


TAG = re.compile(r"\[([a-z ]+)\]", re.I)


def _bible_rules() -> tuple[set[str], list[str]]:
    """Allowed delivery tags and banned phrases, read from BIBLE.md."""
    text = (ROOT / "BIBLE.md").read_text(encoding="utf-8")
    allowed_line = re.search(r"^- Allowed:(.*)$", text, re.M)
    allowed = {t.lower() for t in TAG.findall(allowed_line.group(1))} if allowed_line else set()
    banned_block = re.search(r"## Banned phrases\s+(.+?)\n\s*\n", text, re.S)
    banned = [p.strip().lower() for p in banned_block.group(1).split("·")] if banned_block else []
    return allowed, [p for p in banned if p]


def check_script(script: dict) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block voicing; warnings are for the editor."""
    errors: list[str] = []
    warnings: list[str] = []
    speakers = load_yaml(ROOT / "config.yaml")["speakers"]
    allowed, banned = _bible_rules()
    turns = script.get("turns") or []
    if not turns:
        return ["script has no turns"], warnings

    tagged = 0
    previous_tail: list[str] = []
    for number, turn in enumerate(turns, start=1):
        text = str(turn.get("text") or "").strip()
        if turn.get("speaker") not in speakers:
            errors.append(f"line {number}: unknown speaker {turn.get('speaker')!r}")
        if turn.get("cue") not in (None, "jingle", "sting", "bumper", "outro"):
            errors.append(f"line {number}: cue must be jingle, sting, bumper, or outro")
        if not text:
            errors.append(f"line {number}: empty")
            continue
        tags = [t.lower() for t in TAG.findall(text)]
        tagged += bool(tags)
        for tag in tags:
            if tag not in allowed:
                errors.append(f"line {number}: tag [{tag}] is not allowed")
        lowered = text.lower()
        for phrase in banned:
            if phrase in lowered:
                errors.append(f"line {number}: banned phrase {phrase!r}")
        words = re.findall(r"[a-z0-9']+", TAG.sub("", lowered))
        interrupts = TAG.sub("", text).lstrip().startswith("—")
        echoed = any(
            len(previous_tail) >= k and previous_tail[-k:] == words[:k] for k in range(2, 6)
        )
        if echoed and not interrupts:
            warnings.append(f"line {number}: possible echo; check whether it is a natural question or repetition")
        previous_tail = words

    if tagged * 4 > len(turns) + 3:
        warnings.append(f"{tagged} of {len(turns)} lines have tags; aim for one in four or fewer")
    if script.get("rundown"):
        spoken = sum(len(TAG.sub("", str(t.get("text", ""))).split()) for t in turns)
        if not 1250 <= spoken <= 1450:
            warnings.append(f"{spoken} spoken words; target 1,250–1,450 for roughly ten minutes, shorter if evidence is thin")
        if len(turns) < 2 or turns[0].get("cue") is not None or turns[1].get("cue") != "jingle":
            warnings.append("broadcast format: short uncued opening, then jingle cue on second turn (older episodes still supported)")
        elif len(TAG.sub("", str(turns[0].get("text", ""))).split()) > 30:
            warnings.append("opening before jingle is longer than 30 words")
        if not any(t.get("cue") == "outro" for t in turns):
            warnings.append("missing sign-off outro cue")
    return errors, warnings


def load_script(day: str) -> dict:
    path = day_dir(day) / "script.json"
    if not path.exists():
        raise SystemExit(f"No script at {path}. Write the dialogue first.")
    script = json.loads(path.read_text(encoding="utf-8"))
    errors, warnings = check_script(script)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if errors:
        raise SystemExit(f"{path} failed checks:\n  " + "\n  ".join(errors))
    spoken = load_yaml(ROOT / "config.yaml").get("pronunciation") or {}
    for turn in script["turns"]:
        for written, said in spoken.items():
            turn["text"] = re.sub(rf"\b{re.escape(written)}\b", said, turn["text"])
    return script


def encode_mp3(folder: Path, wav_path: Path, bitrate: str) -> Path:
    mp3_path = folder / "episode.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-af", ",".join(voice_filters() + ["loudnorm=I=-16:TP=-1.5:LRA=11"]),
            "-codec:a", "libmp3lame", "-b:a", bitrate,
            str(mp3_path),
        ],
        check=True,
        capture_output=True,
        creationflags=WINDOWLESS_FLAGS,
    )
    return mp3_path


SOUNDS = {
    "theme": ROOT / "assets" / "theme.flac",
    "sting": ROOT / "assets" / "sting.wav",
    "bumper": ROOT / "assets" / "bumper.wav",
}
SAME = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"


def _ffmpeg(*args: str) -> str:
    done = subprocess.run(["ffmpeg", "-y", "-hide_banner", *args], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", creationflags=WINDOWLESS_FLAGS)
    return done.stderr


def _seconds(path: Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], text=True, creationflags=WINDOWLESS_FLAGS).strip())


def _gain_to(path: Path, lufs: float, start: float = 0, length: float | None = None) -> float:
    """Normalize the actual excerpt, not the whole source track; cap amplification."""
    trim = f"atrim=start={start}" + (f":duration={length}" if length is not None else "")
    report = _ffmpeg("-i", str(path), "-af", trim + ",ebur128", "-f", "null", "-")
    measured = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", report)[-1])
    return min(9.0, lufs - measured)


def _audible_end(path: Path) -> float:
    duration = _seconds(path)
    report = _ffmpeg("-i", str(path), "-af", "silencedetect=n=-34dB:d=0.25", "-f", "null", "-")
    starts = re.findall(r"silence_start: ([\d.]+)", report)
    ends = re.findall(r"silence_end: ([\d.]+)", report)
    if starts and ends and abs(float(ends[-1]) - duration) < 0.1:
        return min(duration, float(starts[-1]) + 0.15)
    return duration


def _under_music(out: Path, voice: Path, voice_len: float, start: float, length: float,
                 after: bool, audio: dict) -> Path:
    """Overlap the theme with speech using a timed, gentle music duck."""
    theme = SOUNDS["theme"]
    gain = _gain_to(theme, float(audio.get("cue_lufs", -18)), start, length)
    duck = float(audio.get("music_under_db", -14))
    fade = min(0.5, length / 2)
    if after:
        overlap = min(float(audio.get("outro_overlap_s", 3)), voice_len, length / 2)
        voice_at = 0
        music_at = round((voice_len - overlap) * 1000)
        envelope = f"if(lt(t,{overlap}),{duck},min(0,{duck}+(t-{overlap})*28))"
    else:
        overlap = min(float(audio.get("intro_overlap_s", 2.5)), length / 2)
        lead = length - overlap
        voice_at = round(lead * 1000)
        music_at = 0
        envelope = f"max({duck},min(0,-(t-{lead - 0.25})*56))"
    # FFmpeg volume expressions use linear amplitude, not decibels.
    music = [f"atrim=start={start}:duration={length}", "asetpts=PTS-STARTPTS",
             f"volume='pow(10,({gain}+{envelope})/20)':eval=frame"]
    music += ["afade=t=in:d=0.15", f"afade=t=out:st={length-fade}:d={fade}"]
    _ffmpeg("-i", str(voice), "-i", str(theme), "-filter_complex",
            f"[1:a]{','.join(music)},{SAME},adelay={music_at}:all=1[m];"
            f"[0:a]{SAME},adelay={voice_at}:all=1[v];"
            "[m][v]amix=inputs=2:duration=longest:normalize=0[out]",
            "-map", "[out]", str(out))
    return out


def mix_episode(folder: Path, sections: list[tuple[str | None, Path]], bitrate: str) -> Path:
    """Clean each voice section, lay the theme and stings around them, master to one MP3.

    Cues: "jingle" = short theme ducks under the welcome; "sting" = transition before the
    section; "outro" = theme rises after the sign-off.
    """
    audio = load_yaml(ROOT / "config.yaml")["audio"]
    work = folder / "mix"
    work.mkdir(exist_ok=True)
    voice_chain = ",".join(voice_filters() + ["loudnorm=I=-16:TP=-1.5:LRA=11", SAME])
    theme = SOUNDS["theme"] if SOUNDS["theme"].exists() else None
    tail = float(audio.get("outro_tail_s", 8))

    parts: list[Path] = []
    for index, (cue, wav) in enumerate(sections):
        clean = work / f"voice-{index:02d}.wav"
        _ffmpeg("-i", str(wav), "-af", voice_chain, str(clean))
        length = _seconds(clean)
        if cue == "jingle" and theme:
            parts.append(_under_music(work / f"intro-{index:02d}.wav", clean, length, 0.0,
                                      min(_audible_end(theme), float(audio.get("intro_max_s", 8))), False, audio))
        elif cue == "outro" and theme:
            end = _audible_end(theme)
            start = max(0.0, end - tail)
            parts.append(_under_music(work / f"outro-{index:02d}.wav", clean, length, start,
                                      end - start, True, audio))
        else:
            cue_file = SOUNDS.get(cue or "")
            if cue_file is not None and cue_file.exists():
                leveled = work / f"cue-{index:02d}.wav"
                cue_length = min(_audible_end(cue_file), float(audio.get(f"{cue}_max_s", 3)))
                gain = _gain_to(cue_file, float(audio.get("cue_lufs", -18)), 0, cue_length)
                fade = min(0.25, cue_length / 2)
                _ffmpeg("-i", str(cue_file), "-af",
                        f"atrim=duration={cue_length},asetpts=PTS-STARTPTS,volume={gain}dB,"
                        f"afade=t=out:st={cue_length - fade}:d={fade},{SAME}", str(leveled))
                parts.append(leveled)
            parts.append(clean)

    if theme and audio.get("jingle_at_end") and not any(cue == "outro" for cue, _ in sections):
        end_at = _audible_end(theme)
        start = max(0.0, end_at - tail)
        end = work / "theme-end.wav"
        gain = _gain_to(theme, float(audio.get("cue_lufs", -18)), start, end_at-start)
        _ffmpeg("-i", str(theme), "-af",
                f"atrim=start={start}:duration={end_at - start},asetpts=PTS-STARTPTS,"
                f"volume={gain}dB,afade=t=in:d=0.3,afade=t=out:st={max(0,end_at-start-0.5)}:d=0.5,{SAME}", str(end))
        parts.append(end)

    inputs = [arg for path in parts for arg in ("-i", str(path))]
    joined = "".join(f"[{index}:a]" for index in range(len(parts)))
    mp3_path = folder / "episode.mp3"
    _ffmpeg(*inputs, "-filter_complex",
            f"{joined}concat=n={len(parts)}:v=0:a=1,loudnorm=I=-16:TP=-2:LRA=11[out]",
            "-map", "[out]", "-codec:a", "libmp3lame", "-b:a", bitrate, str(mp3_path))
    # Validate the actual encoded file before the caller can publish it.
    report = _ffmpeg("-i", str(mp3_path), "-af", "ebur128=peak=true", "-f", "null", "-")
    measured = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", report)[-1])
    peak = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", report)[-1])
    duration = _seconds(mp3_path)
    qa = {"duration_seconds": round(duration, 2), "integrated_lufs": measured, "true_peak_dbfs": peak}
    (folder / "audio-qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")
    if not (-19 <= measured <= -13 and peak <= -0.5 and duration > 0):
        raise SystemExit(f"Audio quality check failed: {qa}")
    print(f"Audio QA: {qa}")
    return mp3_path


def voice_filters() -> list[str]:
    audio = load_yaml(ROOT / "config.yaml")["audio"]
    tempo = float(audio.get("tempo", 1.0))
    max_pause = audio.get("max_pause_s")
    chain = []
    if max_pause:
        chain.append(
            "silenceremove=start_periods=1:start_threshold=-45dB:"
            "stop_periods=-1:stop_threshold=-40dB:"
            f"stop_duration={float(max_pause)}:stop_silence={float(max_pause) * 0.7}"
        )
    chain += [
        "highpass=f=80",
        "deesser=i=0.4",
        "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2",
    ]
    if tempo != 1.0:
        chain.append(f"atempo={tempo}")
    return chain


def speak(day: str) -> Path:
    try:
        from kokoro import KPipeline
        import numpy as np
        import soundfile as sf
    except ImportError as exc:
        raise SystemExit(
            "Kokoro is not installed. From this folder:\n"
            "  py -3.12 -m venv .venv\n"
            "  .venv\\Scripts\\pip install -r requirements.txt"
        ) from exc

    config = load_yaml(ROOT / "config.yaml")
    script = load_script(day)
    folder = day_dir(day)
    pipeline = KPipeline(lang_code=config.get("language", "a"))
    pause = int(config["audio"]["pause_ms"])
    rate = int(config["audio"]["sample_rate"])
    gap = np.zeros(int(rate * pause / 1000), dtype="float32")
    pieces = []
    for index, turn in enumerate(script["turns"], start=1):
        voice = config["speakers"][turn["speaker"]]["voice"]
        audio = None
        for _graphemes, _phonemes, chunk in pipeline(turn["text"].strip(), voice=voice):
            audio = chunk if audio is None else np.concatenate([audio, chunk])
        if audio is None or len(audio) == 0:
            raise SystemExit(f"Kokoro returned silence for turn {index}")
        wav = folder / f"turn-{index:02d}.wav"
        sf.write(wav, audio, rate)
        pieces.append(audio)
        pieces.append(gap)
        print(f"{index:02d} {turn['speaker']} {voice}")

    show = np.concatenate(pieces) if pieces else np.zeros(1, dtype="float32")
    wav_path = folder / "episode.wav"
    sf.write(wav_path, show, rate)
    mp3_path = encode_mp3(folder, wav_path, config["audio"]["mp3_bitrate"])
    print(mp3_path)
    return mp3_path


def speak_sesame(day: str) -> Path:
    """Conversational Sesame CSM: two speaker ids, one continuous conversation."""
    try:
        import numpy as np
        import soundfile as sf
        import torch
        from transformers import AutoProcessor, CsmForConditionalGeneration
    except ImportError as exc:
        raise SystemExit(
            "Sesame deps missing. From this folder:\n"
            "  .venv\\Scripts\\pip install -r requirements-sesame.txt"
        ) from exc

    if not torch.cuda.is_available():
        raise SystemExit("Sesame needs a CUDA GPU. Current torch sees no CUDA.")

    config = load_yaml(ROOT / "config.yaml")
    script = load_script(day)
    folder = day_dir(day)
    sesame = config.get("sesame") or {}
    model_id = sesame.get("model_id", "sesame/csm-1b")
    speaker_ids = sesame.get("speaker_ids") or {"mark": 0, "riya": 1}
    max_ms = int(sesame.get("max_audio_length_ms", 30_000))

    device = "cuda"
    try:
        processor = AutoProcessor.from_pretrained(model_id)
        model = CsmForConditionalGeneration.from_pretrained(
            model_id,
            torch_dtype=torch.float16,
            device_map=device,
        )
    except OSError as exc:
        raise SystemExit(
            "Sesame model is gated. In a browser, while logged into Hugging Face as "
            "the same account as your CLI token:\n"
            "  1) https://huggingface.co/sesame/csm-1b  → Agree and access\n"
            "  2) https://huggingface.co/meta-llama/Llama-3.2-1B → Accept license\n"
            "Then re-run speak-sesame."
        ) from exc

    conversation = []
    pieces = []
    rate = int(config["audio"]["sample_rate"])
    pause = int(config["audio"]["pause_ms"])
    gap = np.zeros(int(rate * pause / 1000), dtype="float32")

    for index, turn in enumerate(script["turns"], start=1):
        speaker = turn["speaker"]
        sid = int(speaker_ids.get(speaker, 0))
        text = turn["text"].strip()
        conversation.append(
            {
                "role": str(sid),
                "content": [{"type": "text", "text": text}],
            }
        )
        inputs = processor.apply_chat_template(
            conversation,
            tokenize=True,
            return_dict=True,
        ).to(device)
        with torch.inference_mode():
            audio = model.generate(
                **inputs,
                output_audio=True,
                max_new_tokens=max(256, max_ms // 80),
            )
        # Transformers returns a list/tensor of waveform(s). Normalize to float32 mono.
        wave = audio[0] if isinstance(audio, (list, tuple)) else audio
        if hasattr(wave, "detach"):
            wave = wave.detach().float().cpu().numpy()
        wave = np.asarray(wave, dtype="float32").reshape(-1)
        if wave.size == 0:
            raise SystemExit(f"Sesame returned silence for turn {index}")
        peak = float(np.max(np.abs(wave))) or 1.0
        if peak > 1.0:
            wave = wave / peak
        wav = folder / f"turn-{index:02d}.wav"
        sf.write(wav, wave, rate)
        pieces.append(wave)
        pieces.append(gap)
        # Feed prior audio back so the next turn keeps conversational continuity.
        conversation[-1]["content"].append({"type": "audio", "path": wave})
        print(f"{index:02d} {speaker} sesame:{sid}")

    show = np.concatenate(pieces) if pieces else np.zeros(1, dtype="float32")
    wav_path = folder / "episode.wav"
    sf.write(wav_path, show, rate)
    mp3_path = encode_mp3(folder, wav_path, config["audio"]["mp3_bitrate"])
    print(mp3_path)
    return mp3_path


def feed_base_url(config: dict) -> str:
    port = int(config["feed"]["port"])
    public_base = (local_settings().get("public_base_url") or "").rstrip("/")
    if public_base:
        return public_base
    return f"http://{lan_ip()}:{port}"


def _atomic_write(path: Path, data: bytes) -> None:
    """Readers see either the previous complete file or the new complete file."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
        except BaseException:
            handle.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _is_published(day: str) -> bool:
    public = OUT / "public"
    try:
        root = ET.parse(public / "feed.xml").getroot()
        for item in root.findall("./channel/item"):
            if item.findtext("guid") != day:
                continue
            enclosure = item.find("enclosure")
            if enclosure is None:
                continue
            name = enclosure.get("url", "").rsplit("/", 1)[-1]
            if not name.startswith(day + "-") or not name.endswith(".mp3"):
                continue
            file = public / "episodes" / name
            size = int(enclosure.get("length", "0"))
            if size > 0 and file.stat().st_size == size:
                return True
    except (OSError, ET.ParseError, ValueError):
        pass
    return False


@contextmanager
def _production_lock():
    """Separate from infrastructure recovery, so the watchdog can still run."""
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "production.lock").open("a+b") as handle:
        if handle.seek(0, os.SEEK_END) == 0:
            handle.write(b"\\0")
            handle.flush()
        handle.seek(0)
        try:
            import msvcrt
        except ImportError:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit("Another production run is active. No audio was generated.")
        else:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise SystemExit("Another production run is active. No audio was generated.")
        yield
        # Closing the handle releases the OS lock, including on exceptions.


def publish(day: str) -> Path:
    """Publish a public directory-ready RSS feed (Apple / Spotify)."""
    config = load_yaml(ROOT / "config.yaml")
    feed_cfg = config["feed"]
    public = OUT / "public"
    episodes = public / "episodes"
    episodes.mkdir(parents=True, exist_ok=True)
    folder = day_dir(day)
    mp3 = folder / "episode.mp3"
    script_path = folder / "script.json"
    if not mp3.exists():
        raise SystemExit(f"No audio at {mp3}. Run speak first.")
    script = json.loads(script_path.read_text(encoding="utf-8")) if script_path.exists() else {}
    target = episodes / f"{day}.mp3"
    _atomic_write(target, mp3.read_bytes())
    # Cloudflare caches the public MP3 for hours. A new filename is what Spotify fetches.
    published_name = f"{day}-{int(target.stat().st_mtime)}.mp3"
    _atomic_write(episodes / published_name, target.read_bytes())

    cover_src = ROOT / feed_cfg.get("cover", "assets/cover.jpg")
    cover_name = "cover.jpg"
    if cover_src.exists():
        shutil.copyfile(cover_src, public / "cover.jpg")
        # A new filename makes Apple and Spotify fetch the art instead of a cached cover.
        cover_name = f"cover-{int(cover_src.stat().st_mtime)}.jpg"
        shutil.copyfile(cover_src, public / cover_name)
        for old_cover in public.glob("cover-*.jpg"):
            if old_cover.name != cover_name:
                old_cover.unlink()

    catalog_path = public / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.exists() else []
    # Migrate older token-scoped catalogs if the root catalog is empty.
    if not catalog:
        legacy = OUT / "public" / local_settings()["token"] / "catalog.json"
        if legacy.exists():
            catalog = json.loads(legacy.read_text(encoding="utf-8"))
            legacy_eps = legacy.parent / "episodes"
            for item in catalog:
                src = legacy_eps / item["file"]
                if src.exists():
                    shutil.copyfile(src, episodes / item["file"])
    catalog = [item for item in catalog if item.get("day") != day]
    catalog.append(
        {
            "day": day,
            "title": script.get("title") or f"Morning Brief {day}",
            "summary": script.get("summary") or "",
            "file": published_name,
            "bytes": (episodes / published_name).stat().st_size,
        }
    )
    catalog.sort(key=lambda item: item["day"], reverse=True)
    keep = int(feed_cfg["keep_episodes"])
    expired = catalog[keep:]
    catalog = catalog[:keep]
    _atomic_write(catalog_path, json.dumps(catalog, indent=2).encode("utf-8"))

    base = feed_base_url(config)
    items = []
    for item in catalog:
        when = dt.datetime.strptime(item["day"], "%Y-%m-%d").replace(
            tzinfo=dt.datetime.now().astimezone().tzinfo
        )
        file_url = f"{base}/episodes/{item['file']}"
        items.append(
            "    <item>\n"
            f"      <title>{xml_escape.escape(item['title'])}</title>\n"
            f"      <description>{xml_escape.escape(item['summary'])}</description>\n"
            f"      <itunes:title>{xml_escape.escape(item['title'])}</itunes:title>\n"
            f"      <itunes:summary>{xml_escape.escape(item['summary'])}</itunes:summary>\n"
            f"      <itunes:author>{xml_escape.escape(feed_cfg['author'])}</itunes:author>\n"
            f"      <itunes:explicit>{feed_cfg.get('explicit', 'false')}</itunes:explicit>\n"
            f"      <guid isPermaLink=\"false\">{xml_escape.escape(item['day'])}</guid>\n"
            f"      <pubDate>{format_datetime(when)}</pubDate>\n"
            f"      <enclosure url=\"{xml_escape.escape(file_url)}\" "
            f"length=\"{item['bytes']}\" type=\"audio/mpeg\"/>\n"
            "    </item>"
        )

    title = xml_escape.escape(feed_cfg["title"])
    author = xml_escape.escape(feed_cfg["author"])
    description = xml_escape.escape((feed_cfg.get("description") or "").strip())
    category = xml_escape.escape(feed_cfg.get("category", "Technology"))
    subcategory = xml_escape.escape(feed_cfg.get("subcategory", "Tech News"))
    language = xml_escape.escape(feed_cfg.get("language", "en-us"))
    email = xml_escape.escape(feed_cfg.get("email", ""))
    explicit = feed_cfg.get("explicit", "false")
    cover_url = f"{base}/{cover_name}"
    rss = (
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<rss version=\"2.0\" "
        "xmlns:itunes=\"http://www.itunes.com/dtds/podcast-1.0.dtd\" "
        "xmlns:atom=\"http://www.w3.org/2005/Atom\">\n"
        "  <channel>\n"
        f"    <title>{title}</title>\n"
        f"    <link>{base}/</link>\n"
        f"    <atom:link href=\"{base}/feed.xml\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        f"    <description>{description}</description>\n"
        f"    <language>{language}</language>\n"
        f"    <itunes:author>{author}</itunes:author>\n"
        f"    <itunes:summary>{description}</itunes:summary>\n"
        f"    <itunes:explicit>{explicit}</itunes:explicit>\n"
        "    <itunes:owner>\n"
        f"      <itunes:name>{author}</itunes:name>\n"
        f"      <itunes:email>{email}</itunes:email>\n"
        "    </itunes:owner>\n"
        f"    <itunes:image href=\"{cover_url}\"/>\n"
        f"    <image><url>{cover_url}</url><title>{title}</title>"
        f"<link>{base}/</link></image>\n"
        f"    <itunes:category text=\"{category}\">\n"
        f"      <itunes:category text=\"{subcategory}\"/>\n"
        "    </itunes:category>\n"
        + "\n".join(items)
        + "\n  </channel>\n</rss>\n"
    )
    feed_path = public / "feed.xml"
    _atomic_write(feed_path, rss.encode("utf-8"))
    for old in expired:
        (episodes / old["file"]).unlink(missing_ok=True)
    print(f"{base}/feed.xml")
    return feed_path


def lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def serve() -> None:
    config = load_yaml(ROOT / "config.yaml")
    public = OUT / "public"
    public.mkdir(parents=True, exist_ok=True)
    port = int(config["feed"]["port"])
    print(f"{feed_base_url(config)}/feed.xml")
    subprocess.run(
        [
            sys.executable, "-m", "http.server", str(port),
            "--bind", "0.0.0.0", "--directory", str(public),
        ],
        check=True,
    )


def _dia2_root() -> Path:
    return Path(os.environ.get("DIA2_ROOT", ROOT.parent / "dia2")).resolve()


def _script_to_dia_text(script: dict) -> str:
    """Flatten turns into Dia2 [S1]/[S2] dialogue. mark→S1, riya→S2."""
    parts: list[str] = []
    for turn in script["turns"]:
        tag = "[S1]" if turn["speaker"] == "mark" else "[S2]"
        text = " ".join(str(turn["text"]).split())
        parts.append(f"{tag} {text}")
    return " ".join(parts)


def _chunk_dia_text(text: str, max_chars: int = 700) -> list[str]:
    """Dia2 caps ~2 minutes; split on speaker tags so chunks stay dialogue-shaped."""
    import re

    beats = re.findall(r"\[S[12]\]\s.*?(?=(?:\[S[12]\])|$)", text, flags=re.S)
    if not beats:
        return [text]
    chunks: list[str] = []
    buf = ""
    for beat in beats:
        beat = beat.strip()
        if buf and len(buf) + 1 + len(beat) > max_chars:
            chunks.append(buf)
            buf = beat
        else:
            buf = f"{buf} {beat}".strip() if buf else beat
    if buf:
        chunks.append(buf)
    return chunks


def speak_dia(day: str) -> Path:
    """High-quality two-host dialogue via Nari Dia2 (separate uv env)."""
    import soundfile as sf
    import numpy as np

    dia_root = _dia2_root()
    if not (dia_root / "pyproject.toml").exists():
        raise SystemExit(f"Dia2 not found at {dia_root}. Clone nari-labs/dia2 next to morning-brief.")

    config = load_yaml(ROOT / "config.yaml")
    script = load_script(day)
    folder = day_dir(day)
    full = _script_to_dia_text(script)
    chunks = _chunk_dia_text(full)
    rate = int(config["audio"]["sample_rate"])
    pause = int(config["audio"]["pause_ms"])
    gap = np.zeros(int(rate * pause / 1000), dtype="float32")
    pieces: list = []
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    prefix1 = dia_root / "example_prefix1.wav"
    prefix2 = dia_root / "example_prefix2.wav"

    for index, chunk in enumerate(chunks, start=1):
        inp = folder / f"dia-chunk-{index:02d}.txt"
        wav = folder / f"dia-chunk-{index:02d}.wav"
        inp.write_text(chunk + "\n", encoding="utf-8")
        cmd = [
            uv, "run", "-m", "dia2.cli",
            "--hf", "nari-labs/Dia2-2B",
            "--input", str(inp),
            "--cfg", "2.0",
            "--temperature", "0.8",
            "--cuda-graph",
        ]
        if prefix1.exists() and prefix2.exists():
            cmd.extend(
                [
                    "--prefix-speaker-1", str(prefix1),
                    "--prefix-speaker-2", str(prefix2),
                ]
            )
        cmd.append(str(wav))
        print(f"dia2 chunk {index}/{len(chunks)}")
        subprocess.run(cmd, check=True, cwd=str(dia_root), creationflags=WINDOWLESS_FLAGS)
        if not wav.exists():
            raise SystemExit(f"Dia2 produced no audio for chunk {index}")
        audio, sr = sf.read(wav, dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if sr != rate:
            # Light resample via linear interp when rates differ.
            n = int(len(audio) * rate / sr)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(
                "float32"
            )
        pieces.append(audio)
        pieces.append(gap)
        print(f"{index:02d} dia2 ok ({len(audio)/rate:.1f}s)")

    show = np.concatenate(pieces) if pieces else np.zeros(1, dtype="float32")
    wav_path = folder / "episode.wav"
    sf.write(wav_path, show, rate)
    mp3_path = encode_mp3(folder, wav_path, config["audio"]["mp3_bitrate"])
    print(mp3_path)
    return mp3_path


ELEVEN_API = "https://api.elevenlabs.io/v1"


def _eleven_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY") or local_settings().get("elevenlabs_api_key")
    if not key:
        raise SystemExit(
            "No ElevenLabs key. Put elevenlabs_api_key: <key> in local.yaml "
            "or set ELEVENLABS_API_KEY."
        )
    return key


def _eleven_request(path: str, payload: dict | None = None) -> bytes:
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        f"{ELEVEN_API}{path}",
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"xi-api-key": _eleven_key(), "Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"ElevenLabs {exc.code} on {path}: {detail}") from exc


def eleven_voices() -> None:
    data = json.loads(_eleven_request("/voices"))
    for voice in sorted(data.get("voices", []), key=lambda v: v.get("name", "")):
        labels = voice.get("labels") or {}
        tags = ", ".join(str(v) for v in labels.values() if v)
        print(f"{voice['voice_id']}  {voice.get('name', ''):<24} {tags}")


def _eleven_batches(turns: list[dict], max_chars: int) -> list[list[dict]]:
    batches: list[list[dict]] = []
    batch: list[dict] = []
    size = 0
    for turn in turns:
        length = len(turn["text"])
        if batch and size + length > max_chars:
            batches.append(batch)
            batch, size = [], 0
        batch.append(turn)
        size += length
    if batch:
        batches.append(batch)
    return batches


def speak_eleven(day: str) -> Path:
    """Two-host dialogue through the ElevenLabs text-to-dialogue API."""
    import numpy as np
    import soundfile as sf

    config = load_yaml(ROOT / "config.yaml")
    settings = config.get("elevenlabs") or {}
    voices = settings.get("voices") or {}
    script = load_script(day)
    folder = day_dir(day)
    rate = 24000

    # Sections break at cues; the jingle opens the show unless the script places it.
    sections: list[tuple[str | None, list[dict]]] = []
    has_jingle = any(turn.get("cue") == "jingle" for turn in script["turns"])
    for turn in script["turns"]:
        voice_id = voices.get(turn["speaker"])
        if not voice_id:
            raise SystemExit(f"config.yaml elevenlabs.voices has no voice for {turn['speaker']!r}")
        if turn.get("cue") or not sections:
            cue = turn.get("cue") or (None if has_jingle else "jingle")
            sections.append((cue, []))
        sections[-1][1].append({"text": " ".join(str(turn["text"]).split()), "voice_id": voice_id})

    max_chars = int(settings.get("max_chars", 2500))
    total = sum(len(_eleven_batches(turns, max_chars)) for _, turns in sections)
    done = 0
    mixed: list[tuple[str | None, Path]] = []
    pieces = []
    for number, (cue, turns) in enumerate(sections, start=1):
        audio_parts = []
        for batch in _eleven_batches(turns, max_chars):
            done += 1
            body = {"inputs": batch, "model_id": settings.get("model", "eleven_v3")}
            if settings.get("stability") is not None:
                body["settings"] = {"stability": float(settings["stability"])}
            pcm = _eleven_request(f"/text-to-dialogue?output_format=pcm_{rate}", body)
            audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0
            if len(audio) == 0:
                raise SystemExit(f"ElevenLabs returned no audio for batch {done}")
            if audio_parts:
                audio_parts.append(np.zeros(round(rate * 0.18), dtype="float32"))
            audio_parts.append(audio)
            print(f"{done:02d}/{total} elevenlabs ok ({len(audio) / rate:.1f}s)")
        section = np.concatenate(audio_parts)
        path = folder / f"eleven-{number:02d}.wav"
        sf.write(path, section, rate)
        mixed.append((cue, path))
        pieces.append(section)

    sf.write(folder / "episode.wav", np.concatenate(pieces), rate)
    mp3_path = mix_episode(folder, mixed, config["audio"]["mp3_bitrate"])
    print(mp3_path)
    return mp3_path


def remix(day: str) -> Path:
    """Rebuild episode.mp3 from the saved ElevenLabs sections. No credits."""
    folder = day_dir(day)
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    cues: list[str | None] = []
    has_jingle = any(turn.get("cue") == "jingle" for turn in script["turns"])
    for turn in script["turns"]:
        if turn.get("cue") or not cues:
            cues.append(turn.get("cue") or (None if has_jingle else "jingle"))
    paths = [folder / f"eleven-{n:02d}.wav" for n in range(1, len(cues) + 1)]
    if not all(path.exists() for path in paths):
        # Rendered before cues existed: one voice section, jingle up front.
        cues, paths = ["jingle"], [folder / "episode.wav"]
    mp3_path = mix_episode(folder, list(zip(cues, paths)), load_yaml(ROOT / "config.yaml")["audio"]["mp3_bitrate"])
    print(mp3_path)
    return mp3_path


def make_sounds() -> None:
    """Generate the segment sting with ElevenLabs once. Skips it if it exists.

    The jingle and outro are cut from an ACE-Step take (scripts/jingle_acestep.py).
    """
    def balance() -> int | None:
        try:
            sub = json.loads(_eleven_request("/user/subscription"))
        except SystemExit:
            return None  # the key lacks user_read; usage still shows on the website
        return int(sub.get("character_limit", 0)) - int(sub.get("character_count", 0))

    before = balance()
    if before is not None:
        print(f"Credits left: {before:,}")
    SOUNDS["sting"].parent.mkdir(parents=True, exist_ok=True)
    if not SOUNDS["sting"].exists():
        SOUNDS["sting"].write_bytes(_eleven_request("/sound-generation", {
            "text": (
                "Crisp modern podcast segment transition: a quick clean synth swoosh that "
                "resolves into a bright, punchy electric piano chord hit. High fidelity, "
                "studio quality, upbeat news show, C major."
            ),
            "duration_seconds": 2.0,
            "prompt_influence": 0.6,
            "model_id": "eleven_text_to_sound_v3",
        }))
        print(f"wrote {SOUNDS['sting']}")
    after = balance()
    if before is not None and after is not None:
        print(f"Credits left: {after:,} (used {before - after:,})")


def speak_auto(day: str) -> Path:
    """Try preferred engines; Kokoro is the guaranteed floor."""
    config = load_yaml(ROOT / "config.yaml")
    order = list(config.get("engines") or ["kokoro"])
    errors: list[str] = []
    for name in order:
        try:
            if name == "elevenlabs":
                return speak_eleven(day)
            if name == "dia2":
                return speak_dia(day)
            if name == "kokoro":
                return speak(day)
            if name == "sesame":
                return speak_sesame(day)
            errors.append(f"{name}: not wired yet")
        except SystemExit as exc:
            errors.append(f"{name}: {exc}")
        except Exception as exc:  # noqa: BLE001 - engine shopping must not kill the run
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
    if "kokoro" not in order:
        return speak(day)
    raise SystemExit("No speak engine succeeded:\n  " + "\n  ".join(errors))


def take_script(day: str) -> Path:
    """Find the script the morning writer pushed and save it under queue/<date>/."""
    dest = ROOT / "queue" / day / "script.json"
    subprocess.run(["git", "fetch", "origin"], cwd=ROOT, check=True, creationflags=WINDOWLESS_FLAGS)
    listed = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname)", "refs/remotes/origin"],
        cwd=ROOT, capture_output=True, text=True, check=True, creationflags=WINDOWLESS_FLAGS,
    )
    found = [
        ref for ref in listed.stdout.split()
        if subprocess.run(["git", "cat-file", "-e", f"{ref}:queue/{day}/script.json"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=WINDOWLESS_FLAGS).returncode == 0
    ]
    if not found:
        if dest.exists():
            print(f"Using the script already at {dest}")
            return dest
        raise SystemExit(
            f"No script for {day} on the remote yet, so nothing was voiced."
        )
    preferred = f"refs/remotes/origin/production/chatgpt-{day}"
    newest = preferred if preferred in found else max(
        found,
        key=lambda ref: subprocess.run(
            ["git", "log", "-1", "--format=%ct", ref], cwd=ROOT, capture_output=True, text=True, creationflags=WINDOWLESS_FLAGS,
        ).stdout,
    )
    content = subprocess.run(["git", "show", f"{newest}:queue/{day}/script.json"], cwd=ROOT, capture_output=True, check=True, creationflags=WINDOWLESS_FLAGS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content.stdout)
    print(f"Took the script from {newest}")
    return dest


def produce(day: str) -> None:
    """Voice, mix, and publish a script the morning writer already delivered."""
    from infra import ensure_serving, notify

    with _production_lock():
        if _is_published(day):
            print(f"Episode {day} already published; skipping automatic production.")
            return
        folder = day_dir(day)
        marker = folder / "production-state.json"
        audio = folder / "episode.mp3"
        script = folder / "script.json"
        try:
            if marker.exists():
                state = json.loads(marker.read_text(encoding="utf-8"))
                if (state.get("stage") != "voiced" or not audio.exists()
                        or not script.exists()
                        or state.get("script_sha256") != hashlib.sha256(script.read_bytes()).hexdigest()
                        or state.get("audio_sha256") != hashlib.sha256(audio.read_bytes()).hexdigest()):
                    raise SystemExit("Previous voice attempt is incomplete or changed; review before retrying. No new audio was generated.")
                ensure_serving(purpose="produce")
            else:
                # Legacy or manually generated audio is ambiguous: never automatically pay again.
                if audio.exists() or (OUT / "public" / "episodes" / f"{day}.mp3").exists():
                    raise SystemExit("Existing audio is not confirmed published; review and publish it manually. No new audio was generated.")
                queued = take_script(day)
                shutil.copyfile(queued, script)
                check(day)
                ensure_serving(purpose="produce")
                state = {"stage": "voicing", "script_sha256": hashlib.sha256(script.read_bytes()).hexdigest()}
                _atomic_write(marker, json.dumps(state).encode("utf-8"))
                speak_auto(day)
                state.update(stage="voiced", audio_sha256=hashlib.sha256(audio.read_bytes()).hexdigest())
                _atomic_write(marker, json.dumps(state).encode("utf-8"))
            publish(day)
            if not _is_published(day):
                raise SystemExit("Publication could not be verified locally; audio is retained.")
            remember(day)
        except (Exception, SystemExit) as exc:
            notify("produce:" + day, f"Morning Brief production {day}: {exc}")
            raise


def run_daily(day: str, limit: int) -> None:
    """Fetch, write, edit, speak, mix, and publish. Nothing is pasted in by hand."""
    fetch(limit)
    script = day_dir(day) / "script.json"
    if script.exists():
        print(f"Using the script already at {script}. Delete it to have this run write a new one.")
    else:
        compose(day)
    speak_auto(day)
    publish(day)
    remember(day)


def _parse_model_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _stories_for_writer(day: str) -> list[dict]:
    """Stories with the article text capped, so the writer model can hold the whole day."""
    cap = int((load_yaml(ROOT / "config.yaml").get("writer") or {}).get("story_chars", 2400))
    path = day_dir(day) / "candidates.json"
    stories = json.loads(path.read_text(encoding="utf-8")).get("stories") or []
    return [
        {
            "lane": story.get("lane"),
            "source": story.get("source"),
            "title": story.get("title"),
            "url": story.get("url"),
            "published": story.get("published"),
            "summary": story.get("summary"),
            "text": (story.get("text") or "")[:cap],
        }
        for story in stories
    ]


def _model_prompt(day: str, editor: bool) -> str:
    date_words = dt.date.fromisoformat(day).strftime("%A, %B %d").replace(" 0", " ")
    parts = [
        (ROOT / ("editor.txt" if editor else "prompt.txt")).read_text(encoding="utf-8"),
        f"# Episode date\n\n{date_words}",
        "# BIBLE.md\n\n" + (ROOT / "BIBLE.md").read_text(encoding="utf-8"),
        "# memory.json\n\n" + json.dumps(load_memory()[-MEMORY_IN_PACKET:], indent=2),
        "# candidates.json\n\n" + json.dumps(_stories_for_writer(day), indent=2),
    ]
    if editor:
        parts.append("# Draft script.json\n\n" + (day_dir(day) / "script.json").read_text(encoding="utf-8"))
    return "\n\n---\n\n".join(parts)


def _ollama(model: str, prompt: str) -> dict:
    import urllib.error
    import urllib.request

    writer = load_yaml(ROOT / "config.yaml").get("writer") or {}
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.7, "num_ctx": int(writer.get("context", 32768))},
    }
    request = urllib.request.Request(
        f"{writer.get('url', 'http://127.0.0.1:11434')}/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            payload = json.loads(response.read())
    except urllib.error.URLError as exc:
        raise SystemExit(f"Ollama is not answering ({exc}). Open the Ollama app, then run again.") from exc
    return _parse_model_json(payload["message"]["content"])


def _as_script(payload: dict) -> dict:
    return payload["script"] if isinstance(payload.get("script"), dict) else payload


def compose(day: str) -> None:
    """Write and edit script.json with the local model. Stops before any voice credits if it fails."""
    writer = load_yaml(ROOT / "config.yaml").get("writer") or {}
    model = writer.get("model")
    if not model:
        raise SystemExit("config.yaml writer.model is not set.")
    folder = day_dir(day)
    print(f"Writing with {model}...")
    script = _as_script(_ollama(model, _model_prompt(day, editor=False)))
    (folder / "draft.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")

    errors, _warnings = check_script(script)
    if errors:
        print("The draft missed the checks. Revising once...")
        script = _as_script(_ollama(model, _model_prompt(day, editor=False) + (
            "\n\n---\n\nThe draft failed these checks. Return the full corrected script JSON.\n"
            + "\n".join(errors)
            + "\n\n# Draft\n\n" + json.dumps(script)
        )))
        (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")

    editor = writer.get("editor_model", model)
    print(f"Editing with {editor}...")
    edited = _ollama(editor, _model_prompt(day, editor=True))
    script = _as_script(edited)
    (folder / "edit.json").write_text(json.dumps(edited, indent=2), encoding="utf-8")
    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")

    errors, warnings = check_script(script)
    for warning in warnings:
        print(f"warning: {warning}")
    if errors:
        raise SystemExit("Script still fails, so nothing was voiced:\n  " + "\n  ".join(errors))
    print("Script passes.")


MEMORY = ROOT / "memory.json"
MEMORY_IN_PACKET = 10


def load_memory() -> list[dict]:
    return json.loads(MEMORY.read_text(encoding="utf-8")) if MEMORY.exists() else []


def check(day: str) -> None:
    path = day_dir(day) / "script.json"
    if not path.exists():
        raise SystemExit(f"No script at {path}")
    errors, warnings = check_script(json.loads(path.read_text(encoding="utf-8")))
    for line in errors:
        print(f"error: {line}")
    for line in warnings:
        print(f"warning: {line}")
    if errors:
        raise SystemExit(1)
    print("Script passes." if not warnings else "Script passes, with warnings.")


def packet(day: str, editor: bool) -> Path:
    """Bundle instructions, bible, memory, and stories into one file for any model."""
    folder = day_dir(day)
    candidates = folder / "candidates.json"
    if not candidates.exists():
        raise SystemExit(f"No {candidates}. Run fetch first.")
    date_words = dt.date.fromisoformat(day).strftime("%A, %B %d").replace(" 0", " ")
    parts = [
        (ROOT / ("editor.txt" if editor else "prompt.txt")).read_text(encoding="utf-8"),
        f"# Episode date\n\n{date_words}",
        "# BIBLE.md\n\n" + (ROOT / "BIBLE.md").read_text(encoding="utf-8"),
        "# memory.json\n\n" + json.dumps(load_memory()[-MEMORY_IN_PACKET:], indent=2),
        "# candidates.json\n\n" + json.dumps(_stories_for_writer(day), indent=2),
    ]
    if editor:
        draft = folder / "script.json"
        if not draft.exists():
            raise SystemExit(f"No draft at {draft}. Save the writer's output there first.")
        parts.append("# Draft script.json\n\n" + draft.read_text(encoding="utf-8"))
    out = folder / ("editor-packet.md" if editor else "writer-packet.md")
    out.write_text("\n\n---\n\n".join(parts), encoding="utf-8")
    print(out)
    return out


def apply_edit(day: str) -> None:
    """Take the editor's edit.json: keep the draft, write the revised script, show the review."""
    folder = day_dir(day)
    edit = json.loads((folder / "edit.json").read_text(encoding="utf-8"))
    shutil.copyfile(folder / "script.json", folder / "draft.json")
    (folder / "script.json").write_text(json.dumps(edit["script"], indent=2), encoding="utf-8")
    for item in edit.get("review") or []:
        if item.get("result") != "pass":
            print(f"fixed {item.get('item')}: {item.get('note', '')}")
    check(day)


def remember(day: str) -> None:
    """Add the episode to memory.json so later scripts can call back to it."""
    script = json.loads((day_dir(day) / "script.json").read_text(encoding="utf-8"))
    entry = {
        "date": day,
        "title": script.get("title", ""),
        "summary": script.get("summary", ""),
        "stories": [s.get("title", "") for s in script.get("sources") or []],
        "memorable": script.get("memorable") or [],
    }
    memory = [m for m in load_memory() if m.get("date") != day] + [entry]
    MEMORY.write_text(json.dumps(memory, indent=2), encoding="utf-8")
    print(f"Remembered {day}: {entry['title']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch, speak, and publish the morning brief.")
    parser.add_argument(
        "command",
        choices=(
            "fetch", "speak", "speak-dia", "speak-sesame", "speak-eleven", "eleven-voices",
            "speak-auto", "publish", "serve", "run",
            "check", "writer-packet", "editor-packet", "apply-edit", "remember",
            "make-sounds", "remix", "produce",
        ),
    )
    parser.add_argument("--date", default=today())
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    if args.command == "fetch":
        fetch(args.limit)
    elif args.command == "check":
        check(args.date)
    elif args.command in ("writer-packet", "editor-packet"):
        packet(args.date, editor=args.command == "editor-packet")
    elif args.command == "apply-edit":
        apply_edit(args.date)
    elif args.command == "remember":
        remember(args.date)
    elif args.command == "make-sounds":
        make_sounds()
    elif args.command == "remix":
        remix(args.date)
    elif args.command == "speak":
        speak(args.date)
    elif args.command == "speak-dia":
        speak_dia(args.date)
    elif args.command == "speak-sesame":
        speak_sesame(args.date)
    elif args.command == "speak-eleven":
        speak_eleven(args.date)
    elif args.command == "eleven-voices":
        eleven_voices()
    elif args.command == "speak-auto":
        speak_auto(args.date)
    elif args.command == "publish":
        publish(args.date)
    elif args.command == "run":
        run_daily(args.date, args.limit)
    elif args.command == "produce":
        produce(args.date)
    else:
        serve()


if __name__ == "__main__":
    main()
