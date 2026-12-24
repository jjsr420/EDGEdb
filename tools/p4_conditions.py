"""Build and check the Phase 4 condition graph from the four pinned TweakDB caches."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.storage import HOME, open_readonly, current, exclusive
from tools.index_packages import ROOTS
from tools.selection_equipment import DB as SOURCE, SCHEMA, extend, compact, twid
from edgedb.p4_conditions import DB, VERSION, search, evaluate

REPORT = ROOT / 'planning/p4-conditions.json'
SCOPE = {'IPrereq', 'HitPrereqCondition', 'AIActionCondition', 'AIActionSubCondition',
         'ObjectActionPrereq', 'AITicketCondition', 'PrereqCheck', 'Prereq', 'UICondition'}
HANDLERS = {
    'StatPrereq':'stat', 'ItemCreationPrereq':'stat', 'FactValuePrereq':'fact',
    'GameTimePrereq':'time', 'AIGameDifficultyCond':'difficulty',
    'GameplayTagsPrereq':'tags', 'VisualTagsPrereq':'visualTags', 'NPCTypePrereq':'npcType',
    'ItemInSlotPrereq':'equipment', 'StatusEffectPrereq':'status', 'IsPlayerPrereq':'isPlayer',
    'DistrictPrereq':'district', 'PlayerIsNewPerkBoughtPrereq':'perk',
    'AIActionAND':'AND', 'AIActionOR':'OR', 'AIActionCondition':'forward',
    'AlwaysTruePrereq':'always'
}
DDL = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,file TEXT,sha TEXT,scriptSha TEXT,
  counts TEXT, UNIQUE(cat,edition));
CREATE TABLE node(s INTEGER,k INTEGER, name TEXT,kind TEXT,at INTEGER,handler TEXT,mode TEXT,
  fields TEXT, PRIMARY KEY(s,k)) WITHOUT ROWID;
CREATE INDEX byname ON node(s,name);
CREATE TABLE item(s INTEGER,k INTEGER,name TEXT,fields TEXT,PRIMARY KEY(s,k)) WITHOUT ROWID;
CREATE TABLE link(s INTEGER,src INTEGER,field TEXT,idx INTEGER,dst INTEGER,flat INTEGER,at INTEGER,
  isCondition INTEGER);
CREATE INDEX outlinks ON link(s,src);
CREATE INDEX inlinks ON link(s,dst);
"""

def require(ok, message):
    if not ok:
        raise ValueError(message)


def suffixes(script):
    """Candidates only. Each .field must also reproduce an actual unassigned flat ID."""
    require(struct.unpack_from('<4sI',script)==(b'REDS',14), 'Unsupported REDS version')
    start, size = struct.unpack_from('<II',script,32)
    require(116 <= start <= start+size <= len(script), 'Bad REDS string bounds')
    result = {}
    for m in re.finditer(rb'(?<=\0)\.[A-Za-z_][0-9A-Za-z_]*(?=\0)',script[start:start+size]):
        result.setdefault(m.group(), start+m.start())
    return result


def select_mode(handler, f, kind):
    if handler == 'gameMultiPrereq' and f.get('aggregationType') in ('AND','OR'):
        return f['aggregationType']
    if kind == 'HitPrereqCondition' and f.get('type') == str(twid('Prereqs.OR')):
        return 'OR'
    if handler == 'AIActionCondition' and any(v not in ('0',[],None) for k,v in f.items() if k != 'condition'):
        return 'boundary'
    return HANDLERS.get(handler,'boundary')


def graph_summary(g):
    seen, stack, cycles = set(), set(), set()
    def walk(k):
        if k in seen:
            return
        stack.add(k)
        for other in g.get(k,()):
            if other in stack:
                cycles.add((k,other))
            else:
                walk(other)
        stack.remove(k)
        seen.add(k)
    for k in g:
        walk(k)
    return len(cycles)


def build_cache(src, out, source, schema):
    s, cat, edition, file, digest, raw = source
    print(cat, edition, 'checking TweakDB and script pins',flush=True)
    cache = ROOTS[cat]/'r6/cache'
    require(sha256((cache/file).read_bytes()).hexdigest()==digest,'TweakDB input drift')
    script = (cache/'final.redscripts').read_bytes()
    suffix = suffixes(script)
    script_sha = sha256(script).hexdigest()
    counts = Counter(recordsScanned=json.loads(raw)['records'],scriptSuffixes=len(suffix))
    kinds = sorted({c['types'][0] for c in schema.values() if SCOPE.intersection(c['types'])})
    labels = dict(src.execute("SELECT k,name FROM definition WHERE s=?", (s,)))
    require(len(labels)==counts['recordsScanned'], 'Incomplete definition index')
    kinds_by_g = dict(src.execute("SELECT g,kind FROM pool WHERE s=?", (s,)))
    datums = {(g,i):(at,size,v) for g,i,at,size,v in src.execute(
        'SELECT g,i,at,size,v FROM datum WHERE s=?',(s,))}
    def decode(key, row, origin='schema', script_at=None):
        field, flat, at, g, i = row
        require(extend(key,('.'+field).encode())==flat, 'Derived field ID mismatch')
        start, size, text = datums[g,i]
        val = json.loads(text)
        d = dict(field=field,flat=str(flat),at=at,type=kinds_by_g[g],value=val,
                 valueAt=start,size=size,origin=origin)
        if script_at is not None:
            d['scriptAt'] = script_at
        if d['type']=='TweakDBID':
            d['label'] = labels.get(int(val))
        elif d['type']=='array:TweakDBID':
            d['labels'] = [labels.get(int(x)) for x in val]
        return d
    unbound = {k:(g,i,at) for k,g,i,at in src.execute('SELECT k,g,i,at FROM unbound WHERE s=?',(s,))}
    nodes = {k:(name,kind,at,rows) for kind in kinds for k,name,at,rows in src.execute(
        'SELECT k,name,at,fields FROM definition WHERE s=? AND kind=?',(s,kind))}
    # Match only one-to-one candidates within this search, preserving collision counts.
    matches = {}
    for key in nodes:
        for suff, pos in suffix.items():
            flat = extend(key,suff)
            if flat in unbound:
                matches[flat] = (key,suff,pos) if flat not in matches else None
    extra = defaultdict(list)
    for flat, hit in matches.items():
        if hit is None:
            counts['ambiguousSuffixMatches']+=1
            continue
        key, suff, pos = hit
        g,i,at = unbound[flat]
        extra[key].append(decode(key,(suff[1:].decode(),flat,at,g,i),'scriptSuffix',pos))
    by_kind, by_mode, by_handler = Counter(), Counter(), Counter()
    g = defaultdict(list)
    for key,(name,kind,at,rows) in nodes.items():
        fields = [decode(key,r) for r in json.loads(rows)]
        fields.extend(extra.get(key,()))
        fields.sort(key=lambda v:v['at'])
        f = {r['field']:r['value'] for r in fields}
        require(len(f)==len(fields),'Duplicate field owner')
        handler = f.get('prereqClassName') or kind
        mode = select_mode(handler,f,kind)
        by_kind[kind]+=1
        by_handler[handler]+=1
        by_mode[mode]+=1
        counts['fields']+=len(fields)
        counts['unnamed']+=int(name is None)
        out.execute('INSERT INTO node VALUES(?,?,?,?,?,?,?,?)',(s,key,name,kind,at,handler,mode,compact(fields)))
        for field in fields:
            if field['type'] not in ('TweakDBID','array:TweakDBID'):
                continue
            values = field['value']
            entries = enumerate(values) if isinstance(values,list) else [(None,values)]
            for ix, dst in entries:
                dst = int(dst)
                if not dst:
                    continue
                counts['references']+=1
                counts['missingTargets']+=int(dst not in labels)
                if dst in nodes:
                    counts['conditionLinks']+=1
                    g[key].append(dst)
                out.execute('INSERT INTO link VALUES(?,?,?,?,?,?,?,?)',
                    (s,key,field['field'],ix,dst,int(field['flat']),field['at'],int(dst in nodes)))
    for key,name,rows in src.execute("SELECT k,name,fields FROM definition WHERE s=? AND family='Items'", (s,)):
        fields = [decode(key,r) for r in json.loads(rows) if r[0] in ('tags','itemType','itemCategory','evolution','placementSlots')]
        out.execute('INSERT INTO item VALUES(?,?,?,?)',(s,key,name,compact(fields)))
        counts['items']+=1
    counts.update(nodes=len(nodes),kinds=len(by_kind),handlers=len(by_handler),scriptFields=sum(map(len,extra.values())),
                  dynamicOwners=len(extra),boundary=by_mode['boundary'],backEdges=graph_summary(g))
    summary = dict(counts=counts,byKind=by_kind,byHandler=by_handler,byMode=by_mode,
                   cache=file,sha=digest,scriptSha=script_sha)
    out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?)',(s,cat,edition,file,digest,script_sha,compact(summary)))
    print(cat,edition,dict(counts),flush=True)


def build():
    pins = {}
    with closing(open_readonly(SOURCE)) as src:
        pins.update(src.execute('SELECT * FROM metadata'))
        require(sha256(SCHEMA.read_bytes()).hexdigest()==pins['schema'],'Schema changed')
        for cat in ROOTS:
            require(current(HOME,cat).stem == cat+'-'+pins[cat], 'Stale catalog')
        schema = json.loads(SCHEMA.read_text('utf8'))
        pins['inputVersion'] = pins['version']
        pins['version'] = VERSION
        stage = DB.with_suffix('.'+uuid4().hex+'.sqlite')
        with closing(sqlite3.connect(stage)) as out:
            out.executescript(DDL)
            out.executemany('INSERT INTO metadata VALUES(?,?)',pins.items())
            for source in src.execute('SELECT * FROM source ORDER BY s'):
                build_cache(src,out,source,schema)
            from tools.p4_rules import install
            install(out,src)
            require(out.execute('SELECT count(*) FROM source').fetchone()[0]==4,'Expected four caches')
            out.commit()
        verify(stage)
        os.replace(stage,DB)


def verify(path=DB):
    with closing(open_readonly(path)) as db:
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite failure')
        for s,cat,edition,file,digest,ss,raw in db.execute('SELECT * FROM source'):
            counts=json.loads(raw)['counts']
            for table,field in (('node','nodes'),('link','references'),('item','items')):
                require(db.execute('SELECT count(*) FROM '+table+' WHERE s=?',(s,)).fetchone()[0]==counts[field],field)
            require(not db.execute("""SELECT * FROM link l LEFT JOIN node n ON n.s=l.s AND n.k=l.dst
             WHERE l.s=? AND l.isCondition=1 AND n.k IS NULL LIMIT 1""",(s,)).fetchone(),'Dangling edge')
            cache=ROOTS[cat]/'r6/cache'
            require(sha256((cache/file).read_bytes()).hexdigest()==digest,'Stale TweakDB input')
            require(sha256((cache/'final.redscripts').read_bytes()).hexdigest()==ss,'Stale REDS input')



def examples(cat,edition):
    weapon = 'AttachmentSlots.WeaponRight'
    def held(item):
        return {'equipment':{weapon:item}}
    katana = 'Items.Preset_Katana_Default'
    for key,positive,negative in [
        ('Items.JackieNuePrereq',held('Items.Preset_Nue_Jackie'),held('Items.Preset_Liberty_Default')),
        ('Prereqs.WakakoReward',{'facts':{'sq_q001_add_reward':1}},{'facts':{'sq_q001_add_reward':0}}),
        ('TEST.Shop_inline7',{'stats':{'Owner.StreetCred':5}},{'stats':{'Owner.StreetCred':4}}),
        ('Items.AdvancedKerenziovBoostSystemLegendaryPlus_inline4',{'statusEffects':['BaseStatusEffect.KerenzikovPlayerBuff']},{'statusEffects':[]}),
        ('Condition.IsHardGameDifficulty',{'difficulty':3},{'difficulty':2}),
        ('Character.Exo_NPC_Base_inline1',{'tags':['Cyberpsycho']},{'tags':[]}),
        ('Effectors.Phase1_inline0',{'time':120},{'time':119}),
        ('Prereqs.KatanaHeldPrereq',held(katana),{'equipment':{weapon:None,'AttachmentSlots.WeaponLeft':None}}),
    ]:
        test = [evaluate(cat,edition,key,sc) for sc in (positive,negative,{})]
        require([r['result'] for r in test]==['true','false','unknown'],f'{key} has unexpected test results {[(r["result"],r["reason"]) for r in test]}')
        def reduced(r,*fields):
            return {k:r[k] for k in ('scenario','result','reason',*fields)}
        yield dict(**reduced(test[0],'id','name','kind','handler','mode'),alternative=reduced(test[1]),absent=reduced(test[2]))


def report(check=False):
    verify()
    with closing(open_readonly(DB)) as db:
        pins = dict(db.execute('SELECT * FROM metadata'))
        result = dict(version=VERSION,generation=pins['generation'],catalogs={})
        for s,cat,edition,_,_,_,raw in db.execute('SELECT * FROM source ORDER BY s'):
            cat_obj = result['catalogs'].setdefault(cat,dict(snapshot=pins[cat],editions={}))
            summary = json.loads(raw)
            summary['examples'] = list(examples(cat,edition))
            require(search(cat,edition)['total']==summary['counts']['nodes'],'Search count mismatch')
            cat_obj['editions'][edition] = summary
            if edition=='ep1':
                cat_obj['counts'] = summary['counts']
            print(cat,edition,summary['counts']['nodes'],'condition nodes,',len(summary['examples']),'cases verified')
    if check:
        require(json.loads(REPORT.read_text('utf8'))==result,'Condition report is stale')
    else:
        stage = REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--report',action='store_true')
    args = parser.parse_args()
    with exclusive(HOME/'structures','p4-conditions'):
        if not args.report and not args.check:
            build()
        report(args.check)
