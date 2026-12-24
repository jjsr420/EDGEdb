"""Follow missing stock localization JSON selectors, explicit scene bindings and supplied string IDs."""
import argparse
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.names import depot_id
from edgedb.storage import exclusive
from tools.trace_scenes import DB,DEST,HOME,ROOTS,PLAN,Objects,current,load_scene,need,open_readonly,validate_scene
from tools.close_dialogue import filled

REPORT=PLAN/'trace-text.json'
DATABASE={'db-db':'db-db','en_db':'en-us','pl_db':'pl-pl'}


def resource(path):
    return 'depot:'+depot_id(path)


def manifest(cat,folder,idx,stock,refs,dialogue):
    gaps=dict(refs.execute("SELECT k,path FROM gap WHERE cat=? AND ext='json' ORDER BY k",(cat,)))
    files=defaultdict(list)
    for key,path in gaps.items():
        need(resource(path)==key and not stock.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),
             'Stale gap path or existing provider')
        for row in refs.execute('SELECT * FROM slot INDEXED BY slotID WHERE cat=? AND k=? ORDER BY sid,ordinal,pos',(cat,key)):
            files[row['sid'],row['ordinal']].append(row)
    links=defaultdict(list)
    for (sid,o),rows in sorted(files.items()):
        key,sha=stock.execute('SELECT k,sha FROM inspections WHERE sid=? AND ordinal=?',(sid,o)).fetchone()
        obj=Objects(folder,idx,dict(sha=sha))
        imports={i:(dst,int(at)) for i,dst,at in stock.execute("""SELECT pos,dst,location FROM edges INDEXED BY by_source
                 WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,sid,o))}
        wanted={p for row in rows for j,p,at,t in json.loads(row['bindings'])}
        values={p:(t,at,m,v,i) for p,t,at,n,m,v,i in obj.fields(1) if p in wanted or p.endswith(('.langCode','.languageCode','.subtitleGroup'))}
        for row in rows:
            need(key==row['src'] and imports[row['pos']]==(row['k'],row['byte']),'Map import drift')
            for j,path,at,t in json.loads(row['bindings']):
                typ,offset,mode,v,i=values[path]
                need(j==1 and (t,at,'import',row['pos'])==(typ,offset,mode,i),'Typed map selector mismatch')
                base,field=path.split('.',1)
                entry=dict(owner=key,sid=sid,ordinal=o,slot=i,importAt=row['byte'],obj=j,field=path,at=at)
                if field=='subtitleFile':
                    need(obj.objects[j][0]=='localizationPersistenceSubtitleMap','Wrong subtitle map class')
                    slot=values.get(base+'.subtitleGroup')
                    if slot:entry.update(groupAt=slot[1])
                else:
                    code=values.get(base+'.languageCode') or values.get(base+'.langCode')
                    locale=gaps[row['k']].split('\\')[2]
                    need(code and code[3]==DATABASE.get(locale,locale),'Unexpected language field')
                    entry.update(language=code[3],languageAt=code[1])
                links[row['k']].append(entry)
    need(set(links)==set(gaps),'Unaccounted localization imports')
    groups=defaultdict(list)
    for k,path,locale,stems,scene,n,covered in dialogue.execute("""SELECT k,path,locale,stems,scene,dialogue,located
              FROM subtitle WHERE cat=? ORDER BY path""",(cat,)):
        parts=path.split('\\')
        need(gaps.pop(k)==path and locale==parts[2] and stems==1 and scene and
             all(link['field'].endswith('.subtitleFile') for link in links[k]),'Subtitle candidate disagreement')
        groups[parts[0],tuple(parts[3:])].append(dict(k=k,locale=locale,scene=scene,lines=n,covered=covered,links=links[k]))
    selectors=[]
    for k,path in sorted(gaps.items()):
        parts=path.split('\\')
        locale=parts[2]
        need(parts[1]=='localization' and locale not in ('common','en-us') and
             all('language' in v for v in links[k]),'Unclassified map selector')
        # A same-leaf English control checks the structure of this installation only.
        parts[2]='en-us'
        control=resource('\\'.join(parts))
        owner,=stock.execute('SELECT sid,ordinal FROM providers WHERE k=?',(control,)).fetchall()
        selectors.append(dict(k=k,scope=parts[0],file=parts[-1],locale=locale,kind='database' if locale in DATABASE else 'language',
                   links=links[k],englishControl=dict(k=control,sid=owner[0],ordinal=owner[1])))
    return groups,selectors


def bindings(scene,lookup,item):
    result=[]
    for j in lookup.get(item,[]):
        chunk,typ,path,ident,at,hosts=scene['events'][j]
        values=scene['properties'].get(str(chunk),{})
        keep={'visualStyle','duration','mode'}
        if path.startswith('options['):
            prefix=path.split('.',1)[0]+'.'
            keep.update(prefix+k for k in ('exDataFlags','type.properties'))
        result.append(dict(chunk=chunk,kind=typ,field=path,at=at,hosts=hosts,
                           properties={k:v for k,v in values.items() if k in keep}))
    return result


def gather(cat,groups,db,folder):
    scenes=defaultdict(list)
    for key,path,sid,o,sha in db['lines'].execute("""SELECT k,path,sid,ordinal,sha FROM owner
            WHERE cat=? AND mode='scene' ORDER BY sid,ordinal""",(cat,)):
        scenes[key].append((path,sid,o,sha))
    paths=[]
    targets=set()
    variants=set()
    owners=defaultdict(set)
    for (root,parts),rows in sorted(groups.items()):
        key,={r['scene'] for r in rows}
        (path,sid,o,sha),=scenes[key]
        need(path.split('\\')[-1][:-6]==parts[-1][:-5] and '\\versions\\' not in path,'Wrong scene stem')
        scene=load_scene(db['events'],sha)
        lookup=validate_scene(scene)
        obj=Objects(folder,db['idx'],dict(sha=sha))
        choices=sum(v[0]=='scnChoiceNode' for v in obj.objects)
        lines=sum(v[0]=='scnDialogLineEvent' for v in obj.objects)
        items=[]
        for typ,order,item,uid,speaker,mask,at,v in scene['items']:
            need(uid and uid!='0' and typ in ('lines','options'),'Unusable scene ID')
            targets.add(uid)
            owners[uid].add(key)
            variants.update(r[2] for r in v)
            items.append(dict(kind=typ,order=order,item=item,ruid=uid,mask=mask,speaker=speaker,at=at,
                         events=bindings(scene,lookup,item),
                         variants=[dict(descriptor=a,payload=b,id=ident,signature=sign,content=bool(length),at=loc)
                                   for a,b,ident,sign,length,loc in v]))
        partial=bool(scene['counts']['unknownBytes'] or scene['counts']['opaque'])
        paths.append(dict(id=next(x['k'] for x in rows if x['locale']=='en-us'),file=parts[-1],scope=root,
                     candidate=dict(k=key,sid=sid,ordinal=o,sha=sha),byLocale=rows,
                     partial=partial,unknownBytes=scene['counts']['unknownBytes'],opaque=scene['counts']['opaque'],
                     dialogueChunks=lines,choiceChunks=choices,events=len(scene['events']),items=items))
    return paths,targets,variants,owners


def search(cat,db,folder,targets,variants,owners,counts,cache):
    found=defaultdict(list)
    for k,path,sid,o,data in db['lines'].execute("""SELECT k,path,sid,ordinal,data FROM owner JOIN content USING(sha)
              WHERE cat=? AND owner.mode='subtitle' ORDER BY sid,ordinal""",(cat,)):
        counts['subtitleFiles']+=1
        rows=filled(data)
        counts['entries']+=len(rows)
        for chunk,order,ident,at,mask in rows:
            if ident in variants:counts['variantMatches']+=1
            if ident in targets:
                found[ident].append(dict(k=k,locale=path.split('\\')[2],sid=sid,ordinal=o,chunk=chunk,entry=order,at=at,mask=mask))
    # Check other stored scenes by exact string ID. Never copy their text.
    other=defaultdict(Counter)
    for key,sha in db['lines'].execute("SELECT k,sha FROM owner WHERE cat=? AND mode='scene' ORDER BY sid,ordinal",(cat,)):
        counts['sceneFiles']+=1
        for typ,order,item,uid,speaker,mask,at,v in load_scene(db['events'],sha)['items']:
            if uid not in targets or key in owners[uid]:continue
            other[uid]['items']+=1
            other[uid]['withContent']+=int(any(row[4] for row in v))
    # Numeric comparisons to a separate table are diagnostic only.
    for k,sha in db['stock'].execute(r"""SELECT n.k,i.sha FROM names n CROSS JOIN inspections i ON n.k=i.k
           WHERE (n.name LIKE 'base\localization\%\onscreens\%.json' OR n.name LIKE 'ep1\localization\%\onscreens\%.json')
           AND i.sha IS NOT NULL ORDER BY i.sid,i.ordinal"""):
        counts['screenFiles']+=1
        if sha not in cache:
            obj=Objects(folder,db['idx'],dict(sha=sha))
            ids=[v for j,c in enumerate(obj.objects) if c[0]=='localizationPersistenceOnScreenEntries'
                 for f,t,at,n,m,v,i in obj.fields(j) if f.endswith('.primaryKey')]
            cache[sha]=(len(ids),sum(u in targets for u in ids))
        size,hits=cache[sha]
        counts['screenKeys']+=size
        counts['screenMatches']+=hits
    return found,other


def evidence(item,by_locale):
    locales={x['locale'] for x in by_locale if x['mask']}
    embedded=any(v['content'] for v in item['variants'])
    if locales:return ('supplied',embedded,locales)
    return ('embedded only' if embedded else 'no content',embedded,locales)


def assess(cat,snap,db,folder,cache):
    need(current(HOME,cat).stem==cat+'-'+snap,'Stale stock')
    for name,table in [('lines','pin'),('dialogue','metadata')]:
        need(db[name].execute(f'SELECT snapshot FROM {table} WHERE cat=?',(cat,)).fetchone()[0]==snap,'Stale input '+name)
    groups,selectors=manifest(cat,folder,db['idx'],db['stock'],db['refs'],db['dialogue'])
    paths,targets,variants,owners=gather(cat,groups,db,folder)
    c=Counter(groups=len(groups),subtitleIds=sum(len(x) for x in groups.values()),selectors=len(selectors),
            databaseSelectors=sum(x['kind']=='database' for x in selectors),languageSelectors=sum(x['kind']=='language' for x in selectors),
            selectorFields=sum(len(x['links']) for x in selectors),stringIds=len(targets),variantIds=len(variants),
            variantMatches=0,screenMatches=0)
    c['jsonIds']=c['subtitleIds']+c['selectors']
    c['sceneCandidates']=len({g['candidate']['k'] for g in paths})
    locales={r['locale'] for rows in groups.values() for r in rows}
    c['locales']=len(locales)
    print(cat,'checking',c['jsonIds'],'localization paths',flush=True)
    found,other=search(cat,db,folder,targets,variants,owners,c,cache.setdefault(frozenset(targets),{}))
    c['matchedStringIds']=len(found)
    c['matchedEntries']=sum(len(rows) for rows in found.values())
    index=defaultdict(Counter)
    for uid,rows in found.items():
        for row in rows:
            if row['mask']:index[uid][row['locale']]+=1
    for g in paths:
        states=Counter()
        need(len(g['byLocale'])==len(locales) and {x['locale'] for x in g['byLocale']}==locales,'Missing language group')
        if not g['events']:
            need(not (g['dialogueChunks'] or g['choiceChunks']),'Unexpected unbound event chunks')
            c['noEvents']+=1
            c['noItems']+=int(not g['items'])
            c['partialNoEvents']+=int(g['partial'])
        else:
            c['withEvents']+=1
            c['partialWithEvents']+=int(g['partial'])
        for item in g['items']:
            uid=item['ruid']
            status,embedded,matched=evidence(item,found.get(uid,[]))
            item.update(status=status,otherScenes=other.get(uid,{}))
            if not item['events']:
                c['unboundItems']+=1
                continue
            c['bindings']+=len(item['events'])
            label=item['kind'].capitalize()
            c['bound'+label]+=1
            c['embedded'+label]+=int(embedded)
            c['matched'+label]+=int(matched==locales)
            c['onlyEmbedded'+label]+=int(embedded and not matched)
            c['noContent'+label]+=int(not embedded and not matched)
            c['otherSceneOnly']+=int(not embedded and not matched and item['otherScenes'].get('withContent',0)>0)
            states[status]+=1
        g['boundStates']=states
        line_ids=[it['ruid'] for it in g['items'] if it['kind']=='lines']
        active=[it['ruid'] for it in g['items'] if it['events']]
        for row in g['byLocale']:
            locale=row['locale']
            need(row['lines']==len(line_ids) and row['covered']==sum(bool(index[uid][locale]) for uid in line_ids),
                 'Line coverage mismatch')
            row['boundMatches']=sum(bool(index[uid][locale]) for uid in active)
            c['fullyMatchedPaths']+=int(bool(active) and len(active)==row['boundMatches'])
            c['subtitleFields']+=len(row['links'])
            c['repeatBindings']+=int(len(row['links'])>1)
    need(c['groups']==c['noEvents']+c['withEvents'] and c['subtitleIds']==c['groups']*c['locales'],'Group partition')
    need(c['screenMatches']==c['variantMatches']==c['otherSceneOnly']==0,'Review new candidate keys')
    print(cat,dict(c),flush=True)
    return dict(snapshot=snap,counts=c,groups=paths,selectors=selectors,matches=dict(found))


def build():
    meta=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/meta['generation']
    prior=json.loads((PLAN/'repair-refs.json').read_bytes())
    need(meta['generation']==prior['generation'],'Stale localization inventory')
    out=dict(generation=meta['generation'],version='trace-text-1',catalogs={})
    cache={}
    with ExitStack() as stack:
        def connect(path):return stack.enter_context(closing(open_readonly(path)))
        db={name:connect(DEST/(filename+'.sqlite')) for name,filename in
            [('lines','close-lines'),('dialogue','close-dialogue'),('refs','repair-refs')]}
        db.update(idx=connect(folder/'index.sqlite'),events=connect(DB))
        for cat in ROOTS:
            snap=meta['catalogs'][cat]['snapshot']
            need(prior['catalogs'][cat]['snapshot']==snap,'Stale gap catalog')
            db['stock']=connect(current(HOME,cat))
            result=assess(cat,snap,db,folder,cache)
            out['catalogs'][cat]=summary(result)
    return out


def summary(data):
    c=data['counts']
    groups=data['groups']
    named={g['file']:g for g in groups if g['events']}
    examples=[]
    for name in ('cs_homeless_trashcan_player_scene','vset_mq061_loudspeaker','q103_chicken_test',
                 'ma_wat_lch_14_shooting','e3_q110_butchery_corridor_man_big'):
        g=named[name+'.json']
        active=[it for it in g['items'] if it['events']]
        style=active[0]['events'][0]['properties'].get('visualStyle')
        if style:
            detail=f"One dialogue event records visualStyle {style[0]} at byte {style[1]}. The linked ID lacks supplied and embedded content."
        elif len(active)==1:
            uid=active[0]['ruid']
            hits=Counter(r['locale'] for r in data['matches'][uid] if r['mask'])
            copies,=set(hits.values())
            detail=f"Choice string ID {uid} has {copies} supplied entries per locale across {len(hits)} locales. Embedded content is present too."
        elif active[0]['kind']=='lines':
            detail=f"All {len(active)} event-bound lines have other subtitle entries in each locale. Every line also has embedded content."
        else:
            detail=f"All {len(active)} choices have embedded content. No supplied subtitle entry has their IDs."
        examples.append(dict(id=g['id'],title=name,detail=detail))
    data.update(examples=examples,
        summary=f"{c['jsonIds']:,} missing JSON IDs include {c['subtitleIds']:,} subtitle paths. {c['fullyMatchedPaths']} paths have event-bound string IDs covered by supplied entries elsewhere. All original paths remain absent.",
        findings=[
         dict(title='Scene candidates by filename',detail=f"{c['groups']} path groups have {c['sceneCandidates']} same-stem scenes. {c['noEvents']} groups have no stored dialogue event or choice node in the candidate. {c['partialNoEvents']} of these retain partial scene decoding. A shared name alone cannot confirm ownership."),
         dict(title='Lines and choices',detail=f"{c['matchedLines']} of {c['boundLines']} bound lines and {c['matchedOptions']} of {c['boundOptions']} choices have supplied matches across {c['locales']} locales. {c['onlyEmbeddedOptions']} more choices have embedded content only. {c['noContentOptions']} choices and {c['noContentLines']} lines lack either source of content."),
         dict(title='Additional checks',detail=f"All {c['entries']:,} supplied subtitle entries were compared by numeric ID. A further {c['screenKeys']:,} on-screen keys yielded no matches. Other indexed scenes added no content to the unmatched, empty items."),
         dict(title='Language selectors',detail=f"{c['languageSelectors']} voice and length-report paths point to other languages. {c['databaseSelectors']} more paths use en_db, pl_db or db-db. The same filenames exist under en-us. A different locale cannot supply proof for the requested path.")])
    return data


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'trace-text'):
        check=parser.parse_args().check
        report=build()
        if check:need(report==json.loads(REPORT.read_bytes()),'Localization evidence changed')
        else:
            pending=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
            pending.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            pending.replace(REPORT)
