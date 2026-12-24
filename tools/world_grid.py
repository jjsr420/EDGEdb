"""Private, top-down grid of stored placement origins and smart nodes.

Aggregate separately by world, physical archive family and catalog. No game
process, runtime state, map tiles or save files are used.
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
import json
from math import floor, isfinite
from pathlib import Path
from struct import Struct
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader
from edgedb.sector_nodes import INDEX_ROW,_read_page,PAGE
from edgedb.smart import unpack,require

BASE=HOME/'structures'
CELL=128
XYZ=Struct('<fff')
COUNTS=('placements','cover','shooting','other')


def grid(catalog):
    result={}
    stats=Counter()
    missing=Counter()
    with Reader(current(HOME,catalog)) as reader,closing(open_readonly(BASE/'nodes.sqlite')) as sectors, \
            closing(open_readonly(BASE/'smart.sqlite')) as smart:
        snapshot=reader.info['snapshot']
        s=sectors.execute('SELECT summary FROM info WHERE catalog=? AND snapshot=?',(catalog,snapshot)).fetchone()
        t=smart.execute('SELECT summary FROM catalogs WHERE catalog=? AND snapshot=?',(catalog,snapshot)).fetchone()
        require(s and t,'Missing world generation')
        expected=json.loads(s[0]),json.loads(t[0])
        def choose(path,sid):
            if not path:
                world='unnamed'
            elif '\\03_night_city\\' in path:
                world='city'
            elif '\\04_main_menu\\' in path:
                world='menu'
            elif path.endswith('vehiclecovers.smartobjects'):
                world='vehicles'
            else:
                world='other'
            source=reader.sources[sid].split('/')[0]
            return result.setdefault(world+'/'+source,{})
        def add(cells,which,source,i,x,y,z):
            if x is None or y is None or not isfinite(x) or not isfinite(y):
                missing[COUNTS[which]]+=1
                return
            loc=(floor(x/CELL),floor(y/CELL))
            record=cells.get(loc)
            if record is None:
                record=[*loc,0,0,0,0,None,None,None,None]
                cells[loc]=record
            if not record[2+which]:
                record[6+which]=[*source,i,x,y,z if z is not None and isfinite(z) else None]
            record[2+which]+=1
        entries=sectors.execute('''SELECT s.k,s.sid,s.ordinal,b.records,b.id FROM sectors s
            JOIN details d ON s.result=d.result JOIN buffers b ON d.dataId=b.id
            WHERE s.catalog=? ORDER BY s.sid,s.ordinal''',(catalog,))
        for key,sid,ordinal,n,buf in entries:
            cells=choose(reader.name(key),sid)
            src=(key,sid,ordinal)
            count=0
            for page,content in sectors.execute('SELECT page,content FROM pages WHERE dataId=? ORDER BY page',(buf,)):
                require(count==page*PAGE,'Placement page sequence changed')
                m=min(n-count,PAGE)
                data=_read_page(content,m)
                for j in range(m):
                    x,y,z=XYZ.unpack_from(data,j*INDEX_ROW.size)
                    add(cells,0,src,count+j,x,y,z)
                count+=m
            require(n==count,'Placement count mismatch')
            stats['placements']+=count
        print(catalog,'placement grid',stats,flush=True)
        kinds={'gameCompiledCoverData':1,'gameCompiledShootingSpotData':2,'gameCompiledSmartObjectData':3}
        for key,sid,ordinal,blob in smart.execute("""SELECT o.k,o.sid,o.ordinal,m.data FROM owners o
            JOIN maps m ON m.sha=o.sha WHERE o.catalog=? ORDER BY o.sid,o.ordinal""",(catalog,)):
            cells=choose(reader.name(key),sid)
            src=(key,sid,ordinal)
            for item in unpack(blob)['smart']:
                which=kinds[item['type']]
                stats[COUNTS[which]]+=1
                add(cells,which,src,item['index'],*item['position'])
        for i,col in enumerate(COUNTS):
            count=sum(row[2+i] for rows in result.values() for row in rows.values())
            require(count+missing[col]==stats[col]==(expected[0]['records'] if i==0 else expected[1][col]),
                    'Unreconciled grid layer')
        return dict(catalog=catalog,snapshot=snapshot,generation=expected[1]['generation'],counts=stats,unplaced=missing,
                    worlds={k:list(v.values()) for k,v in result.items()})


def main():
    with ProcessPoolExecutor(max_workers=2) as pool:
        builds=list(pool.map(grid,('stock25','stock251')))
    artifact=ROOT/'artifacts'
    artifact.mkdir(exist_ok=True)
    file=artifact/'world-grid.json'
    stage=file.with_suffix('.tmp')
    stage.write_text(json.dumps(dict(cellSize=CELL,layers=COUNTS,builds=builds),separators=(',',':')),encoding='utf8')
    stage.replace(file)
    print(file,file.stat().st_size)


if __name__=='__main__':
    main()
