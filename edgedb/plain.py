"""Plain-language wording for the whole catalogue.

Everything here is written for a reader who is not technical and does not know
game development. Two rules govern the wording:

* no engine words — no resource, asset, edge, node, graph, enum, depot, snapshot
* nothing about behaviour — this layer describes files on disk, never play

Numbers are never written by hand here. Callers pass measured counts in and
receive sentences back.
"""

from __future__ import annotations

import re

# Ten groups wide enough to cover every file in the game, named so that a
# reader who has never opened a game file knows what they are looking at.
GROUPS = (
    ("pictures", "Pictures and textures", "The painted surfaces of everything in the game."),
    ("models", "3D models and shapes", "The shapes of people, vehicles, weapons and buildings."),
    ("sound", "Sound and voice", "Music, effects and spoken lines."),
    ("characters", "Characters and outfits", "How people and their clothing are put together."),
    ("animation", "Animation and movement", "How things move and how those movements are chosen."),
    ("world", "Level layout and world", "Where everything sits and how the city is streamed in."),
    ("gameplay", "Gameplay rules and data", "The numbers and rules that make the game work."),
    ("effects", "Effects and lighting", "Light, shadows, sparks, smoke and glow."),
    ("story", "Story, dialogue and interface", "Quests, conversations, on-screen text and menus."),
    ("technical", "Technical and other", "Plumbing that keeps the rest working."),
)

GROUP_TITLES = {key: title for key, title, _ in GROUPS}
GROUP_NOTES = {key: note for key, _, note in GROUPS}

# Plain meanings for the ideas a reader meets on every page. Each entry is a
# short sentence, not a definition chain.
CONCEPTS = {
    "files": "A game does not keep its contents as tidy separate files. It packs "
             "everything into a few enormous ones, so one file on disk holds "
             "thousands of separate things inside it.",
    "things": "Two of the same thing can sit inside two different packs. Counting "
              "what is actually in the game therefore gives a smaller number than "
              "counting the places things are stored.",
    "refers": "Many things carry a list of the other things they mention, the way a "
              "page carries footnotes. Those lists are what let us follow a trail "
              "from one thing to another.",
    "missing": "Some lists mention something that is not in the shipped game at all. "
               "Nothing arrived to supply it. That is a real observation about the "
               "files, and a good question to ask, but it is not proof that the game "
               "malfunctions.",
    "name": "Every thing has an internal number. Most also have a readable name. A "
            "few have only the number, and we say so rather than inventing one.",
    "version": "Two copies of the game were read. Saying which copy an answer came "
               "from is what makes the answer checkable.",
    "cannot": "Everything here comes from reading files that sit on a disk. The game "
              "is never started. So we can show what the files say, and never what "
              "the game does when somebody plays it.",
}

# Words that must never reach a reader of this layer. The audit test uses this
# list, so it lives here beside the wording rather than in the test.
BANNED = (
    "resource", "asset", "edge", "node", "graph", "enum", "serialization",
    "cr2w", "depot", "snapshot", "parameter", "namespace", "schema",
)


def count(n: int) -> str:
    """A number a reader can take in at a glance, kept exact."""
    return f"{n:,}"


def article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


_PLAIN_SWAPS = (
    (re.compile(r"\bresources\b", re.I), "things"),
    (re.compile(r"\bresource\b", re.I), "thing"),
    (re.compile(r"\bgraphs\b", re.I), "maps"),
    (re.compile(r"\bgraph\b", re.I), "map"),
)


def plain_words(text: str) -> str:
    """Swap engine words in reused vocabulary text for ordinary ones."""
    for pattern, replacement in _PLAIN_SWAPS:
        text = pattern.sub(replacement, text)
    return text


def describe_thing(kind: str | None, role: str | None, mentions: int,
                   mentioned_by: int, copies: int) -> list[str]:
    """Plain sentences about one thing, for someone who is not technical.

    Four short statements: what it is, where it is kept, who mentions it, and
    what it mentions. Deliberately says "thing" rather than any engine word.
    """
    name = plain_words(kind or "thing")
    name = name[:1].lower() + name[1:]
    lines = [f"This is {article(name)} {name}."]
    if role:
        lines.append(plain_words(role).rstrip(".") + ".")
    if copies == 1:
        lines.append("It sits in one place in the game's data packs.")
    elif copies > 1:
        lines.append(f"It sits in {count(copies)} places in the game's data packs.")
    if mentioned_by == 0:
        lines.append("Nothing else in the game mentions it anywhere.")
    elif mentioned_by == 1:
        lines.append("One other thing mentions it.")
    else:
        lines.append(f"{count(mentioned_by)} other things mention it.")
    if mentions == 0:
        lines.append("It does not mention anything else.")
    elif mentions == 1:
        lines.append("It mentions one other thing.")
    else:
        lines.append(f"It mentions {count(mentions)} other things.")
    return lines


def roughly(n: int) -> str:
    """A spoken-form size for prose, where the exact figure would be noise."""
    if n >= 1_000_000:
        return f"about {n / 1_000_000:.1f} million"
    if n >= 1_000:
        return f"about {round(n / 1_000):,} thousand"
    return str(n)


def plural(n: int, one: str, many: str | None = None) -> str:
    return one if n == 1 else (many or one + "s")


# Ordered keyword rules that sort an existing plain label such as "Audio clip"
# or "World sector" into one of the ten groups. First match wins. This is the
# fallback when no audited extension map has been supplied, so that the guide is
# never degenerate; the map always takes precedence when present.
_RULES = (
    ("pictures", ("texture", "image", "icon", "atlas", "gradient", "cubemap",
                  "surrounding view", "material", "surface")),
    ("models", ("model", "mesh", "shape", "hit zone", "geometry")),
    ("sound", ("audio", "sound", "acoustics", "bank", "music", "voice", "speech")),
    ("characters", ("character", "appearance", "clothing", "garment", "hair",
                    "facial", "face", "body", "outfit", "preset")),
    ("animation", ("anim", "motion", "skeleton", "rig", "pose")),
    ("world", ("sector", "world", "level", "navigation", "traffic", "place",
               "terrain", "foliage", "area", "stream", "weather", "wind")),
    ("story", ("scene", "dialog", "subtitle", "interface", "menu", "journal",
               "quest", "story", "widget", "font", "credit", "text")),
    ("effects", ("effect", "light", "particle", "glow", "shadow", "probe")),
    ("gameplay", ("data", "gameplay", "loot", "item", "perk", "stat", "record",
                  "condition", "behavio", "ai ", "rule", "table", "input")),
)


def fallback_group(label: str | None) -> str:
    """Sort an existing plain label into a group by keyword. Unknown stays technical."""
    if not label:
        return "technical"
    text = label.lower()
    for key, words in _RULES:
        if any(word in text for word in words):
            return key
    return "technical"


def group_for(ext: str, mapped: dict | None = None,
              current_kind: str | None = None) -> tuple[str, str, str]:
    """Return (group key, plain label, plain description) for a file extension.

    `mapped` is the audited extension map when available and always wins. Without
    it the existing plain label is bucketed by keyword, so the guide stays useful
    rather than collapsing into a single group. Never invents a label: an
    extension with no known label lands in 'technical' and says so.
    """
    if mapped and ext in mapped:
        row = mapped[ext]
        return row.get("group", "technical"), row.get("plain", ""), row.get("group_note", "")
    return fallback_group(current_kind), (current_kind or ""), ""
