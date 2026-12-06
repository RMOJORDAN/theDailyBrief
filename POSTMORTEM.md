# Morning Brief: end-to-end test, December 5, 2026

One evening test of the two-step morning. A Cursor cloud agent wrote the script. A one-time task on this PC voiced it, mixed it, and published the feed. No other pipeline file was changed for this note.

## Cloud run

- Model: Grok 4.7 extra high (`grok-4.7-xhigh`), from branch `brief-cloud-test`.
- Clock: started about 7:43 PM Central, commit at 8:14 PM Central (02:14:45 UTC). The run reported 31 minutes 11 seconds.
- Usage page, cycle December 4 through January 4: the `grok-4.7-xhigh` line is 3.5 million tokens, 0.6% of the included pool. That page does not split this run out from any other extra-high request in the cycle. Fast mode was not on for this run. `grok-4.7-xhigh-fast` is a separate line, 30.8 million tokens, from other work.
- The tool log is not on this PC. The instructions told the agent to read `BIBLE.md`, `prompt.txt`, and `editor.txt`. The script follows those three. There is no record that it opened `config.yaml`, and the instructions did not tell it to.
- It wrote one file: `queue/2026-12-05/script.json` on `cursor/morning-brief-2026-12-05-e2a7`, commit `102f032`, 504 lines. Spoken length is 1,582 words. Speakers are Mark (28) and Riya (26).
- Cues, in order: `jingle` on the first intro line, after a two-line cold open with no cue; `sting` opening the Talos segment (Riya); `sting` opening the SoftwareOK segment (Mark); `bumper` on the quick hits; `outro` on "That's the Morning Brief. I'm Mark."
- It did not call ElevenLabs and did not publish audio.
- It opened pull request #1 and said it was watching that pull request. The instructions did not ask for a pull request.

## PC run

- Task: `MorningBrief-Produce-Test-20261205`. Once only. Not a daily job. No other scheduled task was changed.
- Trigger: 8:22:51 PM. Files written at 8:24:26 PM. Windows result code 0.
- Command: `.venv\Scripts\python.exe brief.py produce --date 2026-12-05` in `C:\Users\HP\Documents\AIStuff\morning-brief`.
- `produce` fetched the script from the cloud branch, checked it, voiced it, mixed it, rewrote the feed, and updated memory.
- Six ElevenLabs section files, `eleven-01.wav` through `eleven-06.wav`, from 8:22:55 to 8:23:59. Voices were the IDs in `config.yaml`: Mark `bHMGij7OhWM9CNyCNeSn`, Riya `vYENaCJHl4vFKNDYPr8y`, model `eleven_v4_turbo`. No fallback engine. The task saved no text log.
- `episode.mp3` and `out\public\episodes\2026-12-05.mp3` are both 12,093,741 bytes.
- `out\public\feed.xml` lists "Morning Brief for Saturday, December 5" at `https://brief.mydailybrief.us/episodes/2026-12-05.mp3`.
- `memory.json` has that episode, including "A target list is not a victim list." and "A Monday change stops the additions. It does not drain the pile."

## Findings

- `BIBLE.md` says a sting plays before quick hits. `prompt.txt` and `editor.txt` say a bumper does. The agent followed the prompt. The bible sentence should be changed to match. Do that in a later edit, not in this note.
- The pull request was extra. Close #1, or tell the next cloud run to push the script and not open a pull request.
- The usage page cannot show the dollar cost of this run alone. It does not split input and output tokens.

## Next steps

- Model for the daily cloud run: High Fast is selectable (Cloud Agents, Default Model, hover "Grok 4.7 High Fast", set Fast and effort). Fast bills at twice the token rate and is the faster tier. Extra high bills the same per token as High and thinks longer. A coding benchmark averaged 28.5 minutes at extra high and 25.4 minutes at High. Nothing published says what Fast would do to this 31-minute writing run. Keep extra high if the script quality mattered more than the clock. Use High Fast only if a measured rerun is actually shorter.
- Leave at least 40 minutes between the cloud start and the PC task. This test needed 31 minutes plus a few minutes of spin-up.
- Daily shape, once the times are chosen: cloud run around 5:00 AM, PC `produce` around 6:30 AM. Neither is scheduled yet. The 6:30 note in `PIPELINE.md` is still only a note.
- Episode art stays a later stage. The feed already uses `assets/cover.jpg`.
- Spotify for Creators already shows the December 5 episode as published. Apple Podcasts Connect, as of 8:28 PM, still listed only December 2. Apple polls on its own and also has Refresh Feed on the show page. The listener Spotify app cannot subscribe from the feed URL. Use the Share button on the Creators page, then Follow.

## What to keep

- Two steps. The cloud run writes `queue/<date>/script.json` and does not voice. This PC runs `produce`, which stops before ElevenLabs if the script is missing or fails the checks.
- Cue names `produce` already understands: `jingle`, `sting`, `bumper`, `outro`. No `theme` cue.
- Cold open with no cue, then `jingle` on the first welcome line, so the theme plays after the cold open and before the greeting.
- Riya opening one segment. Spoken numbers for counts. Memorable lines tied to the story.
- The public feed stays a local RSS file at `https://brief.mydailybrief.us/feed.xml`. Apple and Spotify pull it after a one-time submit. There is no upload API in `brief.py`.
