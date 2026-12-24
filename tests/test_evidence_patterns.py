"""Path controls and published ID coverage. No game files required."""
from collections import Counter
import json
import unittest

from tools.evidence_patterns import key, normalized, project, patterns, OUT


class PathPatterns(unittest.TestCase):
    def test_version_projection(self):
        a = r'ep1\quest\scenes\versions\patch2_0\lipsync\en\example\speaker.anims'
        self.assertEqual(normalized(project(a)),
                         r'base\localization\en-us\lipsync\ep1\quest\scenes\example\speaker.anims')
        self.assertEqual(normalized(r'base\quest\versions_saved\a.scene'),
                         r'base\quest\versions_saved\a.scene')

    def test_name_boundaries(self):
        def shares(a,b,kind):
            return any(k==kind for k,_ in set(patterns(a)) & set(patterns(b)))
        self.assertTrue(shares(r'a\x_wa_01.mi',r'a\x_ma_01.mi','body'))
        self.assertFalse(shares(r'a\x_wa_01.mi',r'a\x_ma_02.mi','body'))
        self.assertFalse(shares(r'a\x_01.mi',r'b\x_02.mi','number'))
        self.assertFalse(shares(r'a\x_001.mi',r'a\x_02.mi','number'))
        self.assertTrue(shares(r'a\x_10.mi',r'a\x_02.mi','number'))
        self.assertTrue(shares(r'a\skin.xbm',r'a\skin.mi','extension'))
        self.assertFalse(shares(r'a\skin.xbm',r'b\skin.mi','extension'))
        a = r'base\localization\en-us\subtitles\example.json'
        self.assertTrue(shares(a,a.replace('en-us','fr-fr'),'locale'))
        self.assertFalse(shares(a,a.replace('base','ep1'),'locale'))

    @unittest.skipUnless(OUT.exists(), 'Published report absent')
    def test_report_coverage_and_control_targets(self):
        fresh=json.loads((OUT.parent/'fresh-imports.json').read_bytes())
        result=json.loads(OUT.read_bytes())
        ids={r['key'] for r in fresh['missing']+fresh['physical']}
        rows=result['byID']
        self.assertEqual(ids,rows.keys())
        self.assertEqual(Counter(r['state'] for r in rows.values()),result['counts']['states'])
        self.assertEqual(len(ids),27530)
        for k,r in rows.items():
            self.assertTrue(r['summary'])
            if 'path' in r:
                self.assertEqual(k,key(r['path']))
            for guess in r.get('hashMatches',()):
                self.assertEqual(k,key(guess))
            for old in r.get('bodyProbes',()):
                self.assertEqual(old['via'],key(old['suppliedPath']))
                self.assertNotIn(old['via'],ids)
            if 'candidate' in r:
                self.assertEqual(key(r['candidate']),r['target'])
                self.assertEqual(r['candidate'],normalized(project(r['path'])))
                if r['supplied']:
                    self.assertNotIn(r['target'],ids)
                if r['revision']:
                    self.assertTrue(r['normalizedScene'])
                if r['state']=='english_map_missing':
                    self.assertIn(r['target'],ids)
            if 'pattern' in r:
                for sample in r['examples']:
                    self.assertEqual(key(sample['path']),sample['key'])
                    self.assertNotIn(sample['key'],ids)
                    shared=set(patterns(r['path'])) & set(patterns(sample['path']))
                    self.assertIn(r['pattern'],[k for k,_ in shared])
        self.assertEqual(result['english']['wrongRootControl'],0)
        self.assertEqual(result['bodyTests']['counts']['eyebrowSlotMatches'],79)


if __name__=='__main__':
    unittest.main()
