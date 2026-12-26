"""Tests for Phase 8.3 observation boundary, manifest validation, and result classifier."""
import json
from pathlib import Path
import tempfile
import unittest

from edgedb.p8_observe import (
    classify_squad_fence_result,
    read_flat_float_at,
    scan_unrecorded_plugins,
    validate_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
PREFLIGHT = ROOT / 'planning' / 'p8-preflight.json'


class P8ObserveTest(unittest.TestCase):
    def test_validate_manifest_requires_restore_path(self):
        good = {
            'name': 'probe', 'version': '1.0', 'source': 'local',
            'sha256': 'abc', 'installPath': 'x', 'uninstallPath': 'rm x',
        }
        self.assertEqual(validate_manifest(good), [])
        bad = dict(good)
        del bad['uninstallPath']
        self.assertTrue(any('uninstallPath' in e for e in validate_manifest(bad)))

    def test_scan_unrecorded_plugins(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'red4ext' / 'plugins' / 'extra.dll'
            p.parent.mkdir(parents=True)
            p.write_bytes(b'test')
            self.assertEqual(scan_unrecorded_plugins(td), ['red4ext/plugins/extra.dll'])
            self.assertEqual(scan_unrecorded_plugins(td, [p]), [])

    def test_read_flat_float_at(self):
        import struct
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / 't.bin'
            f.write_bytes(b'\x00\x00\x00\x00' + struct.pack('<f', 3.0))
            res = read_flat_float_at(f, 4)
            self.assertEqual(res['floatValue'], 3.0)
            self.assertEqual(len(res['rawHex']), 8)

    def test_classify_squad_fence_result(self):
        obs = {
            'Squads.OffensiveFence': {'flatInner': 3.0, 'flatOuter': 3.0, 'getterResolved': True, 'getterValue': 3.0},
            'Squads.DefensiveFence': {'flatInner': 1.0, 'flatOuter': 1.0, 'getterResolved': True, 'getterValue': 1.0},
            'RTDB.SquadFenceBase': {'flatInner': 0.0, 'flatOuter': 0.0, 'getterResolved': False, 'getterValue': None},
        }
        self.assertEqual(classify_squad_fence_result(obs)[0], 'observed')
        broken_pos = dict(obs)
        broken_pos['Squads.DefensiveFence'] = {'flatInner': 1.0, 'flatOuter': 1.0, 'getterResolved': True, 'getterValue': 0.0}
        self.assertEqual(classify_squad_fence_result(broken_pos)[0], 'unobserved')
        contra = dict(obs)
        contra['RTDB.SquadFenceBase'] = {'flatInner': 0.0, 'flatOuter': 0.0, 'getterResolved': True, 'getterValue': 0.0}
        self.assertEqual(classify_squad_fence_result(contra)[0], 'contradicted')
        extra = dict(obs)
        extra['RTDB.Unexpected'] = {}
        self.assertEqual(classify_squad_fence_result(extra)[0], 'unobserved')

    @unittest.skipUnless(PREFLIGHT.is_file(), 'Requires the complete private preflight')
    def test_generated_preflight_invariants(self):
        data = json.loads(PREFLIGHT.read_text(encoding='utf-8'))
        self.assertTrue(data['preflightPassed'])
        self.assertTrue(data['boundaryApproved'])
        self.assertTrue(data['exeMatchesPin'])
        self.assertEqual(data['unrecordedPlugins'], [])
        self.assertFalse(data['liveRunPerformed'])
        self.assertFalse(data['runtimeClaimsMade'])

    def test_offline_preflight_invariants(self):
        data = json.loads((ROOT / 'tests/fixtures/p8/p8-preflight.json').read_bytes())
        self.assertTrue(data['preflightPassed'])
        self.assertTrue(data['boundaryApproved'])
        self.assertTrue(data['exeMatchesPin'])
        self.assertEqual(data['unrecordedPluginsCount'], 0)
        self.assertFalse(data['liveRunPerformed'])
        self.assertFalse(data['runtimeClaimsMade'])


if __name__ == '__main__':
    unittest.main()
