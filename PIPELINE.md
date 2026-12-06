# Full morning pipeline

## What “done” means each day

1. **Fetch** stories → `out/days/<date>/candidates.json`
2. **Write and edit** dialogue → `script.json`, done by the local Ollama model named in `config.yaml` `writer`. Hosts and rules live in `BIBLE.md`. The checks run before any voice credits are spent. `writer-packet`, `editor-packet`, and `apply-edit` remain for doing a pass by hand.
3. **Speak and mix** with the best available engine → `episode.mp3`. Spellings in `config.yaml` `pronunciation` are swapped in first. The theme plays out before the hosts and again after the sign-off. `assets/sting.wav` marks a new segment and `assets/bumper.wav` marks quick hits, where the script has those cues. `brief.py remix` rebuilds the mix for free.
4. **Remember**: `run` adds the episode to `memory.json` (title, stories, memorable lines) for later callbacks. `brief.py remember` does it by hand.
5. **Art** optional episode card → `out/days/<date>/card.jpg` (and/or refresh show cover)
6. **Publish** → `https://brief.mydailybrief.us/feed.xml`

## Where the job lives

| Layer | Role |
|-------|------|
| **This PC (Docker + `brief.py`)** | Must own TTS + RSS. GPU + tunnel live here. |
| **Cursor Automation (schedule)** | Wakes an agent to run the pipeline on this machine / notify you if it failed. Cursor is not a substitute for local GPU. |
| **Windows Task Scheduler** | Belt-and-suspenders if Cursor is closed: `brief.py run` at 6:30am. |

Cursor Automations are the “amazing orchestration” layer.
The render still happens locally — same as ComfyUI / CapCut on this box.

## One command (target)

```bash
.venv\Scripts\python brief.py run --engine auto
```

`auto` = first engine that is installed and ungated.
