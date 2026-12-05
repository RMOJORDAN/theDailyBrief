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
    "upbeat modern news podcast intro jingle, punchy tight drums, deep synth bass, "
    "bright electric piano stabs, confident and energetic, polished, dry studio mix, no reverb"
)

TAKES = {
    "jingle-sung": dict(
        prompt=STYLE + ", clear group vocal singing the show name",
        lyrics="[Chorus]\nThe Morning Brief!",
        duration=10,
    ),
    "jingle-instrumental": dict(prompt=STYLE, lyrics="[instrumental]", duration=10),
    "sting": dict(
        prompt="short bright synth riser into a clean electric piano hit, news transition, dry",
        lyrics="[instrumental]",
        duration=3,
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
        "key_scale": "C major", "seed": -1, "use_random_seed": True, "batch_size": variants,
        "guidance_scale": 10.0, "inference_steps": 30, "audio_format": "mp3",
        "task_type": "text2music",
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
