"""Trace each missing external ID to its own physical file and the other build."""
from collections import Counter,defaultdict
from contextlib import closing
from itertools import zip_longest
from pathlib import Path
import sqlite3,sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,HOME,open_readonly,current
PLAN=ROOT/'planning'
DB=DEST/'source-gaps.sqlite'


def read(name,meta):
    report=json.loads((PLAN/(name+'.json')).read_bytes())
    if report['generation']!=meta['generation'] or any(report['catalogs'][cat]['snapshot']!=r['snapshot']
                                             for cat,r in meta['catalogs'].items()):
        raise ValueError('Stale study '+name)
    return report['catalogs']


def inputs(cat,refs,payloads,faults):
    result=defaultdict(list)
    matched=set()
    hashes={}
    fields=set()
    for key,src,sid,n,pos,at,flag,trace in refs.execute(
            'SELECT k,src,sid,ordinal,pos,byte,flag,bindings FROM slot WHERE cat=? ORDER BY sid,ordinal,pos',(cat,)):
        if (sid,n) not in hashes:
            row=payloads.execute('SELECT sha,k FROM files WHERE cat=? AND sid=? AND ordinal=?',(cat,sid,n)).fetchone()
            if row is None or src!=row[1]:
                raise ValueError('Physical owner mismatch')
            hashes[sid,n]=row[0]
        sig=(src,key,pos,at,flag,trace,hashes[sid,n])
        result[key].append((sig,sid,n,(sid,n) in faults))
        matched.add(sig)
        fields.add((src,key))
    return result,matched,fields


def peer_evidence(key,rows,peer,stock,payloads):
    providers=[dict(row) for row in stock.execute(
        'SELECT sid,ordinal,name FROM providers JOIN sources ON id=sid WHERE k=? ORDER BY sid,ordinal',(key,))]
    requests=[]
    for sig,sid,ordinal,_ in rows:
        src,_,pos,at,flag,_,sha=sig
        copies=[]
        for other,n,archive in stock.execute(
                'SELECT sid,ordinal,name FROM providers JOIN sources ON id=sid WHERE k=? ORDER BY sid,ordinal',(src,)):
            content=payloads.execute('SELECT sha FROM files WHERE cat=? AND sid=? AND ordinal=? AND k=?',
                                     (peer,other,n,src)).fetchone()
            if content is None:
                raise ValueError('Missing comparison owner')
            matched=any(int(location)==at and json.loads(guard)[1]==flag for location,guard in stock.execute(
                    """SELECT location,guard FROM edges WHERE dst=? AND src=? AND sid=? AND ordinal=?
                    AND pos=? AND verb='imports'""",(key,src,other,n,pos)))
            copies.append(dict(sid=other,ordinal=n,archive=archive,sameSlot=matched,sameBytes=content[0]==sha))
        requests.append(dict(src=src,sid=sid,ordinal=ordinal,pos=pos,byte=at,flag=flag,otherCopies=copies))
    same=sum(any(c['sameSlot'] for c in x['otherCopies']) for x in requests)
    absent=sum(not x['otherCopies'] for x in requests)
    return dict(catalog=peer,providers=providers,requests=requests,sameSlots=same,absentOwners=absent)


def match_fields(cat,peer,key,current,others,lipsync):
    """Compare changed owners without identifying a field solely by byte position."""
    def location(row):
        s,sid,n,_=row
        return dict(sid=sid,ordinal=n,slot=s[2],byte=s[3],fields=json.loads(s[5]))
    def paths(fields):
        return sorted((path,kind) for chunk,path,offset,kind in fields)
    def binding(build,item):
        if len(item['fields'])!=1:
            return
        chunk,path,at,kind=item['fields'][0]
        rows=lipsync.execute("""SELECT language,scene,preview,entry,voice FROM mapping
             WHERE cat=? AND provider=? AND slot=? AND refByte=? AND present=0""",
             (build,key,item['slot'],at)).fetchall()
        if len(rows)!=1 or not path.startswith(f"sceneEntries[{rows[0]['entry']}].animSets["):
            return
        return dict(rows[0],chunk=chunk,type=kind,member=path.split('.',1)[1])
    matches=[]
    for src in current:
        a=location(src)
        candidates=[y for y in others if y[0][:2]==src[0][:2] and y[0][4]==src[0][4]]
        for dst in sorted(candidates,key=lambda x:x[0][:-1]!=src[0][:-1]):
            b=location(dst)
            proof=dict(source=src[0][0],flag=src[0][4],here=a,other=b)
            if paths(a['fields'])==paths(b['fields']) and a['fields']:
                proof['basis']='typed field'
            else:
                left,right=binding(cat,a),binding(peer,b)
                if not left or not right:
                    continue
                old,new=left.pop('entry'),right.pop('entry')
                if left!=right:
                    continue
                proof.update(basis='voice and scene',binding=left,entry=old,otherEntry=new)
            matches.append(proof)
            break
        else:
            matches.append(dict(source=src[0][0],here=a,basis='unconfirmed'))
    return matches


def analyze(cat,refs,master,pilot,db,stock,payloads,lipsync):
    peer=next(other for other in master if other!=cat)
    rows=master[cat][0]
    other,same,sources=master[peer]
    n=Counter()
    special=[]
    examples=[]
    pilotRows=[]
    changed=[]
    for key,path,uses,supplies in refs.execute('SELECT k,path,uses,foreignProviders FROM gap WHERE cat=? ORDER BY k',(cat,)):
        exact=shared=0
        for sig,sid,ordinal,fault in rows[key]:
            owner=sig[0]
            common=(owner,key) in sources
            identical=sig in same
            exact+=identical
            shared+=common
            n['suspectSlots']+=int(fault)
            db.execute('INSERT INTO owners VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (cat,key,sid,ordinal,sig[2],owner,sig[-1],common,identical,fault))
        if uses!=len(rows[key]):
            raise ValueError('Import use count changed')
        classification=('same bytes' if exact else 'same owner' if shared else 'other owner' if key in other else 'one build')
        if classification=='same owner':
            matches=match_fields(cat,peer,key,rows[key],other[key],lipsync)
            changed.append(dict(key=key,path=path,matches=matches))
            modes={x['basis'] for x in matches}
            n['changedIds']+=1
            n['changedTyped']+='typed field' in modes
            n['changedMap']+='voice and scene' in modes
            n['changedUnconfirmed']+='unconfirmed' in modes
        n['ids']+=1
        n['slots']+=uses
        n['identicalSlots']+=exact
        n['ownerSlots']+=shared
        n['common']+=key in other
        n['ownerMatch']+=shared>0
        n['identical']+=exact>0
        n['identicalAll']+=exact==uses
        n['unique']+=key not in other
        n['uniqueWithPeer']+=key not in other and supplies>0
        db.execute('INSERT INTO attribution VALUES(?,?,?,?,?,?,?,?)',(cat,key,path,uses,classification,shared,exact,supplies))
        if key not in other:
            special.append(dict(key=key,path=path,classification=classification,uses=uses,sameOwner=shared,
                         identical=exact,peerProviders=supplies))
        if key not in other:
            detail=peer_evidence(key,rows[key],peer,stock,payloads)
            if len(detail['providers'])!=supplies:
                raise ValueError('Comparison provider count changed')
            special[-1]['peer']=detail
            n['uniqueRepeatedSlots']+=detail['sameSlots']
            n['uniqueNewOwners']+=detail['absentOwners']
            if detail['sameSlots']==uses and supplies:
                reason='The other build has the same request at the same import position and supplies the target in '+detail['providers'][0]['name']+'.'
            elif detail['absentOwners']==uses:
                reason='The requesting file itself is absent in the other build.'
            else:
                reason=f"The other build has {supplies} physical providers and {detail['sameSlots']} matching requests."
            examples.append(dict(id=key,title=path,detail=reason))
    for x in pilot[cat]['absent']:
        key=x['key']
        if not any(x2['key']==key for x2 in pilot[peer]['absent']):
            raise ValueError('Pilot drift')
        pilotRows.append(dict(key=key,path=x['path'],missingBoth=True,externalSlots=len(rows[key]),
                              matchingSlots=sum(sig in same for sig,*_ in rows[key])))
    n['pilotMissingBoth']=len(pilotRows)
    print(cat,n,flush=True)
    peer_note=(f"The other build supplies {n['uniqueWithPeer']} of these and has the same import slots."
               if n['uniqueWithPeer'] else 'The other build supplies none of these.')
    if n['uniqueNewOwners']:
        peer_note+=f" {n['uniqueNewOwners']} imports come from files absent in the other build."
    return dict(snapshot=pilot[cat]['snapshot'],counts=n,changed=changed,exceptions=special,pilot=pilotRows,examples=examples,
      summary=f"{n['common']:,} of {n['ids']:,} unmatched IDs recur in both game builds. For {n['identical']:,}, at least one byte-identical requesting file contains the same import and field locations.",
      findings=[dict(title='Identical request',detail=f"{n['identicalSlots']:,} of {n['slots']:,} import slots match another build’s owner ID, full decoded SHA-256, import number, flag, byte position and field list."),
                dict(title='Only in this build',detail=f"{n['unique']} IDs appear as unmatched here only. {peer_note}"),
                dict(title='Changed requesters',detail=f"Of {n['changedIds']} other shared gaps, {n['changedTyped']} retain the same typed field path. For {n['changedMap']}, the English lip-sync row moves but the scene, voice and target agree.")])


def run(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    pilot=read('repair-pilot',pub)
    integrity=read('source-integrity',pub)
    tmp=DB.with_suffix('.next')
    result=dict(generation=pub['generation'],catalogs={})
    with closing(sqlite3.connect(':memory:' if check else tmp)) as db,closing(open_readonly(DEST/'repair-refs.sqlite')) as refs,\
         closing(open_readonly(DEST/'repair-payloads.sqlite')) as payloads:
        db.executescript("""
             DROP TABLE IF EXISTS attribution; DROP TABLE IF EXISTS owners;
             CREATE TABLE attribution(cat TEXT,k TEXT,path TEXT,uses INT,classification TEXT,sameOwner INT,
                         identical INT,peerProviders INT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
             CREATE TABLE owners(cat TEXT,k TEXT,sid INT,ordinal INT,slot INT,src TEXT,sha256 TEXT,sameOwner INT,
                         identical INT,digestMismatch INT,PRIMARY KEY(cat,k,sid,ordinal,slot)) WITHOUT ROWID;
        """)
        master={cat:inputs(cat,refs,payloads,{(f['sid'],f['ordinal']) for f in integrity[cat]['exceptions']}) for cat in ROOTS}
        with db:
            for cat in ROOTS:
                peer=next(other for other in master if other!=cat)
                with closing(open_readonly(current(HOME,peer))) as stock,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as lipsync:
                    result['catalogs'][cat]=analyze(cat,refs,master,pilot,db,stock,payloads,lipsync)
        if check:
            with closing(open_readonly(DB)) as previous:
                for table in ('attribution','owners'):
                    query='SELECT * FROM '+table+' ORDER BY cat,k'+(',sid,ordinal,slot' if table=='owners' else '')
                    if any(b is None or a!=tuple(b) for a,b in zip_longest(db.execute(query),previous.execute(query))):
                        raise ValueError('Source association changed')
            if result!=json.loads((PLAN/'source-gaps.json').read_bytes()):
                raise ValueError('Attribution drift')
    if not check:
        tmp.replace(DB)
        (PLAN/'source-gaps.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
