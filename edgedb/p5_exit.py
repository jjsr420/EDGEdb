"""Pure helpers for verifying Phase 5 scoped offline exit criteria across stock 2.5 and 2.51."""
from .p5_motion import index_timing_evidence

EXPECTED_BUILDS = ('stock25', 'stock251')
EXPECTED_VENDOR_TARGETS = 12
EXPECTED_VENDOR_LOCATIONS = 14
COVER_CSV_KEY = 'depot:628304274119368619'
EXPECTED_COVER_ROWS = 114
EXPECTED_COVER_CONTROLLERS = 1966
EXPECTED_COVER_EXO_CONTROLLERS = 19
EXPECTED_COVER_EXO_ROWS = 0
EXPECTED_KERENZIKOV_CONTROL_COUNT = 9
EXPECTED_MIN_COVERED_CONTROL_PRESENT = 4000
EXPECTED_SCENE_ANIMSET_POPULATION = {
    'namedScenes': 8612,
    'unnamedScenes': 2,
    'scenesReferencingAnims': 8279,
    'scenesReferencingMissingAnims': 8250,
    'sceneReferencedAnimsKeys': 20824,
    'sceneReferencedExistingSets': 3509,
    'sceneReferencedMissingAnims': 17315,
    'indexedSets': 30,
    'indexedSetsSceneReferenced': 5,
    'indexedSetsNotSceneReferenced': 25,
    'missingExposureTotal': 17520,
    'missingExposureOverlap': 17315,
    'missingExposureNotSceneReferenced': 205,
    'allSceneReferencedAnimsKeys': 20829,
    'allSceneReferencedExistingSets': 3509,
    'allSceneReferencedMissingAnims': 17320,
    'unnamedSceneOnlyMissingAnims': 5,
}
TIMING_FIELDS = (
    'timestamps', 'frameRate', 'frameRates', 'eventTracks', 'syncSlots', 'tags',
    'payloads', 'weightedChoices', 'probabilityWeights',
)


def verify_build_gaps(gaps, expected_targets):
    """Verify a build's vendor gap list matches all 14 locations and 12 exact target IDs."""
    target_set = {g['target'] for g in gaps}
    expected_set = set(expected_targets)
    missing_targets = sorted(expected_set - target_set)
    extra_targets = sorted(target_set - expected_set)
    by_source = {}
    for g in gaps:
        src = g.get('source') or 'unknown'
        by_source[src] = by_source.get(src, 0) + 1
    return {
        'locationCount': len(gaps),
        'distinctTargetCount': len(target_set),
        'bySource': dict(sorted(by_source.items())),
        'matchesExpectedTargets': target_set == expected_set,
        'missingTargets': missing_targets,
        'extraTargets': extra_targets,
        'hasAll14Locations': len(gaps) == EXPECTED_VENDOR_LOCATIONS,
        'hasAll12Targets': len(target_set) == EXPECTED_VENDOR_TARGETS,
        'coverCsvLocations': sum(1 for g in gaps if g['target'] == COVER_CSV_KEY),
    }


def build_clip_label_negative_control(re_dodges):
    """Collect structured clip-label negative-control evidence from planning/re-dodges.json."""
    particle = re_dodges.get('particle') or {}
    particle_ruid = str(particle.get('ruid') or '').strip()
    particle_matching_events = particle.get('matchingEvents')
    particle_key = str(particle.get('key') or '').strip()
    particle_asset_valid = bool(
        particle_key
        and particle_ruid
        and isinstance(particle_matching_events, int)
        and particle_matching_events > 0
    )

    candidates = []
    for row in sorted(re_dodges.get('rows') or [], key=lambda r: r.get('key') or ''):
        example = row.get('example') or {}
        example_ruid = str(example.get('ruid') or '').strip()
        explicit = all(
            str(row.get(field) or '').strip()
            for field in ('clip', 'event', 'eventName', 'label', 'descriptorId', 'field')
        )
        candidates.append({
            'sourceKey': row.get('key'),
            'path': row.get('path'),
            'clip': row.get('clip'),
            'event': row.get('event'),
            'eventLabel': row.get('label'),
            'eventName': row.get('eventName'),
            'descriptorId': row.get('descriptorId'),
            'descriptorField': row.get('field'),
            'uses': row.get('uses'),
            'providers': row.get('providers'),
            'exampleRuid': example_ruid or None,
            'matchesParticleRuid': bool(particle_ruid and example_ruid == particle_ruid),
            'explicitBindingPresent': explicit,
        })

    native = re_dodges.get('native') or {}
    checked_instructions = native.get('checkedInstructions')
    translation_table = str(native.get('translationTable') or '').strip()
    empty_result = str(native.get('emptyResult') or '').strip()
    required_selector_fields = {
        'effectDescs', 'effectName', 'id', 'effect', 'compiledEffectInfo', 'randomWeight',
    }
    selector_step = None
    for step in native.get('steps') or []:
        fields = step.get('fields') or {}
        if required_selector_fields.issubset(fields.keys()):
            selector_step = step
            break
    selector_fields = sorted((selector_step or {}).get('fields', {}).keys()) if selector_step else []
    ruid_in_selector_fields = 'ruid' in selector_fields
    native_selector_excludes_ruid = bool(
        isinstance(checked_instructions, int)
        and checked_instructions > 0
        and translation_table
        and empty_result
        and selector_step is not None
        and not ruid_in_selector_fields
    )
    particle_unreferenced = (
        particle.get('incomingEdges') == 0 and particle.get('packageImports') == 0
    )
    all_explicit = bool(candidates) and all(c['explicitBindingPresent'] for c in candidates)
    all_match_ruid = bool(candidates) and all(c['matchesParticleRuid'] for c in candidates)

    first = dict(candidates[0]) if candidates else {}
    return {
        'sourceKey': first.get('sourceKey'),
        'clip': first.get('clip'),
        'eventLabel': first.get('eventLabel'),
        'eventName': first.get('eventName'),
        'descriptorId': first.get('descriptorId'),
        'descriptorField': first.get('descriptorField'),
        'explicitBindingPresent': first.get('explicitBindingPresent', False),
        'case': 'placement-event-id-match-in-particle-track',
        'study': 'RE_DODGES',
        'checkedKerenzikovControls': len(candidates),
        'allKerenzikovBindingsExplicit': all_explicit,
        'allControlsMatchParticleRuid': all_match_ruid,
        'matchingParticleTrackPresent': bool(particle_asset_valid and all_match_ruid),
        'particleTrackNotUsedBySelector': bool(native_selector_excludes_ruid and particle_unreferenced),
        'particleTrack': {
            'key': particle_key or None,
            'name': particle.get('name'),
            'ruid': particle_ruid or None,
            'matchingEvents': particle_matching_events,
            'incomingEdges': particle.get('incomingEdges'),
            'packageImports': particle.get('packageImports'),
            'at': particle.get('at'),
            'rootEventAt': particle.get('rootEventAt'),
            'particleChunk': particle.get('particleChunk'),
            'particleAt': particle.get('particleAt'),
            'embedded': particle.get('embedded'),
        },
        'nativeSelectorProof': {
            'checkedInstructions': checked_instructions,
            'translationTable': translation_table or None,
            'emptyResult': empty_result or None,
            'selectorFields': selector_fields,
            'ruidInSelectorFields': ruid_in_selector_fields,
            'particleUnreferenced': particle_unreferenced,
        },
        'controls': candidates,
    }


def build_cover_separation_context(fresh_install, kickoff, analysis):
    """Derive the cover separation evidence from RE_COVER, the kickoff record and P5.2."""
    entry = next(
        (row for row in fresh_install.get('vendor', []) if row.get('key') == COVER_CSV_KEY),
        {},
    )
    source = entry.get('analysis') or {}
    controllers = source.get('controllers') or {}
    kickoff_row = next(
        (row for row in kickoff.get('p5_5_vendorControls', {}).get('targets', [])
         if row.get('key') == COVER_CSV_KEY),
        {},
    )
    analysis_row = next(
        (row for row in analysis.get('p5_2_behaviorSelection', {}).get('items', [])
         if row.get('key') == COVER_CSV_KEY),
        {},
    )
    return {
        'missingCsvKey': COVER_CSV_KEY,
        'sourceKey': entry.get('key'),
        'path': entry.get('path'),
        'study': source.get('study'),
        'title': source.get('title'),
        'coverRows': controllers.get('coverRows'),
        'primaryControllers': controllers.get('primary'),
        'exoControllers': controllers.get('exo'),
        'exoCoverRows': controllers.get('exoCoverRows'),
        'kickoffCategory': kickoff_row.get('category'),
        'kickoffFlag': kickoff_row.get('coverRecordPathSeparate'),
        'analysisCategory': analysis_row.get('category'),
        'analysisFlag': analysis_row.get('coverRecordPathSeparate'),
    }


def build_unresolved_context(kickoff, analysis, index=None, missing_paths=()):
    """Collect raw unresolved-selection, runtime-disclosure and timing-scope evidence.

    Timing evidence is recomputed from the stored P5.1 index rows, not trusted from a
    self-declared summary flag. Probability evidence is recomputed from stored values.
    """
    selector = analysis.get('p5_4_selectorSeparation') or {}
    behavior = analysis.get('p5_2_behaviorSelection') or {}
    effect = analysis.get('p5_3_effectBindings') or {}
    motion = kickoff.get('p5_1_motionExposure') or {}
    weighted = behavior.get('weightedChoiceEvidence') or {}
    flags = {
        'p5-analysis.p5_4_selectorSeparation.runtimeClaimsMade': selector.get('runtimeClaimsMade'),
        'p5-kickoff.readiness.runtimeClaimsMade': (kickoff.get('readiness') or {}).get('runtimeClaimsMade'),
    }
    observed = (
        list(behavior.get('items') or [])
        + list(effect.get('items') or [])
        + list(kickoff.get('p5_5_vendorControls', {}).get('targets') or [])
    )
    observed_flags = [row.get('runtimeObserved') for row in observed]
    flags_complete = all(isinstance(value, bool) for value in observed_flags)
    observed_true = sum(1 for value in observed_flags if value is True)
    pairs = (index or {}).get('pairs') if isinstance(index, dict) else []
    evidence = index_timing_evidence(pairs if isinstance(pairs, list) else [], missing_paths)
    probability_fields = sorted(
        key for key in ('probabilities', 'probabilityValues', 'probabilityWeights') if weighted.get(key)
    )
    probabilities_decoded = bool(probability_fields)
    weight_values = weighted.get('weightValuesObserved') or []
    timing_present = []
    if evidence['eventRecords'] > 0:
        timing_present.extend(['eventTracks', 'payloads'])
    if evidence['eventsWithStartFrame'] > 0 or evidence['eventsWithDurationFrames'] > 0:
        timing_present.append('timestamps')
    if evidence['frameRateDecoded']:
        timing_present.append('frameRate')
    if evidence['explicitTagFields']:
        timing_present.append('tags')
    if evidence['syncSlotFields']:
        timing_present.append('syncSlots')
    if weight_values:
        timing_present.append('weightedChoices')
    if probabilities_decoded:
        timing_present.append('probabilityWeights')
    timing_present = sorted(timing_present)
    decoded_timing = {
        'indexedPairs': evidence['indexedPairs'],
        'timelinesWithDuration': evidence['timelinesWithDuration'],
        'eventRecords': evidence['eventRecords'],
        'eventsWithStartFrame': evidence['eventsWithStartFrame'],
        'eventsWithDurationFrames': evidence['eventsWithDurationFrames'],
        'frameRateDecoded': evidence['frameRateDecoded'],
        'frameRateValues': evidence['frameRateValues'],
        'probabilitiesDecoded': probabilities_decoded,
        'probabilityFields': probability_fields,
        'explicitTagFields': evidence['explicitTagFields'],
        'syncSlotFields': evidence['syncSlotFields'],
        'rawPayloadBytesDecoded': evidence['rawPayloadBytesDecoded'],
        'rawPayloadFields': evidence['rawPayloadFields'],
        'typedPayloadFields': evidence['typedPayloadFields'],
        'missingAnimsPerClipTimingDecoded': evidence['missingAnimsPerClipTimingDecoded'],
        'missingAnimsPathsIndexed': evidence['missingAnimsPathsIndexed'],
    }
    timing_limits_explicit = bool(
        evidence['indexedPairs'] > 0
        and evidence['eventRecords'] > 0
        and (evidence['eventsWithStartFrame'] > 0 or evidence['eventsWithDurationFrames'] > 0)
        and not evidence['frameRateDecoded']
        and not evidence['explicitTagFields']
        and not evidence['syncSlotFields']
        and not evidence['rawPayloadBytesDecoded']
        and not evidence['missingAnimsPerClipTimingDecoded']
        and not probabilities_decoded
    )
    rules = [
        {
            'id': 'fallback-precedence',
            'status': 'unobserved',
            'summary': 'Runtime engine fallback precedence across mismatched actor/rig/scene/workspot selectors is not directly observed offline.',
            'evidence': {
                'selectorBuckets': len(selector.get('buckets') or {}),
                'lookupPatterns': len(selector.get('lookupPatterns') or {}),
                'localOnMissPatterns': len(selector.get('localOnMissPatterns') or {}),
                'dimensions': len(selector.get('dimensions') or {}),
                'conflicts': len(selector.get('conflicts') or []),
            },
        },
        {
            'id': 'label-not-effect',
            'status': 'not-established',
            'summary': 'Resource binding roles, wrapper weights and clip labels do not establish that an effect or behavior fires in a live session.',
            'evidence': {
                'runtimeObservedFlagsComplete': flags_complete,
                'runtimeObservedTrueCount': observed_true,
                'reviewedItems': len(observed),
                'kerenzikovEventLinks': len((effect.get('kerenzikov') or {}).get('links') or []),
            },
        },
        {
            'id': 'raw-timing-limits',
            'status': 'partially-decoded',
            'summary': (
                f"{decoded_timing['indexedPairs']} smart-object pair timelines keep {decoded_timing['eventRecords']} event records "
                f"with {decoded_timing['eventsWithStartFrame']} raw startFrame values and "
                f"{decoded_timing['eventsWithDurationFrames']} raw durationFrames values plus "
                f"{decoded_timing['timelinesWithDuration']} raw timeline durations. Typed event fields are retained; "
                f"the serialized frameRate field is absent (derived for 622/622 pairs in p5-recovery.json); "
                f"{motion.get('totalMissingAnims', 0):,} missing .anims per-clip timings, "
                'weighted choice probabilities and raw event payload bytes remain undecoded.'
            ),
            'evidence': decoded_timing,
        },
    ]
    return {
        'runtimeFlags': flags,
        'runtimeObservedFlags': observed_flags,
        'timingFieldsPresent': timing_present,
        'decodedTiming': decoded_timing,
        'timingLimitsExplicit': timing_limits_explicit,
        'rules': rules,
        'limitsCount': len(kickoff.get('limits') or []) + len(analysis.get('limits') or []),
    }


def evaluate_exit_checks(build_checks, positive_control, clip_control, cover_context, unresolved_context):
    """Return the five scoped ROADMAP.md Phase 5 exit checks with evidence-derived flags."""
    all_builds_reproduced = all(
        b['hasAll14Locations'] and b['hasAll12Targets'] and b['matchesExpectedTargets']
        for b in build_checks.values()
    )
    negative = clip_control or {}
    cover = cover_context or {}
    unresolved = unresolved_context or {}

    explicit = negative.get('explicitBindingPresent') is True
    all_explicit = negative.get('allKerenzikovBindingsExplicit') is True
    all_match_ruid = negative.get('allControlsMatchParticleRuid') is True
    particle_present = negative.get('matchingParticleTrackPresent') is True
    particle_not_used = negative.get('particleTrackNotUsedBySelector') is True
    count_ok = negative.get('checkedKerenzikovControls') == EXPECTED_KERENZIKOV_CONTROL_COUNT
    controls_list = negative.get('controls')
    if controls_list is None:
        controls_list_ok = True
        all_match_ruid_ok = negative.get('allControlsMatchParticleRuid', True) is True
    else:
        controls_list_ok = (
            isinstance(controls_list, list)
            and len(controls_list) == EXPECTED_KERENZIKOV_CONTROL_COUNT
            and all(
                isinstance(row, dict)
                and row.get('explicitBindingPresent') is True
                and row.get('matchesParticleRuid') is True
                for row in controls_list
            )
        )
        all_match_ruid_ok = all_match_ruid
    particle_used = particle_present and not particle_not_used
    label_alone_establishes = not (
        explicit and all_explicit and all_match_ruid_ok and controls_list_ok
        and particle_present and particle_not_used
    )
    negative_passed = bool(not label_alone_establishes and count_ok and controls_list_ok)
    negative_evidence = dict(negative)
    negative_evidence.update({
        'matchingParticleTrackSelectsEffect': particle_used,
        'clipLabelAloneEstablishesEffect': label_alone_establishes,
    })

    cover_passed = bool(
        cover.get('study') == 'RE_COVER'
        and str(cover.get('path') or '').lower().endswith('cover_action.csv')
        and cover.get('coverRows') == EXPECTED_COVER_ROWS
        and cover.get('primaryControllers') == EXPECTED_COVER_CONTROLLERS
        and cover.get('exoControllers') == EXPECTED_COVER_EXO_CONTROLLERS
        and cover.get('exoCoverRows') == EXPECTED_COVER_EXO_ROWS
        and cover.get('kickoffCategory') == 'cover-action-csv'
        and cover.get('analysisCategory') == 'cover-action-csv-separate'
        and cover.get('kickoffFlag') is True
        and cover.get('analysisFlag') is True
    )

    runtime_flags = unresolved.get('runtimeFlags')
    runtime_flags = runtime_flags if isinstance(runtime_flags, dict) else {}
    runtime_flags_all_false = bool(runtime_flags) and all(
        value is False for value in runtime_flags.values()
    )
    observed_flags = unresolved.get('runtimeObservedFlags')
    observed_is_list = isinstance(observed_flags, list)
    observed_complete = bool(
        observed_is_list and observed_flags and all(isinstance(value, bool) for value in observed_flags)
    )
    observed_true = sum(1 for value in observed_flags if value is True) if observed_is_list else 0
    runtime_claims_made = (not runtime_flags_all_false) or observed_true > 0
    timing = unresolved.get('timingFieldsPresent')
    timing_fields_present = timing if isinstance(timing, list) else None
    decoded_timing = unresolved.get('decodedTiming')
    decoded_timing = decoded_timing if isinstance(decoded_timing, dict) else {}
    timing_limits_explicit = unresolved.get('timingLimitsExplicit') is True
    timing_scope_ok = bool(
        timing_limits_explicit
        and decoded_timing.get('indexedPairs', 0) > 0
        and decoded_timing.get('eventRecords', 0) > 0
        and decoded_timing.get('frameRateDecoded') is False
        and decoded_timing.get('probabilitiesDecoded') is False
        and decoded_timing.get('rawPayloadBytesDecoded') is False
        and decoded_timing.get('missingAnimsPerClipTimingDecoded') is False
    )
    rules = unresolved.get('rules')
    rules = rules if isinstance(rules, list) else []
    limits_count = unresolved.get('limitsCount')

    unresolved_passed = bool(
        runtime_flags_all_false
        and observed_complete
        and observed_true == 0
        and timing_scope_ok
        and len(rules) >= 3
        and isinstance(limits_count, int)
        and limits_count >= 3
    )
    scan = positive_control.get('coveredControlScan') if isinstance(positive_control, dict) else None
    scan_is_dict = isinstance(scan, dict)
    scan_total = scan.get('total') if scan_is_dict else None
    scan_present = scan.get('resolvedPresent') if scan_is_dict else None
    scan_absent = scan.get('resolvedAbsent') if scan_is_dict else None
    scan_no_target = scan.get('noTarget') if scan_is_dict else None
    scan_ints = all(
        isinstance(v, int) and not isinstance(v, bool)
        for v in (scan_total, scan_present, scan_absent, scan_no_target)
    )
    counts_consistent = bool(
        scan_ints
        and scan_total > 0
        and scan_total == scan_present + scan_absent + scan_no_target
    )
    no_resolved_absent = bool(scan_ints and scan_absent == 0)
    meets_min_present = bool(scan_ints and scan_present >= EXPECTED_MIN_COVERED_CONTROL_PRESENT)
    scan_gate_passed = bool(counts_consistent and no_resolved_absent and meets_min_present)

    return {
        'reproduce14LocationsFor12TargetsPerBuild': {
            'passed': all_builds_reproduced and set(build_checks.keys()) == set(EXPECTED_BUILDS),
            'builds': sorted(build_checks.keys()),
            'expectedLocationsPerBuild': EXPECTED_VENDOR_LOCATIONS,
            'expectedTargetsPerBuild': EXPECTED_VENDOR_TARGETS,
        },
        'positiveEventControlPresentTarget': {
            'passed': bool(
                positive_control
                and positive_control.get('hasEvents')
                and positive_control.get('tier') == 'covered-control'
                and positive_control.get('resolvedTargetKey')
                and positive_control.get('resolvedTargetPresent') is True
                and isinstance(positive_control.get('resolvedTargetSid'), int)
                and not isinstance(positive_control.get('resolvedTargetSid'), bool)
                and isinstance(positive_control.get('resolvedTargetOrdinal'), int)
                and not isinstance(positive_control.get('resolvedTargetOrdinal'), bool)
                and scan_gate_passed
            ),
            'controlKey': positive_control.get('key') if positive_control else None,
            'controlPath': positive_control.get('path') if positive_control else None,
            'requestedKeyPresentInProviders': positive_control.get('requestedKeyPresentInProviders') if positive_control else None,
            'resolvedTargetKey': positive_control.get('resolvedTargetKey') if positive_control else None,
            'resolvedTargetPath': positive_control.get('resolvedTargetPath') if positive_control else None,
            'resolvedTargetPresent': bool(positive_control.get('resolvedTargetPresent')) if positive_control else False,
            'resolvedTargetSid': positive_control.get('resolvedTargetSid') if positive_control else None,
            'resolvedTargetOrdinal': positive_control.get('resolvedTargetOrdinal') if positive_control else None,
            'eventCount': positive_control.get('eventCount', 0) if positive_control else 0,
            'coveredControlScan': scan,
            'scanGate': {
                'minResolvedPresent': EXPECTED_MIN_COVERED_CONTROL_PRESENT,
                'countsConsistent': counts_consistent,
                'noResolvedAbsent': no_resolved_absent,
                'meetsMinResolvedPresent': meets_min_present,
                'passed': scan_gate_passed,
            },
        },
        'clipLabelAloneCannotEstablishEffect': {
            'passed': negative_passed,
            'rule': 'Matching clip labels alone never establish an effect request; explicit event/resource bindings are required.',
            'negativeControl': negative_evidence,
        },
        'coverRecordAndMissingCsvKeptSeparate': {
            'passed': cover_passed,
            'checkKind': 'regression-pin',
            'note': 'Regression pin for pinned stock251 RE_COVER counts; not a general proof across arbitrary inputs.',
            'missingCsvKey': COVER_CSV_KEY,
            'context': cover,
            'expected': {
                'study': 'RE_COVER',
                'coverRows': EXPECTED_COVER_ROWS,
                'primaryControllers': EXPECTED_COVER_CONTROLLERS,
                'exoControllers': EXPECTED_COVER_EXO_CONTROLLERS,
                'exoCoverRows': EXPECTED_COVER_EXO_ROWS,
            },
        },
        'unresolvedSelectionRulesAndRuntimeExplicit': {
            'passed': unresolved_passed,
            'runtimeClaimsMade': runtime_claims_made,
            'runtimeFlags': runtime_flags,
            'runtimeFlagsAllFalse': runtime_flags_all_false,
            'runtimeObservedFlagsComplete': observed_complete,
            'runtimeObservedTrueCount': observed_true,
            'timingFieldsPresent': timing_fields_present,
            'decodedTiming': decoded_timing,
            'timingLimitsExplicit': timing_limits_explicit,
            'timingScopeOk': timing_scope_ok,
            'documentedRules': len(rules),
            'rules': rules,
        },
    }
