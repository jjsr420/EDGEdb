# The whole database, in plain words

Read from Cyberpunk 2077 build `3.0.5832351`. 592,669 files, 553,511 different things.

## What this is

This is a catalogue of everything that ships inside Cyberpunk 2077. It lists all 592,669 files inside the game's data packs and works out, for each one, which of the others it mentions. Pick anything and you can see what it points at and what points back.

## Why the numbers do not match

The game does not keep 553,511 separate things as 553,511 separate files. It packs them, and the same thing can sit in more than one pack, so 592,669 stored copies turn out to be 553,511 different things. Their lists of mentions hold 4,113,596 entries between them, and the tool records 5,045,615 links in total because it files each link from both ends and keeps pack-level and repeated mentions separately. Those figures each count something different.

## What is in the game

| What it is | How many | What that means |
| --- | ---: | --- |
| Pictures and textures | 92,249 | The painted surfaces of everything in the game. |
| 3D models and shapes | 106,140 | The shapes of people, vehicles, weapons and buildings. |
| Sound and voice | 131,069 | Music, effects and spoken lines. |
| Characters and outfits | 25,698 | How people and their clothing are put together. |
| Animation and movement | 17,214 | How things move and how those movements are chosen. |
| Level layout and world | 44,027 | Where everything sits and how the city is streamed in. |
| Gameplay rules and data | 76,966 | The numbers and rules that make the game work. |
| Effects and lighting | 42,033 | Light, shadows, sparks, smoke and glow. |
| Story, dialogue and interface | 18,088 | Quests, conversations, on-screen text and menus. |
| Technical and other | 12 | Plumbing that keeps the rest working. |

### The most common kinds of thing

| Kind | How many |
| --- | ---: |
| Sound clip for speech, music or everyday sound effects. | 122,475 |
| 3D shape of an object, building, vehicle or person. | 105,495 |
| Structured text file storing game rules, lists and settings. | 74,073 |
| Image data such as surface colour or fine detail. | 56,700 |
| Map tile placing buildings, props and scenery in the city. | 26,386 |
| Pre-calculated bounce light making rooms look naturally lit. | 23,097 |
| Blueprint assembling parts into a person, vehicle or object. | 22,240 |
| Settings that blend layers of colour and wear on surfaces. | 17,867 |
| Set of recorded movements for people, vehicles or objects. | 14,024 |
| Surface look settings such as shine, roughness and colour. | 10,660 |
| Light and reflection reading captured for a nearby spot. | 8,864 |
| Scripted conversation or cutscene with timing and cameras. | 8,612 |

_15 of the 553,511 things have no readable name anywhere in the files, so they are listed by number alone rather than given a made-up one._

To find one particular thing, use the search box and type an ordinary word such as vendor, weapon, or a number if you already have one. Nothing here needs you to know how the game stores its data.

## What we found that should not exist

26,185 of those mentions point at something that is not in the shipped game at all. Nothing arrived to supply it. The files really do name it, so the mention is real even though the thing is absent.

## What changed between the two versions

The two copies examined are close releases: 553,470 things in the older one and 553,511 in the newer. Between them 173 appeared, 132 disappeared, 24,472 stayed but with different contents, and 528,866 were untouched. The game barely grew; tens of thousands of individual things were quietly altered.

## What this cannot tell you

All of this comes from reading files on a disk. The game is never started. So this can show what the files say and never what the game does when somebody plays it. A mention of something absent is a good question, not a demonstrated fault, and a mention that resolves is not proof the thing is used.

## Words used on the other pages

- A game does not keep its contents as tidy separate files. It packs everything into a few enormous ones, so one file on disk holds thousands of separate things inside it.
- Two of the same thing can sit inside two different packs. Counting what is actually in the game therefore gives a smaller number than counting the places things are stored.
- Many things carry a list of the other things they mention, the way a page carries footnotes. Those lists are what let us follow a trail from one thing to another.
- Some lists mention something that is not in the shipped game at all. Nothing arrived to supply it. That is a real observation about the files, and a good question to ask, but it is not proof that the game malfunctions.
- Every thing has an internal number. Most also have a readable name. A few have only the number, and we say so rather than inventing one.
- Two copies of the game were read. Saying which copy an answer came from is what makes the answer checkable.
- Everything here comes from reading files that sit on a disk. The game is never started. So we can show what the files say, and never what the game does when somebody plays it.

_Plain wording covers 133 file types; labels are audited. Generated file — do not edit._
