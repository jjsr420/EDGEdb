"""Regression tests for comparing immutable stock catalogs."""
import unittest

from tools.evidence_history import layout, pair


def slot(archive,sha,flag=4,pos=9):
    return dict(src='depot:123',sid=archive,pos=pos,byte=84,flag=flag,sha=sha,
                bindings='[[3,"names[2]",485,"rRef:CResource"]]')


class EvidenceHistoryTest(unittest.TestCase):
    def test_cross_archive_sha_wins_over_changed_copy_without_reuse(self):
        before=[slot(10,'a')]
        pairs,left=pair(before,[slot(10,'b'),slot(37,'a')])
        self.assertEqual(pairs,{1:('exact',before[0])})
        self.assertEqual(left,[])

    def test_both_copies_survive_only_in_prior(self):
        before=[slot(10,'a',pos=89),slot(37,'b',pos=107)]
        pairs,left=pair(before,[slot(10,'b',pos=107)])
        self.assertEqual(pairs,{0:('exact',before[1])})
        self.assertEqual(left,before[:1])

    def test_typed_match_requires_flags_and_source_and_field(self):
        before=[slot(10,'a')]
        other=slot(10,'b',pos=3)
        self.assertEqual(pair(before,[other])[0][0][0],'typed')
        for change in [dict(flag=0),dict(src='depot:321'),dict(bindings='[]'),
                       dict(bindings=other['bindings'].replace('names[2]','names[3]'))]:
            with self.subTest(change=change):
                self.assertEqual(pair(before,[other|change]),({},before))

    def test_reordered_embedded_entries_keep_multiplicity(self):
        a=[(1,'x',4),(2,'a',8),(3,'b',8),(4,'a',8)]
        b=[(1,'x',4),(2,'b',8),(3,'a',8),(4,'a',8)]
        self.assertEqual(layout(a),layout(b))
        self.assertNotEqual(layout(a),layout(b[:-1]))
        self.assertNotEqual(layout(a),layout([(2,'x',4),*b[1:]]))


if __name__=='__main__':
    unittest.main()
