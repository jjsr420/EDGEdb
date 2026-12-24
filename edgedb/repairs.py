"""Pinned stock evidence overlays. Original catalog rows remain intact."""
from contextlib import closing
import json
from hashlib import sha256
from .storage import HOME,ROOT,open_readonly,current
from .names import depot_id

FOLDER=HOME/'structures'
PLAN=ROOT/'planning'


CLOSE={'voice':'voice','audio':'audio','origins':'origins','loot':'loot','prefabs':'world',
       'handlers':'conditions','resources':'resources','rigs':'rigs','dialogue':'dialogue',
       'reach':'reach','identity':'names','parents':'materials'}
RESOLVE={'worldnames':'world','widgets':'widgets','calls':'calls','placedloot':'loot','timers':'handlers','writes':'writes'}


SOURCES={'trust':'gaps','install':'gog','containers':'files','integrity':'integrity','caches':'caches','alternatives':'alternatives','scenes':'scenes'}


TRACE={'fences':'records','surfaces':'materials','text':'text','events':'scenes','dispatch':'dispatch','donor':'donor','videos':'videos'}


def study_file(name):
    if name in TRACE:
        return 'trace-'+TRACE[name]+'.json'
    if name in SOURCES:
        return 'source-'+SOURCES[name]+'.json'
    if name in RESOLVE:
        return 'resolve-'+RESOLVE[name]+'.json'
    if name in CLOSE:
        return 'close-'+CLOSE[name]+'.json'
    return 'repair-'+name+'.json'


def recovered(info):
    if info['id'] not in ('stock25','stock251'):
        return {}
    result={}
    for name in ('repair-names','close-names'):
        file=PLAN/(name+'.json')
        if not file.is_file():
            continue
        data=json.loads(file.read_bytes())['catalogs'][info['id']]
        if data['snapshot']!=info['snapshot']:
            continue
        for k,v in data['recovered'].items():
            if k=='depot:'+depot_id(v['path']):
                if k in result and result[k]['path']!=v['path']:
                    raise ValueError('Conflicting recovered path')
                result[k]=v
    return result


def search(path,cat,group='',q='',key='',kind='',edition='ep1',limit=30,offset=0,sid=None,ordinal=None):
    from .query import read_info,typed
    if cat not in ('stock25','stock251') or current(HOME,cat)!=path:
        raise ValueError('Repairs require the published stock snapshot')
    if not (1<=limit<=100 and 0<=offset<=2_000_000 and len(q)<=512 and edition in ('ep1','base')):
        raise ValueError('Invalid edition, page or filter')
    with closing(open_readonly(path)) as stock:
        snapshot=read_info(stock)['snapshot']
    pub=json.loads((FOLDER/'current.json').read_bytes())
    if pub['catalogs'][cat]['snapshot']!=snapshot:
        raise ValueError('Stale evidence')
    header=dict(catalog=cat,snapshot=snapshot,generation=pub['generation'],group=group,limit=limit,offset=offset)
    if (sid is not None or ordinal is not None) and not (group=='structures' and key and sid and ordinal is not None and ordinal>=0):
        raise ValueError('Select a physical structure with key, sid and ordinal')
    if group=='structures':
        from .repair_structures import search as listing,inspect
        return inspect(cat,key,sid=sid,ordinal=ordinal,offset=offset,limit=limit) if key else listing(cat,q,limit,offset)
    if group=='scripts':
        from .repair_scripts import search as listing,detail
        return (detail(cat,int(key),limit,offset,kind or 'calls',edition) if key else
                listing(cat,q,kind or 'calls',limit,offset,edition))
    if group=='handlers':
        from .p4_conditions_close import search_close
        return search_close(cat,edition,key or q,kind,limit,offset)
    if group=='resources':
        from .close_resources import search as listing,inspect
        return inspect(cat,edition,key,limit=limit,offset=offset) if key else listing(cat,edition,q=q,limit=limit,offset=offset)
    if group=='conditions':
        from .p4_conditions_repair import search_repair
        return search_repair(cat,edition,key or q,kind,limit,offset)
    if group in ('overview','study'):
        result=json.loads((PLAN/'repairs.json').read_bytes())
        if result['generation']!=header['generation'] or result['catalogs'][cat]['snapshot']!=snapshot:
            raise ValueError('Stale overview')
        if group=='study':
            study=result['catalogs'][cat]['studies'].get(kind)
            if not study or not kind.isalpha() or study['source']!=study_file(kind):
                raise ValueError('Choose a repair study by name')
            raw=(PLAN/study['source']).read_bytes()
            if sha256(raw).hexdigest()!=study['sha256']:
                raise ValueError('Study changed since publication')
            return dict(header,kind=kind,evidence=json.loads(raw)['catalogs'][cat])
        return dict(header,**result['catalogs'][cat])
    if group=='events':
        from .scene_events import search_events
        return search_events(header,q,typed(key) if key else None,kind,limit,offset)
    if group=='widgets':
        from .widget_inspector import inspect
        return inspect(header,q,key,kind,limit,offset)
    extra={'variants':'audio','audio':'audio','rigs':'rigs','reach':'reach','origins':'origins','dialogue':'dialogue','subtitles':'dialogue','clips':'dialogue'}
    index=extra.get(group) or {'versions':'versions','mask':'visuals','rig':'visuals','material':'visuals','payloads':'payloads',
           'provenance':'gaps','refs':'refs','lipsync':'lipsync','names':'names'}.get(group)
    if not index:
        raise ValueError('Unknown evidence group')
    prefix='source-' if group=='provenance' else 'close-' if group in extra else 'repair-'
    marker=json.loads((PLAN/(prefix+('refs' if index=='lipsync' else index)+'.json')).read_bytes())
    if marker['generation']!=header['generation'] or marker['catalogs'][cat]['snapshot']!=snapshot:
        raise ValueError('Stale repair table')
    if group=='names':
        first=marker['catalogs'][cat]
        latest=search(path,cat,'study',kind='identity')['evidence']
        found=recovered(dict(id=cat,snapshot=snapshot))
        remaining=latest['remaining']
        if set(first['remaining'])!=set(latest['recovered'])|set(remaining) or set(found)&set(remaining) or len(found)+len(remaining)!=first['counts']['original']:
            raise ValueError('Inconsistent depot name coverage')
        return dict(header,recovered=found,remaining=remaining,
                    counts=dict(original=first['counts']['original'],recovered=len(found),remaining=len(remaining)),
                    sources=['repair-names.json','close-names.json'])
    def page(sql,values,order):
        total=db.execute('SELECT count(*) FROM ('+sql+')',values).fetchone()[0]
        res=[dict(r) for r in db.execute(sql+' ORDER BY '+order+' LIMIT ? OFFSET ?',(*values,limit,offset))]
        for r in res:
            for f in ('bindings','copies','flags','cohorts','roles','gaps','examples','local','independent','candidates','route','detail','members','names'):
                if isinstance(r.get(f),str):
                    r[f]=json.loads(r[f])
        return dict(header,total=total,rows=res)
    with closing(open_readonly(FOLDER/(prefix+index+'.sqlite'))) as db:
        if group=='provenance':
            filters={'':'1','identical':'identical>0','unique':"classification='one build'",
                     'both':'sameOwner>0','changed':'sameOwner>0 AND identical=0'}
            if kind not in filters:
                raise ValueError('Unknown provenance filter')
            sql='SELECT * FROM attribution WHERE cat=? AND '+filters[kind]
            values=[cat]
            if q:
                sql+=' AND (instr(lower(path),lower(?)) OR instr(k,?))'
                values.extend([q,q])
            if key:
                k=typed(key)
                info=db.execute(sql+' AND k=?',(*values,k)).fetchone()
                if not info:
                    raise ValueError('No such import for this filter')
                return dict(page('SELECT * FROM owners WHERE cat=? AND k=?',(cat,k),'sid,ordinal,slot'),
                            attribution=dict(info),fieldMatches=next((x['matches'] for x in marker['catalogs'][cat]['changed']
                                                                          if x['key']==k),[]),
                            peer=next((x['peer'] for x in marker['catalogs'][cat]['exceptions']
                                                              if x['key']==k and 'peer' in x),None))
            return page(sql,values,'k')
        if group=='audio':
            sql='SELECT * FROM audio WHERE cat=?'
            values=[cat]
            if key:
                if not key.isascii() or not key.isdecimal() or len(key)>20:
                    raise ValueError('Use the decimal string ID for a voice line')
                sql+=' AND ruid=?'
                values.append(key)
            if kind:
                sql+=' AND mode=?'
                values.append(kind)
            if q:
                sql+=' AND (instr(lower(fp),lower(?)) OR instr(lower(mp),lower(?)))'
                values.extend([q,q])
            return page(sql,values,'sid,ordinal,entry')
        if group=='variants':
            sql='SELECT * FROM variants WHERE cat=?'
            values=[cat]
            if key:
                sql+=' AND k=?'
                values.append(typed(key))
            if kind:
                if kind=='noClips':
                    sql+=' AND direct=0 AND revised=0 AND other=0'
                else:
                    sql+=' AND sound=?'
                    values.append(kind)
            if q:
                sql+=' AND (instr(lower(label),lower(?)) OR ruid=?)'
                values.extend([q,q])
            return page(sql,values,'sid,ordinal,line')
        if group=='origins':
            sql='SELECT * FROM origin WHERE cat=?'
            values=[cat]
            if kind:
                if kind=='previous':
                    sql+=' AND previous=1'
                elif kind in ('single','cycle'):
                    sql+=' AND kind=?'
                    values.append(kind)
                else:
                    raise ValueError('Choose single, cycle or previous')
            if key:
                sql+=' AND k=?'
                values.append(typed(key))
            if q:
                sql+=' AND (instr(lower(path),lower(?)) OR instr(lower(name),lower(?)))'
                values.extend([q,q])
            return page(sql,values,'k')
        if group=='reach':
            sql='SELECT p.k,g.path,p.cohort,p.depth,p.route FROM path p JOIN gap g USING(cat,k) WHERE p.cat=?'
            values=[cat]
            if kind:
                if kind not in marker['catalogs'][cat]['cohorts']:
                    raise ValueError('Unknown route source')
                sql+=' AND p.cohort=?'
                values.append(kind)
            if key:
                sql+=' AND p.k=?'
                values.append(typed(key))
            if q:
                sql+=' AND instr(lower(g.path),lower(?))'
                values.append(q)
            return page(sql,values,'p.cohort,p.k')
        if group=='rigs':
            sql='SELECT * FROM route WHERE cat=?'
            values=[cat]
            if key:
                sql+=' AND rid=?'
                values.append(int(key))
            if kind:
                sql+=' AND state=?'
                values.append(kind)
            if q:
                sql+=' AND instr(lower(detail),lower(?))'
                values.append(q)
            return page(sql,values,'rid')
        if group in ('dialogue','subtitles','clips'):
            table,fields,order={'dialogue':('voice',('k','src','voice','label'),'rowid'),
                'subtitles':('subtitle',('k','scene','path'),'k'),
                'clips':('clip',('k','src','target','name','ruid'),'rowid')}[group]
            if group=='subtitles' and key:
                info=db.execute('SELECT * FROM subtitle WHERE cat=? AND k=?',(cat,typed(key))).fetchone()
                if not info:
                    raise ValueError('Unknown subtitle ID')
                return dict(page('SELECT * FROM companion WHERE cat=? AND k=?',(cat,typed(key)),'rowid'),subtitle=dict(info))
            sql='SELECT * FROM '+table+' WHERE cat=?'
            values=[cat]
            if kind and group=='clips':
                sql+=' AND match=?'
                values.append(kind)
            if key:
                sql+=' AND k=?'
                values.append(typed(key))
            if q:
                sql+=' AND ('+' OR '.join('instr(lower('+f+'),lower(?))' for f in fields)+')'
                values.extend([q]*len(fields))
            return page(sql,values,order)
        if group=='payloads':
            if key:
                k=typed(key)
                delta=db.execute('SELECT * FROM delta WHERE k=?',(k,)).fetchone()
                if not delta:
                    raise ValueError('Unknown payload')
                return dict(page('SELECT * FROM files WHERE k=?',(k,),'cat,sid,ordinal'),comparison=dict(delta))
            return page('SELECT * FROM delta WHERE state=?',(kind or 'changed bytes',),'k')
        if group=='refs':
            def annotate(rows):
                # Keep the resource verdict separate from the import flags and
                # owner provenance. It applies to the target, never the source.
                if cat!='stock251' or not (PLAN/'classifications.json').is_file():
                    return
                from .classification import brief
                by_key={}
                for row in rows:
                    target=row['k']
                    if target not in by_key:
                        by_key[target]=brief(cat,snapshot,target)
                    if by_key[target] is not None:
                        row['classification']=by_key[target]
            if key:
                k=typed(key)
                info=db.execute('SELECT k,path,uses,bindings,owners,dependencies,hosts,otherUses,foreignProviders FROM gap WHERE cat=? AND k=?',(cat,k)).fetchone()
                if not info:
                    raise ValueError('Unknown unmatched import')
                result=dict(page('SELECT * FROM slot WHERE cat=? AND k=?',(cat,k),'sid,ordinal,pos'),resource=dict(info))
                annotate([result['resource'],*result['rows']])
                return result
            sql='SELECT k,path,ext,uses,bindings,owners,dependencies,hosts,foreignProviders,otherUses,roles,flags,cohorts FROM gap WHERE cat=?'
            values=[cat]
            if kind:
                sql+=' AND ext=?'
                values.append(kind)
            if q:
                sql+=' AND (instr(lower(path),lower(?)) OR instr(k,?))'
                values.extend([q,q])
            result=page(sql,values,'k')
            annotate(result['rows'])
            return result
        if group=='versions':
            values=[cat]
            sql='SELECT * FROM comparison WHERE cat=?'
            if kind:
                if kind!='confirmed':
                    raise ValueError('Choose confirmed or leave the filter empty')
                sql+=' AND confirmed=1'
            if key:
                sql+=' AND (k=? OR src=? OR main=?)'
                values.extend([typed(key)]*3)
            if q:
                sql+=' AND (instr(lower(path),lower(?)) OR instr(lower(asset),lower(?)) OR voice=?)'
                values.extend([q,q,q])
            return page(sql,values,'rowid')
        if group=='lipsync':
            sql='SELECT * FROM actor WHERE cat=?'
            values=[cat]
            if key:
                sql+=' AND (k=? OR src=? OR provider=?)'
                values.extend([typed(key)]*3)
            if q:
                sql+=' AND (instr(lower(owner),lower(?)) OR instr(lower(path),lower(?)) OR voice=?)'
                values.extend([q,q,q])
            if kind:
                if kind not in ('supplied','open'):
                    raise ValueError('Choose supplied or open')
                sql+=' AND present=?'
                values.append(int(kind=='supplied'))
            return page(sql,values,'src,sid,ordinal,slot,actor,entry,rowid')
        sql='SELECT * FROM '+group+' WHERE cat=?'
        values=[cat]
        if key:
            if group=='material':
                sql+=' AND k=?'
                values.append(typed(key))
            else:
                sql+=' AND rid=?'
                values.append(int(key))
        return page(sql,values,'k' if group=='material' else 'rid')
