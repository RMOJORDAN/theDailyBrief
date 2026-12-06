# Full morning pipeline

## What “done” means each day

1. **Fetch** stories → `out/days/<date>/candidates.json`
2. **Write** dialogue → `script.json`. Hosts and rules live in `BIBLE.md`.
   - `brief.py writer-packet` builds `writer-packet.md` (instructions, bible, memory, stories). Give it to the writer model; save its JSON as `script.json`.
   - `brief.py editor-packet` builds `editor-packet.md` with the draft. Give it to a second model; save its JSON as `edit.json`.
   - `brief.py apply-edit` keeps the draft as `draft.json`, writes the revised `script.json`, and runs the checks.
   - `brief.py check` runs the checks alone. Speaking refuses a script that fails, so no credits go to a bad script.
3. **Speak** with best available engine → `episode.mp3`. Spellings in `config.yaml` `pronunciation` are swapped in first. With ElevenLabs, `assets/jingle.flac` (open), `assets/sting.mp3` (between segments), and `assets/outro.flac` (close) are mixed in where the script has `cue` lines. The jingle and outro are cut from one ACE-Step take (`assets/jingle-full.flac`, made with `scripts/jingle_acestep.py`); the sting is ElevenLabs (`brief.py make-sounds`). `brief.py remix` rebuilds the mix for free.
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
