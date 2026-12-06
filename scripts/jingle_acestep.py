"""Make jingle and sting candidates with the local ACE-Step API (free, runs on this GPU).

Start the API first (ACE-Step-1.5 folder: uv run acestep-api, port 8001), then:
    .venv\\Scripts\\python scripts\\jingle_acestep.py
Candidates land in out/sounds/. Copy the one you like to assets/jingle.mp3 or assets/sting.mp3.
"""

import json
import shutil
import time
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

API = "http://127.0.0.1:8001"
OUT = Path(__file__).resolve().parent.parent / "out" / "sounds"

STYLE = (
    "upbeat modern pop news jingle, punchy drums, synth bass, bright electric piano, "
    "confident and energetic, crisp, radio-ready, high fidelity"
)

# Vocals need room: generate 30 s and cut the best 8 to 10 s afterwards.
TAKES = {
    "jingle-sung": dict(
        prompt=STYLE + ", powerful female and male pop vocals, clear English words, catchy hook",
        lyrics=(
            "[Intro]\n\n[Chorus]\nThe Morning Brief!\nThe Morning Brief!\n"
            "Wake up, catch up, the Morning Brief!\n\n[Outro]\nThe Morning Brief!"
        ),
        duration=30,
    ),
    "jingle-instrumental": dict(prompt=STYLE, lyrics="[instrumental]", duration=15),
    "sting": dict(
        prompt="short bright synth riser into a clean electric piano hit, news transition",
        lyrics="[instrumental]",
        duration=5,
    ),
}


def post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{API}{path}", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def generate(name: str, prompt: str, lyrics: str, duration: float, variants: int = 3) -> list[Path]:
    task = post("/release_task", {
        "prompt": prompt, "lyrics": lyrics, "audio_duration": duration, "bpm": 120,
        "key_scale": "C major", "vocal_language": "en", "seed": -1, "use_random_seed": True,
        "batch_size": variants, "audio_format": "mp3", "task_type": "text2music",
        # The language model plans the song and is what makes the lyrics get sung.
        # The turbo model is tuned for 8 steps; more steps muffle it.
        "thinking": True, "inference_steps": 8,
    })["data"]["task_id"]
    while True:
        time.sleep(3)
        result = post("/query_result", {"task_id_list": [task]})["data"][0]
        if result["status"] >= 3:
            raise SystemExit(f"{name} failed: {result.get('progress_text')}")
        items = json.loads(result["result"]) if result.get("result") else []
        if items and all(item.get("stage") == "succeeded" for item in items):
            break
    saved = []
    for index, item in enumerate(items, start=1):
        query = parse_qs(urlparse(item["file"]).query)
        source = Path(unquote(query["path"][0])) if "path" in query else Path(item["file"])
        dest = OUT / f"{name}-{index}.mp3"
        shutil.copyfile(source, dest)
        saved.append(dest)
        print(dest)
    return saved


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, take in TAKES.items():
        generate(name, **take)


if __name__ == "__main__":
    main()
