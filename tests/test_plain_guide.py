"""Independent audit of the plain-English guide.

This test trusts nothing the guide says about itself. It reads the pinned
catalogue directly, reads the working tree's plain-language sources, and checks
the three published artifacts:

* planning/plain-guide.json
* docs/PLAIN_GUIDE.md
* artifacts/PlainGuide.html

The guide is written for a reader who does not know game development, so any
banned jargon word in the reader-visible text fails the audit.
"""

from collections import Counter
from contextlib import closing
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

from edgedb.plain import BANNED, GROUPS, describe_thing, plain_words
from edgedb.storage import HOME, current, open_readonly

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'planning' / 'plain-guide.json'
MARKDOWN = ROOT / 'docs' / 'PLAIN_GUIDE.md'
HTML = ROOT / 'artifacts' / 'PlainGuide.html'
KINDS = ROOT / 'planning' / 'plain-kinds.json'
MAPPED = ROOT / 'planning' / 'plain-kinds-mapped.json'
DIFF = ROOT / 'planning' / 'p9-diff.json'

# Pinned catalogue figures from owner direction / board #79.
PINNED = {
    'files': 592669,
    'things': 553511,
    'refs': 5045615,
    'imports': 4113596,
    'missing': 26185,
    'named': 553496,
}
REQUIRED_BANNED = {
    'resource', 'asset', 'edge', 'node', 'graph', 'enum', 'serialization',
    'cr2w', 'depot', 'snapshot', 'parameter',
}
GROUP_KEYS = tuple(key for key, _title, _note in GROUPS)
STYLE_BLOCK = re.compile(r'<style\b[^>]*>.*?</style\s*>', re.IGNORECASE | re.DOTALL)


def fmt(n):
    return f'{n:,}'


def catalogue(catalog):
    """Read headline counts straight from the pinned catalogue, not the guide."""
    path = current(HOME, catalog)
    with closing(open_readonly(path)) as db:
        info = json.loads(db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
        files = db.execute('SELECT count(*) FROM providers').fetchone()[0]
        things = db.execute('SELECT count(DISTINCT k) FROM providers').fetchone()[0]
        refs = db.execute('SELECT count(*) FROM edges').fetchone()[0]
    if info.get('rows') != files or info.get('distinct') != things:
        raise AssertionError(f'Catalogue {catalog} meta does not match table counts')
    return {
        'catalog': catalog,
        'build': info['build'],
        'files': files,
        'things': things,
        'refs': refs,
        'imports': info['imports'],
        'missing': info['missingImports'],
        'named': info['named'],
        'unnamed': things - info['named'],
    }


class _VisibleText(HTMLParser):
    """Collect only text a reader can see; ignore style and script bodies."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self._hidden += 1

    def handle_endtag(self, tag):
        if tag in ('style', 'script') and self._hidden:
            self._hidden -= 1

    def handle_data(self, data):
        if not self._hidden:
            self.parts.append(data)


def html_reader_text(raw):
    """Strip the style block first, then extract visible text from HTML."""
    without_style = STYLE_BLOCK.sub(' ', raw)
    parser = _VisibleText()
    parser.feed(without_style)
    parser.close()
    return ' '.join(' '.join(parser.parts).split())


def banned_hits(text):
    """Return any whole-word banned terms, case-insensitive, plural included."""
    pattern = re.compile(
        r'\b(' + '|'.join(re.escape(word) for word in sorted(BANNED, key=len, reverse=True)) + r')(?:s|es)?\b',
        re.IGNORECASE,
    )
    return sorted({match.group(0).lower() for match in pattern.finditer(text)})


def markdown_group_rows(text):
    """Parse the ten group rows from the Markdown table."""
    if '## What is in the game' not in text:
        return []
    section = text.split('## What is in the game', 1)[1].split('\n## ', 1)[0]
    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        if len(cells) != 3 or cells[0] == 'What it is' or set(cells[0]) <= set('-: '):
            continue
        if not re.fullmatch(r'[\d,]+', cells[1]):
            continue
        rows.append((cells[0], cells[1], int(cells[1].replace(',', '')), cells[2]))
    return rows


def html_group_rows(raw):
    """Parse the ten group rows from the HTML table."""
    body = re.search(r'<tbody>(.*?)</tbody>', raw, re.IGNORECASE | re.DOTALL)
    if not body:
        return []
    rows = []
    for title, count, note in re.findall(
        r'<tr>\s*<td>(.*?)</td>\s*<td>([\d,]+)</td>\s*<td>(.*?)</td>\s*</tr>',
        body.group(1), re.IGNORECASE | re.DOTALL,
    ):
        rows.append((
            html.unescape(title).strip(),
            count,
            int(count.replace(',', '')),
            html.unescape(note).strip(),
        ))
    return rows


def source_kind_rows():
    """Read the read-only kind survey and audited extension map."""
    kinds = json.loads(KINDS.read_text(encoding='utf8'))
    mapped = {}
    if MAPPED.is_file():
        mapped = json.loads(MAPPED.read_text(encoding='utf8')).get('extensions') or {}
    return kinds, mapped


def expected_largest_types(kinds, mapped):
    """Recompute the twelve most common plain kinds from the two source rows."""
    labels = Counter()
    for row in kinds['extensions']:
        if row['ext'] in mapped:
            label = mapped[row['ext']].get('plain', '')
        else:
            label = row.get('current_kind') or ''
        if label:
            labels[label] += row['count']
    return dict(labels.most_common(12))


def markdown_largest_rows(text):
    marker = '### The most common kinds of thing'
    if marker not in text:
        return []
    section = text.split(marker, 1)[1].split('\n## ', 1)[0]
    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        if len(cells) != 2 or cells[0] == 'Kind' or set(cells[0]) <= set('-: '):
            continue
        if not re.fullmatch(r'[\d,]+', cells[1]):
            continue
        rows.append((cells[0], cells[1], int(cells[1].replace(',', ''))))
    return rows


def html_largest_rows(raw):
    marker = 'The most common kinds of thing'
    if marker not in raw:
        return []
    tail = raw.split(marker, 1)[1]
    body = re.search(r'<tbody>(.*?)</tbody>', tail, re.IGNORECASE | re.DOTALL)
    if not body:
        return []
    rows = []
    for title, count in re.findall(
        r'<tr>\s*<td>(.*?)</td>\s*<td>([\d,]+)</td>\s*</tr>',
        body.group(1), re.IGNORECASE | re.DOTALL,
    ):
        rows.append((html.unescape(title).strip(), count, int(count.replace(',', ''))))
    return rows


def allowed_rendered_numbers(now, before, versions, groups, extensions, extra=()):
    """Every number the guide is allowed to show, derived from checked sources."""
    allowed = set()
    for record in (now, before):
        for key in ('files', 'things', 'refs', 'imports', 'missing', 'named', 'unnamed'):
            allowed.add(record[key])
    allowed.update(versions.values())
    allowed.update(group['count'] for group in groups)
    allowed.update(extra)
    allowed.add(extensions)
    return allowed


def rendered_numbers(text, builds):
    """Extract numbers from reader-visible text, ignoring the game name and build ids."""
    cleaned = re.sub(r'cyberpunk\s+2077', ' ', text, flags=re.IGNORECASE)
    for build in builds:
        cleaned = cleaned.replace(build, ' ')
    return [int(token.replace(',', '')) for token in re.findall(r'\b\d[\d,]*\b', cleaned)]


@unittest.skipUnless(GUIDE.is_file(), 'Requires planning/plain-guide.json')
class PlainGuideAuditTest(unittest.TestCase):
    def setUp(self):
        for path in (GUIDE, MARKDOWN, HTML):
            self.assertTrue(path.is_file(), f'Missing guide artifact: {path.relative_to(ROOT)}')
            self.assertGreater(path.stat().st_size, 0, f'Empty guide artifact: {path.relative_to(ROOT)}')
        self.guide = json.loads(GUIDE.read_text(encoding='utf8'))
        self.markdown = MARKDOWN.read_text(encoding='utf8')
        self.html_raw = HTML.read_text(encoding='utf8')
        self.html_text = html_reader_text(self.html_raw)

    def load_catalogs(self):
        if not all((HOME / name).is_file() for name in ('stock25.json', 'stock251.json')):
            self.skipTest('Requires both stock catalogs')
        self.now = catalogue('stock251')
        self.before = catalogue('stock25')

    def assert_no_banned(self, label, text):
        hits = banned_hits(text)
        if hits:
            self.fail(f'{label} leaks banned jargon to the reader: ' + ', '.join(hits))

    def assert_numbers_derived(self, label, text, allowed, builds):
        unexpected = sorted(set(rendered_numbers(text, builds)) - allowed)
        if unexpected:
            self.fail(f'{label} shows numbers not derived from the catalogue: '
                      + ', '.join(fmt(n) for n in unexpected))

    def test_three_artifacts_exist(self):
        self.assertEqual(GUIDE.relative_to(ROOT).as_posix(), 'planning/plain-guide.json')
        self.assertEqual(MARKDOWN.relative_to(ROOT).as_posix(), 'docs/PLAIN_GUIDE.md')
        self.assertEqual(HTML.relative_to(ROOT).as_posix(), 'artifacts/PlainGuide.html')
        self.assertIsInstance(self.guide, dict)

    @unittest.skipUnless(DIFF.is_file() and KINDS.is_file(), 'Requires the version diff and kind survey')
    def test_headline_numbers_equal_pinned_catalogue(self):
        self.load_catalogs()
        # Independent read of the pinned catalogue first.
        for key, pinned in PINNED.items():
            self.assertEqual(self.now[key], pinned, f'Catalogue {key} does not equal the pinned value')
        self.assertEqual(self.now['catalog'], 'stock251')
        self.assertEqual(self.now['unnamed'], 15)
        self.assertEqual(self.now['named'] + self.now['unnamed'], self.now['things'])

        # The guide JSON must carry exactly the counts read from the catalogue.
        self.assertEqual(self.guide.get('catalog'), 'stock251')
        self.assertEqual(self.guide.get('measures'), self.now)
        self.assertEqual(self.guide.get('older-build'), self.before)

        # Headline figures must also be rendered for the reader.
        for label, text in (('docs/PLAIN_GUIDE.md', self.markdown),
                            ('artifacts/PlainGuide.html', self.html_text)):
            self.assertIn(self.now['build'], text, f'{label} missing build {self.now["build"]}')
            for key in ('files', 'things', 'refs', 'imports', 'missing'):
                self.assertIn(fmt(self.now[key]), text, f'{label} missing {key} {self.now[key]}')

        # The change-between-versions figures are also numbers shown to the reader.
        self.assertTrue(DIFF.is_file(), f'Missing {DIFF.relative_to(ROOT)}')
        diff = json.loads(DIFF.read_text(encoding='utf8'))['identityDiff']
        expected_versions = {
            'added': diff['addedIn251'],
            'removed': diff['removedFrom251'],
            'changed': diff['changedDigest'],
            'same': diff['unchangedDigestAndSize'],
        }
        self.assertEqual(self.guide.get('versions'), expected_versions)
        for label, text in (('docs/PLAIN_GUIDE.md', self.markdown),
                            ('artifacts/PlainGuide.html', self.html_text)):
            for value in (self.before['things'], *expected_versions.values()):
                self.assertIn(fmt(value), text, f'{label} missing version figure {fmt(value)}')

        # Every number anywhere in the reader-visible text must come from one
        # of the checked sources: both catalogues, the diff, the groups, or the
        # counted extension total. A stale figure in prose cannot hide behind a
        # correct headline strip.
        extensions = self.guide.get('extensions')
        kinds, mapped = source_kind_rows()
        self.assertEqual(extensions, len(kinds['extensions']))
        largest = expected_largest_types(kinds, mapped)
        self.assertEqual(self.guide.get('largest-types'), largest)
        allowed = allowed_rendered_numbers(
            self.now, self.before, expected_versions, self.guide['groups'], extensions,
            largest.values(),
        )
        builds = {self.now['build'], self.before['build']}
        for label, text in (('docs/PLAIN_GUIDE.md', self.markdown),
                            ('artifacts/PlainGuide.html', self.html_text)):
            self.assert_numbers_derived(label, text, allowed, builds)

    @unittest.skipUnless(KINDS.is_file() and (HOME / 'stock251.json').is_file(), 'Requires stock251 and the kind survey')
    def test_group_counts_sum_to_named_total(self):
        self.now = catalogue('stock251')
        self.assertEqual(self.now['named'], 553496)
        self.assertEqual(self.now['named'], PINNED['named'])
        kinds, _mapped = source_kind_rows()
        self.assertEqual(kinds['totalNamed'], self.now['named'])
        self.assertEqual(sum(row['count'] for row in kinds['extensions']), self.now['named'])

        groups = self.guide.get('groups')
        self.assertIsInstance(groups, list)
        self.assertEqual(len(groups), 10, 'Guide must have exactly ten groups')
        self.assertEqual(tuple(group['key'] for group in groups), GROUP_KEYS)
        self.assertEqual(
            [(group['key'], group['title'], group['note']) for group in groups],
            list(GROUPS),
        )
        for group in groups:
            self.assertIsInstance(group['count'], int)
            self.assertGreaterEqual(group['count'], 0)

        counted = sum(group['count'] for group in groups)
        self.assertEqual(counted, self.now['named'], 'Ten group counts must sum to named total')
        self.assertEqual(counted, 553496)

        shown = [(group['title'], fmt(group['count']), group['count'], group['note'])
                 for group in groups if group['count']]
        md_rows = markdown_group_rows(self.markdown)
        html_rows = html_group_rows(self.html_raw)
        for label, rows in (('docs/PLAIN_GUIDE.md', md_rows), ('artifacts/PlainGuide.html', html_rows)):
            self.assertEqual(len(rows), 10, f'{label} must show ten group rows')
            self.assertEqual(rows, shown, f'{label} group table does not match guide JSON')
            self.assertEqual(sum(row[2] for row in rows), self.now['named'],
                             f'{label} group rows must sum to named total')

    @unittest.skipUnless(KINDS.is_file(), 'Requires the kind survey')
    def test_largest_types_match_kind_sources_and_rendered_tables(self):
        kinds, mapped = source_kind_rows()
        self.assertEqual(len(kinds['extensions']), 133)
        expected = expected_largest_types(kinds, mapped)
        self.assertEqual(len(expected), 12)
        self.assertEqual(self.guide.get('largest-types'), expected)
        shown = [(label, fmt(count), count) for label, count in expected.items()]
        for label, rows in (('docs/PLAIN_GUIDE.md', markdown_largest_rows(self.markdown)),
                            ('artifacts/PlainGuide.html', html_largest_rows(self.html_raw))):
            self.assertEqual(len(rows), 12, f'{label} must show twelve common kinds')
            self.assertEqual(rows, shown, f'{label} common-kinds table does not match the kind sources')

    def test_no_banned_words_in_reader_visible_text(self):
        self.assertTrue(REQUIRED_BANNED <= set(BANNED),
                        'edgedb.plain.BANNED is missing required words: '
                        + ', '.join(sorted(REQUIRED_BANNED - set(BANNED))))
        self.assert_no_banned('docs/PLAIN_GUIDE.md', self.markdown)
        self.assert_no_banned('artifacts/PlainGuide.html', self.html_text)
        # The generated guide also claims its own footer without jargon.
        self.assertIn('Generated', self.html_text)
        self.assertIn('do not edit', self.markdown.lower())

    def test_guide_states_game_is_never_started_and_no_play_claims(self):
        never_started = re.compile(r'\bthe game is never (?:started|run|launched)\b', re.IGNORECASE)
        no_play_claim = re.compile(
            r'\b(?:never|not|cannot|can not)\b[^.]{0,120}'
            r'\bwhat the game does when\b[^.]{0,60}\bplay(?:s|ed|ing)?\b',
            re.IGNORECASE,
        )
        story_cannot = self.guide.get('story', {}).get('cannot')
        self.assertIsInstance(story_cannot, str)
        self.assertGreater(len(story_cannot), 20)
        self.assertIn(story_cannot, self.markdown)
        self.assertIn(story_cannot, self.html_text)
        for label, text in (('planning/plain-guide.json story.cannot', story_cannot),
                            ('docs/PLAIN_GUIDE.md', self.markdown),
                            ('artifacts/PlainGuide.html', self.html_text)):
            self.assertRegex(text, never_started, f'{label} must say the game is never started')
            self.assertRegex(text, no_play_claim,
                             f'{label} must say the figures do not show what the game does when played')

    def test_runtime_claims_made_is_false(self):
        self.assertIn('runtimeClaimsMade', self.guide)
        self.assertIs(self.guide['runtimeClaimsMade'], False)

    def test_banned_word_guard_fails_on_in_memory_injection(self):
        # Prove the guard catches a single leak without touching the real file.
        injected_md = self.markdown.replace(
            'This is a catalogue of everything', 'This is a resource catalogue of everything', 1,
        )
        self.assertNotEqual(injected_md, self.markdown)
        self.assertIn('resource', banned_hits(injected_md))
        with self.assertRaises(AssertionError):
            self.assert_no_banned('in-memory markdown mutation', injected_md)

        injected_html = self.html_raw.replace(
            '<h1>The whole database, in plain words</h1>',
            '<h1>The whole database, in plain words for a snapshot</h1>',
            1,
        )
        self.assertNotEqual(injected_html, self.html_raw)
        self.assertIn('snapshot', banned_hits(html_reader_text(injected_html)))
        with self.assertRaises(AssertionError):
            self.assert_no_banned('in-memory HTML mutation', html_reader_text(injected_html))

        # A banned word inside CSS is not reader-visible and must be stripped.
        self.assertEqual(banned_hits(html_reader_text(
            '<style>.resource{color:red}</style><p>Plain words only.</p>'
        )), [])

    @unittest.skipUnless(DIFF.is_file() and KINDS.is_file(), 'Requires the version diff and kind survey')
    def test_rendered_number_guard_fails_on_in_memory_injection(self):
        self.load_catalogs()
        # A wrong prose number must fail even when the headline strip is left right.
        diff = json.loads(DIFF.read_text(encoding='utf8'))['identityDiff']
        versions = {
            'added': diff['addedIn251'],
            'removed': diff['removedFrom251'],
            'changed': diff['changedDigest'],
            'same': diff['unchangedDigestAndSize'],
        }
        kinds, mapped = source_kind_rows()
        largest = expected_largest_types(kinds, mapped)
        allowed = allowed_rendered_numbers(
            self.now, self.before, versions, self.guide['groups'], self.guide['extensions'],
            largest.values(),
        )
        builds = {self.now['build'], self.before['build']}
        injected = self.html_raw.replace('records 5,045,615 links', 'records 9,999,999 links', 1)
        self.assertNotEqual(injected, self.html_raw)
        mutated_text = html_reader_text(injected)
        self.assertIn(9999999, rendered_numbers(mutated_text, builds))
        self.assertNotIn(9999999, allowed)
        with self.assertRaises(AssertionError):
            self.assert_numbers_derived('in-memory HTML prose mutation', mutated_text, allowed, builds)


class PerThingPlainLanguage(unittest.TestCase):
    """The sentence a reader gets on one item must be jargon-free too.

    The guide explains the catalogue as a whole. A reader who lands on a single
    item sees text built from the vocabulary layer instead, so that text is
    audited here against the same word list.
    """

    @staticmethod
    def jargon_pattern():
        return re.compile(r'\b(?:' + '|'.join(re.escape(word) for word in BANNED)
                          + r')(?:s|es)?\b', re.I)

    def test_every_kind_reads_plain(self):
        from edgedb.vocabulary import _FORMATS
        self.assertGreater(len(_FORMATS), 100, 'vocabulary table looks empty')
        pattern = self.jargon_pattern()
        leaking = []
        for kind, role in _FORMATS.values():
            hits = pattern.findall(' '.join(describe_thing(kind, role, 63, 0, 1)))
            if hits:
                leaking.append((kind, sorted(set(hits))))
        self.assertEqual(leaking, [], f'{len(leaking)} kinds leak jargon: {leaking[:5]}')

    def test_count_sentences_match_their_numbers(self):
        cases = [
            (dict(mentions=5, mentioned_by=0), 'Nothing else in the game mentions it anywhere.'),
            (dict(mentions=0, mentioned_by=1), 'One other thing mentions it.'),
            (dict(mentions=0, mentioned_by=1034), '1,034 other things mention it.'),
            (dict(mentions=63, mentioned_by=0), 'It mentions 63 other things.'),
            (dict(mentions=0, mentioned_by=0), 'It does not mention anything else.'),
            (dict(mentions=1, mentioned_by=0), 'It mentions one other thing.'),
        ]
        for kwargs, expected in cases:
            with self.subTest(expected=expected):
                text = ' '.join(describe_thing('Entity template', None, **kwargs, copies=1))
                self.assertIn(expected, text)
        self.assertIn('It sits in 2 places', ' '.join(describe_thing('X', None, 0, 0, copies=2)))
        self.assertIn('It sits in one place', ' '.join(describe_thing('X', None, 0, 0, copies=1)))

    def test_article_follows_the_kind(self):
        self.assertTrue(describe_thing('Entity template', None, 0, 0, 1)[0]
                        .startswith('This is an entity template.'))
        self.assertTrue(describe_thing('3D model', None, 0, 0, 1)[0]
                        .startswith('This is a 3D model.'))

    def test_guard_can_fail_and_plain_words_removes_jargon(self):
        """Falsifiability: the guard must see raw jargon, and the swap must clear it."""
        raw = 'Describes audio resources and their identifying details.'
        pattern = self.jargon_pattern()
        self.assertTrue(pattern.search(raw), 'the guard failed to see real jargon')
        self.assertFalse(pattern.search(plain_words(raw)), 'plain_words left jargon behind')
        self.assertNotIn('resource', ' '.join(describe_thing('Sound information', raw, 0, 0, 1)))


if __name__ == '__main__':
    unittest.main()
