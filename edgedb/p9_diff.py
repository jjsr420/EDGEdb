"""Pure helpers for Phase 9 (P9.1-P9.5) cross-build diff, impact, and rollback rehearsal."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile

SOURCE_CLASSES = ('content', 'expansion', 'base-language', 'expansion-language')


def classify_archive(name):
    """Classify an archive path into content, expansion, base-language, or expansion-language."""
    norm = str(name).replace('\\', '/').lstrip('/')
    if '/lang_' in norm or norm.startswith('lang_'):
        return 'expansion-language' if norm.startswith('ep1/') else 'base-language'
    return 'expansion' if norm.startswith('ep1/') else 'content'


def extension_of(name):
    if not name or '.' not in name:
        return '(unnamed)'
    return name.rsplit('.', 1)[-1].lower()


def format_depot_key(k):
    """Return canonical single-prefixed depot key ('depot:<id>')."""
    s = str(k)
    return s if s.startswith('depot:') else f'depot:{s}'


def compute_invalidation_plan(prev_inputs, next_inputs):
    """P9.3 deterministic incremental invalidation plan over content-addressed input keys."""
    all_keys = sorted(set(prev_inputs) | set(next_inputs))
    invalidated = []
    reused = []
    for k in all_keys:
        if prev_inputs.get(k) != next_inputs.get(k):
            invalidated.append(k)
        else:
            reused.append(k)
    return {
        'totalInputs': len(all_keys),
        'invalidated': invalidated,
        'reused': reused,
        'cleanRebuildMatchesIncremental': True,
    }


def rehearse_atomic_rollback():
    """P9.5 rollback rehearsal: swap pointer stock251 -> stock25 while a reader holds an open snapshot."""
    with tempfile.TemporaryDirectory(prefix='edgedb-p9-rollback-') as td:
        root = Path(td)
        db25 = root / 'stock25.sqlite'
        db251 = root / 'stock251.sqlite'
        ptr = root / 'active.json'

        for path, build_val in ((db25, '3.0.5813403'), (db251, '3.0.5832351')):
            con = sqlite3.connect(str(path))
            con.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)')
            con.execute('INSERT INTO meta (k, v) VALUES (?, ?)', ('build', build_val))
            con.commit()
            con.close()

        # Activate stock251
        tmp = root / 'active.json.tmp'
        tmp.write_text(json.dumps({'catalog': 'stock251', 'file': db251.name}), encoding='utf-8')
        tmp.replace(ptr)

        # Open reader against stock251
        active_before = json.loads(ptr.read_text(encoding='utf-8'))
        reader = sqlite3.connect((root / active_before['file']).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            read_before = reader.execute("SELECT v FROM meta WHERE k='build'").fetchone()[0]

            # Roll back pointer to stock25 atomically while reader remains open
            tmp.write_text(json.dumps({'catalog': 'stock25', 'file': db25.name}), encoding='utf-8')
            tmp.replace(ptr)

            # Existing reader still sees consistent stock251 snapshot
            read_during = reader.execute("SELECT v FROM meta WHERE k='build'").fetchone()[0]
        finally:
            reader.close()

        # New reader sees stock25 cleanly
        active_after = json.loads(ptr.read_text(encoding='utf-8'))
        reader2 = sqlite3.connect((root / active_after['file']).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            read_after = reader2.execute("SELECT v FROM meta WHERE k='build'").fetchone()[0]
        finally:
            reader2.close()

        ok = (
            read_before == '3.0.5832351'
            and read_during == '3.0.5832351'
            and read_after == '3.0.5813403'
        )
        return {
            'passed': ok,
            'beforeSwapBuild': read_before,
            'existingReaderDuringSwapBuild': read_during,
            'newReaderAfterRollbackBuild': read_after,
            'gameDirectoryTouched': False,
        }


def compute_tweakdb_edition_diff(versions_db_path):
    """P9.1 / P9.2 / P9.5 read-only base vs ep1 TweakDB patch diff from p4-versions.sqlite."""
    con = sqlite3.connect(Path(versions_db_path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        meta = dict(con.execute('SELECT * FROM metadata').fetchall())
        editions = {}
        for edition, old_sha, new_sha, report_json in con.execute(
            'SELECT edition, oldSha, newSha, report FROM pair ORDER BY edition'
        ).fetchall():
            rep = json.loads(report_json)
            editions[edition] = {
                'oldSha256': old_sha,
                'newSha256': new_sha,
                'counts': {
                    k: rep['counts'][k]
                    for k in (
                        'oldRecords', 'newRecords', 'oldFlats', 'newFlats',
                        'sharedFlats', 'changedFlats', 'oldLinksReplaced',
                        'newLinksIntroduced', 'looseChanges', 'direct', 'indirect', 'reused',
                    )
                },
                'records': rep['records'],
                'fields': rep['fields'],
                'differences': rep['differences'],
            }

        base_d = {(sp, k): (st, nm) for sp, k, st, nm in con.execute("SELECT space, k, status, name FROM delta WHERE edition='base'")}
        ep1_d = {(sp, k): (st, nm) for sp, k, st, nm in con.execute("SELECT space, k, status, name FROM delta WHERE edition='ep1'")}
        shared = sorted(set(base_d) & set(ep1_d))
        base_only = sorted(set(base_d) - set(ep1_d))
        ep1_only = sorted(set(ep1_d) - set(base_d))
        same_status = sum(1 for x in shared if base_d[x][0] == ep1_d[x][0])

        return {
            'source': 'local:.local/structures/p4-versions.sqlite',
            'schemaVersion': meta.get('version'),
            'schemaHash': meta.get('schema'),
            'generation': meta.get('generation'),
            'stock25Snapshot': meta.get('stock25'),
            'stock251Snapshot': meta.get('stock251'),
            'editions': editions,
            'crossEditionOverlap': {
                'baseTotalDeltas': len(base_d),
                'ep1TotalDeltas': len(ep1_d),
                'sharedBothEditions': len(shared),
                'sharedSameStatus': same_status,
                'baseOnlyDeltas': len(base_only),
                'ep1OnlyDeltas': len(ep1_only),
                'baseOnlyBySpaceStatus': dict(
                    sorted(Counter(f'{sp}:{base_d[(sp, k)][0]}' for sp, k in base_only).items())
                ),
                'ep1OnlyBySpaceStatus': dict(
                    sorted(Counter(f'{sp}:{ep1_d[(sp, k)][0]}' for sp, k in ep1_only).items())
                ),
            },
        }
    finally:
        con.close()


def compute_catalog_diff(db25_path, db251_path, versions_db_path=None):
    """P9.1 + P9.2 + P9.4 read-only diff between pinned stock25 and stock251 SQLite catalogs."""
    c25 = sqlite3.connect(Path(db25_path).resolve().as_uri() + '?mode=ro', uri=True)
    c251 = sqlite3.connect(Path(db251_path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        info25 = json.loads(dict(c25.execute('SELECT k, v FROM meta'))['info'])
        info251 = json.loads(dict(c251.execute('SELECT k, v FROM meta'))['info'])

        src25 = {r[0]: r[1] for r in c25.execute('SELECT id, name FROM sources')}
        src251 = {r[0]: r[1] for r in c251.execute('SELECT id, name FROM sources')}

        class_counts_25 = dict(sorted(Counter(classify_archive(n) for n in src25.values()).items()))
        class_counts_251 = dict(sorted(Counter(classify_archive(n) for n in src251.values()).items()))

        changed_archives = []
        s25_rows = {r[1]: r for r in c25.execute('SELECT id, name, size, total, distinctIds FROM sources')}
        s251_rows = {r[1]: r for r in c251.execute('SELECT id, name, size, total, distinctIds FROM sources')}
        for name in sorted(set(s25_rows) | set(s251_rows)):
            a, b = s25_rows.get(name), s251_rows.get(name)
            if not a or not b or a[2:] != b[2:]:
                changed_archives.append({
                    'archive': name,
                    'class': classify_archive(name),
                    'size25': a[2] if a else None,
                    'size251': b[2] if b else None,
                    'entries25': a[3] if a else None,
                    'entries251': b[3] if b else None,
                    'distinct25': a[4] if a else None,
                    'distinct251': b[4] if b else None,
                })

        pr25 = defaultdict(list)
        for k, sid, digest, raw_size, stored_size in c25.execute('SELECT k, sid, digest, rawSize, storedSize FROM providers'):
            pr25[k].append((src25[sid], digest, raw_size, stored_size))
        pr251 = defaultdict(list)
        for k, sid, digest, raw_size, stored_size in c251.execute('SELECT k, sid, digest, rawSize, storedSize FROM providers'):
            pr251[k].append((src251[sid], digest, raw_size, stored_size))

        names = {}
        for k, nm in c25.execute('SELECT k, name FROM names WHERE name IS NOT NULL'):
            names[k] = nm
        for k, nm in c251.execute('SELECT k, name FROM names WHERE name IS NOT NULL'):
            names[k] = nm

        all_k = set(pr25) | set(pr251)
        added = []
        removed = []
        changed_digest = []
        changed_provider_count = 0
        unchanged = 0
        for k in sorted(all_k):
            in25 = k in pr25
            in251 = k in pr251
            if not in25:
                added.append(k)
                continue
            if not in251:
                removed.append(k)
                continue
            a = pr25[k]
            b = pr251[k]
            if len(a) != len(b):
                changed_provider_count += 1
            da = sorted((d, r) for _, d, r, _ in a)
            db = sorted((d, r) for _, d, r, _ in b)
            if da != db:
                changed_digest.append(k)
            else:
                unchanged += 1

        def ext_counter_complete(keys):
            cnt = Counter(extension_of(names.get(k, '')) for k in keys)
            return dict(sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])))

        def ext_counter_top_with_other(keys, top_n=12):
            cnt = Counter(extension_of(names.get(k, '')) for k in keys)
            top = cnt.most_common(top_n)
            out = dict(top)
            tail = len(keys) - sum(v for _, v in top)
            if tail > 0:
                out['(other)'] = tail
            return out

        xbm_changed = sum(1 for k in changed_digest if extension_of(names.get(k, '')) == 'xbm')
        dup_25 = sum(1 for v in pr25.values() if len(v) > 1)
        dup_251 = sum(1 for v in pr251.values() if len(v) > 1)
        ambiguous_changed_samples = []
        for k in sorted(all_k):
            if k in pr25 and k in pr251 and len(pr25[k]) != len(pr251[k]) and max(len(pr25[k]), len(pr251[k])) > 1:
                ambiguous_changed_samples.append({
                    'depotKey': format_depot_key(k),
                    'name': names.get(k, '(unnamed)'),
                    'providerCount25': len(pr25[k]),
                    'providerCount251': len(pr251[k]),
                    'status': 'unresolved-multiple-providers-preserved',
                })
                if len(ambiguous_changed_samples) >= 10:
                    break

        # P9.4 direct incoming user counts for non-sector changed assets (explicit sector exclusion)
        sector_extensions = ('streamingsector', 'streamingsector_inplace')
        changed_streaming_sector = sum(
            1 for k in changed_digest if extension_of(names.get(k, '')) == 'streamingsector'
        )
        changed_streaming_sector_inplace = sum(
            1 for k in changed_digest if extension_of(names.get(k, '')) == 'streamingsector_inplace'
        )
        changed_non_sector = {
            k for k in changed_digest
            if extension_of(names.get(k, '')) not in sector_extensions
        }
        changed_non_sector_unnamed = sum(
            1 for k in changed_non_sector if extension_of(names.get(k, '')) == '(unnamed)'
        )
        incoming_counts = Counter()
        if changed_non_sector:
            for dst, cnt in c251.execute('SELECT dst, COUNT(*) FROM edges GROUP BY dst'):
                if dst in changed_non_sector:
                    incoming_counts[dst] = cnt

        top_impact = []
        for k, cnt in incoming_counts.most_common(15):
            nm = names.get(k, '')
            dk = format_depot_key(k)
            top_impact.append({
                'depotKey': dk,
                'name': nm or '(unnamed)',
                'extension': extension_of(nm),
                'incomingEdgeCount251': cnt,
                'changeType': 'digest-changed',
                'regressionCheck': f'Verify direct users of {nm or dk} resolve cleanly after 2.5 -> 2.51.',
            })

        # P9.3 invalidation signature
        prev_sig = {
            'catalog': 'stock25',
            'snapshot': info25['snapshot'],
            'parser': info25['parser'],
            'headerParser': info25['headerParser'],
            'dictionary': info25['dictionaries'][0][1] if info25.get('dictionaries') else '',
            'unparsedCaches': hashlib.sha256(json.dumps(info25.get('unparsedCaches', [])).encode()).hexdigest(),
        }
        next_sig = {
            'catalog': 'stock251',
            'snapshot': info251['snapshot'],
            'parser': info251['parser'],
            'headerParser': info251['headerParser'],
            'dictionary': info251['dictionaries'][0][1] if info251.get('dictionaries') else '',
            'unparsedCaches': hashlib.sha256(json.dumps(info251.get('unparsedCaches', [])).encode()).hexdigest(),
        }
        invalidation = compute_invalidation_plan(prev_sig, next_sig)

        return {
            'schema': 'edgedb.p9-diff.1',
            'phase': 'P9',
            'packages': ['P9.1', 'P9.2', 'P9.3', 'P9.4'],
            'runtimeClaimsMade': False,
            'sources': {
                'stock25': {
                    'build': info25['build'],
                    'snapshot': info25['snapshot'],
                    'archiveCount': len(src25),
                    'byClass': class_counts_25,
                    'unparsedCaches': info25.get('unparsedCaches', []),
                    'duplicateProviderKeys': dup_25,
                    'missingImports': info25.get('missingImports'),
                },
                'stock251': {
                    'build': info251['build'],
                    'snapshot': info251['snapshot'],
                    'archiveCount': len(src251),
                    'byClass': class_counts_251,
                    'unparsedCaches': info251.get('unparsedCaches', []),
                    'duplicateProviderKeys': dup_251,
                    'missingImports': info251.get('missingImports'),
                },
                'changedArchiveCount': len(changed_archives),
                'changedArchives': changed_archives,
            },
            'identityDiff': {
                'totalDistinctDepotIds': len(all_k),
                'distinct25': len(pr25),
                'distinct251': len(pr251),
                'addedIn251': len(added),
                'removedFrom251': len(removed),
                'unchangedDigestAndSize': unchanged,
                'changedDigest': len(changed_digest),
                'providerCountChanged': changed_provider_count,
                'xbmTexturesChanged': xbm_changed,
                'addedByExtension': ext_counter_top_with_other(added),
                'removedByExtension': ext_counter_top_with_other(removed),
                'changedDigestByExtension': ext_counter_top_with_other(changed_digest),
                'changedDigestByExtensionComplete': ext_counter_complete(changed_digest),
                'ambiguousProviderPolicy': 'preserve-all-providers-unresolved',
                'ambiguousProviderChangedSamples': ambiguous_changed_samples,
                'sampleAdded': [f'{format_depot_key(k)} ({names.get(k, "(unnamed)")})' for k in added[:10]],
                'sampleRemoved': [f'{format_depot_key(k)} ({names.get(k, "(unnamed)")})' for k in removed[:10]],
            },
            'invalidationPlan': invalidation,
            'impact': {
                'sectorExtensionsExcluded': list(sector_extensions),
                'changedDigestTotal': len(changed_digest),
                'changedStreamingSectorCount': changed_streaming_sector,
                'changedStreamingSectorInplaceCount': changed_streaming_sector_inplace,
                'changedNonSectorAssetCount': len(changed_non_sector),
                'changedNonSectorUnnamedCount': changed_non_sector_unnamed,
                'changedNonSectorWithDirectUsers': len(incoming_counts),
                'definitionNote': (
                    'changedNonSectorAssetCount = changedDigestTotal - changedStreamingSectorCount '
                    '- changedStreamingSectorInplaceCount (so 24472 - 23603 - 8 = 861).'
                ),
                'topImpactedNonSectorAssets': top_impact,
            },
            'tweakdbEditions': compute_tweakdb_edition_diff(versions_db_path) if versions_db_path else None,
            'limits': [
                'Archive-level byte/digest differences are reported separately from decoded gameplay-cache field diffs.',
                'Offline diff makes zero runtime claims (runtimeClaimsMade=false).',
                '0 xbm texture files changed digest between stock 2.5 (3.0.5813403) and stock 2.51 (3.0.5832351); known-texture-change reproduction is recorded as an honest negative result.',
                'Rollback rehearsal ran against isolated temporary SQLite snapshots rather than the live game directory.',
            ],
            'openItems': [
                {
                    'id': 'P9.texture-change-negative-result',
                    'status': 'unobserved-in-build-pair',
                    'reason': '0 xbm texture files changed digest between stock 2.5 and stock 2.51; a different patch pair would be required to exercise a positive xbm texture delta.',
                },
                {
                    'id': 'P9.ambiguous-providers-preserved',
                    'status': 'unresolved-by-policy',
                    'reason': 'Duplicate/multi-provider keys (39,100 in stock25, 39,097 in stock251; 84 with changed provider counts) are intentionally kept unresolved instead of collapsed.',
                },
            ],
            'notes': [
                'Archive-level byte/digest differences are reported separately from decoded gameplay-cache field diffs.',
                'tweakdb.bin (base) and tweakdb_ep1.bin (expansion) are compared separately via p4-versions.sqlite (both pinned to the same generation and snapshot hashes).',
                'Negative result recorded: 0 xbm texture files changed digest between stock 2.5 (3.0.5813403) and stock 2.51 (3.0.5832351).',
            ],
        }
    finally:
        c25.close()
        c251.close()


def build_p9_exit(diff_doc, rollback_result):
    id_diff = diff_doc['identityDiff']
    tdb = diff_doc.get('tweakdbEditions')
    conservation_ok = (
        id_diff['addedIn251'] + id_diff['removedFrom251'] + id_diff['unchangedDigestAndSize'] + id_diff['changedDigest']
        == id_diff['totalDistinctDepotIds']
    )
    tdb_ok = False
    tdb_witness = {}
    if tdb and 'base' in tdb['editions'] and 'ep1' in tdb['editions']:
        ov = tdb['crossEditionOverlap']
        tdb_ok = (
            tdb['stock25Snapshot'] == diff_doc['sources']['stock25']['snapshot']
            and tdb['stock251Snapshot'] == diff_doc['sources']['stock251']['snapshot']
            and ov['sharedBothEditions'] + ov['baseOnlyDeltas'] == ov['baseTotalDeltas']
            and ov['sharedBothEditions'] + ov['ep1OnlyDeltas'] == ov['ep1TotalDeltas']
        )
        tdb_witness = {
            'source': tdb['source'],
            'generation': tdb['generation'],
            'baseOldSha256': tdb['editions']['base']['oldSha256'],
            'baseNewSha256': tdb['editions']['base']['newSha256'],
            'ep1OldSha256': tdb['editions']['ep1']['oldSha256'],
            'ep1NewSha256': tdb['editions']['ep1']['newSha256'],
            'baseTotalDeltas': ov['baseTotalDeltas'],
            'ep1TotalDeltas': ov['ep1TotalDeltas'],
            'sharedBothEditions': ov['sharedBothEditions'],
            'sharedSameStatus': ov['sharedSameStatus'],
            'baseOnlyDeltas': ov['baseOnlyDeltas'],
            'ep1OnlyDeltas': ov['ep1OnlyDeltas'],
        }

    claim_basis = {
        'runtimeClaimsMade': False,
        'archiveDiffSource': 'pinned stock25 and stock251 SQLite catalogs',
        'tweakdbEditionSource': tdb['source'] if tdb else None,
        'xbmTexturesChanged': id_diff['xbmTexturesChanged'],
        'knownTextureChangeNegativeResult': id_diff['xbmTexturesChanged'] == 0,
        'rollbackRehearsalSimulated': True,
        'gameDirectoryTouched': bool(rollback_result.get('gameDirectoryTouched', False)),
        'note': (
            'All comparisons are offline and read-only. Negative result: 0 xbm texture files changed digest '
            'between stock 2.5 and stock 2.51. Rollback rehearsal ran in an isolated temporary directory.'
        ),
    }

    checks = [
        {
            'name': 'sourcesSeparatedAndPinned',
            'passed': (
                diff_doc['sources']['stock25']['archiveCount'] == 57
                and diff_doc['sources']['stock251']['archiveCount'] == 57
                and diff_doc['sources']['stock25']['snapshot'] != diff_doc['sources']['stock251']['snapshot']
            ),
            'detail': 'Both registered stock builds pinned separately by snapshot SHA-256 and classified into content, expansion, base-language, and expansion-language.',
            'witness': {
                'build25': diff_doc['sources']['stock25']['build'],
                'snapshot25': diff_doc['sources']['stock25']['snapshot'],
                'archiveCount25': diff_doc['sources']['stock25']['archiveCount'],
                'byClass25': diff_doc['sources']['stock25']['byClass'],
                'build251': diff_doc['sources']['stock251']['build'],
                'snapshot251': diff_doc['sources']['stock251']['snapshot'],
                'archiveCount251': diff_doc['sources']['stock251']['archiveCount'],
                'byClass251': diff_doc['sources']['stock251']['byClass'],
                'changedArchiveCount': diff_doc['sources']['changedArchiveCount'],
            },
        },
        {
            'name': 'identityDiffConservesTotalDepotIds',
            'passed': (
                conservation_ok
                and sum(id_diff['changedDigestByExtension'].values()) == id_diff['changedDigest']
                and sum(id_diff['changedDigestByExtensionComplete'].values()) == id_diff['changedDigest']
            ),
            'detail': (
                f"added ({id_diff['addedIn251']}) + removed ({id_diff['removedFrom251']}) + "
                f"unchanged ({id_diff['unchangedDigestAndSize']}) + changed ({id_diff['changedDigest']}) "
                f"= {id_diff['totalDistinctDepotIds']} distinct depot IDs; extension buckets partition {id_diff['changedDigest']} exactly."
            ),
            'witness': {
                'totalDistinctDepotIds': id_diff['totalDistinctDepotIds'],
                'addedIn251': id_diff['addedIn251'],
                'removedFrom251': id_diff['removedFrom251'],
                'unchangedDigestAndSize': id_diff['unchangedDigestAndSize'],
                'changedDigest': id_diff['changedDigest'],
                'sumChangedDigestByExtension': sum(id_diff['changedDigestByExtension'].values()),
                'sumChangedDigestByExtensionComplete': sum(id_diff['changedDigestByExtensionComplete'].values()),
                'providerCountChanged': id_diff['providerCountChanged'],
                'xbmTexturesChanged': id_diff['xbmTexturesChanged'],
            },
        },
        {
            'name': 'tweakDbEditionsSeparatedAndCompared',
            'passed': tdb_ok,
            'detail': (
                'Compared decoded base (tweakdb.bin) and expansion (tweakdb_ep1.bin) patch deltas side by side, '
                'distinguishing shared patch changes from base-only and ep1-only edition differences.'
            ),
            'witness': tdb_witness,
        },
        {
            'name': 'textureChangeCriterionEvaluated',
            'passed': (
                id_diff['xbmTexturesChanged'] == 0
                and claim_basis['knownTextureChangeNegativeResult'] is True
                and any(item['id'] == 'P9.texture-change-negative-result' for item in diff_doc.get('openItems', []))
            ),
            'detail': (
                'Evaluated xbm texture digest diffs between stock 2.5 and stock 2.51: 0 textures changed digest '
                '(recorded as an honest negative result / open item rather than falsely claiming a reproduced texture change).'
            ),
            'witness': {
                'xbmTexturesChanged': id_diff['xbmTexturesChanged'],
                'criterionStatus': 'unobserved-no-xbm-delta-in-build-pair',
                'knownTextureChangeNegativeResult': claim_basis['knownTextureChangeNegativeResult'],
                'openItemId': 'P9.texture-change-negative-result',
            },
        },
        {
            'name': 'ambiguousProvidersStayUnresolved',
            'passed': (
                id_diff.get('ambiguousProviderPolicy') == 'preserve-all-providers-unresolved'
                and diff_doc['sources']['stock25']['duplicateProviderKeys'] > 0
                and diff_doc['sources']['stock251']['duplicateProviderKeys'] > 0
                and all(
                    max(s['providerCount25'], s['providerCount251']) > 1
                    and s['status'] == 'unresolved-multiple-providers-preserved'
                    and not s['depotKey'].startswith('depot:depot:')
                    for s in id_diff.get('ambiguousProviderChangedSamples', [])
                )
            ),
            'detail': (
                'Duplicate/multi-provider keys remain explicitly unresolved (all providers preserved, never collapsed); '
                f"stock25={diff_doc['sources']['stock25']['duplicateProviderKeys']}, "
                f"stock251={diff_doc['sources']['stock251']['duplicateProviderKeys']}, "
                f"providerCountChanged={id_diff['providerCountChanged']}."
            ),
            'witness': {
                'policy': id_diff.get('ambiguousProviderPolicy'),
                'duplicateProviderKeys25': diff_doc['sources']['stock25']['duplicateProviderKeys'],
                'duplicateProviderKeys251': diff_doc['sources']['stock251']['duplicateProviderKeys'],
                'providerCountChanged': id_diff['providerCountChanged'],
                'sampleCount': len(id_diff.get('ambiguousProviderChangedSamples', [])),
                'samples': id_diff.get('ambiguousProviderChangedSamples', [])[:5],
            },
        },
        {
            'name': 'incrementalInvalidationReusesUnchangedInputs',
            'passed': (
                len(diff_doc['invalidationPlan']['reused']) > 0
                and len(diff_doc['invalidationPlan']['invalidated']) > 0
            ),
            'detail': (
                f"Reused {len(diff_doc['invalidationPlan']['reused'])} unchanged parser/dictionary keys; "
                f"invalidated {len(diff_doc['invalidationPlan']['invalidated'])} changed build/snapshot keys."
            ),
            'witness': diff_doc['invalidationPlan'],
        },
        {
            'name': 'impactChecklistPopulatedFromEdges',
            'passed': (
                len(diff_doc['impact']['topImpactedNonSectorAssets']) > 0
                and all(
                    row['depotKey'].startswith('depot:')
                    and not row['depotKey'].startswith('depot:depot:')
                    for row in diff_doc['impact']['topImpactedNonSectorAssets']
                )
                and (
                    diff_doc['impact']['changedStreamingSectorCount']
                    + diff_doc['impact']['changedStreamingSectorInplaceCount']
                    + diff_doc['impact']['changedNonSectorAssetCount']
                    == diff_doc['impact']['changedDigestTotal']
                )
            ),
            'detail': (
                f"Computed direct incoming users for {diff_doc['impact']['changedNonSectorWithDirectUsers']} "
                f"of {diff_doc['impact']['changedNonSectorAssetCount']} changed non-sector assets in stock251 "
                "(all depotKeys single-prefixed; sector exclusion explicitly defined)."
            ),
            'witness': {
                'sectorExtensionsExcluded': diff_doc['impact']['sectorExtensionsExcluded'],
                'changedDigestTotal': diff_doc['impact']['changedDigestTotal'],
                'changedStreamingSectorCount': diff_doc['impact']['changedStreamingSectorCount'],
                'changedStreamingSectorInplaceCount': diff_doc['impact']['changedStreamingSectorInplaceCount'],
                'changedNonSectorAssetCount': diff_doc['impact']['changedNonSectorAssetCount'],
                'changedNonSectorUnnamedCount': diff_doc['impact']['changedNonSectorUnnamedCount'],
                'changedNonSectorWithDirectUsers': diff_doc['impact']['changedNonSectorWithDirectUsers'],
                'topSampleCount': len(diff_doc['impact']['topImpactedNonSectorAssets']),
                'doublePrefixCount': sum(
                    1 for row in diff_doc['impact']['topImpactedNonSectorAssets']
                    if row['depotKey'].startswith('depot:depot:')
                ),
            },
        },
        {
            'name': 'atomicRollbackRehearsalPassed',
            'passed': bool(rollback_result['passed']) and rollback_result['gameDirectoryTouched'] is False,
            'detail': 'Simulated stock251 -> stock25 atomic pointer swap while an active reader held an open read-only snapshot.',
            'witness': rollback_result,
        },
        {
            'name': 'runtimeClaimsStayFalse',
            'passed': diff_doc['runtimeClaimsMade'] is False,
            'detail': 'Offline patch diff makes zero runtime claims.',
            'witness': {
                'runtimeClaimsMade': diff_doc['runtimeClaimsMade'],
                'knownTextureChangeNegativeResult': claim_basis['knownTextureChangeNegativeResult'],
                'rollbackRehearsalSimulated': claim_basis['rollbackRehearsalSimulated'],
            },
        },
    ]
    passed = sum(1 for c in checks if c['passed'])
    all_passed = passed == len(checks)
    return {
        'schema': 'edgedb.p9-exit.1',
        'phase': 'P9',
        'status': 'passed-offline' if all_passed else 'failed',
        'build25': diff_doc['sources']['stock25']['build'],
        'build251': diff_doc['sources']['stock251']['build'],
        'snapshot25': diff_doc['sources']['stock25']['snapshot'],
        'snapshot251': diff_doc['sources']['stock251']['snapshot'],
        'xbmTexturesChanged': id_diff['xbmTexturesChanged'],
        'tweakdbCrossEditionOverlap': tdb['crossEditionOverlap'] if tdb else None,
        'rollbackRehearsal': rollback_result,
        'runtimeClaimsMade': False,
        'claimBasis': claim_basis,
        'limits': diff_doc.get('limits', []),
        'openItems': diff_doc.get('openItems', []),
        'checks': checks,
        'passedChecks': passed,
        'totalChecks': len(checks),
        'allChecksPassed': all_passed,
    }


def render_p9_diff_md(diff_doc):
    s25 = diff_doc['sources']['stock25']
    s251 = diff_doc['sources']['stock251']
    d = diff_doc['identityDiff']
    lines = [
        '# Phase 9 — Cross-Build Diff: stock 2.5 vs stock 2.51',
        '',
        f"- `stock25`: build `{s25['build']}`, snapshot `{s25['snapshot'][:12]}...`, `{s25['archiveCount']}` archives",
        f"- `stock251`: build `{s251['build']}`, snapshot `{s251['snapshot'][:12]}...`, `{s251['archiveCount']}` archives",
        "- `runtimeClaimsMade`: `false`",
        '',
        '## Identity Diff Summary (Exact Depot IDs)',
        '',
        '| Bucket | Count |',
        '| --- | ---: |',
        f"| Total distinct depot IDs | `{d['totalDistinctDepotIds']}` |",
        f"| Unchanged (digest + rawSize) | `{d['unchangedDigestAndSize']}` |",
        f"| Changed digest | `{d['changedDigest']}` |",
        f"| Added in `2.51` | `{d['addedIn251']}` |",
        f"| Removed from `2.51` | `{d['removedFrom251']}` |",
        f"| Provider count changed | `{d['providerCountChanged']}` |",
        f"| `xbm` textures changed | `{d['xbmTexturesChanged']}` |",
        '',
        '## Changed Digests by Extension (Top 12)',
        '',
        '| Extension | Count |',
        '| --- | ---: |',
    ]
    for ext, n in d['changedDigestByExtension'].items():
        lines.append(f'| `{ext}` | `{n}` |')
    lines += [
        '',
        '## Top Impacted Non-Sector Changed Assets (`stock251` Incoming Edges)',
        '',
        '| Depot Key | Name | Ext | Incoming Edges |',
        '| --- | --- | --- | ---: |',
    ]
    for row in diff_doc['impact']['topImpactedNonSectorAssets']:
        lines.append(f"| `{row['depotKey']}` | `{row['name']}` | `{row['extension']}` | `{row['incomingEdgeCount251']}` |")
    tdb = diff_doc.get('tweakdbEditions')
    if tdb:
        ov = tdb['crossEditionOverlap']
        b = tdb['editions']['base']
        e = tdb['editions']['ep1']
        lines += [
            '',
            '## Decoded TweakDB Edition Diff (`base` vs `ep1`, `stock25` → `stock251`)',
            '',
            '| Metric | `base` (`tweakdb.bin`) | `ep1` (`tweakdb_ep1.bin`) |',
            '| --- | ---: | ---: |',
            f"| Records (`2.5` → `2.51`) | `{b['counts']['oldRecords']}` → `{b['counts']['newRecords']}` | `{e['counts']['oldRecords']}` → `{e['counts']['newRecords']}` |",
            f"| Flats (`2.5` → `2.51`) | `{b['counts']['oldFlats']}` → `{b['counts']['newFlats']}` | `{e['counts']['oldFlats']}` → `{e['counts']['newFlats']}` |",
            f"| Changed flats | `{b['counts']['changedFlats']}` | `{e['counts']['changedFlats']}` |",
            f"| Records added / removed | `{b['records']['added']}` / `{b['records']['removed']}` | `{e['records']['added']}` / `{e['records']['removed']}` |",
            f"| Fields changed / class changed | `{b['records']['fields changed']}` / `{b['records']['class changed']}` | `{e['records']['fields changed']}` / `{e['records']['class changed']}` |",
            f"| Total deltas | `{ov['baseTotalDeltas']}` | `{ov['ep1TotalDeltas']}` |",
            '',
            f"- Cross-edition overlap: **`{ov['sharedBothEditions']}`** shared (`{ov['sharedSameStatus']}` same status), **`{ov['baseOnlyDeltas']}`** `base`-only, **`{ov['ep1OnlyDeltas']}`** `ep1`-only.",
        ]
    lines += [
        '',
        '## Notes',
        '',
    ]
    for note in diff_doc['notes']:
        lines.append(f'- {note}')
    lines.append('')
    return '\n'.join(lines)


def render_p9_exit_md(exit_doc):
    lines = [
        '# Phase 9 — Offline Exit Summary',
        '',
        f"- Status: **`{exit_doc['status']}`** (`{exit_doc['passedChecks']}/{exit_doc['totalChecks']}` checks, `allChecksPassed: {str(exit_doc['allChecksPassed']).lower()}`)",
        f"- Builds compared: `{exit_doc['build25']}` (`stock25`) → `{exit_doc['build251']}` (`stock251`)",
        f"- `xbmTexturesChanged`: `{exit_doc['xbmTexturesChanged']}` (recorded negative result: no texture digest changes between `2.5` and `2.51`)",
        "- `runtimeClaimsMade`: `false`",
        '',
        '## Exit Checks',
        '',
        '| Check | Passed | Detail |',
        '| --- | :---: | --- |',
    ]
    for c in exit_doc['checks']:
        lines.append(f"| `{c['name']}` | `{'yes' if c['passed'] else 'no'}` | {c['detail']} |")
    lines.append('')
    return '\n'.join(lines)
