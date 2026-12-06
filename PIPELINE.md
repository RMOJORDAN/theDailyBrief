# Full morning pipeline

## What “done” means each day

1. **Fetch** stories → `out/days/<date>/candidates.json`
2. **Write and edit** dialogue → `script.json`, done by the local Ollama model named in `config.yaml` `writer`. Hosts and rules live in `BIBLE.md`; `prompt.txt` handles producing/reporting/writing and `editor.txt` performs an independent evidence and listening review. Cloud writers follow `WRITING-BRIEF.md`. The checks run before any voice credits are spent. `writer-packet`, `editor-packet`, and `apply-edit` remain for doing a pass by hand.
3. **Speak and mix** with the best available engine → `episode.mp3`. Spellings in `config.yaml` `pronunciation` are swapped in first. The theme plays out before the hosts and again after the sign-off. `assets/sting.wav` marks a new segment and `assets/bumper.wav` marks quick hits, where the script has those cues. `brief.py remix` rebuilds the mix for free.
4. **Remember**: `run` adds the episode to `memory.json` (title, stories, memorable lines) for later callbacks. `brief.py remember` does it by hand.
5. **Art** optional episode card → `out/days/<date>/card.jpg` (and/or refresh show cover)
6. **Publish** → `https://brief.mydailybrief.us/feed.xml`

## Where the job lives

| Layer | Role |
|-------|------|
| **This PC (Docker + `brief.py`)** | Must own TTS + RSS. GPU + tunnel live here. |
| **Cursor Automation (schedule)** | Wakes an agent to run the pipeline on this machine / notify you if it failed. Cursor is not a substitute for local GPU. |
| **Windows Task Scheduler** | PC production via `brief.py produce` after the writing test is accepted; no schedule change in this redesign. |

Cursor Automations are the “amazing orchestration” layer.
The render still happens locally — same as ComfyUI / CapCut on this box.

## A morning, in two steps

1. A Cursor automation, running in Cursor's cloud, writes `queue/<date>/script.json` and pushes a branch. It does not voice or publish. The ElevenLabs key never leaves this PC.
2. This PC is already on for the feed. A scheduled task runs `brief.py produce`, which takes that script, voices it, mixes it, and publishes it. If the script has not arrived, it stops before any credits are spent.

## Writing-only test

Use the writer/editor packet commands and `check` with a test script under `out/days/<date>/`. Do not put tests in `queue/`: the PC searches remote branches for queued scripts. See `WRITING-BRIEF.md` for acceptance criteria.
