"""P8.3 read-only live TweakDB observer for Cyberpunk 2077 2.51 (3.0.5832351).

Uses ONLY Win32 PROCESS_VM_READ | PROCESS_QUERY_INFORMATION (no injection,
no hooks, no breakpoints, no game-file edits, no save loading).
Strictly limited to the 3 declared records in planning/p8-boundary.json:
  - Squads.OffensiveFence (positive-control-high)
  - Squads.DefensiveFence (positive-control-low)
  - RTDB.SquadFenceBase   (subject-under-test)
"""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p8_observe import (  # noqa: E402
    classify_squad_fence_result,
    scan_unrecorded_plugins,
    sha256_file,
    validate_manifest,
)

PLAN = ROOT / 'planning'
BOUNDARY = PLAN / 'p8-boundary.json'
FRESH = PLAN / 'fresh-records.json'
OUT_JSON = PLAN / 'p8-observation.json'
OUT_MD = ROOT / 'docs' / 'P8_OBSERVATION.md'

TWEAKDB_SINGLETON_RVA = 0x0523A528

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
LIST_MODULES_ALL = 0x03

kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.ReadProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
kernel32.ReadProcessMemory.restype = wintypes.BOOL
psapi.EnumProcessModulesEx.argtypes = [
    wintypes.HANDLE,
    ctypes.POINTER(ctypes.c_void_p),
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
]
psapi.EnumProcessModulesEx.restype = wintypes.BOOL


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def tdb_id(name):
    b = name.encode('utf-8')
    return (len(b) << 32) | (zlib.crc32(b) & 0xFFFFFFFF)


def rpm(handle, addr, size):
    buf = ctypes.create_string_buffer(size)
    nread = ctypes.c_size_t(0)
    ok = kernel32.ReadProcessMemory(handle, ctypes.c_void_p(addr), buf, size, ctypes.byref(nread))
    if not ok or nread.value != size:
        return None
    return buf.raw


def rpm_u32(handle, addr):
    d = rpm(handle, addr, 4)
    return struct.unpack('<I', d)[0] if d else None


def rpm_i32(handle, addr):
    d = rpm(handle, addr, 4)
    return struct.unpack('<i', d)[0] if d else None


def rpm_u64(handle, addr):
    d = rpm(handle, addr, 8)
    return struct.unpack('<Q', d)[0] if d else None


def get_main_module_base(handle):
    mods = (ctypes.c_void_p * 1024)()
    needed = wintypes.DWORD(0)
    if not psapi.EnumProcessModulesEx(handle, mods, ctypes.sizeof(mods), ctypes.byref(needed), LIST_MODULES_ALL):
        return None
    return mods[0]


def lookup_record_live(handle, tdb_ptr, rec_id):
    """Mirror of Cyberpunk2077.exe RVA 0x157f2f0 (read-only)."""
    count = rpm_u32(handle, tdb_ptr + 0x60)
    buckets_count = rpm_u32(handle, tdb_ptr + 0x64)
    buckets_ptr = rpm_u64(handle, tdb_ptr + 0x58)
    nodes_ptr = rpm_u64(handle, tdb_ptr + 0x68)
    stride = rpm_u32(handle, tdb_ptr + 0x74)
    if not count or not buckets_count or not buckets_ptr or not nodes_ptr or not stride:
        return {'found': False, 'reason': 'empty-or-null-map', 'mapCount': count, 'bucketCount': buckets_count}

    target_crc = rec_id & 0xFFFFFFFF
    target_len = (rec_id >> 32) & 0xFF
    bidx = target_crc % buckets_count
    node_idx = rpm_i32(handle, buckets_ptr + bidx * 4)
    steps = 0
    while node_idx is not None and node_idx != -1 and steps < 256:
        node_addr = nodes_ptr + node_idx * stride
        raw = rpm(handle, node_addr, min(stride, 0x20))
        if not raw or len(raw) < 0x18:
            return {'found': False, 'reason': 'node-read-failed', 'steps': steps}
        nxt, stored_hash, stored_id = struct.unpack('<iIQ', raw[:16])
        if stored_hash == target_crc and (stored_id & 0xFFFFFFFF) == target_crc and ((stored_id >> 32) & 0xFF) == target_len:
            h_ptr, h_ref = struct.unpack('<QQ', raw[16:32]) if len(raw) >= 32 else (struct.unpack('<Q', raw[16:24])[0], 0)
            return {
                'found': h_ptr != 0,
                'handlePtr': hex(h_ptr),
                'refBlockPtr': hex(h_ref),
                'nodeAddr': hex(node_addr),
                'bucket': bidx,
                'steps': steps,
                'mapCount': count,
            }
        node_idx = nxt
        steps += 1
    return {'found': False, 'reason': 'not-in-map', 'bucket': bidx, 'steps': steps, 'mapCount': count}


def lookup_flat_live(handle, tdb_ptr, flat_id):
    """Mirror of Cyberpunk2077.exe RVA 0x157fa10 (read-only binary search + live float read).

    Tail at 0x157faf2..0x157fb16:
      b5 = byte[5], b6 = byte[6], b7 = byte[7] (big-endian 24-bit offset)
      voff = (b5 << 16) | (b6 << 8) | b7
      value_ptr = *(uint64_t*)(tdb_ptr + 0x00) + voff
    """
    flat_buf_base = rpm_u64(handle, tdb_ptr + 0x00)
    arr_ptr = rpm_u64(handle, tdb_ptr + 0x40)
    count = rpm_u32(handle, tdb_ptr + 0x4C)
    if not flat_buf_base or not arr_ptr or not count:
        return {'found': False, 'flatCount': count, 'flatBufBase': hex(flat_buf_base or 0)}
    target_key = (flat_id & 0xFFFFFFFFFF)
    target_crc = target_key & 0xFFFFFFFF
    target_len = (target_key >> 32) & 0xFF
    lo, hi = 0, count - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        val = rpm_u64(handle, arr_ptr + mid * 8)
        if val is None:
            return {'found': False, 'reason': 'rpm-failed', 'flatCount': count}
        mcrc = val & 0xFFFFFFFF
        mlen = (val >> 32) & 0xFF
        if (mcrc, mlen) == (target_crc, target_len):
            b5 = (val >> 40) & 0xFF
            b6 = (val >> 48) & 0xFF
            b7 = (val >> 56) & 0xFF
            voff = (b5 << 16) | (b6 << 8) | b7
            val_addr = flat_buf_base + voff
            raw16 = rpm(handle, val_addr, 16)
            vtable_ptr = struct.unpack('<Q', raw16[0:8])[0] if raw16 else None
            raw4 = raw16[8:12] if raw16 else None
            live_float = round(struct.unpack('<f', raw4)[0], 6) if raw4 else None
            return {
                'found': True,
                'index': mid,
                'entryHex': f'{val:016x}',
                'valueOffset': voff,
                'flatBufBase': hex(flat_buf_base),
                'slotAddr': hex(val_addr),
                'typeVtablePtr': hex(vtable_ptr) if vtable_ptr is not None else None,
                'valueAddr': hex(val_addr + 8),
                'rawHex': raw4.hex() if raw4 else None,
                'raw16Hex': raw16.hex() if raw16 else None,
                'liveFloatValue': live_float,
                'flatCount': count,
            }
        if (mcrc, mlen) < (target_crc, target_len):
            lo = mid + 1
        else:
            hi = mid - 1
    return {'found': False, 'reason': 'not-in-flats', 'flatCount': count}


def read_live_record_float_fields(handle, tdb_ptr, handle_ptr, rec_flat_val_offsets):
    """Read raw float bytes from the live TweakDB flat-value buffer if pointer is discoverable."""
    # Probe candidate TweakDB flat-value buffer pointers in header (0x10..0x100) using OffensiveFence offset?
    # We keep this strictly read-only and verify against exact known IEEE754 float values.
    return None


def snapshot_saves_metadata(saves_dir):
    """Snapshot file count, relative paths, sizes, and mtimes. Never reads save contents."""
    p = Path(saves_dir)
    if not p.exists():
        return {'exists': False, 'count': 0, 'digest': None}
    items = []
    for f in sorted(p.rglob('*')):
        if f.is_file():
            st = f.stat()
            items.append((str(f.relative_to(p)).replace('\\', '/'), st.st_size, int(st.st_mtime_ns)))
    digest = hashlib.sha256(json.dumps(items).encode('utf-8')).hexdigest()
    return {'exists': True, 'count': len(items), 'digest': digest}


def render_observation_md(report):
    lines = [
        '# Phase 8.3 — Live Observation: RTDB.SquadFenceBase',
        '',
        f"- Session: `{report['sessionId']}`",
        *([f"- Supersedes: `{report['supersedes']['sessionId']}` — {report['supersedes']['reason']}"] if report.get('supersedes') else []),
        f"- Build: `{report['build']}` (`{report['release']}`), catalog `{report['catalog']}`",
        f"- Snapshot: `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`",
        f"- Outcome label: **`{report['outcome']}`** (`{report['outcomeReason']}`)",
        f"- `runtimeClaimsMade`: `{str(report['runtimeClaimsMade']).lower()}`",
        '',
        '## Live Record Map & Flat Table Observations',
        '',
        '| Role | Record | TweakDB ID | Live `recordsByID` | Live `handlePtr` | Live `valueOffset` (inner / outer) | Live Float (inner / outer) | Disk `tweakdb.bin` Float |',
        '| --- | --- | ---: | :---: | --- | ---: | ---: | ---: |',
    ]
    for r in report['observations']:
        li = r['liveFlats']['paddingInnerFence']
        lo = r['liveFlats']['paddingOuterFence']
        lines.append(
            f"| `{r['role']}` | `{r['record']}` | `{r['recordId']}` | "
            f"`{'found' if r['liveRecord']['found'] else 'absent'}` | `{r['liveRecord'].get('handlePtr', '—')}` | "
            f"`{li.get('valueOffset', '—')}` / `{lo.get('valueOffset', '—')}` | "
            f"`{li.get('liveFloatValue', '—')}` (`{li.get('rawHex', '—')}`) / `{lo.get('liveFloatValue', '—')}` (`{lo.get('rawHex', '—')}`) | "
            f"`{r['diskFlat']['paddingInnerFence']['floatValue']}` / `{r['diskFlat']['paddingOuterFence']['floatValue']}` |"
        )
    lines += [
        '',
        '## Instrumentation Manifest (Read-Only, Zero Install)',
        '',
        f"- Name: `{report['instrumentation']['name']}` (`{report['instrumentation']['version']}`)",
        f"- SHA-256: `{report['instrumentation']['sha256']}`",
        f"- Uninstall / restore: {report['instrumentation']['uninstallPath']}",
        '',
        '## Isolation & Recovery Verification',
        '',
        f"- Unrecorded plugins before launch: `{len(report['unrecordedPluginsBefore'])}`",
        f"- Save directory metadata unchanged: **`{report['savesUnchanged']}`** (before `{report['savesBefore']['digest'][:12]}...` / after `{report['savesAfter']['digest'][:12]}...`; zero save contents read)",
        f"- Game process terminated cleanly: **`{report['processTerminated']}`**",
        '',
        '## Event Sequence',
        '',
    ]
    for ev in report['events']:
        lines.append(f"- `{ev['ts']}` **{ev['event']}**: {ev['detail']}")
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Run or check P8.3 read-only live TweakDB observation.')
    ap.add_argument('--timeout', type=int, default=120, help='Seconds to wait for TweakDB init.')
    ap.add_argument('--check', action='store_true', help='Verify planning/p8-observation.json and docs/P8_OBSERVATION.md without launching.')
    args = ap.parse_args()

    if args.check:
        if not OUT_JSON.exists() or not OUT_MD.exists():
            raise SystemExit('Missing p8-observation.json or P8_OBSERVATION.md')
        report = json.loads(OUT_JSON.read_text(encoding='utf-8'))
        expected_md = render_observation_md(report).encode('utf-8')
        if OUT_MD.read_bytes() != expected_md:
            raise SystemExit('docs/P8_OBSERVATION.md is out of date')
        if report.get('schema') != 'edgedb.observation-report.1' or not report.get('savesUnchanged'):
            raise SystemExit('Invalid observation report invariants')
        print(json.dumps({
            'ok': True,
            'sessionId': report['sessionId'],
            'outcome': report['outcome'],
            'recordsById': report['liveTweakDbCounts']['recordsById'],
            'flats': report['liveTweakDbCounts']['flats'],
            'savesUnchanged': report['savesUnchanged'],
        }))
        return

    boundary = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    pins = boundary['pins']
    exe_path = Path(pins['exePath'])
    game_root = exe_path.parents[2]
    saves_dir = Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'

    session_id = f'p8-live-{uuid.uuid4().hex[:12]}'
    events = []

    def log(name, detail):
        ev = {'ts': utc_now(), 'event': name, 'detail': detail}
        events.append(ev)
        print(f"[{ev['ts']}] {name}: {detail}", flush=True)

    # Instrumentation manifest (self, read-only script)
    self_path = Path(__file__).resolve()
    manifest = {
        'name': 'edgedb-p8-live-probe',
        'version': '1.0.0',
        'source': 'local:tools/p8_live_probe.py',
        'sha256': sha256_file(self_path),
        'installPath': str(self_path),
        'uninstallPath': 'Delete tools/p8_live_probe.py; zero files written into E:\\2077\\Cyberpunk 2077; read-only handle closed on exit.',
    }
    m_errs = validate_manifest(manifest)
    if m_errs:
        raise SystemExit(f'Invalid manifest: {m_errs}')

    if not boundary['approval']['approved']:
        raise SystemExit('Stop: boundary not approved')

    exe_sha = sha256_file(exe_path)
    if exe_sha != pins['exeSha256']:
        raise SystemExit(f'Stop condition 1: exeSha256 mismatch ({exe_sha})')
    log('preflight-pin', f'exeSha256 matches pin ({exe_sha[:16]}...)')

    unrecorded = scan_unrecorded_plugins(game_root)
    if unrecorded:
        raise SystemExit(f'Stop condition 2: unrecorded plugins: {unrecorded}')
    log('preflight-plugins', '0 unrecorded plugins in game install')

    saves_before = snapshot_saves_metadata(saves_dir)
    log('saves-snapshot-before', f"{saves_before['count']} files, digest={saves_before['digest'][:16]}...")

    # Pre-read exact raw disk bytes from tweakdb.bin (pinned reference)
    preflight = json.loads((PLAN / 'p8-preflight.json').read_text(encoding='utf-8'))

    # Launch Cyberpunk2077.exe directly (normal process, no save loaded, no flags modifying files)
    log('launch', f'Launching {exe_path}')
    proc = subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent))
    terminated = False
    handle = None
    try:
        handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, proc.pid)
        if not handle:
            raise SystemExit(f'OpenProcess failed: err={ctypes.get_last_error()}')
        log('attach-readonly', f'Opened pid={proc.pid} with PROCESS_QUERY_INFORMATION|PROCESS_VM_READ')

        mod_base = None
        tdb_ptr = 0
        map_count = 0
        flat_count = 0
        last_mc = -1
        last_fc = -1
        stable_since = None
        deadline = time.time() + args.timeout
        while time.time() < deadline:
            if proc.poll() is not None:
                raise SystemExit(f'Process exited prematurely with code {proc.returncode}')
            if not mod_base:
                mod_base = get_main_module_base(handle)
                if mod_base:
                    log('module-base', f'main module base={hex(mod_base)}')
            if mod_base:
                ptr = rpm_u64(handle, mod_base + TWEAKDB_SINGLETON_RVA)
                if ptr:
                    mc = rpm_u32(handle, ptr + 0x60) or 0
                    fc = rpm_u32(handle, ptr + 0x4C) or 0
                    if mc > 50000 and fc > 50000:
                        if mc == last_mc and fc == last_fc:
                            if stable_since is None:
                                stable_since = time.time()
                            elif time.time() - stable_since >= 5.0:
                                tdb_ptr = ptr
                                map_count = mc
                                flat_count = fc
                                log('tweakdb-stable', f'tdb_ptr={hex(tdb_ptr)} recordsByID.count={map_count} flats.count={flat_count} (stable >=5s)')
                                break
                        else:
                            if last_mc != mc:
                                log('tweakdb-loading', f'recordsByID.count={mc} flats.count={fc}')
                            last_mc, last_fc = mc, fc
                            stable_since = None
            time.sleep(0.5)

        if not tdb_ptr:
            raise SystemExit('Stop condition 4: TweakDB singleton did not initialize before timeout')

        # Strictly observe ONLY the 3 declared records + their 6 padding flats
        observations = []
        classifier_input = {}
        for ctrl in boundary['controls']:
            rec_name = ctrl['record']
            rec_id = tdb_id(rec_name)
            live_rec = lookup_record_live(handle, tdb_ptr, rec_id)
            live_inner = lookup_flat_live(handle, tdb_ptr, tdb_id(f'{rec_name}.paddingInnerFence'))
            live_outer = lookup_flat_live(handle, tdb_ptr, tdb_id(f'{rec_name}.paddingOuterFence'))
            disk_flat = preflight['flatReads'][rec_name]
            log(
                'observe-record',
                f"{rec_name} ({rec_id}): record={'FOUND' if live_rec['found'] else 'ABSENT'} "
                f"inner={live_inner.get('liveFloatValue')} (off={live_inner.get('valueOffset')}, hex={live_inner.get('rawHex')}) "
                f"outer={live_outer.get('liveFloatValue')} (off={live_outer.get('valueOffset')}, hex={live_outer.get('rawHex')})",
            )
            observations.append({
                'role': ctrl['role'],
                'record': rec_name,
                'recordId': str(rec_id),
                'liveRecord': live_rec,
                'liveFlats': {
                    'paddingInnerFence': live_inner,
                    'paddingOuterFence': live_outer,
                },
                'diskFlat': disk_flat,
            })
            # Feed strictly LIVE flat float values and LIVE record map resolution into the classifier.
            live_in = live_inner.get('liveFloatValue')
            live_out = live_outer.get('liveFloatValue')
            classifier_input[rec_name] = {
                'flatInner': live_in,
                'flatOuter': live_out,
                'getterResolved': bool(live_rec['found']),
                'getterValue': (live_in if live_rec['found'] else None),
            }

        outcome, reason = classify_squad_fence_result(classifier_input)
        log('classify', f'outcome={outcome} ({reason})')
    finally:
        if handle:
            kernel32.CloseHandle(handle)
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        terminated = (proc.poll() is not None)
        log('cleanup', f'Process terminated={terminated}, exit={proc.returncode}')

    saves_after = snapshot_saves_metadata(saves_dir)
    saves_unchanged = (saves_before['digest'] == saves_after['digest'])
    log('saves-snapshot-after', f"{saves_after['count']} files, unchanged={saves_unchanged}")

    report = {
        'schema': 'edgedb.observation-report.1',
        'phase': 'P8',
        'package': 'P8.3',
        'sessionId': session_id,
        'experimentId': boundary['experimentId'],
        'predictionId': boundary['predictionId'],
        'build': pins['build'],
        'release': pins['release'],
        'catalog': pins['catalog'],
        'snapshot': pins['snapshot'],
        'generation': pins['generation'],
        'exeSha256Observed': exe_sha,
        'instrumentation': manifest,
        'tweakdbSingletonRva': hex(TWEAKDB_SINGLETON_RVA),
        'liveTweakDbCounts': {'recordsById': map_count, 'flats': flat_count},
        'unrecordedPluginsBefore': unrecorded,
        'savesBefore': saves_before,
        'savesAfter': saves_after,
        'savesUnchanged': saves_unchanged,
        'processTerminated': terminated,
        'observations': observations,
        'outcome': outcome,
        'outcomeReason': reason,
        'runtimeClaimsMade': True,
        'scopeNote': (
            'Live recordsByID hash-map presence/absence, live flats binary-search indices, big-endian 24-bit '
            'valueOffsets, and live 4-byte IEEE-754 float values at *(uint64_t*)(tdb_ptr+0x00)+valueOffset+0x08 '
            '(after the 8-byte Float flat vtable pointer at +0x00) were all read directly from '
            'Cyberpunk2077.exe memory (read-only PROCESS_VM_READ). The C++ typed getter itself was mirrored '
            'in memory rather than invoked via breakpoint/hook; disk tweakdb.bin values are shown alongside '
            'for cross-check only.'
        ),
        'events': events,
    }
    OUT_JSON.write_bytes((json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8'))
    OUT_MD.write_bytes(render_observation_md(report).encode('utf-8'))
    print(json.dumps({
        'ok': True,
        'sessionId': session_id,
        'outcome': outcome,
        'recordsById': map_count,
        'flats': flat_count,
        'savesUnchanged': saves_unchanged,
    }))


if __name__ == '__main__':
    main()
