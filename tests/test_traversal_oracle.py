"""Compare paged path searches against exhaustive, in-memory simple paths."""
from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb.demo import demo
from edgedb.query import Reader
from edgedb.storage import current


def enumerate_paths(links, start, end, reverse, applicable):
    """Walk each distinct prefix once. Parallel edges have distinct locations."""
    adjacency = defaultdict(list)
    for i, (src, dst, state) in enumerate(links):
        if applicable and state == 'false':
            continue
        entry, other = (dst, src) if reverse else (src, dst)
        edge = (f'link-{i}', src, dst, f'fields[{i}]', state)
        adjacency[entry].append((other, edge))
    routes = []
    cycles = 0

    def visit(node, seen, path):
        nonlocal cycles
        for other, edge in adjacency[node]:
            if other in seen:
                cycles += 1
            elif other == end:
                steps = path + (edge,)
                states = {item[-1] for item in steps}
                condition = next(s for s in ('false', 'unknown', 'true') if s in states)
                routes.append((steps, condition))
            else:
                visit(other, seen | {other}, path + (edge,))

    visit(start, {start}, ())
    return routes, cycles


class TraversalOracleTests(unittest.TestCase):
    # The goal has no provider. Both adjacent and nonadjacent occurrences repeat.
    small = [
        ('s:a', 's:b', 'true'), ('s:b', 's:a', 'true'),
        ('s:b', 's:c', 'unknown'), ('s:b', 's:z', 'true'),
        ('s:b', 's:z', 'true'), ('s:c', 's:b', 'true'),
        ('s:c', 's:z', 'false'), ('s:a', 's:z', 'unknown'),
        ('s:a', 's:b', 'true'), ('s:b', 's:b', 'true'),
        ('s:a', 's:c', 'false'), ('s:c', 's:z', 'true'),
    ]

    def publish(self, links):
        home = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        guards = {'true': None, 'false': {'eq': ['mode', 'off']}, 'unknown': {'eq': ['extra', True]}}
        fixture = dict(
            labels={}, profiles={}, examples=[], scenarios={'test': {'mode': 'on'}},
            sources=[dict(name='fixture.archive', rows=[[k, k] for k in sorted({r[0] for r in links})])],
            links=[[src, dst, 'uses', f'fields[{i}]', guards[state]]
                   for i, (src, dst, state) in enumerate(links)])
        source = home / 'graph.json'
        source.write_text(json.dumps(fixture), encoding='utf8')
        with patch('edgedb.demo.FIXTURE', source):
            demo(home)
        return current(home, 'demo')

    def check_pages(self, db, links, direction, applicable, sizes, depth=5):
        reverse = direction == 'usedBy'
        start, end = ('s:z', 's:a') if reverse else ('s:a', 's:z')
        expected, cycle_count = enumerate_paths(links, start, end, reverse, applicable)
        actual, stops = [], set()
        cursor = None
        examined = cycles = 0
        for page_index in range(500):
            budget, limit = sizes[page_index % len(sizes)]
            # Reopen the reader to rule out dependence on a previous request.
            with Reader(db) as reader:
                result = reader.paths(start, end, direction=direction, applicable=applicable,
                                      continuation=cursor, budget=budget, limit=limit, depth=depth)
            self.assertEqual((result['start'], result['end'], result['direction']), (start, end, direction))
            self.assertLessEqual(len(result['paths']), limit)
            self.assertLessEqual(result['examined'], budget)
            for path in result['paths']:
                signature = tuple((e['id'], e['source'], e['target'], e['location'], e['condition'])
                                  for e in path['edges'])
                self.assertLessEqual(len(signature), depth)
                actual.append((signature, path['condition']))
            examined += result['examined']
            cycles += result['cycles']
            self.assertEqual((result['totalExamined'], result['totalCycles'], result['totalPaths']),
                             (examined, cycles, len(actual)))
            stops.update(result['limits'])
            cursor = result['nextCursor']
            if cursor is None:
                self.assertFalse(result['truncated'])
                break
            self.assertTrue(result['truncated'])
            self.assertIsInstance(cursor, str)
            self.assertTrue(cursor)
            if 'depth' in result['limits']:
                self.assertGreater(result['pending']['branches'], 0)
                depth += 1
                self.assertLessEqual(depth, 12)
        else:
            self.fail('Search did not finish within 500 pages')

        self.assertCountEqual(actual, expected)
        self.assertEqual([len(p) for p, _ in actual], sorted(len(p) for p, _ in expected))
        self.assertEqual(cycles, cycle_count)
        return stops

    def test_all_occurrences_with_cycles_and_guarded_edges(self):
        db = self.publish(self.small)
        for direction in ('uses', 'usedBy'):
            for applicable in (False, True):
                for budget in (1, 2, 3, 5, 8, 21):
                    with self.subTest(direction=direction, applicable=applicable, budget=budget):
                        self.check_pages(db, self.small, direction, applicable, [(budget, 2)])

    def test_increasing_depth_and_changing_page_size(self):
        db = self.publish(self.small)
        for direction in ('uses', 'usedBy'):
            stops = self.check_pages(db, self.small, direction, False, [(1, 2), (1000, 1)], depth=1)
            self.assertTrue({'depth', 'results', 'budget'} <= stops)

    def test_wide_endpoints_and_nested_branches(self):
        # Neither endpoint fits the old 200-neighbor window. Both have a late
        # direct match, and reaching the other matches requires resuming at B.
        links = [('s:a', 's:b', 'true'), ('s:b', 's:z', 'true')]
        for i in range(205):
            links.extend([('s:a', f's:out{i}', 'true'), (f's:in{i}', 's:z', 'true'),
                          ('s:b', f's:leaf{i}', 'true'), (f's:head{i}', 's:b', 'true')])
        links.extend([('s:a', 's:z', 'true'), ('s:a', 's:b', 'true'), ('s:b', 's:z', 'true')])
        db = self.publish(links)
        for direction in ('uses', 'usedBy'):
            with self.subTest(direction=direction):
                stops = self.check_pages(db, links, direction, False, [(199, 1), (3, 2), (200, 1)])
                self.assertIn('budget', stops)
