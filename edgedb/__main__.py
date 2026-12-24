"""Run python -m edgedb --help in the project root."""
import argparse
import json
from pathlib import Path
import signal
import sqlite3
import sys

from .compare import compare
from .demo import demo
from .service import dispatch, server
from .reading import path_report
from .stock import scan
from .storage import HOME, current, published


def parser():
    root = argparse.ArgumentParser(description='EDGEdb • local archive inventory and dependency explorer')
    commands = root.add_subparsers(dest='command', required=True)
    commands.add_parser('demo', help='Build the synthetic scenario lab')
    commands.add_parser('catalogs', help='List published snapshots')
    deep = commands.add_parser('deepen', help='Inspect every physical row in a stock catalog')
    deep.add_argument('catalog')
    deep.add_argument('root',type=Path)
    deep.add_argument('--pause-after',type=int,metavar='N',help='Checkpoint at archive N without publishing')
    args = commands.add_parser('scan', help='Read stock indexes into an isolated local catalog')
    args.add_argument('catalog')
    args.add_argument('root', type=Path)
    args.add_argument('--names', action='append', type=Path, default=[], help='Path list or supported dictionary')
    args.add_argument('--header', action='append', default=[], help='Read one stock CR2W header by ID or depot path (max 32)')
    args.add_argument('--clean', action='store_true', help='Discard the partial stage and start over')
    args.add_argument('--pause-after', type=int, metavar='N', help='Stop at archive N without publishing')
    args = commands.add_parser('compare', help='Compare two stock catalogs')
    args.add_argument('left')
    args.add_argument('right')
    args = commands.add_parser('serve', help='Start the local explorer until Ctrl+C')
    args.add_argument('--port', type=int, default=8765)
    args.add_argument('--open', action='store_true', help='Open the local explorer in the default browser')
    args=commands.add_parser('shortest',help='Find one shortest route without a hop ceiling')
    args.add_argument('catalog')
    args.add_argument('start')
    args.add_argument('end')
    args.add_argument('--direction',choices=('uses','usedBy'),default='uses')
    args.add_argument('--applicable',action='store_true')
    args.add_argument('--scenario',default='')
    args=commands.add_parser('evidence',help='Read six independent tests for the 2.51 stock study')
    args.add_argument('catalog')
    for field in ('q','key','kind','method','state','review','tag'):
        args.add_argument('--'+field,default=argparse.SUPPRESS)
    for field in ('offset','limit'):
        args.add_argument('--'+field,type=int,default=argparse.SUPPRESS)
    args.add_argument('--text',action='store_true')
    args=commands.add_parser('classifications',help='Find unresolved stock 2.51 references by evidence flag')
    args.add_argument('catalog')
    args.add_argument('--group',choices=('resources','records','all'),default='resources')
    for field in ('q','flag','key','kind','review'):
        args.add_argument('--'+field,default=argparse.SUPPRESS)
    for field in ('offset','limit'):
        args.add_argument('--'+field,type=int,default=argparse.SUPPRESS)
    args.add_argument('--text',action='store_true')
    args=commands.add_parser('repairs',help='Inspect offline evidence')
    args.add_argument('catalog')
    args.add_argument('group',choices=('overview','study','refs','payloads','lipsync','versions','dialogue','clips','subtitles','variants','audio','provenance','events','widgets','reach','origins','resources','handlers','rigs','mask','rig','material','structures','conditions','scripts','names'))
    for field in ('key','edition','q','kind'):
        args.add_argument('--'+field,default=argparse.SUPPRESS)
    for field in ('offset','limit','sid','ordinal'):
        args.add_argument('--'+field,type=int,default=argparse.SUPPRESS)
    args=commands.add_parser('gameplay', help='Read gameplay records, script symbols, calls and scenarios')
    args.add_argument('catalog')
    args.add_argument('group')
    for field in ('key','edition','q','kind','scenario'):
        args.add_argument('--'+field,default=argparse.SUPPRESS)
    for field in ('offset','limit'):
        args.add_argument('--'+field,type=int,default=argparse.SUPPRESS)
    for name in ('structure','bindings','type','variant','world','impact'):
        args=commands.add_parser(name, help='Read '+name+' evidence from the local structure index')
        args.add_argument('catalog')
        args.add_argument('key')
        if name in ('world','impact'):
            if name=='impact':
                args.add_argument('--name')
            args.add_argument('--text',action='store_true')
            args.add_argument('--group')
            for option in ('sid','ordinal','chunk','offset'):
                args.add_argument('--'+option,type=int,default=argparse.SUPPRESS)
        if name=='variant':
            args.add_argument('name')
            args.add_argument('--sid',type=int)
            args.add_argument('--ordinal',type=int)
        if name=='bindings':
            args.add_argument('--cursor')
        if name=='structure':
            args.add_argument('--text',action='store_true')
            args.add_argument('--q',default='')
            for option in ('sid','ordinal','chunk','offset','field-offset','byte-offset','compiled-offset'):
                dest=option.replace('-offset','Offset')
                args.add_argument('--'+option,dest=dest,type=int,default=argparse.SUPPRESS)
    for name in ('explain','search','inspect','uses','usedBy','paths'):
        args = commands.add_parser(name, help='Print a readable resource report' if name=='explain'
                                   else 'Read ' + name + ' results as JSON')
        args.add_argument('catalog')
        if name == 'paths':
            args.add_argument('start')
            args.add_argument('end')
            args.add_argument('--depth', type=int, default=5)
            args.add_argument('--budget', type=int, default=1000)
            args.add_argument('--continuation', help='Resume using nextCursor from the last path page')
            args.add_argument('--timeout-ms', type=int, default=2000, help='Cooperative time limit per page')
            args.add_argument('--text', action='store_true', help='Print a readable path report')
            args.add_argument('--direction', choices=('uses','usedBy'), default='uses')
            args.add_argument('--applicable', action='store_true', help='Exclude false branches, keep unknowns')
        elif name == 'search':
            args.add_argument('q', nargs='?', default='')
        else:
            args.add_argument('key')
        if name in ('uses','usedBy'):
            args.add_argument('--cursor', type=int, default=0)
        args.add_argument('--limit', type=int, default=argparse.SUPPRESS)
        args.add_argument('--scenario', default='')
        args.add_argument('--profile', default='')
    return root


def run(options, home=HOME, *, cancelled=None):
    args = vars(options).copy()
    command = args.pop('command')
    if command == 'serve':
        with server(home, options.port) as app:
            url = f'http://127.0.0.1:{app.server_port}/'
            print(f'EDGEdb  {url}  (Ctrl+C to stop)', flush=True)
            if options.open:
                import webbrowser
                webbrowser.open(url)
            app.serve_forever()
    elif command == 'demo':
        return demo(home)
    elif command == 'deepen':
        from .publication import deepen
        if options.pause_after is not None and options.pause_after < 1:
            raise ValueError('--pause-after must be positive')
        def progress(text):
            print(text,file=sys.stderr,flush=True)
        def tick(sid, n, total):
            if n==total or n % 16384 == 0:
                progress(f'Archive {sid} · {n:,} of {total:,} records checked')
        return deepen(home,options.catalog,options.root,tick=tick,progress=progress,stop=options.pause_after)
    elif command == 'scan':
        if options.pause_after is not None and options.pause_after < 1:
            raise ValueError('--pause-after must be positive')
        def report(number, label, resumed):
            print(f'{number:3}  {"checked" if resumed else "read"}  {label}', file=sys.stderr, flush=True)
        return scan(home, options.catalog, options.root, options.names,
                    clean=options.clean, pause_after=options.pause_after, progress=report, headers=options.header)
    elif command == 'compare':
        return compare(current(home, options.left), current(home, options.right))
    if command == 'shortest':
        from .traversal import shortest
        from .query import Reader,typed
        with Reader(current(home,args['catalog']),args['scenario']) as reader:
            return shortest(reader,typed(args['start']),typed(args['end']),args['direction'],args['applicable'])
    if command=='evidence' and args.pop('text'):
        from .reference_evidence import report
        return report(dispatch(published(home),command,args))
    if command=='classifications' and args.pop('text'):
        from .classification import report
        return report(dispatch(published(home),command,args))
    if command == 'explain':
        return dispatch(published(home), 'inspect', args)['report']
    if command in ('structure','world','impact') and args.pop('text'):
        return dispatch(published(home), command, args)['report']
    if command == 'paths' and args.pop('text', False):
        return path_report(dispatch(published(home), command, args, cancelled=cancelled))
    return dispatch(published(home), command, args, cancelled=cancelled)


def main():
    try:
        options = parser().parse_args()
        interrupted = False
        if options.command == 'paths':
            def cancel(signum, frame):
                nonlocal interrupted
                interrupted = True
            previous = signal.signal(signal.SIGINT,cancel)
            try:
                result = run(options, cancelled=lambda: interrupted)
            finally:
                signal.signal(signal.SIGINT, previous)
        else:
            result = run(options)
        if isinstance(result,str):
            if hasattr(sys.stdout,'reconfigure'):
                sys.stdout.reconfigure(encoding='utf8')
            print(result, end='')
        elif result is not None:
            print(json.dumps(result, indent=2))
        if interrupted:
            return 130
    except KeyboardInterrupt:
        print('Stopped.', file=sys.stderr)
        return 130
    except (ValueError, OverflowError, OSError, sqlite3.Error) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
