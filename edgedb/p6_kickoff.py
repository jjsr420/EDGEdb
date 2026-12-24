"""Pure helpers for the Phase 6 kickoff inventory and readiness report."""
import re

TEXT_ARCHIVE_RE = re.compile(r'^(?P<scope>content|ep1)/lang_(?P<lang>[a-z]{2}(?:-[a-z]{2})?)_text\.archive$')
VOICE_ARCHIVE_RE = re.compile(r'^(?P<scope>content|ep1)/lang_(?P<lang>[a-z]{2}(?:-[a-z]{2})?)_voice\.archive$')

TARGET_ROOTS = (
    'questQuestResource',
    'questQuestPhaseResource',
    'scnSceneResource',
    'JsonResource',
    'inkWidgetLibraryResource',
    'inkTextureAtlas',
    'inkStyleResource',
    'gameJournalResource',
)

WORK_PACKAGES = [
    {
        'id': 'P6.1',
        'title': 'Reconstruct control flow',
        'status': 'ready',
        'primaryInputs': ['questQuestResource', 'questQuestPhaseResource'],
        'goal': 'Index quest phases, nodes, input/output sockets, subgraphs, facts, conditions, timers, interrupts, and cleanup branches; retain multiple entry paths to the same node.',
    },
    {
        'id': 'P6.2',
        'title': 'Connect scenes',
        'status': 'ready',
        'primaryInputs': ['scnSceneResource', 'planning/p5-recovery.json', 'planning/p5-motion-index.json'],
        'goal': 'Preserve caller sockets, actors, roles, choice points, scene events, tracks, cameras, and return routes; join P5 evidence where available and expose missing actor/animation resolution.',
    },
    {
        'id': 'P6.3',
        'title': 'Link presentation assets',
        'status': 'ready',
        'primaryInputs': ['JsonResource', 'lang_*_text.archive', 'lang_*_voice.archive'],
        'goal': 'Follow dialogue IDs, subtitles, localization keys, voice/language variants, audio events, banks, lipsync data, and sequences; report coverage by installed language.',
    },
    {
        'id': 'P6.4',
        'title': 'Extend to interface assets',
        'status': 'ready',
        'primaryInputs': ['inkWidgetLibraryResource', 'inkTextureAtlas', 'inkStyleResource', 'gameJournalResource'],
        'goal': 'Map widgets, controllers, styles, icons, atlases, journal entries, and cinematic resources; trace displayed text or icons back to selecting records.',
    },
    {
        'id': 'P6.5',
        'title': 'Evaluate branches',
        'status': 'ready',
        'primaryInputs': ['P6.1 index', 'P6.2 index'],
        'goal': 'Compare two sets of facts at the same entry socket; trace repeatable and interrupted routes with bounded traversal; preserve ordered state transitions and report unsupported side effects.',
    },
]

EXIT_CRITERIA = [
    'Two caller sockets to the same scene remain distinct.',
    'A supplied fact excludes one route.',
    'Removing that fact restores uncertainty.',
    'A missing language pack is distinguished from a missing dialogue key.',
    'Static analysis makes no assertion of successful playback.',
]


def classify_lang_archives(sources):
    """Classify installed language text and voice archives into sorted inventories."""
    text_langs = {'content': [], 'ep1': []}
    voice_langs = {'content': [], 'ep1': []}
    other = []
    for sid, name in sources:
        mt = TEXT_ARCHIVE_RE.match(name)
        if mt:
            text_langs[mt.group('scope')].append({'sid': sid, 'lang': mt.group('lang'), 'name': name})
            continue
        mv = VOICE_ARCHIVE_RE.match(name)
        if mv:
            voice_langs[mv.group('scope')].append({'sid': sid, 'lang': mv.group('lang'), 'name': name})
            continue
        if 'lang_' in name.lower() or 'voice' in name.lower():
            other.append({'sid': sid, 'name': name})
    for scope in ('content', 'ep1'):
        text_langs[scope].sort(key=lambda r: r['lang'])
        voice_langs[scope].sort(key=lambda r: r['lang'])
    all_text = sorted({r['lang'] for scope in ('content', 'ep1') for r in text_langs[scope]})
    all_voice = sorted({r['lang'] for scope in ('content', 'ep1') for r in voice_langs[scope]})
    missing_voice = sorted(set(all_text) - set(all_voice))
    return {
        'installedTextLanguages': all_text,
        'installedVoiceLanguages': all_voice,
        'textLanguagesWithoutVoicePack': missing_voice,
        'textArchiveCount': len(text_langs['content']) + len(text_langs['ep1']),
        'voiceArchiveCount': len(voice_langs['content']) + len(voice_langs['ep1']),
        'textArchives': text_langs,
        'voiceArchives': voice_langs,
        'otherArchives': other,
    }


def render_kickoff_markdown(report):
    counts = report['decodedResourceCounts']
    lang = report['languageCoverage']
    lines = [
        '# Phase 6 Kickoff — Quests, Scenes, Dialogue & Presentation',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, structure generation `{report['generation'][:12]}...`).",
        "- Mode: **built offline** from decoded stock data; no live run, no save access, no mods, no playback claims.",
        "- Dependency status: **P4 complete**, **P5 complete** within its offline scope.",
        '',
        '## Measured Decoded Input Inventory (`stock251`)',
        '',
        '| CR2W Root Class | Decoded Entries (`sid`, `ordinal`) |',
        '| --- | ---: |',
    ]
    for root in TARGET_ROOTS:
        lines.append(f"| `{root}` | {counts[root]:,} |")
    lines += [
        '',
        '## Installed Language & Voice Pack Baseline',
        '',
        f"- Installed text languages (**{len(lang['installedTextLanguages'])}**, **{lang['textArchiveCount']}** archives across `content` + `ep1`): `{', '.join(lang['installedTextLanguages'])}`.",
        f"- Installed voice languages (**{len(lang['installedVoiceLanguages'])}**, **{lang['voiceArchiveCount']}** archives across `content` + `ep1`): `{', '.join(lang['installedVoiceLanguages'])}`.",
        f"- Text languages **without** an installed voice pack (**{len(lang['textLanguagesWithoutVoicePack'])}**): `{', '.join(lang['textLanguagesWithoutVoicePack'])}` (must be distinguished from missing dialogue keys in P6.3).",
        '',
        '## Work Packages',
        '',
        '| ID | Title | Status | Primary Inputs |',
        '| --- | --- | --- | --- |',
    ]
    for wp in report['workPackages']:
        lines.append(f"| `{wp['id']}` | {wp['title']} | `{wp['status']}` | {', '.join('`' + x + '`' for x in wp['primaryInputs'])} |")
    lines += [
        '',
        '## Recommended Build Order',
        '',
        '1. **P6.1 first** — Quest control-flow index (`questQuestResource` + `questQuestPhaseResource`): nodes, input/output sockets, subgraphs, facts, timers, interrupts, multiple entry paths.',
        '2. **P6.2 second** — Scene graph & caller-socket connector (`scnSceneResource`), joining verified P5 evidence where available.',
        '3. **P6.3 third** — Dialogue, subtitle, localization, and installed-language voice/lipsync coverage (`JsonResource` + 40 lang/voice archives).',
        '4. **P6.4 fourth** — UI/journal/atlas/style traceability (`inkWidgetLibraryResource`, `inkTextureAtlas`, `inkStyleResource`, `gameJournalResource`).',
        '5. **P6.5 last** — Bounded fact-comparison branch evaluator over P6.1 + P6.2 (testing all 5 exit criteria including T10).',
        '',
        '## Exit Criteria (`ROADMAP.md`)',
        '',
    ]
    for crit in report['exitCriteria']:
        lines.append(f'- {crit}')
    lines.append('')
    return '\n'.join(lines)
