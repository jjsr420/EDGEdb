"""Build one registered game installation into SQLite and optionally PostgreSQL."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb import names, publication, stock
from edgedb.paths import bridge_paths
from edgedb.query import read_info
from edgedb.storage import Build, HOME, current, open_readonly

CATALOGS = {"3.0.5813403": "stock25", "3.0.5832351": "stock251"}


def log(message):
    print(message, file=sys.stderr, flush=True)


def existing(home, catalog, inputs, origins):
    """Only reuse the exact inventory or deep generation for these inputs."""
    if not (home / (catalog + ".json")).exists():
        return None
    path = current(home, catalog)
    with closing(open_readonly(path)) as db:
        info = read_info(db)
        if "deep" in info:
            identity = [publication.EDITION, publication.DECODER, info["inventorySnapshot"], inputs]
        else:
            identity = dict(inputs, dictionaries=origins)
        signature = db.execute("SELECT v FROM meta WHERE k='signature'").fetchone()
        if (info["id"] != catalog or info["kind"] != "stock" or info["build"] != inputs["build"]
                or info.get("dictionaries") != origins or path.name != f"{catalog}-{info['snapshot']}.sqlite"
                or not signature or signature[0] != Build(home, catalog, identity).signature):
            raise ValueError(f"Active {catalog} has different inputs. Use a separate checkout or "
                             "--rebuild to advance the pointer and keep the old snapshot.")
        return info


def verify_output(home, catalog, info):
    path = current(home, catalog)
    with closing(open_readonly(path)) as db:
        if read_info(db) != info or path.name != f"{catalog}-{info['snapshot']}.sqlite":
            raise ValueError("The active snapshot changed before verification.")
        counts = {"providers": info["rows"], "inspections": info["rows"],
                  "sources": info["sources"], "edges": info["edges"]}
        if info["deep"]["checked"] != info["rows"] or info["rows"] <= 0:
            raise ValueError("Incomplete inspection coverage.")
        for table, expected in counts.items():
            if db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != expected:
                raise ValueError(f"Unexpected row count in {table}.")
        return dict(catalog=catalog, snapshot=info["snapshot"], database=str(path), **counts)


def run(args, home=HOME):
    inputs = stock.manifest(args.game_root)
    build = inputs["build"]
    catalog = CATALOGS.get(build)
    if not catalog or (args.catalog and catalog != args.catalog):
        raise ValueError(f"Game build {build} maps to {catalog}, incompatible with the requested catalog.")
    directory, _ = bridge_paths(args.bridge)
    os.environ["EDGEDB_REDBRIDGE"] = str(directory)
    dictionary = directory / "WolvenKit.Common.dll"
    names._read_known(dictionary, names._ASSEMBLY)
    names._kraken()
    origins = stock.dictionary_identity([dictionary])
    profile = stock.approved(build)
    log(f"{catalog} / {profile['release']} / {build}. Checking {len(profile['files'])} stock files.")
    if args.check:
        stock.verify_game(args.game_root, inputs, origins)
        return dict(catalog=catalog, verifiedFiles=len(profile["files"]), build=build,
                    dictionary=origins[0][0], decoder="kraken.dll")

    info = None if args.rebuild else existing(home, catalog, inputs, origins)
    if info is None:
        stock.scan(home, catalog, args.game_root, [dictionary],
                   progress=lambda n, label, resumed: log(f"Inventory {n}: {label}"))
    elif "deep" in info:
        stock.verify_game(args.game_root, inputs, origins)
        log("Reusing the matching published database.")
    if not info or "deep" not in info:
        def tick(sid, done, total):
            if done == total:
                log(f"Inspected archive {sid}: {total:,} records")
        info = publication.deepen(home, catalog, args.game_root, tick=tick, progress=log)
    result = verify_output(home, catalog, info)
    if args.postgres:
        log("Importing the verified catalog into PostgreSQL.")
        subprocess.run(["node", "pg/etl.mjs", "--core-only", "--catalog", catalog], cwd=ROOT,
                       env=dict(os.environ, EDGEDB_DATA_ROOT=str(home.parent)), check=True,
                       stdout=sys.stderr)
        result["postgres"] = "core-only"
    return result


def main():
    if '--all' in sys.argv[1:]:
        from tools.full_database import main as complete
        return complete(sys.argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        'For the complete PostgreSQL publication, use --all --archive EDGEdb-full-inputs.zip '
        'or --all --source DIR. See --all --help for options.'))
    parser.add_argument("--game-root", type=Path, required=True, help="Folder containing bin, archive and r6")
    parser.add_argument("--bridge", help="REDbridge 0.24.0 directory or executable (default EDGEDB_REDBRIDGE)")
    parser.add_argument("--catalog", choices=CATALOGS.values(), help="Require a specific catalog (default auto)")
    parser.add_argument("--check", action="store_true", help="Verify game and DLLs only, without writing")
    parser.add_argument("--rebuild", action="store_true", help="Rescan even with an existing active snapshot")
    parser.add_argument("--postgres", action="store_true", help="Replace this catalog's core rows using EDGEDB_PG*")
    args = parser.parse_args()
    if args.check and (args.rebuild or args.postgres):
        parser.error("--check cannot be combined with --rebuild or --postgres")
    try:
        print(json.dumps(run(args), indent=2))
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Rebuild failed: {exc}\n")


if __name__ == "__main__":
    main()
