import io
import json
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile
import unittest

from edgedb.types_index import describe_type, type_summary
from tools.types.build import write_db


def fixture():
    def definition(name, parent=None, properties=(), values=()):
        return dict(name=name, managedName=name, kind='enum' if values else 'class',
                    parent=parent, flags=bool(values), underlyingType='UInt64' if values else None,
                    properties=properties, values=values)

    def field(name, expression, ignored=False):
        return dict(name=name, type=expression, ordinal=3, before=None, after=None, ignored=ignored)

    return [dict(assembly='fixture', version='1'),
            definition('Child', 'Parent', [field('item', 'array:handle:Parent'), field('helper', 'Child', True)]),
            definition('Parent', 'Root', [field('item', 'static:2,[3]Mask')]),
            definition('Root'),
            definition('Mask', values=[dict(name='A', value='1'), dict(name='Alias', value='1'),
                                       dict(name='High', value='9223372036854775808')])]


class DeclarationTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.path = self.home / 'types' / 'types.sqlite'

    def publish(self, records):
        self.path.parent.mkdir()
        with closing(sqlite3.connect(self.path)) as db:
            write_db(db, io.StringIO('\n'.join(map(json.dumps, records))))

    def test_owner_preserves_repeated_fields_and_ignored_helpers_are_separate(self):
        self.publish(fixture())
        result = describe_type('array:handle:Child', self.home)
        self.assertEqual(result['inheritance'], ['Parent', 'Root'])
        self.assertEqual(result['wrappers'], [dict(name='array'), dict(name='handle')])
        self.assertEqual([(p['owner'], p['name'], p['target']) for p in result['properties']],
                         [('Parent', 'item', 'Mask'), ('Child', 'item', 'Parent')])
        self.assertEqual(type_summary(self.home)['ignoredProperties'], 1)
        self.assertFalse(describe_type('child', self.home)['known'])
        self.assertFalse(describe_type('custom:Child', self.home)['known'])

    def test_enum_aliases_and_dimensions_are_lossless(self):
        self.publish(fixture())
        result = describe_type('static:2,[3]Mask', self.home)
        self.assertEqual(result['wrappers'], [dict(name='static', count=2), dict(name='fixed', count=3)])
        self.assertTrue(result['flags'])
        self.assertEqual(result['values'], fixture()[-1]['values'])

    def test_missing_or_corrupt_indexes_remain_explicit_and_read_only(self):
        self.assertFalse(describe_type('Root', self.home)['available'])
        self.assertFalse(self.path.exists())
        self.path.parent.mkdir()
        self.path.write_bytes(b'invalid')
        self.assertFalse(type_summary(self.home)['available'])
        self.assertFalse(describe_type('Root', self.home)['available'])
        self.assertEqual(self.path.read_bytes(), b'invalid')

    def test_bad_target_fails_foreign_key_check(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.publish(fixture()[:-1])

    def test_parent_cycle_rejected(self):
        records = fixture()
        records[3]['parent'] = 'Child'
        with self.assertRaisesRegex(ValueError, 'ancestry'):
            self.publish(records)
