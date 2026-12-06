# Brief for another model: fix how Morning Brief is written

Read this first. Then read `prompt-draft.txt`, `BIBLE.md`, `editor.txt`, and `prompt.txt`. Do not voice audio. Do not call ElevenLabs. Do not publish.

## What the show is

A daily ten-minute newscast. Two hosts, Mark and Riya, talk through cybersecurity and AI news. The listener has not read the article. The feed is https://brief.mydailybrief.us/feed.xml.

## What already works

The pipeline runs. A cloud agent writes `queue/<date>/script.json`. This PC runs `brief.py produce`, which checks the script, voices it, mixes the theme, and updates the RSS feed. Saturday, December 5, 2026 was produced end to end and is on Spotify.

## The gap

The scripts sound like someone reading an article the listener never saw. They say "The Record says" and "the page" before anyone has been told what The Record is or whose page it was. Long runs sound like a paper. Short runs are clearer and still assume the article is open.

Two finished scripts are in git:

- Long, Grok 4.7 extra high, 1,582 words, paper-like: branch `cursor/morning-brief-2026-12-05-e2a7`, and a copy at `queue/2026-12-05/script.json` on this commit. Worst line: "And I'm Riya. Then a server Cisco Talos could read outright, and a Microsoft case where the official updater carried the backdoor in."
- Short, Grok 4.7 low, 191 words, one story: branch `brief-cloud-test`, commit `fc2fa1f`. Clearer, and it still says "The Record says the page" with no introduction.

`POSTMORTEM.md` is the log of that night.

## What we tried

Grok 4.7 extra high took 31 minutes. Grok 4.7 low took about 6 minutes. High Fast was stopped before it finished. Claude and GPT are available and bill a separate pool that is almost used up. Grok still has room. Writing quality, not the clock, is the open problem.

`prompt.txt` is what the writer used. `prompt-draft.txt` is a proposed replacement. It is not in use. `editor.txt` and `BIBLE.md` were not updated. The bible still says a sting plays before quick hits. The prompt says a bumper.

## Your job

Create the greeting, and show how the first story should sound.

1. Write the episode open. Mark says, in words a person would actually say, that this is the Morning Brief, he is with Riya, and each morning they explain cybersecurity and AI news: what happened, why it matters, and what it means for the listener. Keep it short enough to say in one breath after the music.
2. Rewrite the opening of one real story from `queue/2026-12-05/script.json` or from the short script on `brief-cloud-test`, under these rules:
   - The listener has never seen the article.
   - On first use, say every name, organization, date, number, and outlet in full. No "they," "the page," or "that date" until the full name has been said.
   - One fact per sentence. Most lines under twenty-five words. The next line answers the last one.
   - No press-release language, no headline grammar, no notes about the script inside the dialogue.
   - No CVE numbers or unsayable identifiers in the spoken lines. Say the product and what failed.
3. Say, in a short note, which lines in `prompt-draft.txt` you would change, and why. Do not replace `prompt.txt` unless asked.

Put your result in `queue/writing-review.md`.
