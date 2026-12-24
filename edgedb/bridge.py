"""Read-only REDbridge session. Never attach to or edit a running host."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Timer
from contextlib import contextmanager
from .storage import HOME
from .stock import game_root,manifest,check_space
from .deep import verify_source
from .rdar import _HEADER,read_archive


def reply(stream):
    size = None
    left = 8192
    while True:
        line = stream.readline(left)
        if not line or len(line)>=left:
            raise ValueError('Truncated or oversized REDbridge header')
        left -= len(line)
        if line in (b'\n',b'\r\n'):
            break
        key,_,value = line.partition(b':')
        if key.lower()==b'content-length':
            if size is not None or not value.strip().isdigit():
                raise ValueError('Invalid REDbridge frame')
            size = int(value.strip())
    if not size or size > 2**20:
        raise ValueError('Missing or excessive REDbridge body length')
    body = stream.read(size)
    if len(body)!=size:
        raise ValueError('Incomplete REDbridge body')
    return json.loads(body)


def _sparse(stream):
    if os.name=='nt':
        import ctypes,msvcrt
        handle=ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
        returned=ctypes.c_ulong()
        # FSCTL_SET_SPARSE avoids allocating any space for missing payloads.
        if not ctypes.windll.kernel32.DeviceIoControl(handle,0x900C4,None,0,None,0,ctypes.byref(returned),None):
            raise OSError('The private archive index view requires sparse files')


def _stage_game(source,folder,inventory):
    """Stage only published RDAR headers and indexes for dictionary lookups."""
    root=game_root(source)
    inputs=manifest(root)
    view=folder/'Game'
    if set(inventory)!=set(inputs['archives']):
        raise ValueError('Private reader archive inventory differs from publication')
    for name,state in inputs['archives'].items():
        row=inventory[name]
        if state!=json.loads(row['stamp']):
            raise ValueError('Game archive metadata changed')
        path=root/'archive/pc'/name
        a=verify_source(path,state,row)
        target=view/'archive/pc'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        check_space(folder)
        with target.open('xb') as out,path.open('rb') as stream:
            _sparse(out)
            out.write(stream.read(_HEADER.size))
            stream.seek(a.index_offset)
            out.seek(a.index_offset)
            out.write(stream.read(a.index_size))
            out.truncate(a.size)
        staged=read_archive(target)
        if (staged.header_sha256,staged.index_sha256)!=(row['header'],row['idx']):
            raise ValueError('Private archive index copy differs from publication')
    if manifest(root)!=inputs:
        raise ValueError('Game selection changed during REDbridge staging')
    return view


@contextmanager
def private(game,inventory,timeout=120):
    exe = Path(os.environ['APPDATA'])/'EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk/bridge/0.24.0/REDbridge.exe'
    with TemporaryDirectory(prefix='bridge-',dir=HOME) as stage:
        game = _stage_game(game,Path(stage),inventory).resolve(strict=True)
        # REDbridge checks for this pathname. No game code is copied or run.
        marker=game/'bin/x64/Cyberpunk2077.exe'
        marker.parent.mkdir(parents=True)
        marker.touch(exist_ok=False)
        with subprocess.Popen([str(exe),'--game',str(game)],cwd=stage,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            seq = 0
            def call(method,**params):
                nonlocal seq
                if method not in ('bridge.info','hash.resolve'):
                    raise ValueError('Expected an inspection method')
                seq += 1
                request = json.dumps(dict(jsonrpc='2.0',id=seq,method=method,params=params)).encode()
                timer = Timer(timeout,proc.kill)
                timer.start()
                try:
                    proc.stdin.write(f'Content-Length: {len(request)}\r\n\r\n'.encode()+request)
                    proc.stdin.flush()
                    while True:
                        msg = reply(proc.stdout)
                        if 'id' in msg:
                            if msg['id']!=seq or 'result' not in msg or msg.get('error'):
                                raise ValueError(str(msg)[:500])
                            return msg['result']
                finally:
                    timer.cancel()
                    timer.join()
            try:
                info=call('bridge.info')
                if (info.get('gameLoaded') is not True or Path(info['gameDir']).resolve()!=game
                    or info.get('archives')!=len(inventory) or not info['version'].startswith('0.24.')):
                    raise ValueError('Unexpected private bridge context '+str({k:info.get(k) for k in ('version','gameLoaded','gameDir','archives','files','error')}))
                yield info,call
            finally:
                try:
                    proc.stdin.close()
                    proc.wait(timeout=5)
                except (subprocess.TimeoutExpired,BrokenPipeError):
                    proc.kill()
                    proc.wait()
