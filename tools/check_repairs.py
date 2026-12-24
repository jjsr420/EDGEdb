"""Offline integration controls against pinned stock rows. No native game execution."""
from contextlib import closing
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,published
from edgedb.service import dispatch
from edgedb.query import Reader
from edgedb.traversal import shortest
from edgedb.names import depot_id


def require(test):
    if not test:
        raise ValueError('Unexpected offline evidence')


def main():
    paths=published(HOME)
    for cat in ('stock25','stock251'):
        def get(group, cat=cat, **kw):
            return dispatch(paths,'repairs',dict(catalog=cat,group=group,**kw))
        overview=get('overview')
        studies=overview['studies']
        for name,s in studies.items():
            data=get('study',kind=name)['evidence']
            require(data['snapshot']==overview['snapshot'] and data['counts']==s['counts'])
        require(overview['bufferBytes']['accounted']==2_078_280)
        require(get('payloads',limit=1)['total']==24_388)
        require(get('scripts',kind='calls',limit=1)['total']==2160)
        require(get('structures',limit=1)['total']==studies['structures']['counts']['partial']+1)
        require(get('rig',limit=1)['total']==8973)
        require(get('material',limit=1)['total']==44)
        require(get('mask',limit=1)['total']>100000)
        for edition in ('ep1','base'):
            require(get('conditions',edition=edition,kind='open')['total']==22)
            require(get('handlers',edition=edition,kind='open')['total']==11)
            require(get('resources',edition=edition)['total']==(121 if edition=='base' else 132))
        require(get('refs',limit=1)['total']==26185)
        counts=studies['trust']['counts']
        require(get('provenance',limit=1)['total']==counts['ids']==26185)
        for label,total in [('both',26177),('identical',25898),('unique',8),('changed',279)]:
            result=get('provenance',kind=label,limit=8)
            require(result['total']==total)
            if not total:
                continue
            x=result['rows'][0]
            detail=get('provenance',key=x['k'],kind=label)
            require(detail['attribution']==x and detail['total']==x['uses'])
            require(all(len(r['sha256'])==64 and not r['digestMismatch'] for r in detail['rows']))
            if label=='unique':
                for a in result['rows']:
                    peer=get('provenance',key=a['k'])['peer']
                    require(len(peer['providers'])==a['peerProviders'])
                    require(peer['sameSlots']+peer['absentOwners']==a['uses'])
        require(counts['changedTyped']==277 and counts['changedMap']==2 and counts['changedUnconfirmed']==0)
        require(studies['alternatives']['counts']['reviewed']+studies['scenes']['counts']['extraImports']==counts['unique'])

        for ident in ('depot:17979680504412168270','depot:3275021320201449521'):
            moved=get('provenance',key=ident)['fieldMatches']
            require(len(moved)==1 and moved[0]['basis']=='voice and scene' and abs(moved[0]['entry']-moved[0]['otherEntry'])==1)
        require(counts['suspectSlots']==studies['integrity']['counts']['ownerFailures']==0)
        require(studies['caches']['counts']['pinnedFiles']==3)
        require(get('events',kind='unlinked',limit=1)['total']==3282)
        require(get('events',kind='linked',limit=1)['total']==studies['events']['counts']['withEvent'])
        ident=get('events',kind='only',limit=1)['rows'][0]['k']
        example=get('events',key=ident,kind='only',limit=1)['rows'][0]
        require(example['role']=='additional' and example['proof']['role']=='OnlyLipsync' and example['proof']['route'])
        require(get('names')['counts']['remaining']==(3 if cat=='stock25' else 9))
        require(get('rigs',limit=1)['total']==studies['rigs']['counts']['routes'])
        require(get('origins',limit=1)['total']==26185)
        require(get('origins',kind='previous',limit=1)['total']==studies['reach']['counts']['noWitness'])
        cycles=get('origins',kind='cycle')
        require(cycles['total']==2)
        for x in cycles['rows']:
            require(x['members']==[x['source']] and len(x['names'])==x['depth'] and x['route'][-1][1]==x['k'])
        widgets=studies['widgets']['counts']
        require(get('widgets',kind='different',limit=1)['total']==widgets['differentClasses']==8)
        require(get('widgets',kind='inline',limit=1)['total']==widgets['inlineOnly']==49)
        require(get('widgets',kind='both',limit=1)['total']==widgets['paired'])
        controllers=get('widgets',q='ComputerInkGameController',limit=5)
        require(controllers['total']>0)
        for item in controllers['rows']:
            for form in ('authored','compiled'):
                matches=[x for x in item[form]['bindings'] if x['kind']=='ComputerInkGameController']
                require(matches and matches[0]['trace'][0][0]==0)
        require(studies['calls']['counts']['baseline']==widgets['remaining'])
        audio=studies['audio']['counts']
        require(get('variants',limit=1)['total']==audio['lines'])
        require(get('variants',kind='shared',limit=1)['total']==audio['shared'])
        require(get('variants',kind='noClips',limit=1)['total']==audio['neither'])
        require(get('audio',limit=1)['total']==audio['entries'])
        for row in get('audio',key='748633411227205640')['rows']:
            require(row['f']==row['m']=='depot:'+depot_id(row['fp']))
        require(get('audio',key='748633411227205640')['total']>0)
        dialogue=studies['dialogue']['counts']
        require(audio['neither']*2+audio['one']==dialogue['missing'])
        require(get('dialogue',limit=1)['total']==dialogue['actorRows'])
        require(get('subtitles',limit=1)['total']==dialogue['subtitleIds'])
        for mode in ('direct','revised'):
            require(get('clips',kind=mode,limit=1)['total']==dialogue[mode])
        with closing(open_readonly(paths[cat])) as archive,closing(open_readonly(HOME/'structures/packages.sqlite')) as pk:
            kinds=set()
            for cohort in ('base','ep1','quest','world','sector','game'):
                result=get('reach',kind=cohort,limit=8)
                require(result['total']==studies['reach']['counts'][cohort+'Targets'])
                for witness in result['rows']:
                    steps=witness['route']
                    require(len(steps)==witness['depth'] and steps[-1][1]==witness['k'])
                    for i,(src,dst,num) in enumerate(steps):
                        require(i==0 or src==steps[i-1][1])
                        kinds.add(num<0)
                        if num<0:
                            require(pk.execute("""SELECT 1 FROM packages p JOIN owners o USING(result)
                                JOIN uses u ON u.package=p.id WHERE p.id=? AND o.catalog=? AND o.k=? AND u.target=?""",
                                (-num,cat,src,int(dst[6:])-(1<<63))).fetchone())
                        else:
                            require(archive.execute("SELECT 1 FROM edges WHERE rowid=? AND src=? AND dst=?",(num,src,dst)).fetchone())
            require(kinds=={True,False})
        older=get('versions',kind='confirmed',limit=1)['rows'][0]
        require(older['src']!=older['main'])
        require(any(x['voice']==older['voice'] and x['provider']==older['provider']
                for x in get('lipsync',key=older['main'],kind='supplied',limit=100)['rows']))
        match=get('lipsync',kind='supplied',limit=1)['rows'][0]
        k=match['k']
        ref=get('refs',key=k)
        require(any(r['src']==match['src'] and any(f[2]==match['slotByte'] for f in r['bindings']) for r in ref['rows']))
        require(get('payloads',key=match['provider'])['total']>=1)
        with Reader(paths[cat]) as r:
            require(shortest(r,match['src'],k)['found'])
            require(r.name(match['provider'])==match['path'])
            for k,row in get('names')['recovered'].items():
                require(r.name(k)==row['path'] and r.inspect(k)['aliases'][0]['name']==row['path'])
                require(k in {i['key'] for i in r.search(row['path'])['matches']})
        bad=[dict(group='provenance',kind='any'),dict(group='refs',limit=0),dict(group='study',kind='../../edgedb'),dict(group='mask',offset=-2),
             dict(group='structures',sid=1),dict(group='scripts',edition='invalid')]
        for args in bad:
            try:
                get(**args)
            except ValueError:
                continue
            raise ValueError('Bad input accepted')
        with closing(open_readonly(HOME/'structures/repair-lipsync.sqlite')) as db:
            # Reconcile every actor lookup with the actual paired arrays and provider.
            sql="""SELECT count(*) FROM actor a WHERE a.cat=? AND a.entry IS NOT NULL AND NOT EXISTS
               (SELECT 1 FROM mapping m WHERE m.cat=a.cat AND m.scene=a.src AND m.voice=a.voice AND m.entry=a.entry
                  AND m.provider=a.provider AND m.path=a.path AND m.present=a.present)"""
            require(db.execute(sql,(cat,)).fetchone()[0]==0)
            with closing(open_readonly(paths[cat])) as stock:
                for k,path,found in db.execute('SELECT DISTINCT provider,path,present FROM mapping WHERE cat=?',(cat,)):
                    require('depot:'+depot_id(path)==k and
                            bool(stock.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(k,)).fetchone())==bool(found))
        print(cat,len(studies),'studies and all APIs verified')


if __name__=='__main__':
    main()
