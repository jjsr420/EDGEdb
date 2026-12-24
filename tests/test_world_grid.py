import unittest

from tools.check_world import audit_grid


class GridTests(unittest.TestCase):
    def setUp(self):
        self.counts = dict(placements=1, cover=0, shooting=0, other=0)
        self.example = ['depot:9', 2, 3, 0, -0.25, 128, 6]
        self.rows = [[-1, 1, 1, 0, 0, 0, self.example, None, None, None]]
        self.build = dict(catalog='test', generation='g', snapshot='s', counts=self.counts,
                          unplaced={}, worlds={'city/content':self.rows})
        self.grid = dict(cellSize=128, layers=list(self.counts), builds=[self.build])

    def audit(self):
        return audit_grid('test','s','g',self.grid,self.counts)

    def test_negative_coordinate_and_boundary(self):
        self.assertEqual(self.audit()['bySpaceAndArchive']['city/content']['placements'],1)
        self.example[4] = 0
        with self.assertRaises(ValueError):
            self.audit()

    def test_reject_duplicate_and_wrong_count(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.audit()
        self.rows.pop()
        self.rows[0][2] += 1
        with self.assertRaises(ValueError):
            self.audit()

    def test_reject_stale_and_missing_example(self):
        self.build['snapshot'] = 'old'
        with self.assertRaises(ValueError):
            self.audit()
        self.build['snapshot'] = 's'
        self.rows[0][6] = None
        with self.assertRaises(ValueError):
            self.audit()
