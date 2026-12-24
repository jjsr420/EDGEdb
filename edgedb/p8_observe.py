"""Pure helpers for Phase 8.3 live-observation boundary enforcement and verification."""
import hashlib
from pathlib import Path
import struct

VALID_LABELS = ('observed', 'contradicted', 'unobserved', 'dropped', 'unmapped')
REQUIRED_MANIFEST_FIELDS = ('name', 'version', 'source', 'sha256', 'installPath', 'uninstallPath')
PLUGIN_DIRS = ('red4ext/plugins', 'r6/scripts', 'bin/x64/plugins')
ALLOWED_RECORDS = (
    'Squads.OffensiveFence',
    'Squads.DefensiveFence',
    'RTDB.SquadFenceBase',
)


def sha256_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def scan_unrecorded_plugins(game_root, recorded_paths=()):
    """Return sorted list of plugin/script files under PLUGIN_DIRS not in recorded_paths."""
    root = Path(game_root)
    recorded = {str(Path(p).resolve()).lower() for p in recorded_paths}
    found = []
    for rel in PLUGIN_DIRS:
        d = root / rel
        if not d.exists():
            continue
        for item in sorted(d.rglob('*')):
            if item.is_file():
                if str(item.resolve()).lower() not in recorded:
                    found.append(str(item.relative_to(root)).replace('\\', '/'))
    return sorted(found)


def validate_manifest(manifest):
    """Validate an instrumentation manifest before any install/attach."""
    if not isinstance(manifest, dict):
        return ['manifest must be a dict']
    errors = []
    for field in REQUIRED_MANIFEST_FIELDS:
        val = manifest.get(field)
        if not val or not isinstance(val, str):
            errors.append(f'missing or invalid manifest field: {field}')
    return errors


def read_flat_float_at(tweakdb_path, value_offset):
    """Read the 4-byte little-endian IEEE 754 float and raw hex bytes at value_offset."""
    with Path(tweakdb_path).open('rb') as fh:
        fh.seek(int(value_offset))
        raw = fh.read(4)
    if len(raw) != 4:
        raise ValueError(f'Truncated read at offset {value_offset}')
    val = struct.unpack('<f', raw)[0]
    return {'valueOffset': int(value_offset), 'rawHex': raw.hex(), 'floatValue': round(val, 6)}


def classify_squad_fence_result(results_by_record):
    """Classify the 3-record SquadFenceBase experiment per P8.2 success criteria.

    results_by_record: mapping record name -> {'flatInner': float, 'flatOuter': float, 'getterResolved': bool, 'getterValue': float|None}
    Returns (outcome_label, reason).
    """
    extra = sorted(set(results_by_record) - set(ALLOWED_RECORDS))
    if extra:
        return 'unobserved', f'stop-condition-6: extra records read: {extra}'

    off = results_by_record.get('Squads.OffensiveFence')
    dfn = results_by_record.get('Squads.DefensiveFence')
    sub = results_by_record.get('RTDB.SquadFenceBase')
    if not (off and dfn and sub):
        return 'unobserved', 'stop-condition-4: missing getter observation for one or more declared records'

    if not off.get('getterResolved') or not dfn.get('getterResolved'):
        return 'unobserved', 'inconclusive: positive control failed to resolve through typed getter'
    if off.get('getterValue') != 3.0 or dfn.get('getterValue') != 1.0:
        return 'unobserved', 'inconclusive: positive controls did not return distinct expected values (3.0 / 1.0)'

    if sub.get('getterResolved') or sub.get('flatInner') != 0.0 or sub.get('flatOuter') != 0.0:
        return 'contradicted', 'RTDB.SquadFenceBase resolved through getter or flat padding != 0.0'
    return 'observed', 'Both positives resolved (3.0, 1.0); RTDB.SquadFenceBase flat=0.0 and getter absent'
