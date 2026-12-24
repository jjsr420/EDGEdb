"""P4 R2 experiment 6: read-only live probe for sector prop proxy substitution.

Question (docs/P4_R2_BOUNDARIES.md, experiment 6): When a world-sector prop's proxy mesh dependency is absent but its appearance shares a supplied mesh dependency, does the in-world prop keep its collision and interaction role through the sibling mesh, or does the prop lose collision/interaction?

The instrument is the owner's owner physical test of the in-world prop, named by the approved boundary. Impact response plus solid collision = the proxy role is handled; walks-through or no impact response = contradicted (a concrete defect).
No memory scans: the proxy failure happens at stream-in, long before the test. The probe exists to pin the session, run the pre-flight, and
record the verdict and keyset.

Keyset:
  subjectMesh: depot:10081102546057826939
  subjectPath: base\\worlds\\03_night_city\\sectors\\_external\\proxy\\2586672975\\hinged_a.mesh
  alternateSubject: depot:12611154378974004696 (data_term01.mesh, 8 of 8 shared)
  alternateSibling: depot:9390520422179024027 (data_term01_dirty.mesh - the dirty variant of the same terminal)
  alternateAppearance: depot:717669436036359317 (data_term.app - the fast-travel device appearance)
  proxyHelperFamily: base\\gameplay\\devices\\doors\\single_doorppearances\\decorative\\_proxyhelper\\*_mproxy.mesh supply the door proxy-helper roles
  classRows: 16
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
OUT_JSON = OUT_DIR/'p4-r2-sector-prop-proxy.json'
SAVES_DIR = Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'

CLASS_KEYSET = {
    "subjectMesh": "depot:10081102546057826939",
    "subjectPath": "base\\worlds\\03_night_city\\sectors\\_external\\proxy\\2586672975\\hinged_a.mesh",
    "alternateSubject": "depot:12611154378974004696 (data_term01.mesh, 8 of 8 shared)",
    "alternateSibling": "depot:9390520422179024027 (data_term01_dirty.mesh - the dirty variant of the same terminal)",
    "alternateAppearance": "depot:717669436036359317 (data_term.app - the fast-travel device appearance)",
    "proxyHelperFamily": "base\\gameplay\\devices\\doors\\single_door\u0007ppearances\\decorative\\_proxyhelper\\*_mproxy.mesh supply the door proxy-helper roles",
    "classRows": 16
}

VERDICT_PROMPT = 'Answer via the assistant: did the prop keep impact response and solid collision (observed), did it lose collision/interaction (contradicted), or was it unreachable?'


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def wait_for_verdict(log):
    log('waiting-verdict', VERDICT_PROMPT)
    trigger = ROOT/'.local'/'p4r2-sector.trigger'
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

    manifest = {'name': 'edgedb-p4-live-probe-r2-sector', 'version': '1.0.0',
                'source': 'local:tools/p4_live_probe_r2_sector.py', 'sha256': sha256_file(Path(__file__).resolve()),
                'installPath': str(Path(__file__).resolve()),
                'uninstallPath': 'Delete tools/p4_live_probe_r2_sector.py; zero files written into the game install; read-only handle closed on exit.'}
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

    log('awaiting-test', 'The owner travels to the selected prop (primary: hinged_a in sector 2586672975; alternate: a fast-travel data terminal using data_term01), melees or shoots it, then walks into it.')
    verdict, note = wait_for_verdict(log)
    if proc is not None:
        proc.terminate()
        log('terminate', f'process terminated by probe (exitcode={proc.poll()})')
    saves_after = snapshot_saves_metadata(SAVES_DIR)
    log('saves-snapshot-after', f"digest unchanged={saves_after['digest'] == saves_before['digest']}")
    kernel32.CloseHandle(handle)

    report = {'schema': 'edgedb.observation-report.1', 'experimentId': 'p4-r2-sector',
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
