"""Regenerate the private RED declaration index offline from pinned metadata."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from edgedb.storage import HOME, exclusive
from edgedb.types_index import BRIDGE, CORE, RED4, SCHEMA, SCOPE, describe_type, split_expression

DDL = """
PRAGMA foreign_keys=ON;
CREATE TABLE metadata(summary TEXT NOT NULL);
CREATE TABLE type_defs(
    name TEXT PRIMARY KEY, managedName TEXT NOT NULL, kind TEXT NOT NULL,
    parent TEXT REFERENCES type_defs(name) DEFERRABLE INITIALLY DEFERRED,
    flags INTEGER NOT NULL, underlyingType TEXT
) WITHOUT ROWID;
CREATE INDEX subclasses ON type_defs(parent);
CREATE TABLE properties(
    owner TEXT REFERENCES type_defs(name), position INTEGER, name TEXT NOT NULL,
    type TEXT NOT NULL, target TEXT NOT NULL REFERENCES type_defs(name) DEFERRABLE INITIALLY DEFERRED,
    ordinal INTEGER, before INTEGER, after INTEGER, ignored INTEGER NOT NULL,
    PRIMARY KEY(owner,position)
) WITHOUT ROWID;
CREATE INDEX typed_properties ON properties(target,ignored);
CREATE TABLE enum_values(
    owner TEXT REFERENCES type_defs(name), position INTEGER, name TEXT NOT NULL,
    value TEXT NOT NULL, PRIMARY KEY(owner,position)
) WITHOUT ROWID;
"""


def extract(bridge, stage, stream):
    """Keep all SDK caches and build products under the private project stage."""
    env = dict(os.environ, DOTNET_CLI_HOME=str(stage), DOTNET_NOLOGO='1',
               DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_ADD_GLOBAL_TOOLS_TO_PATH='false',
               DOTNET_GENERATE_ASPNET_CERTIFICATE='false',
               DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true',
               NUGET_PACKAGES=str(stage / 'packages'))
    build = stage / 'build'
    subprocess.run(['dotnet', 'build', HERE / 'TypeDeclarations.csproj', '--configfile',
                    HERE / 'NuGet.Config', '--disable-build-servers', '--artifacts-path',
                    build, '-c', 'Release', '-p:UseSharedCompilation=false'],
                   check=True, env=env, stdout=sys.stderr)
    exe = build / 'bin' / 'TypeDeclarations' / 'release' / 'TypeDeclarations.dll'
    subprocess.run(['dotnet', exe, bridge, CORE, RED4], check=True, env=env, stdout=stream)


def write_db(db, stream):
    records = map(json.loads, stream)
    header = next(records)
    db.executescript(DDL)
    totals = Counter()
    parents = {}
    for item in records:
        owner = item['name']
        parents[owner] = item['parent']
        db.execute('INSERT INTO type_defs VALUES (:name,:managedName,:kind,:parent,:flags,:underlyingType)', item)
        totals['types'] += 1
        totals[item['kind'] + ('es' if item['kind'] == 'class' else 's')] += 1
        totals['flags'] += int(item['flags'])
        for index, p in enumerate(item['properties']):
            target, _ = split_expression(p['type'])
            db.execute('INSERT INTO properties VALUES (?,?,?,?,?,?,?,?,?)',
                       (owner, index, p['name'], p['type'], target, p['ordinal'],
                        p['before'], p['after'], p['ignored']))
            totals['ignoredProperties' if p['ignored'] else 'properties'] += 1
        for index, entry in enumerate(item['values']):
            db.execute('INSERT INTO enum_values VALUES (?,?,?,?)',
                       (owner, index, entry['name'], entry['value']))
            totals['values'] += 1
    for name in parents:
        ancestor = name
        seen = set()
        while ancestor is not None:
            if ancestor in seen or ancestor not in parents:
                raise ValueError(f'Invalid ancestry for {name}')
            seen.add(ancestor)
            ancestor = parents[ancestor]

    source = f"{header['assembly']} {header['version']} / REDbridge {BRIDGE}"
    summary = dict(header, **totals, schema=SCHEMA, scope=SCOPE, source=source,
                   bridge=BRIDGE, sha256=RED4, coreSha256=CORE)
    db.execute('INSERT INTO metadata VALUES (?)', (json.dumps(summary, sort_keys=True),))
    db.commit()  # Foreign keys verify all property targets and parents.
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('Type database integrity check failed')
    return summary


def verify(summary, home):
    expected = dict(classes=16350, structs=19, wrappers=13, enums=1604, flags=31,
                    properties=45517, ignoredProperties=4908, values=13963)
    if any(summary.get(k) != n for k, n in expected.items()):
        raise ValueError(f'Declaration counts changed for pinned assembly: {summary}')
    entity = describe_type('entEntityTemplate', home)
    mask = describe_type('ERenderMeshStreamsMask', home)
    if (entity['inheritance'][:1] != ['resStreamedResource'] or
            not any(p['name'] == 'compiledData' and p['type'] == 'DataBuffer' for p in entity['properties']) or
            not mask['flags'] or {'name': 'TangentFrame', 'value': '4'} not in mask['values']):
        raise ValueError('Declaration read-back failed')


def build(bridge, home=HOME):
    folder = home / 'types'
    with exclusive(folder, 'types'), tempfile.TemporaryDirectory(dir=folder) as work:
        temp_home = Path(work)
        stage = temp_home / 'types' / 'types.sqlite'
        stage.parent.mkdir()
        with tempfile.TemporaryFile(dir=folder) as stream:
            extract(bridge, folder, stream)
            stream.seek(0)
            with closing(sqlite3.connect(stage)) as db:
                summary = write_db(db, stream)
        verify(summary, temp_home)
        stage.replace(folder / 'types.sqlite')
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bridge', type=Path, help='Directory containing the two pinned WolvenKit DLLs')
    args = parser.parse_args()
    bridge = args.bridge
    if bridge is None:
        if not os.environ.get('APPDATA'):
            parser.error('Supply --bridge when APPDATA is unavailable')
        bridge = Path(os.environ['APPDATA']) / 'EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk/bridge' / BRIDGE
    print(json.dumps(build(bridge), indent=2))
