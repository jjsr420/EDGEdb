import unittest
from tools.p4_pilot import controls, applicability, TRACE
from tools.trace_donor import targets
import json


class StockReferences(unittest.TestCase):
    @staticmethod
    def sample():
        if TRACE.is_file():
            return json.loads(TRACE.read_bytes())['catalogs']['stock251']
        # A synthetic field binding suffices for the two mutation tests.
        data = {'rows': [
            {**row, 'counts': {'compiledFields': 1}, 'fields': {'Fixture.reference': 1},
             'example': {'kind': 'Fixture', 'field': 'reference'}}
            for row in targets()['absent']
        ]}
        controls(data)
        return data

    @unittest.skipUnless(TRACE.is_file(), 'Requires planning/trace-donor.json')
    def test_exact_twelve_and_typed_fields(self):
        rows = controls(json.loads(TRACE.read_bytes())['catalogs']['stock251'])
        self.assertEqual({r['key']for r in rows},{x['key']for x in targets()['absent']})
        self.assertTrue(all(r['counts']['compiledFields']for r in rows))

    def test_substitution_rejected(self):
        data = self.sample()
        data['rows'][0]['key']='depot:47'
        with self.assertRaises(ValueError):
            controls(data)

    def test_shifted_binding_rejected_even_with_same_total(self):
        data = self.sample()
        data['rows'][0]['example']['field']='incorrectField'
        with self.assertRaises(ValueError):
            controls(data)

    def test_unspecified_and_inactive_sets_differ(self):
        events=[dict(key='smg') for i in range(9)]
        self.assertEqual(applicability(events,None)['result'],'unknown')
        self.assertEqual(applicability(events,{'civilian'})['result'],'false')
        self.assertEqual(applicability(events,{'smg','civilian'})['requests'],9)

