"""Index cooked sector resource IDs in reverse using the two offline publications."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from edgedb.names import depot_id
from edgedb.query import read_info
from edgedb.sector_tails import (LAYOUTS, REFERENCE_ROLES, USE, USE_PAGE, USES_VERSION,
                                   VERSION, read_tails, tail_users)
from edgedb.stock import check_space, stamp
from edgedb.storage import HOME, ROOT, current, exclusive, open_readonly

DDL = """
CREATE TABLE catalogs(catalog TEXT PRIMARY KEY, snapshot TEXT, version TEXT, sourceVersion TEXT,
                      generation TEXT, summary TEXT);
CREATE TABLE owners(catalog TEXT,id INTEGER,sid INTEGER,ordinal INTEGER,k TEXT,sha TEXT,
                    PRIMARY KEY(catalog,id),UNIQUE(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE targets(id INTEGER PRIMARY KEY,catalog TEXT,k TEXT,total INTEGER,name TEXT,providers INTEGER,
                     UNIQUE(catalog,k));
CREATE TABLE postings(target INTEGER,page INTEGER,payload BLOB,PRIMARY KEY(target,page)) WITHOUT ROWID;
"""
ROLES = {role:(code,owner,field,LAYOUTS[role][1].index(field),delta,LAYOUTS[role][0].size)
         for code,(role,owner,field,delta) in enumerate(REFERENCE_ROLES)}


def _catalog_names(stock, keys):
    providers, names = {}, defaultdict(set)
    for first in range(0,len(keys),500):
        batch = keys[first:first+500]
        marks = ','.join('?' for _ in batch)
        providers.update(stock.execute('SELECT k,count(*) FROM providers WHERE k IN ('+marks+') GROUP BY k',batch))
        for key,name in stock.execute('SELECT k,name FROM names WHERE k IN ('+marks+')',batch):
            if key in providers and 'depot:'+depot_id(name)==key:
                names[key].add(name)
    return providers,{k:next(iter(v)) for k,v in names.items() if len(v)==1}


def _stats(counts, providers, names):
    result = Counter(occurrences=sum(counts.values()), distinct=len(counts),present=0,named=0,
                     multipleProviders=0,absent=0,distinctAbsent=0)
    for key, n in counts.items():
        copies = providers.get(key,0)
        result['present' if copies else 'absent'] += n
        result['distinctAbsent'] += int(not copies)
        if copies>1:
            result['multipleProviders'] += n
        if key in names:
            result['named'] += n
    return dict(result)


def collect(tails, output, stock, catalog, summary):
    """Copy only location metadata, ordered by SID, ordinal and absolute entry index."""
    by_key = defaultdict(bytearray)
    by_field = defaultdict(Counter)
    by_role = Counter()
    owners = tails.execute('''SELECT sid,ordinal,k,sha,block FROM owners JOIN blocks ON block=id
                              WHERE catalog=? ORDER BY sid,ordinal''',(catalog,))
    query = ('SELECT start,stop,chunk,owner,at,width,role,proof,element,payload FROM pages '
             'WHERE block=? AND role IN ('+','.join('?' for _ in ROLES)+') ORDER BY start')
    checked = 0
    for checked,(sid,ordinal,k,sha,block) in enumerate(owners,1):
        output.execute('INSERT INTO owners VALUES (?,?,?,?,?,?)',(catalog,checked,sid,ordinal,k,sha))
        for start,stop,chunk,owner,at,width,role,proof,element,payload in tails.execute(query,(block,*ROLES)):
            code, expected, field, idx, delta, size = ROLES[role]
            rows = json.loads(zlib.decompress(payload) if payload[:1]==b'x' else payload)
            if owner!=expected or width!=size or stop-start!=len(rows) or proof!='source':
                raise ValueError('Invalid cooked reference location')
            counts = by_field[field]
            by_role[role] += len(rows)
            for n,row in enumerate(rows):
                value = row[idx]
                if type(value) is not int or not 0 <= value < 2**64:
                    raise ValueError('Invalid unsigned depot ID')
                key = 'depot:'+str(value)
                counts[key] += 1
                by_key[key].extend(USE.pack(checked,chunk,start+n,at+width*n+delta,element+n,code))
        if checked%12000==0:
            print(catalog,checked,'physical sectors',sum(by_role.values()),'uses',flush=True)
    if checked!=summary['checked']:
        raise ValueError('Incomplete sector owner inventory')
    keys = sorted(by_key)
    providers,names = _catalog_names(stock,keys)
    totals = {}
    step = USE_PAGE*USE.size
    for key in keys:
        bucket = by_key.pop(key)
        count = len(bucket)//USE.size
        totals[key] = count
        target = output.execute('INSERT INTO targets(catalog,k,total,name,providers) VALUES (?,?,?,?,?)',
                                (catalog,key,count,names.get(key),providers.get(key,0))).lastrowid
        output.executemany('INSERT INTO postings VALUES (?,?,?)',
                           ((target,i//step,zlib.compress(bucket[i:i+step],1)) for i in range(0,len(bucket),step)))
    if not sum(totals.values())==sum(by_role.values())==sum(sum(c.values()) for c in by_field.values()):
        raise ValueError('Reference counts disagree')
    result = dict(_stats(totals,providers,names),catalog=catalog,checked=checked,snapshot=summary['snapshot'],
                  byField={field:_stats(c,providers,names) for field,c in by_field.items()},byRole=by_role)
    if any(k!='depot:0' for k in totals):
        largest = max((k for k in totals if k!='depot:0'),key=totals.get)
        result['example'] = dict(key=largest,count=totals[largest])
    output.execute('INSERT INTO catalogs VALUES (?,?,?,?,?,?)',
                   (catalog,summary['snapshot'],USES_VERSION,VERSION,summary['generation'],json.dumps(result)))
    output.commit()
    return result


def slot_coverage(db, report):
    """Keep zero-valued fields for location accounting, outside real link totals."""
    coverage = {}
    for catalog, summary in report['catalogs'].items():
        empty = Counter()
        for row in db.execute("""SELECT p.payload FROM postings p JOIN targets t ON p.target=t.id
                                 WHERE t.catalog=? AND t.k='depot:0'""",(catalog,)):
            for *_, role in USE.iter_unpack(zlib.decompress(row[0])):
                empty[REFERENCE_ROLES[role][2]] += 1
        n = sum(empty.values())
        counted = db.execute("""SELECT coalesce(sum(total),0),count(*),coalesce(sum(providers=0),0)
                                FROM targets WHERE catalog=? AND k!='depot:0'""",(catalog,)).fetchone()
        if counted[0]+n!=summary['occurrences'] or n>summary['absent']:
            raise ValueError('Empty resource path count disagrees with slots')
        coverage[catalog] = dict(slots=summary['occurrences'],empty=n,emptyByField=dict(empty),
                                 nonzero=counted[0],distinctNonzero=counted[1],
                                 absentNonzero=summary['absent']-n,distinctAbsentNonzero=counted[2])
    report['slotCoverage'] = coverage
    report['interpretation'] = ('Catalog and field totals include all stored slots. WolvenKit ResourcePath.Empty '
                                'is zero. Only nonzero slots count as references in reverse lookup.')


def validate(temp, home, catalog, summary):
    """Test real pages across the first storage boundary and the last occurrence."""
    key = summary['example']['key']
    for offset in (0,USE_PAGE-1,summary['example']['count']-1):
        if offset >= summary['example']['count']:
            continue
        page = tail_users(temp,catalog,summary['snapshot'],key,offset=offset,limit=2)
        if not page or page['total']!=summary['example']['count'] or not page['matches']:
            raise ValueError('Reverse lookup read-back failed')
        for match in page['matches']:
            forward = read_tails(home,catalog,summary['snapshot'],match['sid'],match['ordinal'],
                                 offset=match['index'],limit=1)
            record = forward['rows'][0]
            if (forward['key']!=match['k'] or forward['sha256']!=match['sha256'] or
                    record['target']!=key or record['targetOffset']!=match['offset'] or
                    record['chunk']!=match['chunk'] or record['role']!=match['role']):
                raise ValueError('Forward and reverse cooked references disagree')


def build(home=HOME):
    folder = home/'structures'
    source = folder/'tails.sqlite'
    before = stamp(source)
    prior = json.loads((ROOT/'planning/sector-tails.json').read_text('utf8'))
    if prior['version']!=VERSION or prior['databaseBytes']!=before[0]:
        raise ValueError('Rebuild streaming-sector appendices first')
    report = dict(version=USES_VERSION,sourceVersion=VERSION,generation=prior['generation'],catalogs={},
                  scope='Direct cooked mesh, decal material and acoustic IDs by physical sector. '
                        'Multiple providers are retained. Excludes appearance, destruction and foliage hashes.')
    with exclusive(folder,'tail-uses'), tempfile.TemporaryDirectory(dir=folder) as directory:
        temp = Path(directory)
        stage = temp/'structures'/'tail-uses.sqlite'
        stage.parent.mkdir()
        check_space(folder)
        with closing(open_readonly(source)) as db, closing(sqlite3.connect(stage)) as output:
            output.executescript(DDL)
            for catalog in ('stock25','stock251'):
                summary = prior['catalogs'][catalog]
                row = db.execute('SELECT summary FROM catalogs WHERE catalog=? AND snapshot=? AND version=?',
                                 (catalog,summary['snapshot'],VERSION)).fetchone()
                if not row or json.loads(row[0])!=summary or summary['generation']!=prior['generation']:
                    raise ValueError('Sector evidence and receipt differ')
                with closing(open_readonly(current(home,catalog))) as stock:
                    info = read_info(stock)
                    if info['snapshot']!=summary['snapshot'] or info['id']!=catalog:
                        raise ValueError('Stale stock catalog')
                    item = collect(db,output,stock,catalog,summary)
                    report['catalogs'][catalog] = item
                    print(catalog,item['occurrences'],'uses',item['distinct'],'IDs',flush=True)
            if output.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                raise ValueError('Invalid reverse index')
            slot_coverage(output,report)
        for catalog, summary in report['catalogs'].items():
            validate(temp,home,catalog,summary)
            if current(home,catalog).stem != catalog+'-'+summary['snapshot']:
                raise ValueError('Catalog changed while indexing')
        if stamp(source)!=before:
            raise ValueError('Sector publication changed during inspection')
        report['databaseBytes'] = stage.stat().st_size
        result = temp/'receipt.json'
        result.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf8')
        stage.replace(folder/'tail-uses.sqlite')
        result.replace(ROOT/'planning/sector-targets.json')


if __name__ == '__main__':
    build()
