"""Build and check Phase 6.3 dialogue/localization/language coverage report.

Reads stock251 catalog SQLite strictly read-only.
Writes planning/p6-presentation.json and docs/P6_PRESENTATION.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_kickoff import TEXT_ARCHIVE_RE, VOICE_ARCHIVE_RE  # noqa: E402
from edgedb.p6_presentation import (  # noqa: E402
    classify_dialogue_availability,
    render_presentation_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-presentation.json'
DOC = ROOT / 'docs' / 'P6_PRESENTATION.md'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']

    with closing(open_readonly(dbfile)) as db:
        sources = [(r['id'], r['name']) for r in db.execute('SELECT id, name FROM sources ORDER BY id')]
        archives = []
        text_langs = set()
        voice_langs = set()
        total_text = 0
        total_voice = 0

        for sid, name in sources:
            mt = TEXT_ARCHIVE_RE.match(name)
            mv = VOICE_ARCHIVE_RE.match(name)
            if not mt and not mv:
                continue
            m = mt or mv
            kind = 'text' if mt else 'voice'
            scope = m.group('scope')
            lang = m.group('lang')
            prov, raw_bytes = db.execute(
                'SELECT count(*), coalesce(sum(rawSize), 0) FROM providers WHERE sid=?', (sid,)
            ).fetchone()
            decoded = db.execute(
                "SELECT count(*) FROM inspections WHERE sid=? AND status='decoded'", (sid,)
            ).fetchone()[0]
            other = db.execute(
                "SELECT count(*) FROM inspections WHERE sid=? AND status='other'", (sid,)
            ).fetchone()[0]
            if kind == 'text':
                text_langs.add(lang)
                total_text += prov
            else:
                voice_langs.add(lang)
                total_voice += prov
            archives.append({
                'sid': sid,
                'name': name,
                'scope': scope,
                'lang': lang,
                'kind': kind,
                'providers': prov,
                'decoded': decoded,
                'other': other,
                'rawBytes': raw_bytes,
            })

        # Pick one real English voice provider key as a live witness for present vs missing-key vs missing-pack
        sample_row = db.execute(
            "SELECT k, sid, ordinal FROM providers WHERE sid IN (16, 42) ORDER BY sid, ordinal LIMIT 1"
        ).fetchone()
        sample_key = sample_row[0] if sample_row else None
        absent_key = 'depot:0'
        sample_voice_keys = {'en': {sample_key}} if sample_key else {'en': set()}

    archives.sort(key=lambda r: (r['scope'], r['kind'], r['lang']))
    all_text = sorted(text_langs)
    all_voice = sorted(voice_langs)
    missing_voice = sorted(text_langs - voice_langs)

    # Verify distinction on live stock251 witness
    witness = {
        'sampleKey': sample_key,
        'sampleSid': sample_row[1] if sample_row else None,
        'sampleOrdinal': sample_row[2] if sample_row else None,
        'enPresentCheck': classify_dialogue_availability(set(all_voice), sample_voice_keys, 'en', sample_key),
        'enMissingKeyCheck': classify_dialogue_availability(set(all_voice), sample_voice_keys, 'en', absent_key),
        'jaMissingPackCheck': classify_dialogue_availability(set(all_voice), sample_voice_keys, 'ja', sample_key),
    }
    need(witness['enPresentCheck'] == 'present', 'Witness failed present check')
    need(witness['enMissingKeyCheck'] == 'missing-dialogue-key', 'Witness failed missing-key check')
    need(witness['jaMissingPackCheck'] == 'missing-language-pack', 'Witness failed missing-pack check')

    return {
        'schema': 1,
        'phase': 'P6',
        'package': 'P6.3',
        'catalog': CAT,
        'snapshot': snap,
        'archiveCount': len(archives),
        'installedTextLanguages': all_text,
        'installedVoiceLanguages': all_voice,
        'textLanguagesWithoutVoicePack': missing_voice,
        'totalTextProviders': total_text,
        'totalVoiceProviders': total_voice,
        'availabilityWitness': witness,
        'archives': archives,
        'runtimeClaimsMade': False,
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P6.3 presentation/language coverage report.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live stock251 scan.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_presentation_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({
        'ok': True,
        'archives': report['archiveCount'],
        'textProviders': report['totalTextProviders'],
        'voiceProviders': report['totalVoiceProviders'],
        'missingVoiceLanguages': len(report['textLanguagesWithoutVoicePack']),
    }))


if __name__ == '__main__':
    main()
