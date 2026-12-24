"""P1 reproducibility proof helpers."""
import unittest

from tools.calibrate import validate_reproducibility
from tools.p1_reproducibility import digest, parse_roots


class ReproducibilityTests(unittest.TestCase):
    def test_root_parser_requires_both_catalogs_once(self):
        self.assertEqual(parse_roots(['stock25=A', 'stock251=B']),
                         {'stock25': 'A', 'stock251': 'B'})
        for items in ([], ['stock25=A'], ['stock25=A', 'stock25=B'],
                      ['stock25=A', 'unknown=B'], ['bad']):
            with self.subTest(items=items), self.assertRaises(ValueError):
                parse_roots(items)

    def test_digest_is_key_order_independent(self):
        left = {'b': {'total': 2, 'idx': 'x'}, 'a': {'total': 1, 'idx': 'y'}}
        right = {'a': {'idx': 'y', 'total': 1}, 'b': {'idx': 'x', 'total': 2}}
        self.assertEqual(digest(left), digest(right))
        self.assertNotEqual(digest(left), digest({'a': left['a'], 'b': {'idx': 'x', 'total': 3}}))

    def test_calibration_rejects_tampered_proof_manifest(self):
        archive = dict(header='a' * 64, idx='b' * 64, size=1, total=1,
                       distinctIds=1, dependencies=0)
        def proof():
            return {'schema': 'edgedb.p1-reproducibility.1', 'builds': {
                catalog: dict(agree=True, publishedSourcesAgree=True, snapshot=catalog,
                              scanA_sha256='c' * 64, scanB_sha256='c' * 64,
                              archiveCount=57, archives={f'a{i}': archive for i in range(57)})
                for catalog in ('stock25', 'stock251')}}
        builds = [{'snapshot': 'stock25'}, {'snapshot': 'stock251'}]
        validate_reproducibility(proof(), builds)
        bad = proof()
        bad['builds']['stock25']['archiveCount'] = 56
        with self.assertRaises(ValueError):
            validate_reproducibility(bad, builds)
        bad = proof()
        bad['builds']['stock251']['archives']['a0'] = dict(archive, header='short')
        with self.assertRaises(ValueError):
            validate_reproducibility(bad, builds)


if __name__ == '__main__':
    unittest.main()
