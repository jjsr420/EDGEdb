"""Verify local candidates for one-build gaps against the exact other-build target."""
import argparse
from collections import Counter
from contextlib import ExitStack,closing
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.names import depot_id
from edgedb.sector_nodes import node_users,read_nodes
from edgedb.storage import exclusive
from edgedb.structures import Objects
from tools.source_gaps import PLAN,DEST,HOME,open_readonly,current,read

REPORT=PLAN/'source-alternatives.json'


def require(ok,msg):
    if not ok:raise ValueError(msg)


def rows_for(source,cat,key):
    return list(source.execute('SELECT * FROM files INDEXED BY resource WHERE k=? AND cat=? ORDER BY sid,ordinal',(key,cat)))


def label(stock,key):
    row,=stock.execute('SELECT DISTINCT name FROM names WHERE k=?',(key,)).fetchall()
    require('depot:'+depot_id(row[0])==key,'Unexpected path binding')
    return row[0]


class Review:
    def __init__(self,stack,meta,sector):
        self.pin={cat:d['snapshot'] for cat,d in meta['catalogs'].items()}
        self.folder=DEST/meta['generation']
        def use(path):return stack.enter_context(closing(open_readonly(path)))
        self.stock={}
        self.files=use(DEST/'repair-payloads.sqlite')
        self.refs=use(DEST/'repair-refs.sqlite')
        self.packages=use(DEST/'packages.sqlite')
        self.index=use(self.folder/'index.sqlite')
        self.gaps={}
        for cat,snapshot in self.pin.items():
            fp=current(HOME,cat)
            require(fp.stem==cat+'-'+snapshot and sector[cat]['snapshot']==snapshot,'Stale snapshot')
            self.stock[cat]=db=use(fp)
            stamps={(r['id'],r['idx'],r['stamp']) for r in db.execute('SELECT id,idx,stamp FROM sources')}
            done=set(map(tuple,self.files.execute('SELECT sid,idx,stamp FROM done WHERE cat=?',(cat,))))
            require(stamps==done,'Payload coverage changed')
            self.gaps[cat]={r['key']:r for r in sector[cat]['gaps']}

    def source(self,cat,key):
        db=self.stock[cat]
        row,=rows_for(self.files,cat,key)
        sid,num=row['sid'],row['ordinal']
        check=db.execute('''SELECT p.digest,p.rawSize,p.segHi-p.segLo,s.name FROM providers p JOIN sources s ON s.id=p.sid
                            WHERE p.k=? AND p.sid=? AND p.ordinal=?''',(key,sid,num)).fetchone()
        require(check and tuple(check[:3])==(row['recorded'],row['raw'],row['segments']),'Payload source mismatch')
        return dict(catalog=cat,key=key,sid=sid,ordinal=num,archive=check[3],bytes=row['raw'],segments=row['segments'],
                    sha256=row['sha'],segmentLayout=row['layout'],archiveDigest=row['recorded'])

    def structure(self,cat,key,sid,ordinal):
        row=self.stock[cat].execute('SELECT sha FROM inspections WHERE k=? AND sid=? AND ordinal=?',(key,sid,ordinal)).fetchone()
        require(row,'Missing structure')
        return Objects(self.folder,self.index,row)

    def fields(self,cat,key,sid,ordinal):
        body=self.structure(cat,key,sid,ordinal)
        imports={i:dict(importIndex=i,target=d) for i,d in self.stock[cat].execute(
              "SELECT pos,dst FROM edges INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'",(key,sid,ordinal))}
        return body,imports

    def trace(self,cat,other,item):
        key=item['key']
        require(item['peer']['catalog']==other and item['peerProviders']==1,'Changed other-build classification')
        require('depot:'+depot_id(item['path'])==key,'Unexpected requested path')
        require(not rows_for(self.files,cat,key) and not self.stock[cat].execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),
                'Target now supplied directly')
        require(not self.refs.execute('SELECT 1 FROM local WHERE cat=? AND k=?',(cat,key)).fetchone(),'New embedded target')
        foreign=self.source(other,key)
        require(item['peer']['providers']==[dict(sid=foreign['sid'],ordinal=foreign['ordinal'],name=foreign['archive'])],'Peer source changed')
        links=[]
        for req in item['peer']['requests']:
            slot=self.refs.execute('SELECT * FROM slot WHERE cat=? AND sid=? AND ordinal=? AND pos=? AND k=?',
                    (cat,req['sid'],req['ordinal'],req['pos'],key)).fetchone()
            require(slot and slot['byte']==req['byte'] and slot['flag']==req['flag']==4 and slot['src']==req['src'],'Changed request')
            binding,=json.loads(slot['bindings'])
            peer,=req['otherCopies']
            root=slot['src']
            current=self.source(cat,root)
            alternate=self.source(other,root)
            require(peer['sameSlot'] and (current['sid'],current['ordinal'])==(slot['sid'],slot['ordinal']) and
                    (alternate['sid'],alternate['ordinal'])==(peer['sid'],peer['ordinal']) and
                    peer['sameBytes']==(current['sha256']==alternate['sha256']),'Owner drift')
            for entry in (current,alternate):
                obj,imports=self.fields(entry['catalog'],root,entry['sid'],entry['ordinal'])
                require(imports[slot['pos']]['target']==key,'Changed target')
                member,=[r for r in obj.fields(binding[0]) if r[0]==binding[1]]
                require(member[4]=='import' and member[6]==slot['pos'] and member[1]==binding[3],'Changed field')
                entry['fieldOffset']=member[2]
                if entry is current:require(member[2]==binding[2],'Binding location drift')
                if slot['root']=='entEntityTemplate':
                    choice,=[r for r in obj.variants(imports) if r.get('target')==key]
                    entry['choice']=choice
            links.append(dict(owner=slot['owner'],index=slot['pos'],importOffset=slot['byte'],flag=slot['flag'],field=binding[1],
                              sameBytes=peer['sameBytes'],localOwner=current,peerOwner=alternate))
        require(len(links)==item['uses'],'Incomplete usage list')
        return dict(id=key,path=item['path'],supplied=False,embedded=False,peerTarget=foreign,requests=links)

    def placements(self,cat,key,count):
        result=node_users(HOME,cat,self.pin[cat],key,limit=200)
        require(result['status']=='decoded' and result['total']==count and result['nextOffset'] is None,'Incomplete placement count')
        placed={}
        for use in result['matches']:
            out=read_nodes(HOME,cat,self.pin[cat],use['sid'],use['ordinal'],offset=use['index'],limit=1)
            pt,=out['rows']
            require(pt['externalTarget']==key and pt['externalOffset']==use['offset'] and pt['dataGroupName']=='EP1','Changed node target')
            identity=(use['k'],pt['globalNodeId'],pt['instanceIndex'])
            require(identity not in placed,'Ambiguous placement')
            placed[identity]=dict(pt,sid=use['sid'],ordinal=use['ordinal'])
        return placed

    def sector(self,cat,other,row):
        key=row['id']
        g=self.gaps[cat][key]
        option,=g['sameFilenameCandidates']
        require(not g['embedded'] and option['path']==row['path'].replace('\\default\\ep1\\','\\default\\')
                and 'depot:'+depot_id(option['path'])==option['key'],'Unexpected same-filename alternative')
        left=self.source(cat,option['key'])
        right=self.source(other,option['key'])
        target=row['peerTarget']
        for attr in ('bytes','segments','segmentLayout','sha256','archiveDigest'):
            require(left[attr]==target[attr]==right[attr],'Content or layout differs for '+key)
        a=self.placements(cat,key,g['uses'])
        b=self.placements(other,key,g['uses'])
        require(a.keys()==b.keys() and {k[0] for k in a}=={r['localOwner']['key'] for r in row['requests']},'Placement membership changed')
        matched=[]
        for identity,p in a.items():
            q=b[identity]
            diff=sorted(k for k in p.keys()|q.keys() if p.get(k)!=q.get(k))
            require(not set(diff)&{'type','nodeRef','x','y','z','w','orientation','scale','externalTarget'} and
                    p['externalProviders']==0 and q['externalProviders']==1,'Placement comparison changed')
            matched.append(dict(owner=identity[0],globalNodeId=identity[1],instanceIndex=identity[2],type=p['type'],
                                position=[p['x'],p['y'],p['z']],orientation=p['orientation'],scale=p['scale'],nodeRef=p.get('nodeRef'),
                                differences={k:dict(local=p.get(k),peer=q.get(k)) for k in diff},
                                localIndex=p['index'],otherIndex=q['index'],localOffset=p['externalOffset'],otherOffset=q['externalOffset']))
        return dict(row,status='identical alternate payload',localPath=option['path'],localAlternative=left,
                    peerBase=right,placements=matched)

    def package(self,source):
        cat=source['catalog']
        sid=source['sid']
        n=source['ordinal']
        body,imports=self.fields(cat,source['key'],sid,n)
        variant,=body.variants(imports)
        pkg,=self.packages.execute('''SELECT p.id,p.chunk,p.appearance,p.sha,p.raw,p.objects,p.buffer FROM owners o
            JOIN packages p ON p.result=o.result WHERE o.catalog=? AND o.sid=? AND o.ordinal=? AND o.k=? AND o.snapshot=?''',
            (cat,sid,n,source['key'],self.pin[cat])).fetchall()
        require(pkg['chunk']==variant['chunk'] and pkg['appearance']==variant['name']=='corpse','Changed appearance definition')
        parameters=[]
        for path,_,at,_,kind,_,slot in body.fields(pkg['chunk']):
            if path.startswith('parametersBuffer.parameterBuffers[') and kind=='buffer':
                b=body.buffers[slot]
                parameters.append(dict(index=slot,offset=at,raw=b[4],stored=b[3]))
        require(len(parameters)==2,'Unexpected parameter count')
        return dict(id=pkg['id'],chunk=pkg['chunk'],appearance=pkg['appearance'],objects=pkg['objects'],buffer=pkg['buffer'],
                    sha256=pkg['sha'],bytes=pkg['raw'],parameters=parameters)

    def named_users(self,cat,owner,choices):
        db=self.stock[cat]
        data=[]
        for key,sid,n,pos in db.execute("""SELECT src,sid,ordinal,pos FROM edges INDEXED BY by_target
                WHERE dst=? AND label='h' ORDER BY sid,ordinal,pos""",(owner,)):
            body=self.structure(cat,key,sid,n)
            require(body.objects[0][0]=='worldStreamingSector','New path to appearance')
            counts=Counter()
            hits=[]
            for chunk,obj in enumerate(body.objects):
                if not obj[7]:continue
                fields=list(body.fields(chunk))
                for field in fields:
                    if field[4]!='import' or field[6]!=pos:continue
                    require(field[0]=='entityTemplate' and obj[0]=='worldEntityNode','Changed entity binding')
                    selected,=[f for f in fields if f[0]=='appearanceName' and f[4]=='scalar']
                    name=selected[5]
                    counts[name]+=1
                    if name not in choices:continue
                    page=read_nodes(HOME,cat,self.pin[cat],sid,n,chunk=chunk)
                    require(page['status']=='decoded' and page['nextOffset'] is None,'Incomplete named entity placement')
                    for pt in page['rows']:
                        hits.append(dict(name=name,id=choices[name],template=owner,entityAt=field[2],nameAt=selected[2],chunk=chunk,
                                index=pt['index'],globalNodeId=pt['globalNodeId'],position=[pt['x'],pt['y'],pt['z']],nodeRef=pt.get('nodeRef')))
            require(counts,'Unresolved external entity reference')
            data.append(dict(template=owner,sector=key,path=label(db,key),sid=sid,ordinal=n,importIndex=pos,counts=dict(counts),hits=hits))
        return data


    def appearances(self,cat,other,rows):
        choices={}
        for row in rows:
            req,=row['requests']
            choice=req['localOwner']['choice']
            require(req['sameBytes'] and choice==req['peerOwner']['choice'] and choice['value']=='corpse','Changed named selector')
            choices.setdefault(req['localOwner']['key'],{})[choice['name']]=row['id']
            row.update(status='peer provider only',package=self.package(row['peerTarget']),matchingPackages=[])
        if not rows:return {}
        targets={r['package']['sha256']:r for r in rows}
        params=','.join('?' for _ in targets)
        require(not self.files.execute(f'SELECT 1 FROM files WHERE cat=? AND sha IN ({params}) LIMIT 1',
                (cat,*(r['peerTarget']['sha256'] for r in rows))).fetchone(),'An exact local payload is now present')
        for digest,key in self.packages.execute(f'''SELECT p.sha,o.k FROM packages p JOIN owners o INDEXED BY owner_result ON o.result=p.result
                WHERE p.sha IN ({params}) AND o.catalog=? ORDER BY p.id,o.sid,o.ordinal''',(*targets,cat)):
            row=targets[digest]
            local=self.source(cat,key)
            pkg=self.package(local)
            require(pkg['sha256']==digest and pkg['parameters'][0]['raw']!=row['package']['parameters'][0]['raw'],'Revisit package equivalence')
            row['matchingPackages'].append(dict(source=local,path=label(self.stock[cat],key),package=pkg))
            row['status']='component package only'
        selection={}
        for c in (cat,other):
            hits=[r for k,group in choices.items() for r in self.named_users(c,k,group)]
            unique={(h['sector'],j['globalNodeId']) for h in hits for j in h['hits']}
            selection[c]=dict(imports=hits,physicalBindings=sum(sum(h['counts'].values()) for h in hits),
                              physicalHits=sum(len(h['hits']) for h in hits),uniquePlacements=len(unique))
            for row in rows:
                ids=sorted({j['globalNodeId'] for h in hits for j in h['hits'] if j['id']==row['id']})
                row.setdefault('globalNodes',{})[c]=ids
        return selection


def summarize(review,cat,other,items):
    sectors=[]
    apps=[]
    for item in items:
        if item['classification']!='one build' or not item['peerProviders']:continue
        base=review.trace(cat,other,item)
        if item['path'].endswith('.streamingsector_inplace'):sectors.append(review.sector(cat,other,base))
        elif item['path'].endswith('.app'):apps.append(base)
        else:raise ValueError('A new alternative needs review')
    selection=review.appearances(cat,other,apps)
    placements=[p for r in sectors for p in r['placements']]
    n=dict(exactAlternatives=len(sectors),placements=len(placements),changedOwners=sum(len(x['requests']) for x in sectors),
           shiftedIndices=sum(r['localIndex']!=r['otherIndex'] for r in placements),appearances=len(apps),
           packageOnly=sum(bool(r['matchingPackages']) for r in apps),namedPlacements=selection.get(cat,{}).get('uniquePlacements',0),
           reviewed=len(apps)+len(sectors),directProviders=0)
    require(len(sectors)==3 and all(not u['sameBytes'] for r in sectors for u in r['requests']),'Changed sector population')
    summary=f"{len(sectors)} missing EP1 IDs have byte-identical alternatives in the same build’s base archive. {len(placements)} placements still request the EP1 paths."
    findings=[
        dict(title='The full decoded resources agree',detail='The local base resource matches both the other build’s EP1 target and its base copy in SHA-256, byte length and segment layout. The local EP1 ID still lacks a direct provider.'),
        dict(title='Placement identities survive changed sector files',detail=f"All {len(placements)} placements agree in owner, global node ID, instance, type, transform and target. {n['shiftedIndices']} changed record index. The comparison uses stable IDs across builds.")]
    examples=[dict(id=r['id'],title=r['path'].split('\\')[-1],
             detail=f"{len(r['placements'])} EP1 placements. The matching base resource is {r['localAlternative']['key']} with {r['localAlternative']['bytes']:,} decoded bytes.") for r in sectors]
    if apps:
        byName={a['path'].split('\\')[-1]:a for a in apps}
        for missing,nearby in [('11','01'),('12','05'),('13','02')]:
            entry=byName['ma_mq062_inmate_bd_dead_chip_'+missing+'.app']
            match,=entry['matchingPackages']
            require(match['path'].endswith('_'+nearby+'.app'),'Package pairing changed')
        require(n['packageOnly']==3 and len(apps)==5 and n['namedPlacements']==2 and selection[other]['uniquePlacements']==1,
                'Changed named appearance usage')
        require(all(len(row['globalNodes'][c])==int(row['path'].endswith('_13.app') or (c==cat and row['path'].endswith('_11.app')))
                    for row in apps for c in (cat,other)),'Changed selector membership')
        summary+=' Five missing appearance files have no complete local match.'
        findings.extend([
           dict(title='Three shared component packages',detail='Inmate variants 11, 12 and 13 share component package bytes with 01, 05 and 02 respectively. Each pair has a different first parameter buffer length. Substituting these files would change the appearance data.'),
           dict(title='Named instances in the quest sector',detail='The 2.5 sector explicitly requests variants 11 and 13 at two global nodes. Both physical sector copies contain the same selections. In 2.51, the sector still selects 13 at that global node and no longer selects 11 through this template.')])
        for row in apps:
            examples.append(dict(id=row['id'],title=row['path'].split('\\')[-1],
                detail=f"{len(row['globalNodes'][cat])} distinct named placements through direct template imports. {len(row['matchingPackages'])} local component package matches. No complete payload match."))
    return dict(snapshot=review.pin[cat],counts=n,summary=summary,findings=findings,examples=examples,
                sectors=sectors,appearances=apps,appearanceSelectors=selection)


def build(check):
    meta=json.loads((DEST/'current.json').read_bytes())
    for prev in ('repair-refs','repair-payloads'):read(prev,meta)
    gaps=read('source-gaps',meta)
    sector=json.loads((PLAN/'sector-gaps.json').read_bytes())['catalogs']
    report=dict(generation=meta['generation'],version='source-alternatives-1',
                inputSha256={k:sha256((PLAN/(k+'.json')).read_bytes()).hexdigest()
                             for k in ('source-gaps','sector-gaps','repair-refs','repair-payloads')},
                scope='One-build unmatched imports with a direct provider in the other catalog. No path rewriting or game load behavior is inferred.',catalogs={})
    with ExitStack() as stack:
        study=Review(stack,meta,sector)
        for cat,other in [('stock25','stock251'),('stock251','stock25')]:
            row=summarize(study,cat,other,gaps[cat]['exceptions'])
            report['catalogs'][cat]=row
            print(cat,row['counts'],flush=True)
    if check:require(report==json.loads(REPORT.read_bytes()),'Alternative evidence changed')
    else:
        tmp=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        tmp.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        tmp.replace(REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'source-alternatives'):build(parser.parse_args().check)
