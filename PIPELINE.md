# Full morning pipeline

## What “done” means each day

1. **Fetch** stories → `out/days/<date>/candidates.json`
2. **Write and edit** dialogue → `script.json`, done by the local Ollama model named in `config.yaml` `writer`. Hosts and rules live in `BIBLE.md`; `prompt.txt` handles producing/reporting/writing and `editor.txt` performs an independent evidence and listening review. Cloud writers follow `WRITING-BRIEF.md`. The checks run before any voice credits are spent. `writer-packet`, `editor-packet`, and `apply-edit` remain for doing a pass by hand.
3. **Speak and mix** with the best available engine → `episode.mp3`. Spellings in `config.yaml` `pronunciation` are swapped in first. Mark opens briefly, then an eight-second maximum theme ducks under the second spoken turn; the final nine seconds begin beneath the sign-off. Earlier scripts with a first-turn jingle still work. `assets/sting.wav` marks a new segment and `assets/bumper.wav` marks quick hits, where the script has those cues. `brief.py remix` rebuilds the mix for free.
4. **Remember**: `run` adds the episode to `memory.json` (title, stories, memorable lines) for later callbacks. `brief.py remember` does it by hand.
5. **Art** optional episode card → `out/days/<date>/card.jpg` (and/or refresh show cover)
6. **Publish** → `https://brief.mydailybrief.us/feed.xml`

## Where the job lives

| Layer | Role |
|-------|------|
| **This PC (Docker + `brief.py`)** | Must own TTS + RSS. GPU + tunnel live here. |
| **Cloud writer (4:00 a.m. Central, Monday / Wednesday / Friday)** | Writes and validates the V3.4 script and commits it to GitHub. This schedule is already configured. |
| **Windows Task Scheduler** | `MorningBrief-Produce` at 5:00 a.m. Central on Monday, Wednesday, and Friday. `MorningBrief-Watchdog` every 15 minutes, all week. |

The ChatGPT automation is the writing orchestration layer.
The render still happens locally — same as ComfyUI / CapCut on this box.

## A morning, in two steps

1. A ChatGPT automation, running in the cloud, writes `queue/<date>/script.json` and pushes a branch. It does not voice or publish. The ElevenLabs key never leaves this PC.
2. This PC is already on for the feed. `MorningBrief-Produce` runs `brief.py produce` at 5:00 a.m. Central on Monday, Wednesday, and Friday. It voices only after the feed is actually reachable. A missing script, a failed script check, or a feed that cannot be restored stops the run before ElevenLabs. An episode that is already published is left untouched.

The cloud writer runs at 4:00 a.m. Central on Monday, Wednesday, and Friday. Production runs at 5:00 a.m. on those same days.

**Rendering paused by Richard on December 30, 2026.** The installed MorningBrief-Produce task and its restore template are disabled until Richard requests resumption. This stops automatic audio generation and publication of new episodes. The feed, tunnel, writer's existing schedule, and the MorningBrief-Watchdog remain independent. To resume the normal production schedule on the PC, explicitly enable the MorningBrief-Produce task again. Also change the restore template's Settings/Enabled value to true before a future scheduler restore.

Both Windows tasks now use the virtual environment's pythonw.exe. The producer uses scheduled_produce.py to retain the usual production log and exit status without showing a console. The watchdog uses console-free child processes for feed health checks and Windows notification delivery.

## When the laptop is locked, signed out, or restarted

- **Locked.** Docker, the feed, the tunnel, the watchdog, and the 5:00 a.m. job keep running. This power plan is set never to sleep, so locking the screen overnight does not stop the feed.
- **Signed out.** Docker Desktop runs in the signed-in session. Signing out stops the feed and both scheduled tasks. They do not run again until you sign in.
- **Restarted.** Docker Desktop is set to start when you sign in (`AutoStart` in Docker's settings). The feed and tunnel are `restart: unless-stopped`, so they come back with the engine. That startup setting has not been proven by a reboot. The watchdog, once the session is signed in, starts Docker and those two containers if they are down. It never touches any other container.

The task definitions are in `scheduler/MorningBrief-Produce.xml` and `scheduler/MorningBrief-Watchdog.xml`. GitHub keeps the backup. Windows Task Scheduler on this PC is what actually runs them. Restore with `schtasks /Create /TN "\MorningBrief-Produce" /XML scheduler\MorningBrief-Produce.xml /F` and the same command for the watchdog file. If Task Scheduler rejects the file, save that copy as Unicode first.

`MorningBrief-Watchdog` runs every 15 minutes while you are signed in, including when the screen is locked. It checks the Docker engine, RSS inside the feed container, the tunnel readiness port, and the public RSS feed. The local RSS probe uses Docker exec so it works without a published host feed port. If Docker cannot perform the probe, the watchdog records the problem without restarting a running healthy feed. A stopped or unhealthy feed is restarted on its own. A stopped tunnel, or a tunnel whose readiness port says it is disconnected while the internet is up, is restarted on its own. A connected tunnel is left alone when the failure is an internet outage or a Cloudflare HTTP error. Recovery waits 90 seconds after a restart before trying that container again, tries at most three times, then waits 15 minutes. The watchdog and production preflight share one recovery lock, so they cannot restart the same container at the same time. A separate production lock prevents two automatic renders from spending credits concurrently while allowing the watchdog to continue monitoring. Public RSS must return HTTP 200 with RSS content before automatic voicing; external outages do not trigger unnecessary restarts but do block production. A notice goes to `out/alerts.log` and a Windows balloon. Each failure type has its own six-hour cooldown. A successful recovery is logged and not announced.

## Interrupted production and recovery

Automatic production writes `out/days/<date>/production-state.json` before calling the voice engine. If voicing succeeds, the marker holds the script and MP3 hashes. A failed publication can be retried with `brief.py produce --date YYYY-MM-DD` without voicing again when both hashes match. If the marker says `voicing`, audio is incomplete or unknown; inspect the files and credit usage before any manual retry. Never delete that marker blindly. Existing untracked audio is also treated as ambiguous, not automatically regenerated. A published episode is recognized by its RSS GUID and a matching nonempty enclosure file, not merely by the presence of a date-named MP3.

The RSS and catalog are atomically replaced. The watchdog never invokes a voice engine. A failure before voicing is safe to retry; a failure during voicing requires manual review. The PC must pull these changes before they take effect. Run `python infra.py self-test` and `python -m unittest test_production_safety` before Wednesday. Neither test intentionally calls Docker, the network or ElevenLabs.

## Writing-only test

Use the writer/editor packet commands and `check` with a test script under `out/days/<date>/`. Do not put tests in `queue/`: the PC searches remote branches for queued scripts. See `WRITING-BRIEF.md` for acceptance criteria.

## Broadcast format rollout
Pull current main on the production PC before the next render. The second-turn jingle is backward-compatible with existing cue handling; the eight-second cap, transition trims and duplicate-production guard require the updated local Python and configuration. Verify the original assets before tuning cut points. No existing episode is replaced.


V3.3: excerpt-specific loudness, timed music ducking, 0.8-second pause threshold, and encoded audio QA (audio-qa.json). Original assets and feed metadata are unchanged.
