"""A query is pinned to one immutable database. No editor or process state."""
from contextlib import closing
from functools import lru_cache
import json
import re

from .names import depot_id
from .classification import overlay,brief_row
from .storage import open_readonly, SCHEMA
from .traversal import search as search_paths
from .reading import label, read_resource, markdown, describe_resource as describe
from .vocabulary import EXAMPLES, match_kind


def evaluate(rule, facts):
    """Return true, false or unknown and the inputs still needed for a decision."""
    if rule is None:
        return 'true', []
    if 'eq' in rule:
        key, value = rule['eq']
        if key not in facts:
            return 'unknown', [key]
        return ('true' if type(value) is type(facts[key]) and facts[key] == value else 'false'), []
    if 'not' in rule:
        state, missing = evaluate(rule['not'], facts)
        return {'true':'false', 'false':'true', 'unknown':'unknown'}[state], missing
    for op, winner, fallback in [('all','false','true'), ('any','true','false')]:
        if op in rule:
            unknown = set()
            for child in rule[op]:
                state, missing = evaluate(child, facts)
                if state == winner:
                    return winner, []
                unknown.update(missing)
            return ('unknown', sorted(unknown)) if unknown else (fallback, [])
    return 'unknown', ['unsupported rule']


def typed(key):
    if not isinstance(key, str) or not key or len(key) > 1024:
        raise ValueError('Expected a non-empty key up to 1024 characters')
    if key.isascii() and key.isdecimal():
        key = 'depot:' + key
    if key.startswith('depot:'):
        if not re.fullmatch('depot:(0|[1-9][0-9]{0,19})', key) or int(key[6:]) >= 2**64:
            raise ValueError('Expected a decimal unsigned 64-bit depot ID')
    elif ':' not in key or '\\' in key or '/' in key:
        key = 'depot:' + depot_id(key)
    return key


def read_info(db):
    info = json.loads(db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
    if info['schema'] != SCHEMA:
        raise ValueError('Incompatible catalog schema')
    return info


def lookup_name(db, key):
    row = db.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1', (key,)).fetchone()
    return row[0] if row else None


def catalogs(paths):
    items = []
    for name, path in paths.items():
        with closing(open_readonly(path)) as db:
            info = read_info(db)
            if info['id'] != name or path.stem != name + '-' + info['snapshot']:
                raise ValueError('Catalog pointer and snapshot disagree')
            examples = [dict(ex, title=describe(ex['key'], lookup_name(db, ex['key']))['title'])
                        for ex in info['examples']]
            item = dict(info,displayTitle=label(info),examples=examples)
            if info['kind']=='stock':
                from .structures import publication
                _, coverage = publication(path.parent,name,info['snapshot'])
                if coverage:
                    item['structure'] = coverage
            items.append(item)
    return {'catalogs': items}


class Reader:
    def __init__(self, path, scenario='', profile=''):
        self.db = open_readonly(path)
        try:
            self.info = read_info(self.db)
            self.structure_coverage = None
            if self.info.get('deep'):
                from .structures import publication
                _, evidence = publication(path.parent,self.info['id'],self.info['snapshot'])
                if evidence:
                    self.structure_coverage = 'separate-structure-index'
            self.sources = dict(self.db.execute('SELECT id,name FROM sources'))
            self.scenario, self.facts = self._selection('scenarios', scenario)
            self.profile, self.order = self._selection('profiles', profile)
            from .repairs import recovered
            self.recovered = recovered(self.info)
            evidence=overlay(self.info['id'],self.info['snapshot'])
            self.classifications=evidence[1] if evidence else {}
            self.name = lru_cache(1024)(self._name)
        except BaseException:
            self.db.close()
            raise

    def _selection(self, kind, requested):
        options = self.info[kind]
        if requested and requested not in options:
            raise ValueError('Unsupported option for ' + kind)
        if not options:
            return '', None
        chosen = requested or options[0]
        row = self.db.execute('SELECT v FROM meta WHERE k=?', (kind,)).fetchone()
        return chosen, json.loads(row[0])[chosen]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.name.cache_clear()
        self.db.close()

    def context(self):
        return dict(contract='0.1', catalog=self.info['id'], snapshot=self.info['snapshot'],
                    scenario=self.scenario, profile=self.profile, observation='untested',
                    fieldCoverage='synthetic' if self.info['kind']=='fixture' else self.structure_coverage or 'not-scanned',
                    coverage=self.info['scope'])

    def _name(self, key):
        return lookup_name(self.db, key) or self.recovered.get(key,{}).get('path')

    def known(self, key):
        return (key.startswith("depot:") and key in self.classifications) or self.name(key) is not None or any(self.db.execute(sql, (key,)).fetchone() for sql in (
            'SELECT 1 FROM providers WHERE k=?', 'SELECT 1 FROM edges WHERE dst=?'))

    def search(self, q='', limit=40):
        if len(q) > 512 or not 1 <= limit <= 200:
            raise ValueError('Search accepts 512 characters and 1–200 results')
        found = {}
        def add(key):
            if key not in found:
                name = self.name(key)
                reading = describe(key,name)
                found[key] = dict(key=key, name=name, title=reading['title'], kind=reading['kind'])
                if key in self.classifications:found[key]['classification']=brief_row(self.classifications[key])
        numeric = q.isascii() and q.isdecimal()
        if q:
            key = typed(q)
            if self.known(key):
                add(key)
            if not numeric and not q.startswith('depot:'):
                words = q.lower().split()
                for alias, entry in self.recovered.items():
                    if words and all(word in entry['path'].lower() for word in words):
                        add(alias)
                for alias, title in EXAMPLES.items():
                    if words and all(word in title.lower() for word in words) and self.known(alias):
                        add(alias)
                pattern = '%' + '%'.join(s.replace('!', '!!').replace('%', '!%').replace('_', '!_')
                                         for s in words) + '%'
                terms = [pattern] + ['%.'+s.replace('_','!_') for s in match_kind(words)]
                clauses = " OR ".join(["name LIKE ? ESCAPE '!'"] * len(terms))
                rows = self.db.execute("SELECT k FROM names WHERE " + clauses +
                                       " ORDER BY name COLLATE NOCASE,k", terms)
                for row in rows:
                    add(row[0])
                    if len(found) > limit:
                        break
                if len(found)<=limit:
                    for item in self.classifications.values():
                        if item['group']=='resources' and item['path'] and words and all(w in item['path'].lower() for w in words):
                            add(item['key'])
                            if len(found)>limit:break
        else:
            for ex in self.info['examples']:
                add(ex['key'])
            for row in self.db.execute('SELECT DISTINCT k FROM providers ORDER BY k LIMIT ?', (limit+1,)):
                add(row[0])
        return dict(self.context(), matches=list(found.values())[:limit], truncated=len(found)>limit)

    def providers(self, key):
        items = []
        for row in self.db.execute('SELECT * FROM providers WHERE k=? ORDER BY sid,ordinal LIMIT 201', (key,)):
            items.append(dict(source=self.sources[row['sid']], ordinal=row['ordinal'], selected=False,
                              digest=row['digest'], rawSize=row['rawSize'], storedSize=row['storedSize'],
                              segments=[row['segLo'], row['segHi']], dependencies=[row['depLo'], row['depHi']]))
        winners = items
        if self.order:
            # Only the synthetic profiles define precedence. Highest priority is last.
            for source in reversed(self.order):
                active = [p for p in items if p['source'] == source]
                if active:
                    winners = active
                    break
        if len(winners) == 1 and len(items) <= 200:
            winners[0]['selected'] = True
            resolution = 'selected'
        else:
            resolution = 'ambiguous' if items else 'absent-in-scope'
        if key.startswith('embedded:') and self.db.execute(
                "SELECT 1 FROM edges WHERE dst=? AND verb='embeds'", (key,)).fetchone():
            resolution = 'embedded'
        if key.startswith(('opus.audio:','wwise.bank:','wwise.media:')) and self.db.execute(
                "SELECT 1 FROM edges WHERE dst=? AND label='m'",(key,)).fetchone():
            resolution = 'audio-id'
        return resolution, items[:200], len(items) > 200

    def _edge(self, row):
        if row['label'] in ('h','m'):
            archive = self.sources[row['sid']]
            loc = f"{archive} · row {row['ordinal']}"
            if row['label'] == 'm':
                label = f"media-{row['sid']}-{row['ordinal']}-{row['pos']}"
                location = loc + ' · ' + row['location']
                evidence = 'Media table'
            else:
                label = f"cr2w-{row['sid']}-{row['ordinal']}-{row['pos']}"
                path,flags,cls,owners = json.loads(row['guard'])
                location = loc + f" · imports[{row['pos']}] · offset {row['location']} · flags {flags}"
                evidence = 'CR2W header'
            condition, missing = 'unknown', ['activation rule']
        elif row['sid'] is not None and row['label']:
            label, location = row['label'], row['location']
            condition, missing, evidence = 'unknown', ['activation rule'], 'CR2W header'
        elif row['sid'] is not None:
            label = f"rdar-{row['sid']}-{row['ordinal']}-{row['pos']}"
            location = f"{self.sources[row['sid']]} · row {row['ordinal']} · dependency {row['pos']}"
            condition, missing, evidence = 'unknown', ['activation rule'], 'RDAR index'
        else:
            label, location = row['label'], row['location']
            condition, missing = evaluate(json.loads(row['guard']), self.facts)
            evidence = 'synthetic field'
        result = dict(id=label, source=row['src'], target=row['dst'], sourceName=self.name(row['src']),
                    targetName=self.name(row['dst']), relation=row['verb'] or 'archive-dependency',
                    location=location, condition=condition, missingInputs=missing, evidence=evidence)
        if row['label'] == 'h':
            result['import'] = dict(path=path,flags=flags,className=cls,ordinal=row['pos'],
                                    offset=int(row['location']),embedded=json.loads(owners) if owners else [])
        elif row['label'] == 'm':
            result['media'] = json.loads(row['guard'])
        elif evidence == 'CR2W header':
            result['import'] = json.loads(row['guard'])
        if 'corresponds' in row.keys() and row['corresponds'] is not None:
            result['corresponds'] = row['corresponds']
        if result['target'] in self.classifications:
            result['targetClassification']=brief_row(self.classifications[result['target']])
        for side in ('source','target'):
            result[side+'Title'] = describe(result[side], result[side+'Name'])['title']
        return result

    def neighbors(self, key, direction, limit=50, cursor=0):
        key = typed(key)
        if direction not in ('uses','usedBy') or not 1 <= limit <= 200 or cursor < 0 or cursor > 2**63-1:
            raise ValueError('Expected uses or usedBy, a limit of 1–200 and a valid cursor')
        col = 'src' if direction == 'uses' else 'dst'
        rows = self.db.execute('SELECT rowid,* FROM edges WHERE ' + col +
                               '=? AND rowid>? ORDER BY rowid LIMIT ?', (key, cursor, limit+1)).fetchall()
        return dict(self.context(), key=key, direction=direction,
                    matches=[self._edge(row) for row in rows[:limit]],
                    truncated=len(rows)>limit, nextCursor=rows[limit-1][0] if len(rows)>limit else None)

    def inspect(self, key, limit=50):
        key = typed(key)
        resolution, providers, clipped = self.providers(key)
        outgoing = self.neighbors(key, 'uses', limit)
        incoming = self.neighbors(key, 'usedBy', limit)
        aliases = [dict(row) for row in self.db.execute('SELECT name,origin FROM names WHERE k=?', (key,))]
        if key in self.recovered:
            rec=self.recovered[key]
            aliases.append(dict(name=rec['path'],origin='Recovered from '+rec['method']+' · exact ID'))
        issues = [dict(row) for row in self.db.execute('SELECT * FROM issues WHERE location=?', (key,))]
        context = self.context()
        header = self.info.get('headers',{}).get(key)
        checks = []
        if self.info.get('deep'):
            checks = [dict(row) for row in self.db.execute("""
                SELECT s.name AS source,i.ordinal,i.status,i.kind,i.version,i.flags,i.imports,
                       i.embedded,i.reason,i.sha AS segmentSha256
                FROM inspections i JOIN sources s ON s.id=i.sid WHERE i.k=?
                ORDER BY i.sid,i.ordinal LIMIT 200""",(key,))]
            header = next((c for c in checks if c['status']=='decoded'),None)
        elif self.info['kind'] == 'stock':
            if header:
                context['coverage'] += f" This file has {header['imports']} import records."
            elif providers:
                context['coverage'] += ' This file’s header was not scanned. Empty results are inconclusive.'
        data = dict(context, key=key, name=self.name(key), aliases=aliases, header=header, headerRows=checks,
                    resolution=resolution, providers=providers, uses=outgoing['matches'],
                    usedBy=incoming['matches'], issueDetails=issues,
                    cursors={'uses':outgoing['nextCursor'], 'usedBy':incoming['nextCursor']},
                    truncated=clipped or outgoing['truncated'] or incoming['truncated'])
        data['totals'] = {}
        for direction, col, other, page in [('uses','src','dst',outgoing),('usedBy','dst','src',incoming)]:
            if page['truncated']:
                counts = self.db.execute(f'SELECT count(*),count(DISTINCT {other}) FROM edges WHERE {col}=?',
                                         (key,)).fetchone()
                data['totals'][direction] = dict(entries=counts[0],distinct=counts[1])
            else:
                side = 'source' if direction=='usedBy' else 'target'
                data['totals'][direction] = dict(entries=len(page['matches']),
                                                 distinct=len({edge[side] for edge in page['matches']}))
        if key.startswith("depot:") and key in self.classifications:
            item=self.classifications[key]
            data['classification']=dict(brief_row(item),review=item['review'],path=item['path'],
                                        pathBasis=item['pathBasis'],studies=item['studies'])
        data['reading'] = read_resource(self,data)
        data['report'] = markdown(data)
        return data

    def paths(self, start, end, depth=5, direction='uses', applicable=False, budget=1000, limit=25,
              continuation=None, cancelled=None, timeout_ms=2000):
        """Return one shortest-first page of simple paths within a pinned catalog."""
        return search_paths(self, typed(start), typed(end), depth, direction, applicable,
                            budget, limit, continuation, cancelled, timeout_ms)
