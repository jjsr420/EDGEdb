"""Pure helpers for Phase 6.3 dialogue, localization, and language coverage."""


def classify_dialogue_availability(installed_packs, pack_keys, lang, key):
    """Distinguish a missing language pack from a missing dialogue key.

    Returns one of: 'present', 'missing-language-pack', 'missing-dialogue-key'.
    """
    if lang not in installed_packs:
        return 'missing-language-pack'
    if key not in pack_keys.get(lang, ()):
        return 'missing-dialogue-key'
    return 'present'


def render_presentation_markdown(report):
    lines = [
        '# Phase 6.3 — Dialogue, Localization & Language Coverage',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`).",
        f"- Strictly offline inventory across all **{report['archiveCount']}** installed language/voice archives (`runtimeClaimsMade = false`).",
        '',
        '## Installed Language Archive Matrix',
        '',
        '| Scope | Lang | Kind | Providers | Decoded | Other (e.g. audio) | Raw Bytes |',
        '| --- | --- | --- | ---: | ---: | ---: | ---: |',
    ]
    for row in report['archives']:
        lines.append(
            f"| `{row['scope']}` | `{row['lang']}` | `{row['kind']}` | {row['providers']:,} "
            f"| {row['decoded']:,} | {row['other']:,} | {row['rawBytes']:,} |"
        )
    lines += [
        '',
        '## Summary',
        '',
        f"- Text languages installed: **{len(report['installedTextLanguages'])}** (`{report['totalTextProviders']:,}` providers across base + `ep1`).",
        f"- Voice languages installed: **{len(report['installedVoiceLanguages'])}** (`{', '.join(report['installedVoiceLanguages'])}`, `{report['totalVoiceProviders']:,}` providers across base + `ep1`).",
        f"- Text languages missing a voice pack: **{len(report['textLanguagesWithoutVoicePack'])}**.",
        "- Note: a missing voice pack (`missing-language-pack`) is kept strictly distinct from a missing dialogue key inside an installed pack (`missing-dialogue-key`).",
        '',
    ]
    return '\n'.join(lines)
