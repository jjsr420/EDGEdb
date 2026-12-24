"""Loopback-only, read-only explorer. A running service pins the published snapshots."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import select
import socket
import sqlite3
from time import monotonic
from urllib.parse import urlsplit, parse_qsl

from .query import Reader, catalogs
from .classification import annotate
from .storage import published
from .hud import stylesheet


def dispatch(paths, action, params, *, cancelled=None):
    """CLI and HTTP use the same contract and validation."""
    args = dict(params)
    if action == 'catalogs' and not args:
        return catalogs(paths)
    if action == 'capabilities' and not args:
        from .p10_contract import capabilities_descriptor
        return capabilities_descriptor(paths)
    catalog = args.pop('catalog', '')
    if catalog not in paths:
        raise ValueError('Unknown catalog')
    if action == 'evidence':
        from .reference_evidence import search
        if args.keys()-{'key','q','kind','method','state','tag','review','limit','offset'}:
            raise ValueError('Unsupported evidence parameter')
        for field in ('offset','limit'):
            if field in args:args[field]=int(args[field])
        return search(paths[catalog],catalog,**args)
    if action == 'classifications':
        from .classification import search
        if args.keys()-{'group','key','q','kind','flag','review','limit','offset'}:
            raise ValueError('Unsupported classification parameter')
        for field in ('limit','offset'):
            if field in args:args[field]=int(args[field])
        return search(paths[catalog],catalog,**args)
    if action == 'repairs':
        from .repairs import search
        if args.keys()-{'edition','group','key','q','kind','limit','offset','sid','ordinal'}:
            raise ValueError('Unsupported repairs parameter')
        for field in ('limit','offset','sid','ordinal'):
            if field in args:
                args[field]=int(args[field])
        return search(paths[catalog],catalog,**args)
    if action == 'gameplay':
        from .gameplay import gameplay
        if args.keys()-{'edition','group','key','q','kind','scenario','limit','offset'}:
            raise ValueError('Unsupported gameplay parameter')
        for field in ('limit','offset'):
            if field in args:
                args[field]=int(args[field])
        return gameplay(paths[catalog],catalog,**args)
    allowed = {'search': {'q','limit'}, 'inspect': {'key','limit'},
               'world': {'key','sid','ordinal','group','offset','chunk'},
               'impact': {'key','sid','ordinal','group','offset','chunk','name'},
               'structure': {'key','sid','ordinal','chunk','q','offset','fieldOffset','byteOffset','compiledOffset'},
               'bindings': {'key','cursor'}, 'type': {'key'}, 'variant': {'key','name','sid','ordinal'},
               'uses': {'key','limit','cursor'}, 'usedBy': {'key','limit','cursor'},
               'paths': {'start','end','depth','direction','applicable','budget','limit',
                         'continuation','timeout_ms'}}
    scenario = args.pop('scenario', '')
    profile = args.pop('profile', '')
    if action not in allowed or args.keys() - allowed[action]:
        raise ValueError('Unsupported operation or parameter')
    for field in ('cursor','limit','depth','budget','timeout_ms','sid','ordinal','chunk','offset',
                  'byteOffset','fieldOffset','compiledOffset'):
        if field in args and action != 'bindings':
            args[field] = int(args[field])
    if 'applicable' in args:
        if str(args['applicable']).lower() not in ('true','false'):
            raise ValueError('applicable expects true or false')
        args['applicable'] = str(args['applicable']).lower() == 'true'
    with Reader(paths[catalog], scenario, profile) as query:
        if action == 'search':
            return query.search(**args)
        if action == 'paths':
            if not args.get('start') or not args.get('end'):
                raise ValueError('Expected start and end')
            return query.paths(**args, cancelled=cancelled)
        if not args.get('key'):
            raise ValueError('Expected key')
        if action == 'inspect':
            return query.inspect(**args)
        if action=='impact':
            from .impact import impact
            return annotate(impact(query,paths[catalog].parent,**args),query.classifications)
        if action=='world':
            from .world import world
            return annotate(world(query,paths[catalog].parent,**args),query.classifications)
        if action=='variant':
            from .structures import variant
            if not args.get('name'):
                raise ValueError('Supply an exact appearance name')
            return annotate(variant(query,paths[catalog].parent,**args),query.classifications)
        if action in ('structure','bindings'):
            from .structures import structure, bindings
            operation = structure if action=='structure' else bindings
            return annotate(operation(query,paths[catalog].parent,**args),query.classifications)
        if action=='type':
            from .types_index import describe_type
            return describe_type(args['key'],paths[catalog].parent)
        return query.neighbors(direction=action, **args)


def server(home, port=0):
    paths = published(home)
    if not paths:
        raise ValueError('No catalogs. Run python -m edgedb demo first.')
    catalogs(paths)
    template = Path(__file__).with_name('explorer.html').read_text('utf8')
    html = template.replace('/*EDGE_HUD*/', stylesheet()).encode('utf8')

    impact_html = Path(__file__).with_name('impact.html').read_text('utf8').replace('/*EDGE_HUD*/',stylesheet()).encode('utf8')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, obj):
            is_html = isinstance(obj, bytes)
            data = obj if is_html else json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', ('text/html' if is_html else 'application/json')+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            self.send_header('Content-Security-Policy', "default-src 'none'; connect-src 'self'; "
                             "script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
                             "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def disconnected(self):
            # Browser cancellation closes the request. Check at most once per
            # 10 ms and never consume bytes from a later HTTP request.
            now = monotonic()
            if now < getattr(self,'next_check',0):
                return False
            self.next_check = now + 0.01
            try:
                readable,_,_ = select.select([self.connection],[],[],0)
                return bool(readable) and not self.connection.recv(1,socket.MSG_PEEK)
            except OSError:
                return True

        def do_GET(self):
            authority = '127.0.0.1:' + str(self.server.server_port)
            if (self.headers.get('Host') != authority or
                    self.headers.get('Origin', 'http://' + authority) != 'http://' + authority):
                return self.reply(403, {'error':'Local access only'})
            if len(self.path) > 8192:
                return self.reply(414, {'error':'Query too long'})
            try:
                url = urlsplit(self.path)
                if url.path == '/evidence':
                    from .storage import ROOT,HOME
                    if home!=HOME or 'stock251' not in paths:
                        return self.reply(404, {'error':'Stock 2.51 required'})
                    dispatch(paths,'evidence',dict(catalog='stock251',limit=1))
                    return self.reply(200,(ROOT/'artifacts/Evidence.html').read_bytes())
                if url.path == '/classifications':
                    from .storage import ROOT,HOME
                    if home!=HOME or 'stock251' not in paths:
                        return self.reply(404, {'error':'Stock 2.51 required'})
                    dispatch(paths,'classifications',dict(catalog='stock251',limit=1))
                    return self.reply(200,(ROOT/'artifacts/Classifications.html').read_bytes())
                if url.path == '/repairs':
                    from .storage import ROOT,HOME
                    if home!=HOME:
                        return self.reply(404, {'error':'Stock snapshots required'})
                    for catalog in ('stock25','stock251'):
                        dispatch(paths,'repairs',dict(catalog=catalog,group='overview'))
                    return self.reply(200,(ROOT/'artifacts/Repairs.html').read_bytes())
                if url.path == '/gameplay':
                    from .gameplay import page
                    return self.reply(200,page().encode('utf8'))
                if url.path == '/impact':
                    return self.reply(200,impact_html)
                if url.path == '/':
                    return self.reply(200, html)
                if not url.path.startswith('/api/'):
                    return self.reply(404, {'error':'Unknown route'})
                pairs = parse_qsl(url.query, keep_blank_values=True, max_num_fields=12)
                if len(dict(pairs)) != len(pairs):
                    raise ValueError('Repeated parameter')
                result = dispatch(paths, url.path[5:], dict(pairs), cancelled=self.disconnected)
                if result.get('limits') == ['cancelled']:
                    return
            except ValueError as exc:
                return self.reply(400, {'error':str(exc)})
            except (sqlite3.Error, OSError):
                return self.reply(503, {'error':'Catalog could not be read'})
            self.reply(200, result)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)
