"""Match sector CMesh fields to role-specific declarations and placement owners."""
from array import array
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, ExitStack
from pathlib import Path
import json,sqlite3,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,current,exclusive
from edgedb.names import depot_id
from edgedb.sector_nodes import _inflate,_little_endian
from edgedb.headers import MAX_BLOCK
BASE=HOME/'structures'
N=6
SCHEMA="""CREATE TABLE refs(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,chunk INTEGER,
 field TEXT,at INTEGER,mesh TEXT,appearance TEXT,placements INTEGER,depot TEXT,embedded INTEGER,
 appearanceAt INTEGER,lookState TEXT,owner TEXT)"""


def require(ok, why):
    if not ok:
        raise ValueError(why)


def role_name(field, rows):
    role={'mesh':'meshAppearance','staticMesh':'staticMeshAppearance',
          'meshFractured':'meshFracturedAppearance','meshRef':'meshAppearance'}.get(field)
    named={p:(v,a) for p,t,a,_,kind,v,_ in rows if kind=='scalar' and t=='CName' and
           p in (role,'appearanceName')}
    if role in named:
        return named[role]
    if field in ('mesh','meshRef'):
        return named.get('appearanceName',(None,None))
    return None,None


def partition(state,part):
    folder=BASE/state['generation']
    out=BASE/f'looks-{part}.stage.sqlite'
    with ExitStack() as stack:
        def opened(p):
            return stack.enter_context(closing(open_readonly(p)))
        n=opened(BASE/'nodes.sqlite')
        idx=opened(folder/'index.sqlite')
        materials=opened(BASE/'materials.sqlite')
        db=stack.enter_context(closing(sqlite3.connect(out)))
        db.executescript('PRAGMA synchronous=OFF; PRAGMA journal_mode=OFF; DROP TABLE IF EXISTS refs;'+SCHEMA)
        require(dict(materials.execute('SELECT key,value FROM metadata'))==dict(
            generation=state['generation'],**{c:state['catalogs'][c]['snapshot'] for c in ('stock25','stock251')}),
            'Material metadata mismatch')
        totals={}
        for cat in ('stock251','stock25'):
            st=opened(current(HOME,cat))
            snapshot=state['catalogs'][cat]['snapshot']
            require(current(HOME,cat).stem==cat+'-'+snapshot and
                n.execute('SELECT 1 FROM info WHERE catalog=? AND snapshot=?',(cat,snapshot)).fetchone(),'Stale snapshot')
            counts=Counter()
            meshes=defaultdict(list)
            looks=defaultdict(Counter)
            for k,bid in materials.execute("SELECT k,bid FROM file WHERE root='CMesh' AND catalog=?",(cat,)):
                meshes[k].append(bid)
            for bid,name in materials.execute('SELECT bid,name FROM look WHERE mesh=0'):
                looks[bid][name]+=1
            records=[]
            for sid,ordinal,k,sha,result in n.execute('SELECT sid,ordinal,k,sha,result FROM sectors WHERE catalog=? AND ordinal%?=?',
                                                     (cat,N,part)):
                counts['sectors']+=1
                r=idx.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
                require(r['root']=='worldStreamingSector','Invalid root class')
                if r['bindings']:
                    records.append((r['shard'],r['refs'],r['meta'],r['length'],sid,ordinal,k,result))
            previous=None
            f=None
            for shard,first,meta,length,sid,ordinal,key,result in sorted(records):
                if shard!=previous:
                    if f:
                        f.close()
                    f=(folder/f'{shard}.bin').open('rb')
                    previous=shard
                def raw(at,length, f=f):
                    f.seek(at)
                    return zlib.decompress(f.read(length))
                refs=raw(first,meta-first)
                if b'CMesh' not in refs:
                    continue
                selected=[(slot,chunk,name,at) for slot,chunk,name,at,typ in json.loads(refs)
                          if typ.split(':')[-1]=='CMesh']
                if not selected:
                    continue
                counts['sectorsWithMesh']+=1
                imports={slot:(dst,guard) for slot,dst,guard in st.execute(
                    "SELECT pos,dst,guard FROM edges INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                    (key,sid,ordinal))}
                objects,_,embedded,handles=json.loads(raw(meta,length))
                b,num,payload=n.execute("""SELECT d.metadata,b.records,b.nodeIndices FROM details d
                   JOIN buffers b ON b.id=d.dataId WHERE d.result=?""",(result,)).fetchone()
                node=json.loads(_inflate(b,MAX_BLOCK))
                indices=_little_endian(array('I',_inflate(payload,4*num)))
                require(len(indices)==num,'Placement index size')
                placements=Counter(node['chunks'][i] for i in indices)
                local={slot:i for slot,i,h in embedded}
                pageCache={}
                def obj_fields(obj, pageCache=pageCache):
                    if len(obj)>16 and obj[16]:
                        return [v for _,_,p,nbytes in obj[16] for v in json.loads(raw(p,nbytes))]
                    p,size,which=obj[8:11]
                    if p not in pageCache:
                        data=raw(p,size)
                        pageCache[p]=json.loads(data) if b'ppearance' in data else None
                    values=pageCache[p]
                    return values[which] if values else ()
                entries=[]
                for slot,chunk,field,at in selected:
                    dst,guard=imports[slot]
                    obj=objects[chunk]
                    appearance,loc=role_name(field,obj_fields(obj))
                    owned=local.get(slot)
                    if dst.startswith('embedded:'):
                        require(owned is not None and objects[owned][0]=='CMesh','Missing embedded mesh')
                        path=json.loads(guard)[0] if guard else None
                        depot='depot:'+depot_id(path) if path else None
                        candidates=[objects[i][1] for i,o,p,a in handles if o==owned and p.startswith('appearances[')]
                        matched=candidates.count(appearance)
                        providers=1
                    else:
                        require(owned is None,'Unexpected embedded slot')
                        depot=dst
                        matched=sum(looks[bid][appearance] for bid in meshes[dst]) if appearance else 0
                        providers=len(meshes[dst])
                    status='omitted' if not appearance else 'noMesh' if not providers else 'multipleProviders' if providers>1 else (
                          'exact' if matched==1 else 'multipleLooks' if matched else 'unmatched')
                    entries.append((cat,sid,ordinal,key,chunk,field,at,dst,appearance,placements[chunk],depot,owned,
                                    loc,status,obj[0]))
                counts['references']+=len(entries)
                db.executemany('INSERT INTO refs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',entries)
            if f:
                f.close()
            db.commit()
            totals[cat]=dict(counts)
            print(part,cat,dict(counts),flush=True)
        return totals


def run():
    state=json.loads((BASE/'current.json').read_text('utf8'))
    with ProcessPoolExecutor(max_workers=N) as pool:
        totals=list(pool.map(partition,[state]*N,range(N)))
    (BASE/'looks-parts.json').write_text(json.dumps(dict(generation=state['generation'],parts=totals)))


def publish():
    stage=BASE/'sector-looks.stage.sqlite'
    state=json.loads((BASE/'current.json').read_text('utf8'))
    parts=json.loads((BASE/'looks-parts.json').read_text('utf8'))
    require(state['generation']==parts['generation'] and len(parts['parts'])==N,'Stale sector partitions')
    manifest=dict(generation=state['generation'],catalogs={},
        note='CMesh import fields and their placement counts. External providers and embedded objects stay separate. '
        'The exact state means one provider and one name match. Omitted selections have no assumed default.')
    with closing(sqlite3.connect(stage)) as db:
        db.row_factory=sqlite3.Row
        db.executescript('PRAGMA synchronous=OFF; PRAGMA journal_mode=OFF; PRAGMA temp_store=MEMORY; '
                         'PRAGMA cache_size=-65536; DROP TABLE IF EXISTS metadata; DROP TABLE IF EXISTS refs; '
                         'CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);'+SCHEMA)
        for i in range(N):
            db.execute('ATTACH DATABASE ? AS part',(str(BASE/f'looks-{i}.stage.sqlite'),))
            db.execute('INSERT INTO refs SELECT * FROM part.refs')
            db.commit()
            db.execute('DETACH DATABASE part')
        db.executescript('CREATE INDEX by_mesh ON refs(catalog,mesh); CREATE INDEX by_owner ON refs(catalog,sid,ordinal,chunk);')
        db.execute("INSERT INTO metadata VALUES('generation',?)",(state['generation'],))
        base=json.loads((ROOT/'planning/sector-nodes.json').read_text('utf8'))
        for cat in ('stock25','stock251'):
            counts=Counter()
            for part in parts['parts']:
                counts.update(part[cat])
            info=base['catalogs'][cat]
            snapshot=state['catalogs'][cat]['snapshot']
            require(counts['sectors']==info['checked'] and snapshot==info['snapshot'] and
                    current(HOME,cat).stem==cat+'-'+snapshot,'Sector totals disagree')
            db.execute('INSERT INTO metadata VALUES(?,?)',(cat,snapshot))
            roles=defaultdict(Counter)
            states=Counter()
            examples={}
            for r in db.execute("""SELECT field,lookState,count(*) n,sum(placements) uses,sum(placements=0) empty,
                     sum(embedded IS NOT NULL) local,sum(appearanceAt IS NOT NULL) named,min(rowid) sample
                     FROM refs WHERE catalog=? GROUP BY field,lookState""",(cat,)):
                states[r['lookState']]+=r['n']
                roles[r['field']][r['lookState']]+=r['n']
                counts.update(placementFieldUses=r['uses'],embedded=r['local'],named=r['named'],noPlacements=r['empty'])
                if r['lookState'] not in examples:
                    examples[r['lookState']]=dict(db.execute('SELECT * FROM refs WHERE rowid=?',(r['sample'],)).fetchone())
            counts['owners'],counts['ownerPlacements']=db.execute("""SELECT count(*),sum(n) FROM
                 (SELECT max(placements) n FROM refs INDEXED BY by_owner WHERE catalog=? GROUP BY sid,ordinal,chunk)""",
                 (cat,)).fetchone()
            require(counts['references']==sum(states.values()) and counts['ownerPlacements']<=info['records'],
                    'Direct mesh references do not reconcile')
            examples['embedded']=dict(db.execute('SELECT * FROM refs WHERE catalog=? AND embedded IS NOT NULL LIMIT 1',(cat,)).fetchone())
            manifest['catalogs'][cat]=dict(snapshot=snapshot,counts=counts,states=states,byField=roles,examples=examples)
            print(cat,dict(counts),dict(states),flush=True)
        db.commit()
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Incorrect index')
    require(state==json.loads((BASE/'current.json').read_text('utf8')),'Changed generation')
    dest=ROOT/'planning/sector-looks.json'
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf8')
    stage.replace(BASE/'sector-looks.sqlite')
    tmp.replace(dest)


if __name__=='__main__':
    with exclusive(BASE,'sectorlooks'):
        if '--publish' not in sys.argv:
            run()
        publish()
