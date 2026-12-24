"""P4 R2 experiment 8: read-only live probe for material override with no ancestor.

Question (docs/P4_R2_BOUNDARIES.md, experiment 8): When a material override fails and no ancestor supplies the parameter, does the surface render the engine default value, render empty, or fall back to another supplied texture?

The instrument is the owner's owner visual check of the affected skin, named by the approved boundary. A definite default texture state with the rest of the surface intact = observed; a broken or untextured surface beyond the parameter default = contradicted (a publishable defect record).
No memory scans: the override failure happens at material resolution, before the visual check. The probe exists to pin the session, run the pre-flight, and
record the verdict and keyset.

Keyset:
  subjectTexture: depot:10920329654427998189
  subjectPath: base\\characters\\appearances\\player\\items\\weapons\\meshes\\textures\\a0_003_wa__mantisblade_barghest_rm01.xbm
  alternateSubject: depot:11862411681707259849 (braindance_particle_masks_d.xbm, 0 of 2)
  positiveControl: a failed override WITH a supplied ancestor - the behaviour proven by R1 experiment 2
  classRows: 17
"""
import argparse
import ctypes
from datetime import datetime, timezone
import json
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
OUT_JSON = OUT_DIR/'p4-r2-material-no-ancestor.json'
SAVES_DIR = Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'

CLASS_KEYSET = {
    "subjectTexture": "depot:10920329654427998189",
    "subjectPath": "base\\characters\\appearances\\player\\items\\weapons\\meshes\\textures\\a0_003_wa__mantisblade_barghest_rm01.xbm",
    "alternateSubject": "depot:11862411681707259849 (braindance_particle_masks_d.xbm, 0 of 2)",
    "positiveControl": "a failed override WITH a supplied ancestor - the behaviour proven by R1 experiment 2",
    "classRows": 17
}

VERDICT_PROMPT = 'Answer via the assistant: did the skin render with a definite default state and no breakage (observed), did it render broken/untextured beyond the default (contradicted), or was it unreachable?'


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def wait_for_verdict(log):
    log('waiting-verdict', VERDICT_PROMPT)
    trigger = ROOT/'.local'/'p4r2-noancestor.trigger'
    while True:
        if trigger.is_file():
            try:
                cmd = trigger.read_text(encoding='utf-8').strip()
            except OSError:
                cmd = ''
            if not cmd:
                import time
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
        import time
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

    manifest = {'name': 'edgedb-p4-live-probe-r2-noancestor', 'version': '1.0.0',
                'source': 'local:tools/p4_live_probe_r2_noancestor.py', 'sha256': sha256_file(Path(__file__).resolve()),
                'installPath': str(Path(__file__).resolve()),
                'uninstallPath': 'Delete tools/p4_live_probe_r2_noancestor.py; zero files written into the game install; read-only handle closed on exit.'}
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
            raise SystemExit(f"Stop condition 2: declared environment item missing: {p}")
        if item.get('mutable'):
            log('preflight-declared-mutable', f"{item['name']} present (mutable, not hash-pinned)")
            continue
        if sha256_file(p) != item['sha256']:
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

    log('awaiting-test', 'The owner views the mantis-blade Barghest skin (photo mode with the blade equipped, or a ripperdoc/vendor preview). Record the texture state of the affected parameters.')
    verdict, note = wait_for_verdict(log)
    if proc is not None:
        proc.terminate()
        log('terminate', f'process terminated by probe (exitcode={proc.poll()})')
    saves_after = snapshot_saves_metadata(SAVES_DIR)
    log('saves-snapshot-after', f"digest unchanged={saves_after['digest'] == saves_before['digest']}")
    kernel32.CloseHandle(handle)

    report = {'schema': 'edgedb.observation-report.1', 'experimentId': 'p4-r2-noancestor',
              'session': session, 'build': pins['build'], 'catalog': pins['catalog'],
              'snapshot': pins['snapshot'], 'generation': pins['generation'],
              'exeSha256AtLaunch': exe_sha, 'manifest': manifest, 'events': events,
              'ownerVerdict': verdict, 'ownerNote': note,
              'savesUnchanged': saves_after['digest'] == saves_before['digest'],
              'outcome': verdict, 'runtimeClaimsMade': True,
              'boundary': 'docs/P4_R2_BOUNDARIES.md',
              'classKeyset': CLASS_KEYSET}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OUT_JSON.with_suffix('.tmp.json')
    tmp.write_text(json.dumps(report, indent=2) + '\n', 'utf8')
    tmp.replace(OUT_JSON)
    print(f"recorded -> {OUT_JSON}; ownerVerdict={verdict}")


if __name__ == '__main__':
    main()
