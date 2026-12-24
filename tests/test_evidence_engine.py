"""Stock 2.51 receipt regressions. Read published evidence, never open the game."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import re
import struct
import unittest

from edgedb.names import depot_id
from edgedb.storage import HOME, open_readonly
from tools.evidence_engine import occurrences

PLAN = Path(__file__).resolve().parents[1] / 'planning'
STORE = HOME / 'structures'
UNCONFIRMED = 'depot:4692789510833865549'
MIXED = 'depot:10003492020320554045'


def report(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


class LiteralScan(unittest.TestCase):
    @unittest.skipUnless(find_spec('numpy'), 'NumPy is required by the byte scanner')
    def test_unaligned_boundary_overlap_and_low_bit_collision(self):
        value = 0xFE10123456789ABC
        key = 'depot:' + str(value)
        encoded = struct.pack('<Q', value)
        decoy = struct.pack('<Q', value ^ (1 << 47))
        data = bytearray((1 << 20) + 25)
        positions = [3, (1 << 20) - 3, (1 << 20) + 1 + 16]
        for pos in positions:
            data[pos:pos+8] = encoded
        data[38:46] = decoy
        self.assertEqual(occurrences(data, [key]), {key: positions})
        self.assertEqual(occurrences(encoded[:-1], [key]), {})
        self.assertEqual(occurrences(encoded, [key]), {key: [0]})
        repeated = 'depot:' + str(int.from_bytes(b'x' * 8, 'little'))
        self.assertEqual(occurrences(b'x' * 10, [repeated]), {repeated: [0, 1, 2]})


@unittest.skipUnless((PLAN/'evidence-engine.json').is_file(), 'Published evidence unavailable')
class EngineReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = report('evidence-engine')
        cls.rows = cls.engine['byID']
        cls.anims = report('classify-anims')
        cls.actors = cls.anims['byID']
        cls.twins = report('lipsync-twins')['byID']

    def test_all_input_receipts_and_explicit_routes(self):
        report_data = self.engine
        self.assertEqual(report_data['schema'], 'edgedb.engine-evidence.1')
        self.assertEqual(report_data['catalog'], 'stock251')
        for name, digest in report_data['sources'].items():
            self.assertEqual(sha256((PLAN/(name+'.json')).read_bytes()).hexdigest(), digest, name)
        fresh = report('fresh-imports')
        for name in ('snapshot', 'generation'):
            self.assertEqual(report_data[name], fresh[name])
        keys = {v['key'] for v in fresh['missing'] + fresh['physical']}
        self.assertEqual(len(keys), 27530)
        self.assertEqual(keys, self.rows.keys())
        imports = report('classify-imports')['byID']
        counts, branches, states = Counter(), Counter(), Counter()
        source_ids = set()
        for k, row in self.rows.items():
            self.assertRegex(k, r'^depot:[0-9]+$')
            self.assertEqual(set(row), {'explicit', 'behavior', 'negative'})
            for part in row.values():
                self.assertTrue(part['summary'].strip() and part['state'], k)
            ex, mode = row['explicit'], row['behavior']
            states[ex['state']] += 1
            self.assertEqual(mode['state'], mode['branches'][0], k)
            branches.update(mode['branches'])
            src = imports.get(k, {})
            slots = src.get('slots', [])
            expected = sorted(tuple(t[:5]) for t in slots)
            found = sorted((owner,sid,n,pos,int(loc)) for _,verb,owner,sid,n,pos,loc in ex['edges']
                           if verb=='imports')
            self.assertEqual(found, expected, k)
            self.assertEqual(ex['fields'], sum(len(s[6]) for s in slots), k)
            self.assertEqual(set(ex['routes']), set(src.get('groups', [])), k)
            for route in ex['routes'].values():
                if route:
                    self.assertEqual(route[-1][1], k)
                    self.assertEqual([x[1] for x in route[:-1]], [x[0] for x in route[1:]])
                    self.assertTrue(all(isinstance(x[2], str) and re.fullmatch('-?[0-9]+', x[2]) for x in route))
            owners = {e[2] for e in ex['edges']} | {e[0] for e in ex['compiledUses']}
            self.assertEqual(owners, ex['incomingToOwners'].keys(), k)
            source_ids.update(owners)
            counts.update(edge[1] for edge in ex['edges'])
            counts.update(fields=ex['fields'], packages=len(ex['compiledUses']),
                          compiledUses=sum(t[-1] for t in ex['compiledUses']), compiledIDs=bool(ex['compiledUses']),
                          inboundOwners=len(owners), reachRoutes=len(ex['routes']),
                          mixedOrigins=ex['state']=='import-and-typed', multiStudy=len(mode['branches'])>1,
                          local=bool(row['negative']['localEntries']))
        counts.update(ids=len(keys), directSourceIDs=len(source_ids))
        self.assertEqual(counts, report_data['counts'])
        self.assertEqual(states, {'import':26118, 'typed':1345, 'import-and-typed':67})
        self.assertEqual((counts['imports'], counts['fields'], counts['compiledUses']), (41701,66884,43850))
        self.assertEqual(branches, report_data['branches'])
        self.assertEqual((branches['selected-with-event'], branches['selected-no-event'],
                          branches['no-selection']), (8037,2892,6392))

    def test_all_counterevidence(self):
        swaps = defaultdict(list)
        for item in report('fresh-install')['contentSwaps']['overlap']:
            self.assertFalse(item['destinationPresent'])
            swaps[item['source']].append(item)
        image = report('classify-resources')['keyOffsets']
        physical = report('classify-physical')['byID']
        local = defaultdict(list)
        if (STORE/'repair-refs.sqlite').is_file():
            with closing(open_readonly(STORE/'repair-refs.sqlite')) as db:
                for k,src,sid,n,pos,entry in db.execute(
                    "SELECT k,src,sid,ordinal,pos,entry FROM local WHERE cat='stock251' ORDER BY k,src,sid,ordinal,pos"):
                    local[k].append([src,sid,n,pos,json.loads(entry)])
        states, offsets, ids = Counter(), Counter(), Counter()
        for k, row in self.rows.items():
            negative = row['negative']
            self.assertEqual(negative['exactProviderCount'], 0, k)
            self.assertEqual(negative['contentSwaps'], swaps.get(k, []), k)
            self.assertEqual(negative['executableOffsets'], image.get(k, []), k)
            if local:
                self.assertEqual(negative['localEntries'], local.get(k, []), k)
            expected = {}
            for edition, info in physical.get(k, {}).get('editions', {}).items():
                typed = sorted({f['exactValueAt'] for f in info['fields']})
                if typed:
                    expected[edition] = dict(typed=typed, offsets=typed)
                    offsets[edition] += len(typed)
                    ids[edition] += 1
            self.assertEqual(negative['cacheOccurrences'], expected, k)
            state = ('stock-swap' if k in swaps else 'cache-literal' if expected else
                     'image-literal' if image.get(k) else 'host-local' if negative['localEntries'] else 'no-static-match')
            self.assertEqual(negative['state'], state, k)
            states[state] += 1
        self.assertEqual(states, {'stock-swap':2,'cache-literal':175,'image-literal':2,
                                  'host-local':17,'no-static-match':27334})
        for edition, n, positions in [('base',160,161),('ep1',175,176),('scripts',0,0)]:
            scan = self.engine['cacheScan'][edition]
            self.assertEqual((scan['ids'],scan['typedIds'],ids[edition]), (n,n,n))
            self.assertEqual((scan['offsets'],scan['typedOffsets'],offsets[edition]), (positions,)*3)

    def test_revision_and_direct_are_independent(self):
        self.assertEqual(len(self.actors), 17520)
        self.assertEqual(self.actors.keys(), self.twins.keys())
        confirmed, unconfirmed, direct, twins = set(), set(), set(), set()
        totals = Counter()
        for k, row in self.actors.items():
            revisions = row.get('revisionRows', [])
            selected = self.rows[k]['behavior'].get('selection')
            if selected:
                self.assertEqual(selected['listedRevisions'], len(revisions), k)
            twin = self.twins[k]
            if twin['revision']:
                twins.add(k)
            if row.get('mapped'):
                direct.add(k)
            accepted = [v for v in revisions if v['confirmed']]
            self.assertEqual(bool(accepted), 'revisedComparison' in row, k)
            self.assertEqual(twin['versionEvidence'] in ('revision-only','direct-and-revision'), bool(accepted), k)
            if accepted:
                confirmed.add(k)
                self.assertEqual(row['revisedComparison'], {f:accepted[0][f] for f in ('scene','target','path')})
                self.assertEqual(row['revisedComparison']['target'], twin['twin']['key'])
            for v in revisions:
                self.assertIs(type(v['confirmed']), bool)
                totals[v['confirmed']] += 1
                for field in ('scene','source','database','target'):
                    self.assertRegex(v[field], r'^depot:[0-9]+$')
                self.assertRegex(v['voice'], r'^[0-9]+$')
                self.assertEqual('depot:'+depot_id(v['path']), v['target'])
                if not v['confirmed']:
                    unconfirmed.add(k)
        self.assertEqual(totals, {True:9591,False:1})
        self.assertEqual(unconfirmed, {UNCONFIRMED})
        self.assertNotIn(UNCONFIRMED, confirmed)
        self.assertIn(MIXED, direct & confirmed)
        self.assertEqual((len(confirmed),len(direct & confirmed),len(confirmed-direct)), (8354,2724,5630))
        self.assertTrue(confirmed <= twins)
        self.assertEqual((len(twins-confirmed),len((twins-confirmed)&direct)), (30,23))
        self.assertEqual(Counter(self.twins[k]['versionEvidence'] for k in twins-confirmed),
                         {'unconfirmed-actor':1,'path-and-voice-only':29})
        self.assertEqual(self.anims['sceneResults']['directAndRevised'], 2724)

    @unittest.skipUnless((STORE/'repair-versions.sqlite').is_file(), 'Private version index unavailable')
    def test_all_9592_version_comparisons_in_source_order(self):
        expected = defaultdict(list)
        with closing(open_readonly(STORE/'repair-versions.sqlite')) as db:
            for entry in db.execute("""SELECT k,main AS scene,provider AS target,asset AS path,src AS source,
                    sid,ordinal,slot,byte,actor,voice,entry,db AS 'database',sceneIndex,changeIndex,revision,confirmed
                    FROM comparison WHERE cat='stock251' ORDER BY rowid"""):
                row = dict(entry)
                row['confirmed'] = bool(row['confirmed'])
                expected[row.pop('k')].append(row)
        self.assertEqual(sum(map(len,expected.values())),9592)
        self.assertEqual(expected.keys(), {k for k,v in self.actors.items() if 'revisionRows' in v})
        for k, rows in expected.items():
            self.assertEqual(self.actors[k]['revisionRows'], rows, k)

    def test_actor_index_routes_and_foreign_choices(self):
        """Build a reverse index from the original bindings without using engine.selections."""
        originals, reverse = {}, defaultdict(list)
        for k, row in self.actors.items():
            incoming = row.get('bindings', [])
            self.assertEqual(len(incoming), row.get('actors',0))
            for b in incoming:
                address = b['sid'], b['ordinal'], b['actor']
                self.assertNotIn(address, originals)
                if b.get('target'):
                    target = b['target']
                    branch = 'mapAbsent' if target in self.rows else 'mapSupplied'
                else:
                    target = b.get('localKey', k if b['local']=='sameMissing' else None)
                    branch = ('outOfRange' if target is None else 'sameMissing' if target==k else
                              'differentMissing' if target in self.rows else 'differentSupplied')
                originals[address] = (k,b,branch,target)
                reverse[target].append(address)
        self.assertEqual(len(originals),23342)
        mapping = Counter()
        selected, foreign, linked, linked_foreign = set(), set(), set(), set()
        fully, linked_fully = set(), set()
        foreign_calls = linked_calls = 0
        by_group, distinct = defaultdict(Counter), defaultdict(lambda: defaultdict(set))
        groups_seen = set()
        for k, row in self.rows.items():
            proof = row['behavior'].get('selection')
            if not proof:
                self.assertFalse(reverse.get(k),k)
                self.assertFalse(self.actors.get(k,{}).get('bindings'),k)
                continue
            groups_seen.add(k)
            original = self.actors[k]
            outgoing, inputs = Counter(), []
            scenes = proof['scenes']
            self.assertEqual(set(scenes), {b['scene'] for b in proof['bindings']})
            for record in proof['bindings']:
                addr = record['archive'],record['ordinal'],record['actor']
                source,b,branch,target = originals[addr]
                self.assertEqual((record['original'],record['selected'],record['branch']), (source,target,branch))
                self.assertEqual((record['scene'],record['voice'],record['role'],record['declared'],record['index']),
                                 (b['scene'],b['voice'],b['role'],b['slot'],b['index']))
                self.assertRegex(record['voice'], r'^[0-9]+$')
                self.assertIn(k,(source,target))
                if source==k:
                    outgoing[branch]+=1
                    mapping[branch]+=1
                if target!=k:
                    continue
                inputs.append(addr)
                selected.add(k)
                events = record['events']
                if events:
                    linked.add(k)
                if source!=k:
                    foreign.add(k)
                    if events:
                        linked_foreign.add(k)
                    if original.get('bindings') and all(x['lookup']=='presentUses' for x in original['bindings']):
                        fully.add(k)
                        foreign_calls+=1
                        if events:
                            linked_fully.add(k)
                            linked_calls+=1
                scene = scenes[record['scene']]
                edges = scene['incoming']
                kinds = Counter(edge[2] for edge in edges)
                self.assertEqual(kinds, scene['kinds'])
                group = ('no-edges' if not edges else 'version-only' if set(kinds)=={'scenesversions'} else
                         'quest-import' if any(t[2]=='questphase' and t[6]=='imports' for t in edges) else
                         'other-incoming')
                self.assertEqual(group, scene['group'])
                by_group[group].update(selections=1,withEvent=bool(events))
                distinct[group]['keys'].add(k)
                distinct[group]['scenes'].add(b['scene'])
                if events:
                    distinct[group]['withEventKeys'].add(k)
            self.assertCountEqual(reverse[k],inputs)
            self.assertEqual(outgoing,proof['outgoing'])
            self.assertEqual(sum(outgoing.values()),len(original.get('bindings',[])))
            self.assertEqual(proof['selected'],len(inputs))
            self.assertEqual(proof['foreign'],sum(originals[a][0]!=k for a in inputs))
            n = [originals[a][1].get('events',0) for a in inputs]
            self.assertEqual(proof['linked'],sum(t>0 for t in n))
            self.assertEqual(proof['eventLinks'],sum(n))
            state = 'selected-with-event' if any(n) else 'selected-no-event' if inputs else 'no-selection'
            self.assertEqual(row['behavior']['state'],state,k)
        self.assertEqual(len(groups_seen),17321)
        self.assertEqual(mapping, {'mapSupplied':8002,'mapAbsent':3,'differentMissing':3109,
                                   'sameMissing':11991,'differentSupplied':1,'outOfRange':236})
        self.assertEqual(mapping,self.engine['actorChoices'])
        self.assertEqual((len(fully),len(linked_fully),foreign_calls,linked_calls),(542,313,550,313))
        self.assertEqual(self.engine['selection'],dict(
            selected=len(selected),withEvent=len(linked),incomingForeign=len(foreign),
            incomingForeignWithEvent=len(linked_foreign),fullyMappedAlsoSelected=len(fully),
            fullyMappedAlsoSelectedWithEvent=len(linked_fully),fullyMappedForeignBindings=foreign_calls,
            fullyMappedLinkedForeignBindings=linked_calls))
        for group in by_group:
            by_group[group].update({label:len(values) for label,values in distinct[group].items()})
        self.assertEqual(by_group,self.engine['sceneCallerCounts'])
        self.assertEqual(sum(v['selections'] for v in by_group.values()),15103)

    @unittest.skipUnless(all((STORE/f'{name}.sqlite').is_file() for name in ['trace-scenes','repair-lipsync']),
                         'Private actor/event indexes unavailable')
    def test_physical_actor_and_dialogue_joins(self):
        with closing(open_readonly(STORE/'repair-lipsync.sqlite')) as db:
            actors = {(r['sid'],r['ordinal'],r['actor']):r
                      for r in db.execute("SELECT * FROM actor WHERE cat='stock251'")}
        self.assertEqual(len(actors),23342)
        with closing(open_readonly(STORE/'trace-scenes.sqlite')) as db:
            data = db.execute("""SELECT sid,ordinal,actor,count(*),count(DISTINCT line),sum(role='primary'),
                      sum(role='additional'),sum(direct!=0),sum(revised!=0),sum(other!=0),
                      sum(direct=0 AND revised=0),min(rowid)
                      FROM uses WHERE cat='stock251' AND role IN ('primary','additional') GROUP BY sid,ordinal,actor""")
            expected = {}
            for sid,n,i,*totals in data:
                example = db.execute("""SELECT k,src,sid,ordinal,actor,line,ruid,event,role,direct,revised,other,sound
                                        FROM uses WHERE rowid=?""",(totals.pop(),)).fetchone()
                scores = dict(zip(('eventLinks','distinctLines','primary','additional','direct',
                                   'revised','other','neither'),totals))
                expected[sid,n,i] = dict({field:v for field,v in scores.items() if v},example=dict(example))
        seen = set()
        for row in self.rows.values():
            selection = row['behavior'].get('selection',{})
            for b in selection.get('bindings',[]):
                addr = b['archive'],b['ordinal'],b['actor']
                seen.add(addr)
                a = actors[addr]
                self.assertEqual((a['src'],a['k'],a['slot'],a['voice']),
                                 (b['scene'],b['original'],b['declared'],b['voice']))
                if a['provider']:
                    self.assertEqual(b['selected'],a['provider'])
                    self.assertEqual(b['branch'],'mapSupplied' if a['present'] else 'mapAbsent')
                else:
                    self.assertNotIn(b['branch'],('mapSupplied','mapAbsent'))
                self.assertEqual(b['events'],expected.get(addr,{}),addr)
        self.assertEqual(seen,actors.keys())

    def test_concrete_structural_controls(self):
        rows = self.rows
        overlap = rows['depot:10019914969587089628']['behavior']['selection']
        self.assertEqual(overlap['outgoing'], {'mapSupplied':1})
        self.assertEqual((overlap['foreign'],overlap['linked'],overlap['eventLinks']),(1,1,15))
        other = next(x for x in overlap['bindings'] if x['branch']=='differentMissing')
        self.assertEqual((other['role'],other['declared'],other['index']),('player',2,0))
        self.assertEqual(other['events']['neither'],15)
        control = rows['depot:6659711749663736072']['behavior']['selection']['bindings'][0]
        self.assertEqual((control['branch'],control['selected']),('differentSupplied','depot:13760608060793465122'))
        self.assertEqual(rows['depot:16276890957210087814']['behavior']['branches'],['compiled','physical-animation'])
        origin = rows['depot:10015602568214601129']['behavior']['alignment']
        self.assertEqual((origin['supplied'],origin['sourceMatch'],origin['withAbsentLink']),(30,30,0))
        cover = rows['depot:7682590924856945135']['behavior']
        self.assertEqual(cover['state'],'empty-selector')
        self.assertEqual(cover['roles'],{'animAnimNode_AnimDatabase.animDataBase.animDatabase':1})
        for k,fields,peers in [('depot:15310493020661802135',10907,10907),
                               ('depot:9562379042030747676',10957,10940)]:
            body = rows[k]['behavior']
            self.assertEqual(body['branches'],['setup','RE_FACIAL'])
            self.assertEqual(body['setup']['totalFacialFields'],fields)
            self.assertEqual(body['setup']['sameListFacialPeer'],peers)
        modes = Counter()
        for k,source in report('classify-resources')['byID'].items():
            if not source.get('atlases'):
                continue
            decisions = Counter()
            for binding in source['atlases']:
                target = (binding['slots'][1] or {}).get('key')
                if str(binding['single']).lower() not in ('1','true'):
                    decisions['resolutionDependent']+=1
                elif not target:
                    decisions['emptyFirstSlot']+=1
                else:
                    decisions['singleRequestsKey' if k==target else 'singleBypassesKey']+=1
            self.assertEqual(decisions,rows[k]['behavior']['atlasModes'],k)
            modes.update(decisions)
        self.assertEqual(modes,{'singleRequestsKey':4,'singleBypassesKey':208,'emptyFirstSlot':6,'resolutionDependent':2})


if __name__=='__main__':
    unittest.main()
