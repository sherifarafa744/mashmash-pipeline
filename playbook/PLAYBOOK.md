# The Basbusa playbook

Every build reads this before it writes a prompt, and every published episode writes back what happened. It exists because the same family of mistakes kept reaching the gate: a repeated story, a caption that collided, a second orange cat, a photoreal man in a cartoon alley, a cliffhanger in a format that has none.

Machine-readable copy: `playbook/recipes.json`. The build reads that file (`pipeline/playbook.py`); this page is the same thing in prose, plus the scores.

## The format we are making now

Silent standalone, one per slot (Sherif, 2026-12-03/04). The arc format is retired.

- 15-22 seconds, 5-6 scenes, no voiceover.
- One visual surprise, unmistakable in the first frame and named in the title.
- 5-6 story captions, one plain sentence per beat: Arabic at most 10 words, English under it at most 8. The captions tell the story (Sherif 2026-12-04); no voiceover. Revisit a short ending voice line after a week if the stranger test still fails.
- The story resolves inside the episode: no part number, no "الجزء", no "انتظروا".
- The Egyptian place is part of the surprise, not a backdrop, and it is named in the title.
- The last beat leaves a choice with a cost, then one comment question sits on its own dark plate.
- One orange cat, her blue scarf, one art style. Never for children ("للأطفال" is banned).

## Prompt recipes, per beat

**The first frame is the episode.** Whatever is impossible has to be large, central and obvious in frame one, with Basbusa in the same shot reacting to it. No calm establishing shot, no build-up. Describe it as a picture with its size and place, not as a mood: "a whole bakery oven turned into a red fire truck, as tall as the house, parked inside a narrow Mansoura alley".

Two lessons from the lantern clip (Flow, 2026-12-04):
- Say **free-floating in the sky, nothing holding them**. "Hanging lanterns" came back strung from above.
- Say **tilts and spills light**. "Burst" came back as a fireball; keep burst only for a real impact beat.

**The motion beat** carries one action per shot, named (reach, lift, tilt, run, pull), with the camera move stated. Two actions in one prompt gives two half-actions.

**The reaction beat** is Basbusa's face and nothing else: name the expression (eyes wide, ears back, jaw open) and make her the largest character in the frame.

**The ending** names the cost of the choice, and the comment question is short enough to answer in three words. No tease for tomorrow.

## The story rule (Sherif 2026-12-04)
Gripping AND understandable, not visual surprises. Every episode has a WANT, an OBSTACLE, a TURN and an ENDING a stranger follows with no explanation, in 15-22s, with the hook in the first frame. The script step writes the one-sentence story first (want, obstacle, turn, ending). After the images, `pipeline/storycheck.py` shows a vision model the frames in order and asks what story it sees. A fail triggers ONE rework (rewrite the scenes, redraw); a second fail parks the slot through the checklist. Why: the bakery-flood episode was a striking image with no stated want or problem, and Sherif could not follow it.

## Thumbnails

- Shorts: no text at all (Sherif, 2026-12-04). The thumbnail is a frame from the clip: `pipeline/gen_thumbnail.py` takes scene 1, the surprise frame, unless the episode names a `beat_scene`, and lifts saturation slightly.
- Pick for: the cat big (50-70% of the frame), one clear emotion on her face (scared, sad or shocked beats smiling), the threat or glowing object visible, warm saturated colour on a dark glowing background.
- Long compilations are the exception: one or two words, yellow then white, thick black outline, never over the face, never touching an edge.
- Source: the competitor sweep of 2026-12-04, where the biggest cat-story Shorts are mostly textless.

## Flow clips

- A clip scoring 7/10 or above ships. The caption is rewritten to match what is on screen.
- Regenerate only if the clip is unusable: no action, wrong character, empty shot. Never for a missed detail.
- **The speaking mouth comes from Flow, never from a pass afterwards** (Sherif 2027-01-01, iMessage:
  "مفيش ليب سينك يدوي تاني في أي فيديو. حركة الكلام تطلع من فلو نفسها"). A manual lip-sync pass looked
  wrong and is retired: do not add one to any video, Flow episodes included. Every prompt that shows a
  face speaking must ask for the mouth to move in the generation ("her mouth open, lips moving as she
  speaks", said plainly and once). If a close-up speaking clip comes back with a still mouth, re-request
  that clip with a clearer prompt; never fix the mouth after the fact. Wide shots, detail inserts and
  reaction beats where nobody is speaking are unaffected.
- Capacity: about two generations per account, then the "unusual activity" flag and roughly seven hours of cooldown. Plan one to two clips per account per day. A refused account cools; the next one is used.
- Browser: human-like cursor paths, hover before click, no fast pacing.

## Cast and style lock

- Exactly one orange cat. Any other cat is pale cream, grey or black, and never wears the scarf.
- One art style across the whole episode: 2D cartoon, clean shapes, painted backgrounds.
- Antagonists are animals or objects in that same style. No photoreal characters, no 3D renders, no humans: on 2026-12-04 the arc4 part 4 build drew its ticket guardian as a photoreal man in a coat inside a cartoon alley, and it was stopped at the gate.
- No text or lettering inside the image.

## What scored what, and why

| When | What | Result | Why |
| --- | --- | --- | --- |
| 2026-11-25 | First three direct-public uploads | 1232, 1347, 792 views | Action in the first second, ~30s, no vote question |
| 2026-11-28 | Arc part 7 | 32 views | Title shape reset, 30s, but the feed stopped carrying the channel |
| 2026-12-03 | Recent uploads | under 50 views, one direct-public video at 2 | Feed attribution gone; upload mode is not the cause |
| 2026-12-04 | Flow lantern clip 1 (probe) | 7.5/10 | Superb first frame, kitten and scarf on model; lanterns strung from above, and the touched lantern burst instead of spilling light |
| 2026-12-04 | Silent test build, bakery flood, 17.8s | Approved by Sherif | Surprise in the first frame, captions clear of the plate; one grey cat wore the scarf in scene 5, now caught by the character check |
| 2026-12-04 | Arc4 part 4, mirror guardian | Stopped at the gate | Repeated part 3's story type, scene 5 put 8 caption lines (752px) on screen and cut the English off, a photoreal human guardian, an 8-word opener, a question followed by "انتظروا الجزء الخامس", 35.2s |

Views are the public counter. Each row is appended to `playbook/scores.jsonl` when the episode publishes, and view counts are added when they land.

## The pre-publish checklist

`pipeline/checklist.py` runs before upload, after the similarity and character checks, and a failure parks the slot for a decision exactly like a gate stop:

- standalone: no part number, no cliffhanger, a comment question present
- every scene has its Arabic caption and its English line
- captions within the word caps
- title under 70 characters, with an Egyptian place in it
- duration inside the format's window
- "للأطفال" nowhere

## Updating it

After each episode: `python pipeline/playbook.py record` appends what published. When a clip scores high or low, the reason goes into `recipes.json` under the beat it belongs to and into the table above. A lesson is only written down with the episode or clip that taught it, so the next build is following evidence and not a hunch.
