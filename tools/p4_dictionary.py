"""Independent TweakDB name evidence. Never assign a provider from a dictionary entry."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import sqlite3
import struct
import sys
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.selection_equipment import BRIDGE, _ASSEMBLY, _read_known, decode_kark, string, twid, DEST
from tools.p4_records import check
from edgedb.storage import exclusive

DICT=DEST/'p4-dictionary.sqlite'

def glossary(payload):
    magic,version,*counts=struct.unpack_from('<5I',payload)
    check((magic,version)==(0xbb1db57,1),'Unsupported TweakDB name resource')
    pos=20
    for space,n in enumerate(counts):
        for i in range(n):
            at=pos
            name,pos=string(payload,pos,len(payload))
            check(name and len(name.encode())<=255,'Invalid TweakDB name')
            yield twid(name),space,name,at,i
    check(pos==len(payload),'Unexpected dictionary tail')

def main():
    lib=_read_known(BRIDGE/'WolvenKit.Common.dll',_ASSEMBLY)
    raw=decode_kark(lib[9337308:9337308+7322386],200_000_000)
    meta=dict(version='p4-names-1',library=_ASSEMBLY[1],raw=sha256(raw).hexdigest(),counts=json.dumps(struct.unpack_from('<3I',raw,8)))
    stage=DICT.with_suffix('.'+uuid4().hex+'.tmp')
    with exclusive(DEST,'p4-dictionary'):
        with closing(sqlite3.connect(stage)) as out:
            out.executescript("""pragma journal_mode=off; pragma synchronous=off; pragma cache_size=-240000;
            create table metadata(key text primary key,value text);
            create table label(k integer,space integer,name text,at integer,ord integer);""")
            out.executemany('insert into metadata values(?,?)',meta.items())
            out.executemany('insert into label values(?,?,?,?,?)',glossary(raw))
            out.execute('create index byid on label(space,k)')
            out.commit()
            print(meta,flush=True)
            print(out.execute('select space,count(*),count(distinct k) from label group by space').fetchall(),flush=True)
            check(out.execute('pragma quick_check').fetchone()[0]=='ok','Invalid dictionary')
        stage.replace(DICT)

if __name__=='__main__':main()
