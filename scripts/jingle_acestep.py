"""Make Morning Brief theme candidates with the local ACE-Step API (free, runs on this GPU).

One full theme per take; the intro, bed, outro, and stings are all cut from the chosen take,
so the show has one consistent sound.

Start the API first, from the ACE-Step-1.5 folder (turbo model, port 8001):
    uv run acestep-api
Then:
    .venv\\Scripts\\python scripts\\jingle_acestep.py [takes]
Takes land in out/sounds/ as WAV, each with a .json of the exact settings and seed.
Copy the chosen one to assets/theme.flac (see PIPELINE.md).
"""

import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

API = "http://127.0.0.1:8001"
OUT = Path(__file__).resolve().parent.parent / "out" / "sounds"

CAPTION = (
    "Bright, confident modern pop-funk theme song for a daily tech and cyber security news "
    "podcast. Punchy live drums with a crisp snare, tight synth bass, bright Rhodes electric "
    "piano chords, clean funky guitar, sparkling synth brass stabs. Energetic mixed male and "
    "female group vocals, clear English, catchy chant hook. Polished, wide, radio-ready "
    "studio production."
)

LYRICS = """[Intro - instrumental, punchy drums and brass]

[Chorus - group vocals, anthemic]
THE MORNING BRIEF!
(Wake up, catch up)
THE MORNING BRIEF!
All you need before the day begins

[Instrumental - bright synth brass break]

[Chorus - group vocals, anthemic]
THE MORNING BRIEF!
(Wake up, catch up)
THE MORNING BRIEF!

[Outro - big final hit]
The Morning Brief!
"""

SETTINGS = {
    "task_type": "text2music",
    "prompt": CAPTION,
    "lyrics": LYRICS,
    "vocal_language": "en",
    # Short requests come out muddy; make a full piece and cut stings and the intro from it.
    "audio_duration": 45,
    "bpm": 118,
    "key_scale": "C major",
    "time_signature": "4",
    # The language model plans the song (this is what makes the lyrics get sung), but it
    # must not rewrite the caption.
    "thinking": True,
    "use_cot_caption": False,
    # The turbo model is tuned for 8 steps; more steps muffle it.
    "inference_steps": 8,
    "shift": 3.0,
    # DCW strengths copied from the settings of the earlier good songs. The API's own
    # defaults push the low band harder and dull the top end.
    "dcw_enabled": True,
    "dcw_mode": "double",
    "dcw_scaler": 0.02,
    "dcw_high_scaler": 0.06,
    # One-pass decode. The API's default splits the audio into chunks to save memory,
    # which dulls the top end.
    "use_tiled_decode": False,
    "audio_format": "wav",
}


def post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{API}{path}", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def generate(take: int, name: str, settings: dict) -> Path:
    task = post("/release_task", {**settings, "use_random_seed": True, "batch_size": 1})["data"]["task_id"]
    while True:
        time.sleep(5)
        result = post("/query_result", {"task_id_list": [task]})["data"][0]
        if result["status"] >= 3:
            raise SystemExit(f"take {take} failed: {result.get('progress_text')}")
        items = json.loads(result["result"]) if result.get("result") else []
        if items and all(item.get("stage") == "succeeded" for item in items):
            break
    item = items[0]
    query = parse_qs(urlparse(item["file"]).query)
    source = Path(unquote(query["path"][0])) if "path" in query else Path(item["file"])
    stamp = time.strftime("%m%d-%H%M")
    dest = OUT / f"{name}-{stamp}-{take}.wav"
    shutil.copyfile(source, dest)
    record = {"settings": settings, "seed": item.get("seed_value"), "dit_model": item.get("dit_model"),
              "lm_model": item.get("lm_model"), "metas": item.get("metas"),
              "generation_info": item.get("generation_info")}
    dest.with_suffix(".json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(dest, item.get("dit_model"), f"seed {item.get('seed_value')}", flush=True)
    return dest


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("sting", SETTINGS | dict(
            prompt=(
                "Short bright musical sting, two bars, the same band as a modern pop-funk podcast theme: "
                "crisp snare hit, one punchy synth bass note, bright Rhodes piano chord, one sparkling "
                "synth brass stab. Instrumental, no vocals, clean ending, radio-ready."
            ),
            lyrics="[Instrumental - two short hits, then a clean stop]",
            audio_duration=8,
        )),
        ("bumper", SETTINGS | dict(
            prompt=(
                "Short relaxed musical bumper for a podcast quick-hits segment, one phrase, the same "
                "band as a modern pop-funk theme but lighter: soft Rhodes chords, gentle synth bass, "
                "light shaker, a quiet synth brass line. Instrumental, no vocals, easy ending."
            ),
            lyrics="[Instrumental - one easy phrase, then a soft ending]",
            audio_duration=10,
        )),
    ]
    takes = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for name, settings in jobs:
        for take in range(1, takes + 1):
            generate(take, name, settings)


if __name__ == "__main__":
    main()
