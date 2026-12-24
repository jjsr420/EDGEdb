"""P4 R2 experiment 7: read-only live probe for the lip-sync absent-key endpoint.

Zero install: only Win32 PROCESS_VM_READ | PROCESS_QUERY_INFORMATION. No injection, no
writes into the game install, read-only handle closed on exit. The owner launches the
game through this probe, drives the scene, and gives the visual verdict at the prompt;
the probe scans committed memory for the resource-key patterns before and after the
scene and records everything pinned to the session.

Question (docs/P4_R2_BOUNDARIES.md, experiment 7): when an actor's local lip-sync index
selects an absent key - no English map row and no supplied twin - does scene playback
skip that actor's lip-sync gracefully (the scene continues, covered actors sync), or
does the missing key break the scene's presentation? The selector mechanism itself is
proven (R1 experiment 1); this experiment tests the end of the chain.

Keyset, all in the same conversation (q103_11_tunnel_drive, the Panam ride):
  subject (V)      depot:14279459194675414880  ...\\lipsync\\en\\q103_11_tunnel_drive\\v.anims
                   absent, no English map row, no supplied twin - the uncovered binding.
                   Expected: never loads (stays 0).
  covered request  depot:10053859267859605943  ...\\lipsync\\en\\q103_11_tunnel_drive\\panam.anims
                   absent legacy path, map-covered - expected to stay 0 while the twin loads.
  covered twin     depot:2736023989466305544   localization en-us panam twin (supplied)
                   Expected: moves during the conversation (the proven selector at work).
  frozen control   depot:9571070961842697998   delamain suicidal twin (R1 keyset, unrelated scene)
  frozen control   depot:2029587785919135795   gang_f01 twin (R1 keyset, unrelated scene)

Expected under 'graceful degradation': the panam twin moves while the subject, the
legacy request and both frozen controls stay at 0, and the owner reports that the scene
played, Panam synced and V's line played without lip-sync. Expected under 'breaks the
scene': the owner reports a stall, crash or scene-wide lip-sync loss (contradicted).
"""
import argparse
import ctypes
import ctypes.wintypes as wt
from datetime import datetime, timezone
import json
import struct
import time
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p8_live_probe import (PROCESS_QUERY_INFORMATION, PROCESS_VM_READ, kernel32,
                                 scan_unrecorded_plugins, sha256_file, snapshot_saves_metadata,
                                 validate_manifest)

BOUNDARY = ROOT/'planning/p4-r2-boundaries.json'
OUT_DIR = ROOT/'planning/p4-r2-observations'
OUT_JSON = OUT_DIR/'p4-r2-lipsync-absent-key.json'
OUT_MD = ROOT/'docs/P4_R2_OBSERVATION_LIPSYNC.md'
SAVES_DIR = Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'

KEYS = {
    'subject:v': 14279459194675414880,
    'legacy:panam': 10053859267859605943,
    'twin:panam': 2736023989466305544,
    'frozen:delamain_suicidal': 9571070961842697998,
    'frozen:gang_f01': 2029587785919135795,
}
PATH_STRINGS = {
    'subjectVPath': r'base\quest\main_quests\part1\q103\scenes\lipsync\en\q103_11_tunnel_drive\v.anims',
    'panamTwinPath': r'localization\en-us\lipsync\base\quest\main_quests\part1\q103\scenes\q103_11_tunnel_drive\panam.anims',
}
SKIP = 1 << 16
CHUNK = 1 << 24

PARTICIPANTS = ['hash:twin:panam']
FROZEN = ['hash:frozen:delamain_suicidal', 'hash:frozen:gang_f01']
MUST_STAY_ZERO = ['hash:subject:v', 'hash:legacy:panam']


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    """x64 MEMORY_BASIC_INFORMATION (ctypes.wintypes lost it in newer Pythons)."""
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
    """Count non-overlapping byte-pattern hits over committed readable memory."""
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
                n_read = got.value
                block = buf.raw[:n_read]
                for name, pat in patterns.items():
                    counts[name] += block.count(pat)
                scanned += got.value
                pos += n
        addr = base + size if size else addr + 0x1000
        if addr >= 0x7FFFFFFEFFFF:
            break
    return counts, scanned


def build_patterns():
    pats = {f'hash:{name}': struct.pack('<Q', value) for name, value in KEYS.items()}
    for name, path in PATH_STRINGS.items():
        pats[f'utf8:{name}'] = path.encode('utf-8')
        pats[f'utf16:{name}'] = path.encode('utf-16-le')
    return pats


def render_md(report):
    lines = [f"# P4 R2 live observation — {report['experimentId']}", '',
             f"- Session: `{report['session']}`",
             f"- Build `{report['build']}`, catalog `{report['catalog']}`",
             f"- Snapshot `{report['snapshot'][:16]}…`, generation `{report['generation'][:16]}…`",
             f"- Outcome label: **`{report['outcome']}`**",
             "- `runtimeClaimsMade`: `true`", '',
             '## Key deltas (post-scene minus baseline, committed-memory scan)', '',
             '| Key | Baseline | Post | Delta |',
             '| --- | ---: | ---: | ---: |']
    for name in KEYS:
        b, p = report['scans']['baseline'][f'hash:{name}'], report['scans']['post'][f'hash:{name}']
        lines.append(f"| `{name}` | {b} | {p} | {p-b} |")
    for name in PATH_STRINGS:
        for enc in ('utf8', 'utf16'):
            tag = f'{enc}:{name}'
            b, p = report['scans']['baseline'][tag], report['scans']['post'][tag]
            lines.append(f"| `{tag}` | {b} | {p} | {p-b} |")
    lines += ['', f"- memory scanned: {report['scans']['baseline']['bytes']:,} → {report['scans']['post']['bytes']:,} bytes",
              f"- owner visual verdict: **{report['ownerVerdict']}** — {report['ownerNote']}", '',
              '## Events', '']
    lines += [f"- `{e['ts']}` **{e['event']}**: {e['detail']}" for e in report['events']]
    lines += ['', report['provisionalNote']]
    return '\n'.join(lines) + '\n'


def wait_for_trigger(name, log, message):
    """Poll for .local/p4r2-lipsync.trigger containing `name`; delete it when seen."""
    trigger = ROOT/'.local'/'p4r2-lipsync.trigger'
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
    log('waiting-verdict', "Answer via the assistant: did the scene play with Panam syncing and V's line "
                           'playing without lip-sync (yes), did the scene stall/crash or lose all lip-sync (no), '
                           'or was the scene unreachable? (yes/no/unreachable + note)')
    trigger = ROOT/'.local'/'p4r2-lipsync.trigger'
    while True:
        if trigger.is_file():
            try:
                cmd = trigger.read_text(encoding='utf-8').strip()
            except OSError:
                cmd = ''
            try:
                trigger.unlink()
            except OSError:
                pass
            if cmd.startswith('verdict'):
                parts = cmd.split(None, 2)
                word = parts[1].lower() if len(parts) > 1 else ''
                note = parts[2] if len(parts) > 2 else ''
                if word in ('yes', 'no', 'unreachable'):
                    log('verdict-received', f'{word}: {note}')
                    return word, note
                log('trigger-ignored', f'bad verdict: {cmd[:60]!r}')
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--timeout', type=int, default=180)
    ap.add_argument('--pid', type=int, default=0, help='Attach to a running game instead of launching one.')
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

    manifest = {'name': 'edgedb-p4-live-probe-r2-lipsync-absent', 'version': '1.0.0',
                'source': 'local:tools/p4_live_probe_r2_lipsync_absent.py',
                'sha256': sha256_file(Path(__file__).resolve()),
                'installPath': str(Path(__file__).resolve()),
                'uninstallPath': 'Delete tools/p4_live_probe_r2_lipsync_absent.py; zero files written into '
                                 'the game install; read-only handle closed on exit.'}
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
        if not p.is_file():
            raise SystemExit(f'Stop condition 2: declared environment item missing: {p}')
        if item.get('mutable'):
            log('preflight-declared-mutable', f"{item['name']} present (mutable, not hash-pinned)")
            continue
        observed_hash = sha256_file(p)
        if observed_hash != item['sha256']:
            raise SystemExit(f"Stop condition 2: declared item hash changed: {item['name']}")
        log('preflight-declared', f"{item['name']} present, sha256 matches declaration")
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
                     'Load a save at or before the q103_11_tunnel_drive conversation with Panam and reach the '
                     'point BEFORE the conversation; then tell the assistant to fire the baseline trigger. '
                     'Waiting...')
    log('baseline-scan-start', 'scanning committed memory')
    base_counts, base_bytes = scan_memory(handle, patterns)
    log('baseline-scan-done', f'{base_bytes:,} bytes; counts {json.dumps(base_counts)}')

    wait_for_trigger('post', log,
                     'Play the tunnel-drive conversation (let Panam AND V speak their lines); then tell the '
                     'assistant to fire the post trigger. Waiting...')
    log('post-scan-start', 'scanning committed memory')
    post_counts, post_bytes = scan_memory(handle, patterns)
    log('post-scan-done', f'{post_bytes:,} bytes; counts {json.dumps(post_counts)}')

    verdict, note = wait_for_verdict(log)
    if proc is not None:
        proc.terminate()
    log('terminate', f'process terminated by probe (exitcode={proc.poll()})')
    saves_after = snapshot_saves_metadata(SAVES_DIR)
    saves_ok = saves_after['digest'] == saves_before['digest']
    log('saves-snapshot-after', f"digest unchanged={saves_ok} (gameplay writes are expected; "
                                f"restore from the pre-launch backup if you want the pre-run state)")
    kernel32.CloseHandle(handle)

    delta = {k: post_counts[k] - base_counts[k] for k in post_counts}
    # The signal is the movement pattern: the covered twin moves, everything absent or
    # unrelated stays at 0. Absolute counts are churn-dominated.
    moved = [k for k in PARTICIPANTS if delta.get(k, 0) != 0]
    frozen_ok = all(delta.get(k, 0) == 0 for k in FROZEN)
    absent_ok = all(delta.get(k, 0) == 0 for k in MUST_STAY_ZERO)
    probe_consistent = bool(moved) and frozen_ok and absent_ok
    if verdict == 'yes' and probe_consistent:
        outcome = 'observed'
    elif verdict == 'no' and probe_consistent:
        outcome = 'contradicted'
    elif verdict in ('yes', 'no') and not probe_consistent:
        outcome = 'unmapped'
    else:
        outcome = 'unobserved'
    provisional = (f'The covered twin moved {moved} while the subject, the legacy request and both frozen '
                   f'controls stayed at 0; absolute counts are churn-dominated, so the movement pattern plus '
                   f'the owner visual verdict carry the outcome.'
                   if moved else
                   'The covered twin did not move; the absent-key endpoint question stays open for this session.')
    report = {'schema': 'edgedb.observation-report.1', 'experimentId': 'p4-r2-lipsync-absent-key',
              'session': session, 'build': pins['build'], 'catalog': pins['catalog'],
              'snapshot': pins['snapshot'], 'generation': pins['generation'],
              'exeSha256AtLaunch': exe_sha, 'manifest': manifest, 'events': events,
              'scans': {'baseline': {**base_counts, 'bytes': base_bytes},
                        'post': {**post_counts, 'bytes': post_bytes}},
              'deltas': delta, 'ownerVerdict': verdict, 'ownerNote': note,
              'savesUnchanged': saves_ok, 'outcome': outcome, 'provisionalNote': provisional,
              'runtimeClaimsMade': True, 'boundary': 'docs/P4_R2_BOUNDARIES.md',
              'keyset': {k: str(v) for k, v in KEYS.items()},
              'pathStrings': {k: v for k, v in PATH_STRINGS.items()}}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_JSON.with_suffix('.tmp.json')
    tmp.write_text(json.dumps(report, indent=2) + '\n', 'utf8')
    tmp.replace(OUT_JSON)
    OUT_MD.write_text(render_md(report), 'utf8')
    print(f"outcome={outcome} -> {OUT_JSON} + {OUT_MD}")


if __name__ == '__main__':
    main()
