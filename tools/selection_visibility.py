"""Whole-catalog ordinal, component, shadow and scene eligibility. No engine defaults."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import sys,sqlite3,json
from functools import lru_cache
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,unpack,require,read_info_for
from edgedb.impact import mask_state
DDL="""
CREATE TABLE metadata(key text primary key,value text);
CREATE TABLE render(bid integer,mesh integer,seq integer,flag integer,at integer,primary key(bid,mesh,seq)) without rowid;
CREATE TABLE flag(id integer primary key,role text,lod text,scene integer,shadow integer);
CREATE TABLE piece(bid integer,mesh integer,look integer,seq integer,owner integer,entry integer,flag integer);
CREATE TABLE link(rid integer primary key,cat text,pid integer,obj integer,ident text,enabled integer,
    selection text,mask text,bid integer,mesh integer,look integer,origin text,variant text,exposed integer,
    state text,n integer,positive integer,negative integer,unspecified integer,scene integer,shadow integer);
CREATE TABLE candidate(cat text,bid integer,mesh integer,look integer,rid integer);
CREATE TABLE caller(cat text,sid integer,ordinal integer,chunk integer,k text,source integer,atRow integer,idx integer,name text,at integer);
"""

def role(value):
    if value is None:
        return None,None
    flags=set(value.split(' | '))
    return int('MCF_RenderInScene' in flags),int('MCF_RenderInShadows' in flags)


def disposition(enabled,selection,total,yes,no,unknown,scene,shadow):
    if enabled==0:
        return 'disabled'
    if selection!='exact':
        return selection
    if not total:
        return 'empty look'
    if yes+no+unknown!=total:
        return 'unaligned'
    if no==total:
        return 'all clear'
    if not yes:
        return 'mask unknown'
    if scene and shadow:
        return 'scene and shadow'
    if scene:
        return 'scene only'
    if shadow:
        return 'shadow only'
    return 'other flags'


def pieces(d):
    kinds={}
    def chunks():
        for b,j,blob in d.execute("select bid,obj,data from g.objects where kind='CMesh'"):
            for i,p in enumerate(unpack(blob)['parts']):
                m=p.get('renderMask')
                key=(m,p.get('lodMask'),*role(m))
                yield b,j,i,kinds.setdefault(key,len(kinds)+1),p.get('offset')
    d.executemany("insert into render values(?,?,?,?,?)",chunks())
    d.executemany("insert into flag values(?,?,?,?,?)",[(i,*k) for k,i in kinds.items()])
    d.commit()
    print('flag combinations',len(kinds),flush=True)
    d.executescript("""
    CREATE TABLE concordance(bid integer,mesh integer,look integer,count integer,ok integer,primary key(bid,look)) without rowid;
    INSERT INTO concordance SELECT l.bid,l.mesh,l.obj,count(p.seq),count(p.seq)=v.chunks AND
        (v.chunks=0 OR (min(p.seq)=0 AND max(p.seq)=v.chunks-1 AND count(distinct p.seq)=v.chunks))
        FROM m.look l CROSS JOIN v.layout v ON l.bid=v.bid AND l.mesh=v.obj
        LEFT JOIN m.part p INDEXED BY by_part ON p.bid=l.bid AND p.look=l.obj GROUP BY l.bid,l.obj;
    INSERT INTO piece SELECT c.bid,c.mesh,c.look,p.seq,t.owner,p.entry,
        CASE WHEN c.ok THEN r.flag END
        FROM concordance c CROSS JOIN m.part p INDEXED BY by_part ON p.bid=c.bid AND p.look=c.look
        LEFT JOIN m.material t INDEXED BY by_material ON t.bid=c.bid AND t.mesh=c.mesh AND t.entry=p.entry
        LEFT JOIN render r ON c.bid=r.bid AND c.mesh=r.mesh AND p.seq=r.seq;
    CREATE UNIQUE INDEX ordinalSlots ON piece(bid,look,seq);
    CREATE INDEX byMaterial ON piece(bid,owner,mesh,look);
    """)
    print('all appearance slots',d.execute('select count(*) from piece').fetchone()[0],flush=True)


def analyze(cat,d,pins):
    q=d.execute
    stats=Counter()
    baseline=json.loads((ROOT/'planning/impact.json').read_bytes())['catalogs'][cat]['counts']
    parts=json.loads((ROOT/'planning/render-evidence.json').read_bytes())['catalogs'][cat]['counts']
    choices=Counter()
    d.execute("""insert into caller select catalog,targetSid,targetOrdinal,definition,k,sid,ordinal,idx,name,at
        from h.selection where catalog=? and status='exact'""",(cat,))
    for s,o,ch in q('select sid,ordinal,chunk from caller where cat=?',(cat,)):
        choices[s,o,ch]+=1
    stats['exactChoices']=sum(choices.values())
    stats['multipleCallers']=sum(x>1 for x in choices.values())
    flags={i:(name,lod,scene,shadow) for i,name,lod,scene,shadow in q('select * from flag')}
    @lru_cache(60000)
    def slots(bid,look):
        return list(q('select seq,owner,flag from piece where bid=? and look=? order by seq',(bid,look)))
    roles=Counter()
    lods=Counter()
    @lru_cache(12000)
    def ambiguity(mesh,name):
        return [tuple(v) for v in q("""select distinct f.bid,0,l.obj from m.file f indexed by byKey
                cross join m.look l indexed by by_look on f.bid=l.bid and l.mesh=0
                where f.catalog=? and f.k=? and f.root='CMesh' and (l.name=? or ? is null)""",(cat,mesh,name,name))]
    states=Counter()
    exposure=Counter()
    examples={}
    def compute():
        for rid,pid,obj,sid,o,ch,k,mesh,name,origin,variant,mask,selection,b,j,l,enabled,ident in q("""
             select r.rowid,r.pid,r.obj,r.sid,r.ordinal,r.chunk,r.k,r.mesh,r.lookName,r.origin,r.variant,r.mask,r.selection,
                 r.meshBid,r.meshObj,r.look,c.enabled,c.ident from h.route r left join c.component c on r.pid=c.pid and r.obj=c.obj
                 where r.catalog=?""",(cat,)):
            stats['routes']+=1
            stats['explicitDisabled']+=enabled==0
            stats['omittedEnable']+=enabled is None
            stats['explicitEnabled']+=enabled==1
            exposed=choices[sid,o,ch]
            stats['routesWithChoice']+=bool(exposed)
            count=yes=no=unknown=scene=shadow=0
            if selection=='exact':
                d.execute('insert into candidate values(?,?,?,?,?)',(cat,b,j,l,rid))
                stats['exact']+=1
                for i,owner,flag in slots(b,l):
                    count+=1
                    stats['slots']+=1
                    if not flag:
                        stats['unalignedSlots']+=1
                        continue
                    roleName,lod,s,t=flags[flag]
                    bit=mask_state(mask,i)
                    roles[roleName or 'omitted']+=1
                    stats[bit]+=1
                    if bit=='set':
                        yes+=1
                        scene+=bool(s)
                        shadow+=bool(t)
                        if enabled!=0:
                            lods[lod or 'omitted']+=1
                            stats['positiveSceneSlots']+=bool(s)
                            stats['positiveShadowSlots']+=bool(t)
                            stats['positiveSceneAndShadow']+=bool(s and t)
                    elif bit=='clear':
                        no+=1
                    else:
                        unknown+=1
            elif selection=='omitted' and b is not None:
                d.execute('insert into candidate values(?,?,?,?,?)',(cat,b,j,None,rid))
            elif selection=='multiple providers':
                opts=ambiguity(mesh,name)
                candidates=sorted(set((bid,mo,look if name else None) for bid,mo,look in opts))
                d.executemany('insert into candidate values(?,?,?,?,?)',[(cat,*v,rid) for v in candidates])
                stats['multipleWithScopedLook']+=bool(candidates)
            state=disposition(enabled,selection,count,yes,no,unknown,scene,shadow)
            states[state]+=1
            if selection=='exact':
                exposure[state]+=exposed
                if state not in examples:
                    examples[state]=dict(key=k,sid=sid,ordinal=o,chunk=ch,routeId=rid,componentObject=obj,variant=variant,
                                         mesh=mesh,name=name,mask=mask,enabled=enabled,slots=count,positive=yes,clear=no,unknown=unknown)
            yield rid,cat,pid,obj,ident,enabled,selection,mask,b,j,l,origin,variant,exposed,state,count,yes,no,unknown,scene,shadow
    d.executemany('insert into link values('+','.join('?'*21)+')',compute())
    d.commit()
    stats['physicalLooks'],stats['physicalSlots'],stats['alignedLooks']=q("""select count(*),sum(c.count),sum(c.ok)
        from m.file f cross join concordance c on f.bid=c.bid where f.catalog=?""",(cat,)).fetchone()
    require(stats['physicalSlots']==baseline['materialSlots'] and stats['physicalLooks']==baseline['meshLooks'] and
            stats['alignedLooks']==parts['alignedLooks'],'Appearance slot coverage')
    require(stats['routes']==baseline['componentMeshes']==sum(states.values()) and stats['exact']==baseline['matchedLooks'],'Route coverage')
    require(stats['slots']==sum(stats[k] for k in ['set','clear','unknown','unalignedSlots']),'Incomplete mask census')
    require(stats['exactChoices']==baseline['exactChoices'],'Missing caller')
    print(cat,stats,states,flush=True)
    return dict(snapshot=pins[cat],counts=stats,states=states,exposedByState=exposure,positiveLODs=lods,roles=roles,examples=examples)


def main():
    stage=BASE/(uuid4().hex+'.visibility.stage.sqlite')
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    pins={'generation':gen,**{cat:read_info_for(cat) for cat in ('stock25','stock251')}}
    with closing(sqlite3.connect(stage.as_uri(),uri=True)) as d:
        d.execute('pragma cache_size=-160000')
        d.executescript(DDL)
        d.executemany('insert into metadata values(?,?)',pins.items())
        for alias,name in [('g','geometry'),('m','materials'),('h','impact'),('c','components'),('v','render')]:
            d.execute('attach database ? as '+alias,((BASE/(name+'.sqlite')).as_uri()+'?mode=ro&immutable=1',))
            values=dict(d.execute('select * from '+alias+'.metadata'))
            require(all(values.get(k)==v for k,v in pins.items() if k!='generation' or alias!='c'),'Stale '+name)
        pieces(d)
        result=dict(version='visibility-1',generation=gen,catalogs={cat:analyze(cat,d,pins) for cat in ('stock25','stock251')})
        d.executescript("""create index candidates on candidate(cat,bid,mesh,look);
        create index appearances on caller(cat,sid,ordinal,chunk);
        create index byState on link(cat,state);""")
        require(d.execute('pragma quick_check').fetchone()[0]=='ok','Visibility index corrupt')
    stage.replace(BASE/'visibility.sqlite')
    result['limits']='Bits are compared only at equal contiguous ordinals. Missing masks and enable defaults stay unspecified. Scene and shadow flags describe authored requests. No rendering inferred.'
    (ROOT/'planning/selection-visibility.json').write_text(json.dumps(result,indent=2)+'\n','utf8')
if __name__=='__main__':
    main()
