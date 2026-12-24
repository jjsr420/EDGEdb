"""Pure read-only scene -> .anims population scan shared by P5/P6 builders.

The scan reads only scenes.sqlite and the published catalog SQLite connection.
It returns the raw scene -> .anims edge rows and the key sets every caller needs,
so population counts cannot drift between the census, closure, join and exit tools.
"""


def chunks(values, size=400):
    values = list(values)
    for i in range(0, len(values), size):
        yield values[i:i + size]


def scan_scene_anims(scenes_db, catalog_db):
    named_scene_keys = {
        row['k'] for row in scenes_db.execute(
            "SELECT DISTINCT k FROM scenes WHERE path IS NOT NULL AND path != ''")
    }
    all_scene_keys = {row['k'] for row in scenes_db.execute('SELECT DISTINCT k FROM scenes')}
    names = {row['k']: row['name'] for row in catalog_db.execute('SELECT k, name FROM names')}
    anims_keys = {k for k, name in names.items() if (name or '').lower().endswith('.anims')}
    provider_keys = {row[0] for row in catalog_db.execute('SELECT DISTINCT k FROM providers')}
    all_edges = []
    for chunk in chunks(all_scene_keys):
        marks = ','.join('?' * len(chunk))
        all_edges.extend(
            (row['src'], row['dst'], row['sid'], row['ordinal'], row['pos'], row['label'])
            for row in catalog_db.execute(
                f'SELECT src, dst, sid, ordinal, pos, label FROM edges WHERE src IN ({marks})',
                tuple(chunk))
            if row['dst'] in anims_keys
        )
    named_edges = [row for row in all_edges if row[0] in named_scene_keys]
    named_targets = {row[1] for row in named_edges}
    all_targets = {row[1] for row in all_edges}
    existing = named_targets & provider_keys
    missing = named_targets - provider_keys
    all_existing = all_targets & provider_keys
    all_missing = all_targets - provider_keys
    unnamed_only = sorted(all_targets - named_targets)
    if existing != all_existing or unnamed_only != sorted(all_missing - missing):
        raise ValueError('Unnamed-scene-only keys must all be absent in stock')
    return {
        'namedSceneKeys': named_scene_keys,
        'unnamedSceneKeys': all_scene_keys - named_scene_keys,
        'allSceneKeys': all_scene_keys,
        'names': names,
        'namedEdges': named_edges,
        'allEdges': all_edges,
        'namedTargets': named_targets,
        'allTargets': all_targets,
        'existing': existing,
        'missing': missing,
        'allExisting': all_existing,
        'allMissing': all_missing,
        'unnamedOnlyMissing': unnamed_only,
    }
