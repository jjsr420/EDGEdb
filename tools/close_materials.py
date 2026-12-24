"""Compare actual differing material inputs across archive providers without selecting a winner."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly,exclusive
from edgedb.names import depot_id
from edgedb.structures import Objects
from tools.index_packages import ROOTS,DEST,verified,payload,first_block,stamp
from tools.p4_records import check

REPORT=ROOT/'planning/close-materials.json'


def digest(node):
    return sha256(json.dumps(node,separators=(',',':'),sort_keys=True).encode()).hexdigest()


def normalize(v):
    return 'depot:'+depot_id(v[6:]) if v.startswith('local ') else v


def collect(cat,stock,folder,idx,sel):
    jobs=defaultdict(lambda:defaultdict(set))
    comparisons=[]
    for row in sel['review']:
        fields=[]
        for key in row['differences']:
            addresses=[]
            candidates=[]
            for p in row['providers']:
                unit,=p['values'][key]
                at,=p['offsets'][key]
                typ,kind,ref=unit
                check(kind=='import','Unexpected scalar conflict')
                sid,num=p['sid'],p['ordinal']
                d=Objects(folder,idx,p)
                path,t,_,_,form,_,slot=next(v for v in d.fields(0) if v[2]==at)
                check(form==kind and t==typ and (path==key or path.endswith('.'+key)),'Field location mismatch')
                local=dict((i,j) for i,j,_ in d.embedded)
                target=normalize(ref)
                addresses.append(target)
                sources=[]
                if ref.startswith('local '):
                    sources.append((sid,num,local[slot]))
                else:
                    check(slot not in local,'External import unexpectedly local')
                    sources.extend((s,o,0) for s,o in stock.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal',(target,)))
                jobs[sid][num].add(0)
                for s,o,ch in sources:jobs[s][o].add(ch)
                candidates.append(dict(sid=sid,ordinal=num,fieldAt=at,ref=ref,sources=sources))
            check(len(set(addresses))==1,'Normalized target changed')
            fields.append(dict(field=key,target=addresses[0],candidates=candidates))
        comparisons.append(dict(key=row['key'],name=row['name'],fields=fields))
    return jobs,comparisons


def proof(d,chunk,imports,local,getbuf,block):
    """Follow handle fields, preserve names, array ordering and repeated links, replace buffer numbers by decoded hashes."""
    handles={}
    buffers={}
    resources=[]
    counts=Counter()
    items=[]
    def visit(ch):
        if ch in handles:return handles[ch]
        handles[ch]=rank=len(handles)
        values=[]
        items.append([d.objects[ch][0],values])
        for path,typ,at,size,kind,value,i in d.fields(ch):
            counts[kind]+=1
            if kind=='handle':
                check(0<=i<len(d.objects),'Broken local handle')
                value=visit(i)
            elif kind=='buffer':
                if i not in buffers:buffers[i]=getbuf(i)
                value=[buffers[i]['size'],buffers[i]['sha']]
            elif kind=='import':
                value=imports[i]
                resources.append(dict(path=path,at=at,target=value,local=i in local))
            elif kind=='scalar' and typ!='CName':
                check(at+size<=len(block),'Scalar outside block')
                value=[value,block[at:at+size].hex()]
            elif kind not in ('enum','scalar','object','array'):
                raise ValueError('Unverified data kind '+kind)
            values.append([path,typ,kind,value])
        return rank
    visit(chunk)
    return dict(chunk=chunk,at=d.objects[chunk][4],kind=d.objects[chunk][0],sha=digest(items),objects=len(items),
                fields=sum(counts.values()),buffers=list(buffers.values()),resources=resources)


def inspect(cat,stock,folder,idx,jobs):
    result={}
    for sid,requests in sorted(jobs.items()):
        info=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
        path=ROOTS[cat]/'archive/pc'/info['name']
        pin=tuple(json.loads(info['stamp']))
        arc=verified(path,info['header'],info['idx'],info['total'],pin)
        with path.open('rb') as stream:
            for num,chunks in sorted(requests.items()):
                rec=stock.execute('SELECT k,sha FROM inspections WHERE sid=? AND ordinal=?',(sid,num)).fetchone()
                key=rec['k']
                row=stock.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(key,sid,num)).fetchone()
                block=first_block(stream,arc,row)
                check(sha256(block).hexdigest()==rec['sha'],'Layout changed')
                d=Objects(folder,idx,rec)
                imports={}
                for i,target,guard in stock.execute("SELECT pos,dst,guard FROM edges INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'",(key,sid,num)):
                    imports[i]='depot:'+depot_id(json.loads(guard)[0]) if target.startswith('embedded:') else target
                local={i:j for i,j,_ in d.embedded}
                def getbuf(i, arc=arc, d=d, row=row):
                    b=d.buffers[i]
                    raw=payload(stream,arc,row,dict(buffer=i+1,stored=b[3],size=b[4]))
                    check(len(raw)==b[4],'Unexpected buffer size')
                    return dict(index=i,segment=row['segLo']+i+1,size=len(raw),sha=sha256(raw).hexdigest())
                for chunk in sorted(chunks):
                    result[sid,num,chunk]=dict(sid=sid,ordinal=num,source=key,layout=rec['sha'],**proof(d,chunk,imports,local,getbuf,block))
        check(tuple(stamp(path))==pin,'Archive changed during read')
    return result


def resolve(review,checked,m,h,cat):
    totals=Counter()
    for item in review:
        totals['conflicts']+=1
        providers=item['fields'][0]['candidates']
        roots=[checked[p['sid'],p['ordinal'],0] for p in providers]
        item['roots']=[dict(sid=p['sid'],ordinal=p['ordinal'],layout=p['layout'],sha=p['sha'],fields=p['fields']) for p in roots]
        equal=len({x['sha'] for x in roots})==1
        totals['sameRoot']+=equal
        for field in item['fields']:
            totals['comparedFields']+=1
            proofs=[]
            missing=False
            for candidate in field['candidates']:
                parent=checked[candidate['sid'],candidate['ordinal'],0]
                check(any(v['at']==candidate['fieldAt'] and v['target']==field['target'] for v in parent['resources']),'Different import target')
                sources=candidate.pop('sources')
                if not sources:missing=True
                candidate['evidence']=[]
                for address in sources:
                    proof=checked[tuple(address)]
                    check(not any(r['local'] for r in proof['resources']),'A nested local input needs further comparison')
                    candidate['evidence'].append(dict(proof))
                    proofs.append(proof)
            verdict='missing' if missing else 'equal' if len({p['sha'] for p in proofs})==1 else 'different'
            field['comparison']=verdict
            totals[verdict+'Fields']+=1
            equal &= verdict=='equal'
        item['sameInputs']=equal
        totals['sameInputs']+=equal
        uses=Counter()
        example={}
        for row in h.execute('SELECT sid,ordinal,bid,owner,ref,remaining FROM sensitivity WHERE cat=? AND k=? ORDER BY sid,ordinal,ref',(cat,item['key'])):
            sid,o,bid,owner,ref,remaining=row
            field,at=m.execute('SELECT field,at FROM flow WHERE rowid=? AND bid=? AND owner=? AND target=?',(ref,bid,owner,item['key'])).fetchone()
            kind='parent' if field=='baseMaterial' else 'other'
            uses[kind]+=1
            if remaining:uses['differingNamesNotRepeated']+=1
            if kind not in example:
                source=m.execute('SELECT k FROM file WHERE catalog=? AND sid=? AND ordinal=?',(cat,sid,o)).fetchone()[0]
                example[kind]=dict(source=source,sid=sid,ordinal=o,owner=owner,at=at,field=field)
        item.update(uses=dict(uses),example=example)
        totals['coveredParents' if equal else 'openParents']+=uses['parent']
        totals['coveredOther' if equal else 'openOther']+=uses['other']
    totals['objects']=sum(p['objects'] for p in checked.values())
    totals['decodedFields']=sum(p['fields'] for p in checked.values())
    totals['buffers']=sum(len(p['buffers']) for p in checked.values())
    totals['bufferBytes']=sum(sum(b['size'] for b in p['buffers']) for p in checked.values())
    return totals


def shape(m,b,j):
    atoms=list(m.execute('SELECT name,at FROM atom WHERE bid=? AND owner=? ORDER BY at,name',(b,j)))
    refs={at:(target,emb) for target,emb,at in m.execute("SELECT target,embedded,at FROM flow WHERE bid=? AND owner=? AND field LIKE 'values[%'",(b,j))}
    values=[dict(name=name,at=at,target=refs[at][0],embedded=refs[at][1]) for name,at in atoms if at in refs]
    return values,len(atoms)


def fingerprint(values,total):
    if not values or len(values)!=total or any(r['embedded'] is not None for r in values):return None
    return tuple((r['name'],r['target']) for r in values)


def absent(prior,cat,m,h):
    matches={}
    totals=Counter()
    results=[]
    def peers(signature):
        if signature in matches:return matches[signature]
        rare=min(signature,key=lambda v:m.execute('SELECT count(*) FROM flow WHERE target=?',(v[1],)).fetchone()[0])
        candidates=m.execute("""SELECT DISTINCT f.bid,f.owner FROM flow f INDEXED BY target WHERE f.target=? AND f.field LIKE 'values[%'
                               AND f.embedded IS NULL ORDER BY f.bid,f.owner""",(rare[1],))
        parents=defaultdict(list)
        for b,j in candidates:
            copies=m.execute('SELECT sid,ordinal,k FROM file INDEXED BY physical WHERE bid=? AND catalog=? ORDER BY sid,ordinal',(b,cat)).fetchall()
            if not copies or fingerprint(*shape(m,b,j))!=signature:continue
            for key,at in m.execute("SELECT target,at FROM flow WHERE bid=? AND owner=? AND field='baseMaterial' AND embedded IS NULL",(b,j)):
                known=h.execute("SELECT kind FROM source WHERE cat=? AND k=?",(cat,key)).fetchone()
                if not known or known[0] not in ('CMaterialInstance','CMaterialTemplate'):continue
                for sid,o,source in copies:
                    parents[key].append(dict(sid=sid,ordinal=o,source=source,owner=j,at=at))
        result=[dict(key=k,uses=len(copies),example=copies[0]) for k,copies in sorted(parents.items())]
        matches[signature]=result
        return result
    for missing in prior['missing']:
        cases=[]
        for source in missing['uses']:
            totals['missingUses']+=1
            b,=m.execute('SELECT bid FROM file WHERE catalog=? AND sid=? AND ordinal=? AND k=?',(cat,source['sid'],source['ordinal'],source['source'])).fetchone()
            owner=source['owner']
            check(m.execute("SELECT 1 FROM flow WHERE bid=? AND owner=? AND field='baseMaterial' AND target=? AND at=?",(b,owner,missing['key'],source['at'])).fetchone(),'Missing child drift')
            values,n=shape(m,b,owner)
            check(n==len(source['parameters']),'Child parameter count drift')
            signature=fingerprint(values,n)
            types='referencesOnly' if signature else 'emptyChild' if not n else 'otherParameters'
            totals[types]+=1
            candidates=peers(signature) if signature else []
            if candidates:totals['matchedReferences']+=1
            if len(candidates)==1:totals['uniquePeerParent']+=1
            cases.append(dict(source=source['source'],sid=source['sid'],ordinal=source['ordinal'],owner=owner,at=source['at'],
                              kind=types,parameters=n,values=values,candidates=candidates))
        totals['missing']+=1
        totals['missingWithPeer']+=any(c['candidates'] for c in cases)
        results.append(dict(key=missing['key'],name=missing['name'],uses=cases))
    return totals,results



def summary(cat,stock,folder,idx,m,h,sel,prior):
    jobs,review=collect(cat,stock,folder,idx,sel)
    checked=inspect(cat,stock,folder,idx,jobs)
    counts=resolve(review,checked,m,h,cat)
    missing,rows=absent(prior,cat,m,h)
    counts.update(missing)
    for key in ('differentFields','uniquePeerParent','openParents','openOther'):counts[key]+=0
    check(counts['coveredParents']+counts['openParents']==prior['counts']['allUses'],'Parent coverage drift')
    check(counts['coveredOther']+counts['openOther']==sel['counts']['conflictingUsesWithoutBase'],'Other reference drift')
    check(counts['missing']==prior['counts']['missing'] and counts['missingUses']==prior['counts']['missingUses'],'Missing parent drift')
    for group in rows:
        for r in group['uses']:
            for candidate in r['candidates']:
                candidate['names']=[v[0] for v in stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(candidate['key'],))]
    failed=[x for x in review if not x['sameInputs']]
    check(len(failed)==1 and failed[0]['name'].endswith('bullet_holes_series_metal_c.mi'),'Unresolved input set changed')
    good=max((x for x in review if x['sameInputs']),key=lambda x:x['uses'].get('parent',0))
    hair=next(x for x in rows if any(y['candidates'] for y in x['uses']))
    check(len(hair['uses'][0]['candidates'])==9,'Hair comparison changed')
    c=counts
    title=f"{c['sameInputs']} of {c['conflicts']} disputed material IDs agree on the inspected inputs. They account for {c['coveredParents']:,} direct parent uses. All {c['missing']} absent parent IDs remain unresolved."
    findings=[
        dict(title='What differs between the copies',detail=f"All {c['comparedFields']} differing fields name the same depot IDs after separating embedded names from external references. {c['equalFields']} compare equal on typed data, linked chunks, referenced IDs and any decoded buffers."),
        dict(title='Texture bytes were read from the archives',detail=f"The comparison verified {c['decodedFields']:,} fields and {c['buffers']} decoded buffers totalling {c['bufferBytes']:,} bytes. A private local texture and an external texture can match while the enclosing archive payloads differ."),
        dict(title='One bullet-hole material stays open',detail='The external branch of bullet_holes_series_metal_c.mi lacks the diffuse, normal and roughness textures. The other branch carries all three locally. The indexed material fields contain no direct reference to this ID.'),
        dict(title='Absent parents have limited child evidence',detail=f"Of {c['missingUses']} affected children, {c['emptyChild']} have no indexed overrides and {c['referencesOnly']} have only directly comparable external input IDs. The two hair children with matching peers still have nine possible supplied parent IDs. No redirect was made.")]
    examples=[dict(title='Matching inspected inputs',detail=f"{good['name']} has {good['uses'].get('parent',0):,} direct parent uses. Its compared inputs agree across all stored providers.",key=good['key']),
              dict(title='Embedded textures with no external copy',detail=failed[0]['name'],key=failed[0]['key']),
              dict(title='The same hair profile has several parents',detail=hair['name'],key=hair['key'])]
    return dict(snapshot=sel['snapshot'],counts=dict(c),summary=title,findings=findings,examples=examples,comparisons=review,absent=rows)


def run(verify):
    base=(ROOT/'planning/selection-materials.json').read_bytes()
    old=(ROOT/'planning/p4-materials.json').read_bytes()
    sel=json.loads(base)
    prior=json.loads(old)
    folder=DEST/sel['generation']
    check(prior['sourceHash']==sha256(base).hexdigest() and prior['generation']==folder.name,'Material input drift')
    data=dict(generation=folder.name,version='close-materials-1',selectionSha=prior['sourceHash'],priorSha=sha256(old).hexdigest(),catalogs={})
    with ExitStack() as stack:
        m,h,idx=[stack.enter_context(closing(open_readonly(p))) for p in (DEST/'materials.sqlite',DEST/'precedence.sqlite',folder/'index.sqlite')]
        for cat,entry in sel['catalogs'].items():
            for d in (m,h):
                pins=dict(d.execute('SELECT * FROM metadata'))
                check(pins[cat]==entry['snapshot'] and pins['generation']==folder.name,'Changed material index')
            check(current(HOME,cat).stem==cat+'-'+entry['snapshot'] and prior['catalogs'][cat]['snapshot']==entry['snapshot'],'Catalog drift')
            with closing(open_readonly(current(HOME,cat))) as stock:
                data['catalogs'][cat]=summary(cat,stock,folder,idx,m,h,entry,prior['catalogs'][cat])
                print(cat,data['catalogs'][cat]['counts'],flush=True)
    if verify:
        check(json.loads(REPORT.read_bytes())==data,'Material evidence drift')
    else:
        target=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        target.replace(REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'close-materials'):run(parser.parse_args().check)

