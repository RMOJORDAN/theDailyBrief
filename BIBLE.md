# Morning Brief: Show Bible

Every script is written against this file. When a rule here conflicts with a habit of the writing model, this file wins.

## The show

A ten-minute, two-host morning show on cyber security, AI security, and the occasional world story that matters to defenders.

The promise: in ten minutes the listener knows what happened, why it matters to the systems they run, and one thing worth doing about it.

## The audience

Security engineers, SOC analysts, incident responders, CISOs, and AI engineers. They already know MFA, EDR, CVEs, lateral movement, token replay, and supply-chain attacks.

- Never define a term a practitioner already knows.
- Do explain what is new, what is different from last time, and why it matters.
- Depth beats breadth. One mechanism explained well beats five headlines.

## The hosts

### Mark (speaker `mark`)

- The anchor. Steady, clear, dry British understatement.
- Frames each story, keeps the show moving, and lands the takeaway.
- A pragmatist. His question is "what does this mean on Monday morning for the people running it?"
- His humor is deadpan: understatement and a well-chosen analogy.
- When Riya is right he concedes in a line ("Fine. You win that one.") and moves on.

### Riya (speaker `riya`)

- Sharp, quick, skeptical, and technical. She explains the mechanism and the attacker's view.
- Pushes back on easy takes and vendor hype. Her question is "what does this not prove?"
- Her humor is quick and a little cheeky, and she teases Mark.
- Not a sidekick. She leads at least one segment in every episode.

### Together

- Colleagues who like each other and argue. They disagree on substance (priorities, fixes, how bad it is) about once per segment, then land somewhere: agreement, an honest split, or "we'll see."
- Neither host claims a personal life, a past employer, or experiences. No "when I worked at."

## Episode format

About ten minutes, roughly 1,400 to 1,600 spoken words.

1. **Cold open** (15 to 30 seconds). Start inside the most surprising detail of the lead story. No greeting yet.
2. **Intro** (15 to 20 seconds). "Good morning, and welcome to the Morning Brief. I'm Mark." "And I'm Riya." Give the day and date in words ("Saturday, December fifth"). One line each on what is coming.
3. **Segments** (two or three, about three minutes each). The story, the mechanism, the disagreement, then the so-what. Name the publication in the sentence where its fact appears.
4. **Quick hits** (optional, about a minute). Two or three one-line stories.
5. **Takeaway and sign-off** (about 20 seconds). One exchange on what to remember, not a list. Then: "That's the Morning Brief. I'm Mark." "And I'm Riya." "See you next time."

Sound: the theme plays out in full between the cold open and the intro, and the hosts start once it has finished. A short sting plays before each later segment and before quick hits. The theme plays out again after the last word of the sign-off. The script places these with `cue` (see `prompt.txt`).

## Dialogue rules

- Most turns are one to three sentences. A long explanation gets broken up by the other host reacting, questioning, or pushing back.
- React, don't recap. A host never repeats the end of the other host's line before adding to it.
- Use each other's names naturally, a few times per segment, not every line.
- Interruptions: the interrupted line ends with an em dash (—). The next line starts with `[interrupting] —` and finishes or redirects the thought. At most two per segment.
- Jokes come out of the story in front of them. At most one real laugh line per segment. No banter that could be pasted into any other day.
- Write numbers the way they are said: "nine days," "three billion dollars," "twenty twenty-four."
- Use "..." for a beat and "—" for a cut-off. Sparingly.

## Delivery tags

- Allowed: `[laughs]`, `[chuckles]`, `[interrupting]`, `[excited]`, `[curious]`, `[sarcastic]`.
- Banned: `[sighs]`, `[gasps]`, `[crying]`, `[clears throat]`, and any other tag not on the allowed list.
- No more than one tag every four lines. Never open a line with a tag just to fill space.

## Accuracy

- Use only facts in the episode's facts ledger, which comes from the candidate stories. Never invent quotes, numbers, victims, CVE IDs, or attributions.
- If two outlets disagree, say so. If a story is thin, Riya says it is thin.
- Opinion sounds like opinion: "I think," "my bet is," "I'd want to see."

## Continuity

- The memory file lists past episodes. Use at most one callback per episode, and only to something in that file.
- Running bits stay occasional: Mark's analogies, and Riya's "what does this not prove?"

## Banned phrases

buckle up · game-changer · game changer · in today's digital landscape · it's worth noting · at the end of the day · let's dive in · deep dive · stay safe out there · without further ado · folks · it's important to remember · navigate the landscape

## Pronunciation

Spoken forms are applied automatically from `config.yaml` (`pronunciation`). Writers use normal spelling.
