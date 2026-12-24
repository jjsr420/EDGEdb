"""P4 R1 experiment 4: read-only live probe for atlas slot selection.

Question (docs/P4_R1_BOUNDARIES.md, experiment 2): when a material instance's override
texture fails to load, does the rendered surface use the parent material's ancestor
parameter value, or does the parameter render empty/default?

Subject (amended per the boundary record): the player's own jacket item preview —
seven absent override textures on t2_001_pma_jacket__short_sleeves (BaseColor, two
BaseColor decals, GlobalNormal, Normal decal, Emissive, MultilayerSetup, MultilayerMask),
each with a supplied engine-fallback ancestor (grey.xbm / normal.xbm / black.xbm /
multilayer_default.*), owned by the inventory preview mesh
sh_0000__t2_001_pma_jacket__short_sleeves. Reachable from any save: open the inventory
and view the jacket — the preview resolves fresh on demand.

Numeric signal: the absent overrides' request-path strings appear in memory when the
preview attempts them (they fail — the hashes never register); ancestor-hash movement
is informational (engine fallbacks may be shared); the negative control stays flat.
The decisive instrument is the owner's visual verdict: fallback look (grey/flat/
neutral) = inherited; visibly broken/missing texture = not inherited.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
from datetime import datetime, timezone
import json
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p8_live_probe import (PROCESS_QUERY_INFORMATION, PROCESS_VM_READ, kernel32,
                                 scan_unrecorded_plugins, sha256_file, snapshot_saves_metadata,
                                 validate_manifest)

BOUNDARY = ROOT/'planning/p4-r1-boundaries.json'
OUT_DIR = ROOT/'planning/p4-r1-observations'
OUT_JSON = OUT_DIR/'p4-r1-atlas-slot-selection.json'
SAVES_DIR = Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'

FAMILY = {
    'inkatlas:base': 696148873570484001,
    'inkatlas:bg': 9676617960402228107,
    'inkatlas:scanlines': 11681231477199135172,
    'xbm:base': 11364744828706591043,
    'xbm:uhd': 10147583332351674751,
    'xbm:hd:ABSENT': 10143588524992009886,
    'xbm:bg': 9252885427455075401,
    'xbm:bg_hd:ABSENT': 1688096005329646604,
    'xbm:scanlines': 14446808887906859064,
    'xbm:scanlines_hd:ABSENT': 2533872245835084411,
}
NEGATIVE = {'negativeControl': 10010290499703062805}
PATH_STRINGS = {
    'req:hd': r'atlas_base_milit_hd.xbm',
    'req:bg_hd': r'atlas_base_milit_bg_hd.xbm',
    'req:scanlines_hd': r'atlas_base_milit_scanlines_hd.xbm',
    'info:base': r'atlas_base_milit.xbm',
    'info:uhd': r'atlas_base_milit_uhd.xbm',
    'info:bg': r'atlas_base_milit_bg.xbm',
    'info:scanlines': r'atlas_base_milit_scanlines.xbm',
}
SKIP = 1 << 16
CHUNK = 1 << 24


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p),
                ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wt.DWORD),
                ('alignment1', wt.DWORD),
                ('RegionSize', ctypes.c_size_t),
                ('State', wt.DWORD),
                ('Protect', wt.DWORD),
                ('Type', wt.DWORD),
                ('alignment2', wt.DWORD)]


def scan_memory(handle, patterns):
    counts = {name: 0 for name in patterns}
    scanned = 0
    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
    VirtualQueryEx = kernel32.VirtualQueryEx
    ReadProcessMemory = kernel32.ReadProcessMemory
    VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
    VirtualQueryEx.restype = ctypes.c_size_t
    ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    ReadProcessMemory.restype = wt.BOOL
    got = ctypes.c_size_t()
    while VirtualQueryEx(handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
        base, size = mbi.BaseAddress or 0, mbi.RegionSize
        if size and mbi.State == 0x1000 and not mbi.Protect & (0x01 | 0x100) and mbi.Protect & 0xFE:
            buf = ctypes.create_string_buffer(CHUNK)
            pos = 0
            while pos < size:
                n = min(CHUNK, size - pos)
                if not ReadProcessMemory(handle, ctypes.c_void_p(base + pos), buf, n, ctypes.byref(got)):
                    break
                block = buf.raw[:got.value]
                for name, pat in patterns.items():
                    counts[name] += block.count(pat)
                scanned += got.value
                pos += n
        addr = base + size if size else addr + 0x1000
        if addr >= 0x7FFFFFFEFFFF:
            break
    return counts, scanned


def build_patterns():
    pats = {f'hash:{name}': struct.pack('<Q', value) for name, value in FAMILY.items()}
    pats.update({f'hash:{name}': struct.pack('<Q', value) for name, value in NEGATIVE.items()})
    for name, path in PATH_STRINGS.items():
        pats[f'utf8:{name}'] = path.encode('utf-8')
        pats[f'utf16:{name}'] = path.encode('utf-16-le')
    return pats


def wait_for_trigger(name, log, message):
    trigger = ROOT/'.local'/'p4probe2.trigger'
    log('waiting-trigger', message + f' (trigger file: {trigger})')
    while True:
        if trigger.is_file():
            try:
                cmd = trigger.read_text(encoding='utf-8').strip()
            except OSError:
                cmd = ''
            if not cmd:
                time.sleep(2)
                continue
            try:
                trigger.unlink()
            except OSError:
                pass
            if cmd == name:
                log('trigger-received', name)
                return
            if cmd:
                log('trigger-ignored', f'expected {name!r}, got {cmd[:40]!r}')
        time.sleep(2)


def wait_for_verdict(log):
    log('waiting-verdict', 'Answer via the assistant: fallback look (inherited) or broken texture (not inherited)?')
    trigger = ROOT/'.local'/'p4probe2.trigger'
    while True:
        if trigger.is_file():
            try:
                cmd = trigger.read_text(encoding='utf-8').strip()
            except OSError:
                cmd = ''
            if not cmd:
                time.sleep(2)
                continue
            try:
                trigger.unlink()
            except OSError:
                pass
            if cmd.startswith('verdict'):
                parts = cmd.split(None, 2)
                word = parts[1].lower() if len(parts) > 1 else ''
                note = parts[2] if len(parts) > 2 else ''
                if word in ('observed', 'contradicted', 'unreachable'):
                    log('verdict-received', f'{word}: {note}')
                    return word, note
                log('trigger-ignored', f'bad verdict: {cmd[:60]!r}')
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pid', type=int, default=0)
    args = ap.parse_args()
    boundary = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    if not boundary['authorization']['approved']:
        raise SystemExit('Stop: boundary not approved')
    pins = boundary['shared']['pins']
    exe_path = Path(pins['executable'])
    session = f"p4-live-{uuid.uuid4().hex[:12]}"
    events = []

    def log(name, detail):
        ev = {'ts': utc_now(), 'event': name, 'detail': detail}
        events.append(ev)
        print(f"[{ev['ts']}] {name}: {detail}", flush=True)

    manifest = {'name': 'edgedb-p4-live-probe-atlas', 'version': '1.0.0',
                'source': 'local:tools/p4_live_probe_atlas.py', 'sha256': sha256_file(Path(__file__).resolve()),
                'installPath': str(Path(__file__).resolve()),
                'uninstallPath': 'Delete tools/p4_live_probe_atlas.py; zero files written into the game install; read-only handle closed on exit.'}
    errs = validate_manifest(manifest)
    if errs:
        raise SystemExit(f'Invalid manifest: {errs}')
    log('manifest', json.dumps(manifest))
    exe_sha = sha256_file(exe_path)
    if exe_sha != pins['executableSha256']:
        raise SystemExit(f'Stop condition 1: exeSha256 mismatch ({exe_sha})')
    log('preflight-pin', f'exeSha256 matches pin ({exe_sha[:16]}...)')
    declared = boundary['shared'].get('declaredEnvironment', [])
    recorded = [item['path'] for item in declared]
    for item in declared:
        p = Path(item['path'])
        if not p.is_file() or sha256_file(p) != item['sha256']:
            raise SystemExit(f"Stop condition 2: declared item changed: {item['name']}")
        log('preflight-declared', f"{item['name']} verified")
    unrecorded = scan_unrecorded_plugins(exe_path.parents[2], recorded_paths=recorded)
    if unrecorded:
        raise SystemExit(f'Stop condition 2: unrecorded plugins: {unrecorded}')
    log('preflight-plugins', '0 unrecorded plugins beyond the declared environment')
    saves_before = snapshot_saves_metadata(SAVES_DIR)
    log('saves-snapshot-before', f"{saves_before['count']} files, digest={saves_before['digest'][:16]}...")

    if args.pid:
        proc = None
        handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, args.pid)
        if not handle:
            raise SystemExit(f'OpenProcess failed for pid {args.pid}')
        log('attach-readonly', f'Attached to running pid={args.pid}')
    else:
        log('launch', f'Launching {exe_path}')
        proc = subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent))
        handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, proc.pid)
        if not handle:
            raise SystemExit(f'OpenProcess failed: err={ctypes.get_last_error()}')
        log('attach-readonly', f'Opened pid={proc.pid} with PROCESS_QUERY_INFORMATION|PROCESS_VM_READ')

    patterns = build_patterns()
    wait_for_trigger('baseline', log,
                     'Load a save, get in-game with the inventory CLOSED, then tell the assistant to fire the baseline trigger. Waiting...')
    log('baseline-scan-start', 'scanning committed memory')
    base_counts, base_bytes = scan_memory(handle, patterns)
    log('baseline-scan-done', f'{base_bytes:,} bytes; counts {json.dumps(base_counts)}')

    wait_for_trigger('post', log,
                     'Walk to a generic device screen (vending machine, ATM or terminal), activate it so the UI renders, '
                     'KEEP THE SCREEN OPEN - the scan runs while you browse. Tell the assistant to fire the post trigger now. Waiting...')
    log('post-scan-start', 'scanning committed memory')
    post_counts, post_bytes = scan_memory(handle, patterns)
    log('post-scan-done', f'{post_bytes:,} bytes; counts {json.dumps(post_counts)}')

    verdict, note = wait_for_verdict(log)
    if proc is not None:
        proc.terminate()
        log('terminate', f'process terminated by probe (exitcode={proc.poll()})')
    saves_after = snapshot_saves_metadata(SAVES_DIR)
    log('saves-snapshot-after', f"digest unchanged={saves_after['digest'] == saves_before['digest']}")
    kernel32.CloseHandle(handle)

    delta = {k: post_counts[k] - base_counts[k] for k in post_counts}
    req_fired = sum(1 for k in delta if k.startswith(('utf8:req:', 'utf16:req:')) and delta[k] > 0)
    report = {'schema': 'edgedb.observation-report.1', 'experimentId': 'p4-r1-atlas-slot-selection-v2',
              'session': session, 'build': pins['build'], 'catalog': pins['catalog'],
              'snapshot': pins['snapshot'], 'generation': pins['generation'],
              'exeSha256AtLaunch': exe_sha, 'manifest': manifest, 'events': events,
              'scans': {'baseline': {**base_counts, 'bytes': base_bytes}, 'post': {**post_counts, 'bytes': post_bytes}},
              'deltas': delta, 'requestPathsFired': req_fired,
              'ownerVerdict': verdict, 'ownerNote': note,
              'savesUnchanged': saves_after['digest'] == saves_before['digest'],
              'outcome': verdict, 'runtimeClaimsMade': True,
              'boundary': 'docs/P4_R1_BOUNDARIES.md', 'resolutionNote': 'The selected resolution can change the request; the observation pins the render resolution.',
              'keyset': {k: str(v) for k, v in {**FAMILY, **NEGATIVE}.items()}}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_JSON.with_suffix('.tmp.json')
    tmp.write_text(json.dumps(report, indent=2) + '\n', 'utf8')
    tmp.replace(OUT_JSON)
    print(f"recorded -> {OUT_JSON}; requestPathsFired={req_fired}, ownerVerdict={verdict}")


if __name__ == '__main__':
    main()
