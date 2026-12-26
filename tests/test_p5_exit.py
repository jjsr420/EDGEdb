"""Unit tests for the Phase 5 scoped offline exit report (planning/p5-exit.json + docs/P5_EXIT.md)."""
import copy
import json
from pathlib import Path
import unittest

from edgedb.p5_exit import (
    build_clip_label_negative_control,
    build_unresolved_context,
    evaluate_exit_checks,
    verify_build_gaps,
)

PLAN = Path(__file__).resolve().parents[1] / 'planning'


def valid_inputs():
    builds = {
        'stock25': {'hasAll14Locations': True, 'hasAll12Targets': True, 'matchesExpectedTargets': True},
        'stock251': {'hasAll14Locations': True, 'hasAll12Targets': True, 'matchesExpectedTargets': True},
    }
    positive = {
        'key': 'depot:1',
        'path': 'x.anims',
        'tier': 'covered-control',
        'hasEvents': True,
        'eventCount': 2,
        'requestedKeyPresentInProviders': False,
        'resolvedTargetKey': 'depot:2',
        'resolvedTargetPath': 'y.anims',
        'resolvedTargetPresent': True,
        'resolvedTargetSid': 16,
        'resolvedTargetOrdinal': 42,
        'coveredControlScan': {'total': 4024, 'resolvedPresent': 4004, 'resolvedAbsent': 0, 'noTarget': 20},
    }
    clip = {
        'sourceKey': 'depot:2',
        'study': 'RE_DODGES',
        'explicitBindingPresent': True,
        'allKerenzikovBindingsExplicit': True,
        'checkedKerenzikovControls': 9,
        'matchingParticleTrackPresent': True,
        'particleTrackNotUsedBySelector': True,
    }
    cover = {
        'study': 'RE_COVER',
        'path': r'base\animations\anim_motion_database\cover_action.csv',
        'coverRows': 114,
        'primaryControllers': 1966,
        'exoControllers': 19,
        'exoCoverRows': 0,
        'kickoffCategory': 'cover-action-csv',
        'analysisCategory': 'cover-action-csv-separate',
        'kickoffFlag': True,
        'analysisFlag': True,
    }
    unresolved = {
        'runtimeFlags': {'first': False, 'second': False},
        'runtimeObservedFlags': [False, False],
        'timingFieldsPresent': ['eventTracks', 'payloads', 'timestamps', 'weightedChoices'],
        'decodedTiming': {
            'indexedPairs': 622,
            'timelinesWithDuration': 622,
            'eventRecords': 3952,
            'eventsWithStartFrame': 3249,
            'eventsWithDurationFrames': 1662,
            'frameRateDecoded': False,
            'frameRateValues': [],
            'probabilitiesDecoded': False,
            'probabilityFields': [],
            'explicitTagFields': [],
            'syncSlotFields': [],
            'rawPayloadBytesDecoded': False,
            'rawPayloadFields': [],
            'typedPayloadFields': ['chunk', 'name', 'offset', 'type'],
            'missingAnimsPerClipTimingDecoded': False,
            'missingAnimsPathsIndexed': [],
        },
        'timingLimitsExplicit': True,
        'rules': [{'id': 'a'}, {'id': 'b'}, {'id': 'c'}],
        'limitsCount': 10,
    }
    return builds, positive, clip, cover, unresolved


def load_generated():
    kickoff = json.loads((PLAN / 'p5-kickoff.json').read_bytes())
    analysis = json.loads((PLAN / 'p5-analysis.json').read_bytes())
    index = json.loads((PLAN / 'p5-motion-index.json').read_bytes())
    trace = json.loads((PLAN / 'trace-anims-selection.json').read_bytes())
    missing = {row.get('path') for row in trace['byID'].values() if row.get('path')}
    return kickoff, analysis, index, missing


class P5ExitTest(unittest.TestCase):
    def test_verify_build_gaps_detects_missing(self):
        gaps = [{'source': 'compiled', 'target': 'depot:1'}]
        res = verify_build_gaps(gaps, ['depot:1', 'depot:2'])
        self.assertFalse(res['matchesExpectedTargets'])
        self.assertEqual(res['missingTargets'], ['depot:2'])
        self.assertFalse(res['hasAll14Locations'])

    def test_valid_evidence_passes_checks(self):
        res = evaluate_exit_checks(*valid_inputs())
        self.assertTrue(all(check['passed'] for check in res.values()))

    def test_positive_control_requires_provider_presence(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        positive['resolvedTargetPresent'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['positiveEventControlPresentTarget']['passed'])

    def test_positive_control_requires_sid_and_ordinal(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        positive['resolvedTargetSid'] = None
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['positiveEventControlPresentTarget']['passed'])
        _, positive2, _, _, _ = valid_inputs()
        positive2['resolvedTargetOrdinal'] = None
        res2 = evaluate_exit_checks(builds, positive2, clip, cover, unresolved)
        self.assertFalse(res2['positiveEventControlPresentTarget']['passed'])

    def test_positive_control_scan_gate_rejects_population_regressions(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        positive['coveredControlScan'] = {'total': 4024, 'resolvedPresent': 4003, 'resolvedAbsent': 1, 'noTarget': 20}
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        chk = res['positiveEventControlPresentTarget']
        self.assertFalse(chk['passed'])
        self.assertFalse(chk['scanGate']['noResolvedAbsent'])

        builds, positive, clip, cover, unresolved = valid_inputs()
        positive['coveredControlScan'] = {'total': 4024, 'resolvedPresent': 3999, 'resolvedAbsent': 0, 'noTarget': 25}
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        chk = res['positiveEventControlPresentTarget']
        self.assertFalse(chk['passed'])
        self.assertFalse(chk['scanGate']['meetsMinResolvedPresent'])

        builds, positive, clip, cover, unresolved = valid_inputs()
        positive['coveredControlScan'] = {'total': 4024, 'resolvedPresent': 4004, 'resolvedAbsent': 0, 'noTarget': 19}
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        chk = res['positiveEventControlPresentTarget']
        self.assertFalse(chk['passed'])
        self.assertFalse(chk['scanGate']['countsConsistent'])

        builds, positive, clip, cover, unresolved = valid_inputs()
        del positive['coveredControlScan']
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['positiveEventControlPresentTarget']['passed'])

    def test_clip_label_check_rejects_corrupted_controls_list(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        clip['allControlsMatchParticleRuid'] = True
        clip['controls'] = [
            {'explicitBindingPresent': True, 'matchesParticleRuid': True}
            for _ in range(9)
        ]
        clip['controls'][4]['matchesParticleRuid'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['clipLabelAloneCannotEstablishEffect']['passed'])

    def test_particle_track_not_used_required(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        clip['particleTrackNotUsedBySelector'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['clipLabelAloneCannotEstablishEffect']['passed'])
        self.assertTrue(res['clipLabelAloneCannotEstablishEffect']['negativeControl']['matchingParticleTrackSelectsEffect'])
        self.assertTrue(res['clipLabelAloneCannotEstablishEffect']['negativeControl']['clipLabelAloneEstablishesEffect'])

    def test_missing_particle_track_fails(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        clip['matchingParticleTrackPresent'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['clipLabelAloneCannotEstablishEffect']['passed'])

    def test_explicit_descriptor_binding_required(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        clip['explicitBindingPresent'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['clipLabelAloneCannotEstablishEffect']['passed'])
        _, _, clip, _, _ = valid_inputs()
        clip['allKerenzikovBindingsExplicit'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['clipLabelAloneCannotEstablishEffect']['passed'])

    @unittest.skipUnless((PLAN / 're-dodges.json').is_file(), 'Requires planning/re-dodges.json')
    def test_clip_label_control_is_structured_from_re_dodges(self):
        rd = json.loads((PLAN / 're-dodges.json').read_bytes())
        ctrl = build_clip_label_negative_control(rd)
        self.assertEqual(ctrl['checkedKerenzikovControls'], 9)
        self.assertEqual(len(ctrl['controls']), 9)
        self.assertTrue(ctrl['matchingParticleTrackPresent'])
        self.assertTrue(ctrl['particleTrackNotUsedBySelector'])

        bad_ruid = copy.deepcopy(rd)
        bad_ruid['rows'][0]['example']['ruid'] = '0'
        res = build_clip_label_negative_control(bad_ruid)
        self.assertFalse(res['allControlsMatchParticleRuid'])
        self.assertFalse(res['matchingParticleTrackPresent'])

        bad_sel = copy.deepcopy(rd)
        bad_sel['native']['steps'][2]['fields']['ruid'] = {'offset': '0xff'}
        res2 = build_clip_label_negative_control(bad_sel)
        self.assertTrue(res2['nativeSelectorProof']['ruidInSelectorFields'])
        self.assertFalse(res2['particleTrackNotUsedBySelector'])

        bad_edges = copy.deepcopy(rd)
        bad_edges['particle']['incomingEdges'] = 1
        res3 = build_clip_label_negative_control(bad_edges)
        self.assertFalse(res3['particleTrackNotUsedBySelector'])

        missing_native = copy.deepcopy(rd)
        missing_native['native']['checkedInstructions'] = 0
        res4 = build_clip_label_negative_control(missing_native)
        self.assertFalse(res4['particleTrackNotUsedBySelector'])

    def test_cover_counts_fail_check(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        cover['coverRows'] = 0
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['coverRecordAndMissingCsvKeptSeparate']['passed'])

    def test_runtime_flag_claim_fails_despite_stale_aggregate(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['runtimeFlags'] = {'first': True, 'second': False}
        unresolved['runtimeFlagsAllFalse'] = True
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        check = res['unresolvedSelectionRulesAndRuntimeExplicit']
        self.assertFalse(check['passed'])
        self.assertTrue(check['runtimeClaimsMade'])
        self.assertFalse(check['runtimeFlagsAllFalse'])

    def test_runtime_observed_true_fails_check(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['runtimeObservedFlags'] = [True, False]
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        check = res['unresolvedSelectionRulesAndRuntimeExplicit']
        self.assertFalse(check['passed'])
        self.assertEqual(check['runtimeObservedTrueCount'], 1)

    def test_missing_observed_flags_fails_check(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['runtimeObservedFlags'] = [False, None]
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])

    def test_timing_limits_evidence_required(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['timingLimitsExplicit'] = False
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['decodedTiming']['frameRateDecoded'] = True
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['decodedTiming']['probabilitiesDecoded'] = True
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['decodedTiming']['eventRecords'] = 0
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])

    def test_timing_fields_are_reported_without_failing_when_limits_explicit(self):
        builds, positive, clip, cover, unresolved = valid_inputs()
        unresolved['timingFieldsPresent'] = ['eventTracks', 'payloads', 'timestamps']
        res = evaluate_exit_checks(builds, positive, clip, cover, unresolved)
        self.assertTrue(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])
        self.assertEqual(res['unresolvedSelectionRulesAndRuntimeExplicit']['timingFieldsPresent'], ['eventTracks', 'payloads', 'timestamps'])

    @unittest.skipUnless(all((PLAN / name).is_file() for name in
                             ('p5-kickoff.json', 'p5-analysis.json', 'p5-motion-index.json', 'trace-anims-selection.json')),
                         'Requires P5 kickoff, analysis, motion index and animation selection studies')
    def test_unresolved_context_is_recomputed_from_altered_index_rows(self):
        kickoff, analysis, index, missing = load_generated()
        ctx = build_unresolved_context(kickoff, analysis, index, missing)
        self.assertEqual(ctx['decodedTiming']['eventRecords'], 3952)
        self.assertEqual(ctx['decodedTiming']['eventsWithStartFrame'], 3249)
        self.assertEqual(ctx['timingFieldsPresent'], ['eventTracks', 'payloads', 'timestamps', 'weightedChoices'])
        self.assertTrue(ctx['timingLimitsExplicit'])

        bad_rate = copy.deepcopy(index)
        bad_rate['pairs'][0]['timeline']['frameRate'] = 30
        ctx = build_unresolved_context(kickoff, analysis, bad_rate, missing)
        self.assertTrue(ctx['decodedTiming']['frameRateDecoded'])
        self.assertFalse(ctx['timingLimitsExplicit'])
        self.assertIn('frameRate', ctx['timingFieldsPresent'])

        no_events = copy.deepcopy(index)
        for pair in no_events['pairs']:
            pair['timeline']['events'] = []
        ctx = build_unresolved_context(kickoff, analysis, no_events, missing)
        self.assertEqual(ctx['decodedTiming']['eventRecords'], 0)
        self.assertFalse(ctx['timingLimitsExplicit'])

        tags = copy.deepcopy(index)
        tags['pairs'][0]['explicitTags'] = ['tag']
        ctx = build_unresolved_context(kickoff, analysis, tags, missing)
        self.assertEqual(ctx['decodedTiming']['explicitTagFields'], ['explicitTags'])
        self.assertIn('tags', ctx['timingFieldsPresent'])
        self.assertFalse(ctx['timingLimitsExplicit'])

        raw_payload = copy.deepcopy(index)
        raw_payload['pairs'][0]['timeline']['events'][0]['payloadBytes'] = 'abcd'
        ctx = build_unresolved_context(kickoff, analysis, raw_payload, missing)
        self.assertTrue(ctx['decodedTiming']['rawPayloadBytesDecoded'])
        self.assertEqual(ctx['decodedTiming']['rawPayloadFields'], ['payloadBytes'])
        self.assertFalse(ctx['timingLimitsExplicit'])

        prob = copy.deepcopy(analysis)
        prob['p5_2_behaviorSelection']['weightedChoiceEvidence']['probabilities'] = [0.5, 0.5]
        ctx = build_unresolved_context(kickoff, prob, index, missing)
        self.assertTrue(ctx['decodedTiming']['probabilitiesDecoded'])
        self.assertEqual(ctx['decodedTiming']['probabilityFields'], ['probabilities'])
        self.assertIn('probabilityWeights', ctx['timingFieldsPresent'])
        self.assertFalse(ctx['timingLimitsExplicit'])

        self_flagged = copy.deepcopy(analysis)
        self_flagged['p5_2_behaviorSelection']['weightedChoiceEvidence']['probabilitiesDecoded'] = True
        ctx = build_unresolved_context(kickoff, self_flagged, index, missing)
        self.assertFalse(ctx['decodedTiming']['probabilitiesDecoded'])
        self.assertTrue(ctx['timingLimitsExplicit'])

        overlap = copy.deepcopy(index)
        overlap['pairs'][0]['setName'] = 'absent.anims'
        ctx = build_unresolved_context(kickoff, analysis, overlap, {'absent.anims'})
        self.assertTrue(ctx['decodedTiming']['missingAnimsPerClipTimingDecoded'])
        self.assertEqual(ctx['decodedTiming']['missingAnimsPathsIndexed'], ['absent.anims'])
        self.assertFalse(ctx['timingLimitsExplicit'])

        builds, positive, clip, cover, _ = valid_inputs()
        res = evaluate_exit_checks(builds, positive, clip, cover, ctx)
        self.assertFalse(res['unresolvedSelectionRulesAndRuntimeExplicit']['passed'])

    @unittest.skipUnless((PLAN / 'p5-exit.json').is_file(), 'Requires planning/p5-exit.json')
    def test_generated_p5_exit_invariants(self):
        doc = json.loads((PLAN / 'p5-exit.json').read_bytes())
        self.assertEqual(doc['schema'], 'edgedb.p5-exit.2')
        self.assertTrue(doc['allChecksPassed'])
        self.assertEqual(doc['status'], 'passed-offline')
        self.assertIn('P5.1-P5.5 and Phase 5 are complete', doc['scope'])
        self.assertIn('all P5-scope seam items are closed', doc['scope'])
        self.assertIn('seam.joinComplete = true', doc['scope'])
        self.assertEqual(doc['openItems'], [])
        self.assertEqual([item['id'] for item in doc['closedItems']], [
            'P5.1-graph-ownership', 'P5.1-animset-population-coverage', 'P5.1-scene-anims-absent-in-stock',
        ])
        self.assertEqual([item['state'] for item in doc['closedItems']], [
            'mis-scoped', 'population-census', 'absent-characterized',
        ])
        for item in doc['closedItems']:
            self.assertEqual(item['phase'], 'P5')
            self.assertEqual(item['scope'], 'P5.1')
            self.assertEqual(item['status'], 'closed')
            self.assertFalse(item['runtimeClaimsMade'])
        population = doc['closedItems'][1]['evidence']['population']
        self.assertEqual(population['sceneReferencedAnimsKeys'], 20824)
        self.assertEqual(population['sceneReferencedExistingSets'], 3509)
        self.assertEqual(population['sceneReferencedMissingAnims'], 17315)
        self.assertEqual(population['allSceneReferencedAnimsKeys'], 20829)
        self.assertEqual(population['allSceneReferencedExistingSets'], 3509)
        self.assertEqual(population['allSceneReferencedMissingAnims'], 17320)
        self.assertEqual(population['unnamedScenes'], 2)
        self.assertEqual(population['unnamedSceneOnlyMissingAnims'], 5)
        self.assertEqual(population['indexedSets'], 30)
        self.assertEqual(population['indexedSetsSceneReferenced'], 5)
        self.assertEqual(population['indexedSetsNotSceneReferenced'], 25)
        self.assertEqual(population['missingExposureOverlap'], 17315)
        self.assertEqual(population['missingExposureNotSceneReferenced'], 205)
        census_counts = doc['closedItems'][1]['evidence']['censusCounts']
        self.assertEqual(census_counts['sets'], 3509)
        self.assertEqual(census_counts['distinctPairs'], 35604)
        self.assertEqual(census_counts['events'], 86659)
        self.assertEqual(census_counts['sceneEdgeRows'], 43801)
        self.assertEqual(doc['closedItems'][2]['evidence']['population'], population)
        self.assertEqual(doc['closedItems'][2]['evidence']['allScenes']['missing'], 17320)
        self.assertEqual(len(doc['closedItems'][2]['evidence']['unnamedSceneOnlyMissing']), 5)
        self.assertEqual(doc['closedItems'][2]['evidence']['absentCharacterization']['keys'], 17320)
        self.assertEqual(doc['closedItems'][2]['evidence']['absentCharacterization']['namedKeys'], 17315)
        self.assertEqual(doc['closedItems'][2]['evidence']['absentCharacterization']['unnamedOnlyKeys'], 5)
        self.assertEqual(doc['closedItems'][2]['evidence']['absentCharacterization']['reviewDistribution'],
                         {'priority': 9819, 'explained': 4141, 'mixed': 3360})
        closed = doc['closedItems'][0]
        self.assertFalse(closed['runtimeClaimsMade'])
        self.assertEqual(closed['evidence']['directAnimGraphHostCount'], 0)
        self.assertEqual(closed['evidence']['graphOwnershipField']['status'], 'not-applicable')
        self.assertIn('P5.1-graph-ownership', closed['evidence']['p5MotionIndexClosedItems'])
        self.assertEqual(doc['summary']['p5_1_sceneReferencedAnimsKeys'], 20824)
        self.assertEqual(doc['summary']['p5_1_sceneReferencedExistingSets'], 3509)
        self.assertEqual(doc['summary']['p5_1_sceneReferencedMissingAnims'], 17315)
        self.assertEqual(doc['summary']['p5_1_allSceneReferencedAnimsKeys'], 20829)
        self.assertEqual(doc['summary']['p5_1_allSceneReferencedMissingAnims'], 17320)
        self.assertEqual(doc['summary']['p5_1_unnamedSceneOnlyMissingAnims'], 5)
        self.assertEqual(doc['summary']['p5_1_indexedSetsSceneReferenced'], 5)
        self.assertEqual(doc['summary']['p5_1_censusSets'], 3509)
        self.assertEqual(doc['summary']['p5_1_censusPairs'], 35604)
        self.assertEqual(doc['summary']['p5_1_censusEvents'], 86659)
        self.assertEqual(doc['summary']['p5_1_censusSceneEdges'], 43801)
        self.assertIs(doc['summary']['p5_1_joinComplete'], True)
        doc_text = (PLAN.parent / 'docs' / 'P5_EXIT.md').read_text(encoding='utf-8')
        self.assertIn('## P5-Scope Items (No Open Items)', doc_text)
        self.assertIn('seam.joinComplete = true', doc_text)
        self.assertIn('P5.1-graph-ownership', doc_text)
        self.assertIn('P5.1-animset-population-coverage', doc_text)
        self.assertIn('P5.1-scene-anims-absent-in-stock', doc_text)
        self.assertEqual(doc['sources']['p5-recovery']['file'], 'p5-recovery.json')
        self.assertEqual(doc['summary']['p5_1_recoveryPairsWithDerivedFps'], 622)
        self.assertEqual(doc['summary']['p5_3_recoveryEdges'], 33)
        self.assertTrue(doc['gapsIdenticalAcrossBuilds'])
        self.assertFalse(doc['runtimeClaimsMade'])
        self.assertEqual(len(doc['locations']), 14)
        self.assertNotIn('unresolvedSelectionRules', doc)
        self.assertEqual(doc['summary']['p5_1_samples'], 15)
        self.assertEqual(doc['summary']['p5_1_indexedPairs'], 622)
        self.assertEqual(doc['summary']['p5_1_eventRecords'], 3952)
        self.assertEqual(doc['summary']['p5_1_caseReports'], 8)
        self.assertEqual(doc['summary']['p5_2_wrapperVariables'], 300)
        self.assertEqual(doc['summary']['p5_2_overrideRows'], 436)
        self.assertEqual(doc['summary']['p5_3_priorityEffects'], 14)
        self.assertEqual(doc['summary']['p5_3_mixedKerenzikovControls'], 9)
        self.assertEqual(doc['summary']['p5_3_kerenzikovEventLinks'], 9)
        self.assertEqual(doc['summary']['p5_4_totalAnims'], 17520)
        self.assertEqual(doc['summary']['p5_4_dimensions'], 9)
        self.assertEqual(doc['summary']['p5_4_conflicts'], 6)
        self.assertEqual(doc['summary']['p5_5_referenceLocations'], 14)
        for cat in ('stock25', 'stock251'):
            b = doc['builds'][cat]
            self.assertEqual(b['locationCount'], 14)
            self.assertEqual(b['distinctTargetCount'], 12)
            self.assertTrue(b['matchesExpectedTargets'])
        for name, chk in doc['exitChecks'].items():
            self.assertTrue(chk['passed'], f'Exit check failed: {name}')

        pos = doc['exitChecks']['positiveEventControlPresentTarget']
        self.assertEqual(pos['controlKey'], 'depot:10000071048653421945')
        self.assertFalse(pos['requestedKeyPresentInProviders'])
        self.assertEqual(pos['resolvedTargetKey'], 'depot:13911065569080844020')
        self.assertTrue(pos['resolvedTargetPresent'])
        self.assertEqual(pos['resolvedTargetSid'], 16)
        self.assertEqual(pos['resolvedTargetOrdinal'], 70354)
        self.assertEqual(pos['coveredControlScan'], {
            'total': 4024,
            'resolvedPresent': 4004,
            'resolvedAbsent': 0,
            'noTarget': 20,
            'noTargetBreakdown': {
                'sceneMissOutOfRangeRevisedComparison': 19,
                'voiceMissDifferentSupplied': 1,
                'other': 0,
            },
        })
        self.assertEqual(pos['scanGate'], {
            'minResolvedPresent': 4000,
            'countsConsistent': True,
            'noResolvedAbsent': True,
            'meetsMinResolvedPresent': True,
            'passed': True,
        })

        clip = doc['exitChecks']['clipLabelAloneCannotEstablishEffect']['negativeControl']
        self.assertEqual(clip['sourceKey'], 'depot:12404702954926503449')
        self.assertEqual(clip['study'], 'RE_DODGES')
        self.assertEqual(clip['checkedKerenzikovControls'], 9)
        self.assertEqual(len(clip['controls']), 9)
        self.assertTrue(all(c['explicitBindingPresent'] and c['matchesParticleRuid'] for c in clip['controls']))
        self.assertTrue(all(c['providers'] == 0 for c in clip['controls']))
        self.assertTrue(clip['allKerenzikovBindingsExplicit'])
        self.assertTrue(clip['allControlsMatchParticleRuid'])
        self.assertTrue(clip['matchingParticleTrackPresent'])
        self.assertTrue(clip['particleTrackNotUsedBySelector'])
        self.assertEqual(clip['particleTrack']['key'], 'depot:4067196940203028425')
        self.assertEqual(clip['particleTrack']['ruid'], '2218675861028204544')
        self.assertEqual(clip['particleTrack']['incomingEdges'], 0)
        self.assertEqual(clip['particleTrack']['packageImports'], 0)
        self.assertFalse(clip['nativeSelectorProof']['ruidInSelectorFields'])
        self.assertEqual(clip['nativeSelectorProof']['checkedInstructions'], 104)
        self.assertFalse(clip['matchingParticleTrackSelectsEffect'])
        self.assertFalse(clip['clipLabelAloneEstablishesEffect'])

        cover_check = doc['exitChecks']['coverRecordAndMissingCsvKeptSeparate']
        self.assertEqual(cover_check['checkKind'], 'regression-pin')
        cover = cover_check['context']
        self.assertEqual(cover['study'], 'RE_COVER')
        self.assertEqual(cover['coverRows'], 114)
        self.assertEqual(cover['primaryControllers'], 1966)
        self.assertEqual(cover['exoControllers'], 19)
        self.assertEqual(cover['exoCoverRows'], 0)

        unresolved = doc['exitChecks']['unresolvedSelectionRulesAndRuntimeExplicit']
        self.assertEqual(unresolved['runtimeFlags'], {
            'p5-analysis.p5_4_selectorSeparation.runtimeClaimsMade': False,
            'p5-kickoff.readiness.runtimeClaimsMade': False,
        })
        self.assertTrue(unresolved['runtimeFlagsAllFalse'])
        self.assertTrue(unresolved['runtimeObservedFlagsComplete'])
        self.assertEqual(unresolved['runtimeObservedTrueCount'], 0)
        self.assertEqual(unresolved['timingFieldsPresent'], ['eventTracks', 'payloads', 'timestamps', 'weightedChoices'])
        self.assertTrue(unresolved['timingLimitsExplicit'])
        self.assertTrue(unresolved['timingScopeOk'])
        self.assertEqual(unresolved['decodedTiming'], {
            'indexedPairs': 622,
            'timelinesWithDuration': 622,
            'eventRecords': 3952,
            'eventsWithStartFrame': 3249,
            'eventsWithDurationFrames': 1662,
            'frameRateDecoded': False,
            'frameRateValues': [],
            'probabilitiesDecoded': False,
            'probabilityFields': [],
            'explicitTagFields': [],
            'syncSlotFields': [],
            'rawPayloadBytesDecoded': False,
            'rawPayloadFields': [],
            'typedPayloadFields': ['chunk', 'name', 'offset', 'type'],
            'missingAnimsPerClipTimingDecoded': False,
            'missingAnimsPathsIndexed': [],
        })
        self.assertEqual(len(unresolved['rules']), 3)
        self.assertEqual(unresolved['rules'][2]['id'], 'raw-timing-limits')
        self.assertEqual(unresolved['rules'][2]['evidence']['eventRecords'], 3952)


if __name__ == '__main__':
    unittest.main()
