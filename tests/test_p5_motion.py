"""Unit tests for the Phase 5 scoped offline snapshot (P5.1 index/exposure + P5.5 vendor controls)."""
import json
from pathlib import Path
import unittest
from unittest import mock

from edgedb.p5_motion import (
    classify_vendor_target,
    compact_timeline,
    index_timing_evidence,
    summarize_motion_index,
    summarize_vendor_target,
)
import tools.p5_motion as motion_tool

PLAN = Path(__file__).resolve().parents[1] / 'planning'


class P5MotionTest(unittest.TestCase):
    def test_classify_vendor_targets(self):
        self.assertEqual(
            classify_vendor_target({'key': 'depot:628304274119368619', 'path': r'base\animations\anim_motion_database\cover_action.csv'}),
            'cover-action-csv',
        )
        self.assertEqual(
            classify_vendor_target({'key': 'depot:1', 'path': r'base\animations\cyberware\mantisblade\mantisblade_01_enemy_face.anims'}),
            'facial-anim',
        )
        self.assertEqual(
            classify_vendor_target({'key': 'depot:2', 'path': r'base\fx\characters\npc\kerenzikov\ch_kerenzikov_dodge_01.effect'}),
            'kerenzikov-effect',
        )

    def test_summarize_cover_keeps_path_separate(self):
        row = summarize_vendor_target({
            'key': 'depot:628304274119368619',
            'path': r'base\animations\anim_motion_database\cover_action.csv',
            'compiledFields': 1985,
            'indexedFields': 1985,
            'worldFields': 0,
            'analysis': {'study': 'RE_COVER', 'title': 'Empty table', 'text': 'Separate DB.'},
        })
        self.assertTrue(row['coverRecordPathSeparate'])
        self.assertFalse(row['runtimeObserved'])

    def test_compact_timeline_preserves_raw_units_without_frame_rate(self):
        timeline = compact_timeline({
            'duration': '0.6666667',
            'buffer': 22,
            'events': [
                {'type': 'animAnimEvent_Phase', 'name': 'startup', 'frame': '5', 'duration': '5', 'chunk': 26, 'offset': 9911},
                {'type': 'animAnimEvent_Effect', 'name': 'land', 'frame': None, 'duration': None, 'chunk': 27, 'offset': 9915},
            ],
        })
        self.assertEqual(timeline['duration'], '0.6666667')
        self.assertIsNone(timeline['frameRate'])
        self.assertEqual(timeline['frameRateState'], 'not-serialized-in-decoded-record')
        self.assertEqual(timeline['events'][0]['startFrame'], '5')
        self.assertEqual(timeline['events'][0]['durationFrames'], '5')
        self.assertIsNone(timeline['events'][1]['startFrame'])

    def test_summarize_motion_index_counts(self):
        rows = [
            {
                'matchingClips': 2,
                'overrideVariables': [['Corpo']],
                'alternatives': [1],
                'coexisting': [1],
                'motionDigests': ['aa'],
                'payloadDigests': ['bb'],
                'timeline': {'events': [
                    {'type': 'animAnimEvent_Phase', 'name': 'loop', 'startFrame': '5', 'durationFrames': '5'},
                    {'type': 'animAnimEvent_Effect', 'name': 'land', 'startFrame': None, 'durationFrames': '2'},
                ]},
                'workspots': [{'priority': 127}],
            },
            {
                'matchingClips': 1,
                'overrideVariables': [],
                'alternatives': [],
                'coexisting': [],
                'motionDigests': ['cc'],
                'payloadDigests': ['dd'],
                'timeline': {'events': []},
                'workspots': [{'priority': 10}, {'priority': 200}],
            },
        ]
        res = summarize_motion_index(rows)
        self.assertEqual(res['pairs'], 2)
        self.assertEqual(res['pairsWithEvents'], 1)
        self.assertEqual(res['eventRecords'], 2)
        self.assertEqual(res['eventsWithStartFrame'], 1)
        self.assertEqual(res['eventsWithDurationFrames'], 2)
        self.assertEqual(res['pairsWithWorkspots'], 2)
        self.assertEqual(res['workspotAssignments'], 3)
        self.assertEqual(res['pairsWithVaryingPriority'], 1)
        self.assertEqual(res['pairsWithOverrideVariables'], 1)
        self.assertEqual(res['clipOccurrencesAcrossPairs'], 3)

    def test_index_timing_evidence_derives_from_rows(self):
        pairs = [{
            'pair': 0,
            'setName': 'present.anims',
            'timeline': {
                'duration': '1.0', 'frameRate': None,
                'events': [
                    {'index': 0, 'type': 'animAnimEvent_Phase', 'name': 'loop', 'startFrame': '2', 'durationFrames': None, 'chunk': 1, 'offset': 2},
                ],
            },
        }]
        res = index_timing_evidence(pairs, {'present.anims'})
        self.assertEqual(res['indexedPairs'], 1)
        self.assertEqual(res['eventRecords'], 1)
        self.assertEqual(res['eventsWithStartFrame'], 1)
        self.assertEqual(res['eventsWithDurationFrames'], 0)
        self.assertEqual(res['frameRateValues'], [])
        self.assertFalse(res['frameRateDecoded'])
        self.assertEqual(res['typedPayloadFields'], ['chunk', 'name', 'offset', 'type'])
        self.assertEqual(res['rawPayloadFields'], [])
        self.assertEqual(res['missingAnimsPathsIndexed'], ['present.anims'])
        self.assertTrue(res['missingAnimsPerClipTimingDecoded'])
        bad = [{'timeline': {'frameRate': 30, 'duration': '1', 'events': []}, 'setName': 'x'}]
        self.assertTrue(index_timing_evidence(bad)['frameRateDecoded'])

    @unittest.skipUnless((motion_tool.HOME / 'structures/current.json').is_file() and
                         all((PLAN / (name + '.json')).is_file() for name in
                             (*motion_tool.SOURCES, 'p5-motion-index', 'p5-kickoff')),
                         'Requires the published P5 source studies and structure generation')
    def test_build_without_private_detail_uses_tracked_index(self):
        stored_index = json.loads((PLAN / 'p5-motion-index.json').read_bytes())
        with mock.patch.object(motion_tool, 'DETAIL', PLAN / '__missing_detail__.json'):
            doc, index = motion_tool.build()
        self.assertEqual(index, stored_index)
        self.assertEqual(doc, json.loads((PLAN / 'p5-kickoff.json').read_bytes()))
        self.assertEqual((json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8'),
                         (PLAN / 'p5-kickoff.json').read_bytes())

    @unittest.skipUnless(all((PLAN / name).is_file() for name in ('p5-kickoff.json', 'p5-motion-index.json')),
                         'Requires the p5-kickoff, p5-motion-index studies')
    def test_generated_p5_kickoff_and_index_invariants(self):
        doc = json.loads((PLAN / 'p5-kickoff.json').read_bytes())
        index = json.loads((PLAN / 'p5-motion-index.json').read_bytes())
        self.assertEqual(doc['schema'], 'edgedb.p5-kickoff.3')
        self.assertEqual(doc['status'], 'scoped-offline')
        self.assertEqual(doc['milestone'], 'P5.1-motion-index+P5.5-vendor-controls')
        self.assertNotIn('p5_1_motionIndex', doc)
        exposure = doc['p5_1_motionExposure']
        self.assertEqual(exposure['lipsyncTwinTotals']['ids'], 17520)
        self.assertEqual(exposure['lipsyncTwinTotals']['withTwin'], 12992)
        clip = exposure['clipIndex']
        self.assertEqual(clip['file'], 'p5-motion-index.json')
        self.assertEqual(clip['pairs'], 622)
        self.assertEqual(clip['pairsWithEvents'], 581)
        self.assertEqual(clip['eventRecords'], 3952)
        self.assertEqual(clip['pairsWithWorkspots'], 408)
        self.assertEqual(clip['pairsWithVaryingPriority'], 60)
        self.assertEqual(clip['timelinesWithDuration'], 622)
        self.assertEqual(clip['frameRateValues'], [])
        self.assertEqual(clip['explicitTagFields'], [])
        self.assertEqual(clip['syncSlotFields'], [])
        self.assertEqual(clip['rawPayloadFields'], [])
        self.assertEqual(clip['typedPayloadFields'], ['chunk', 'name', 'offset', 'type'])
        self.assertEqual(index['schema'], 'edgedb.p5-motion-index.1')
        self.assertEqual(index['status'], 'offline-index')
        ownership = index['fieldCoverage']['graphOwnership']
        self.assertEqual(ownership['status'], 'not-applicable')
        self.assertEqual(ownership['state'], 'mis-scoped')
        self.assertEqual(ownership['closedItem'], 'P5.1-graph-ownership')
        self.assertEqual([item['id'] for item in index['closedItems']],
                         ['P5.1-graph-ownership', 'P5.1-animset-population-coverage',
                          'P5.1-scene-anims-absent-in-stock'])
        for item in index['closedItems'][1:]:
            self.assertIn(item['state'], ('population-census', 'absent-characterized'))
            self.assertIs(item['runtimeClaimsMade'], False)
        self.assertEqual(index['closedItems'][0]['status'], 'closed')
        self.assertEqual(index['closedItems'][0]['state'], 'mis-scoped')
        self.assertFalse(index['closedItems'][0]['runtimeClaimsMade'])
        self.assertEqual([item['id'] for item in index['openItems']], [])
        for item in index['closedItems']:
            self.assertEqual(item['phase'], 'P5')
            self.assertEqual(item['status'], 'closed')
            self.assertFalse(item['runtimeClaimsMade'])
        self.assertFalse(index['timingEvidence']['frameRateDecoded'])
        self.assertEqual(index['timingEvidence']['explicitTagFields'], [])
        self.assertEqual(index['timingEvidence']['syncSlotFields'], [])
        self.assertEqual(len(index['pairs']), 622)
        counts = index['counts']
        self.assertEqual(counts['pairs'], 622)
        self.assertEqual(counts['pairsWithEvents'], 581)
        self.assertEqual(counts['eventRecords'], 3952)
        self.assertEqual(counts['eventTypes']['animAnimEvent_Effect'], 9)
        self.assertEqual(counts['eventTypes']['animAnimEvent_Sound'], 58)
        self.assertEqual(len(counts['eventTypes']), 11)
        self.assertEqual(counts['pairsWithWorkspots'], 408)
        self.assertEqual(counts['pairsWithVaryingPriority'], 60)
        self.assertEqual(counts['pairsWithOverrideVariables'], 225)
        self.assertEqual(counts['pairsWithAlternatives'], 431)
        self.assertEqual(counts['eventsWithStartFrame'], 3249)
        self.assertEqual(counts['eventsWithDurationFrames'], 1662)
        self.assertEqual(index['pairs'][0]['timeline']['frameRate'], None)
        self.assertIn('frame rate', ' '.join(doc['limits']).lower())
        self.assertIn('17,520 missing .anims', ' '.join(doc['limits']))
        r = doc['readiness']
        self.assertEqual(r['vendorTargetsTotal'], 12)
        self.assertEqual(r['facialAnimTargets'], 2)
        self.assertEqual(r['kerenzikovEffectTargets'], 9)
        self.assertEqual(r['coverActionCsvTargets'], 1)
        self.assertTrue(r['coverRecordKeptSeparate'])
        self.assertFalse(r['runtimeClaimsMade'])
        self.assertEqual(r['missingAnimsSummarized'], 17520)
        self.assertEqual(r['openAnimsSummarized'], 13379)
        self.assertEqual(r['positiveControlIdsAvailable'], 4141)
        self.assertEqual(r['crossActorDirectCount'], 277)
        self.assertNotIn('missingAnimsIndexed', r)
        self.assertEqual(len(doc['crossActorDirectSamples']), 15)


if __name__ == '__main__':
    unittest.main()
