"""Resolve RED declarations separately from observed game fields.

The optional private index is built by tools/types/build.py. Read requests
never start a compiler, load an assembly or create a database.
"""
from contextlib import closing
import json
import re
import sqlite3

from .storage import HOME, open_readonly

BRIDGE = '0.24.0'
RED4 = '63f26d57f0530de9c54382dbeca56ef540b289a12661a9b4e6cd621d1868a22f'
CORE = 'b76752aa4a297b98382a35bb701a94d2bd57d3291f7cb5fb51cd42abb0fa47cc'
SCHEMA = 1
SCOPE = ('Editor declarations from managed metadata. Field presence, storage '
         'order and live runtime behavior require separate evidence.')
BUILD = 'python tools/types/build.py'
_PREFIX = re.compile(r'(array|handle|whandle|rRef|raRef|curveData|multiChannelCurve):'
                     r'|static:([0-9]{1,10}),|\[([0-9]{1,10})\]')


def split_expression(name):
    """Return leaf name and outermost-first wrappers, preserving each dimension."""
    wrappers = []
    offset = 0
    while match := _PREFIX.match(name, offset):
        word, static, fixed = match.groups()
        if word:
            wrappers.append({'name': word})
        else:
            wrappers.append({'name': 'static' if static else 'fixed', 'count': int(static or fixed)})
        offset = match.end()
    return name[offset:], wrappers


def _read_summary(db):
    row = db.execute('SELECT summary FROM metadata').fetchone()
    meta = json.loads(row[0]) if row else None
    if not isinstance(meta, dict) or any(meta.get(k) != value for k, value in (
            ('schema', SCHEMA), ('bridge', BRIDGE), ('sha256', RED4), ('coreSha256', CORE))):
        raise ValueError('Unsupported declaration index')
    return dict(meta, available=True)


def _unavailable():
    return dict(available=False, scope=SCOPE, source=None,
                reason='Type index unavailable or incompatible', rebuild=BUILD)


def type_summary(home=HOME):
    """Return provenance and counts, or an explicit unavailable status."""
    try:
        with closing(open_readonly(home / 'types' / 'types.sqlite')) as db:
            return _read_summary(db)
    except (OSError, ValueError, sqlite3.Error):
        return _unavailable()


def describe_type(name, home=HOME):
    """Look up an exact RED name or expression such as array:handle:entEntity.

    The kind, inheritance, properties and enum values describe the leaf type.
    Nearest parent comes first. Each property has its own declaring owner, so
    repeated names on different classes stay distinct. Values are decimal text.
    """
    if not isinstance(name, str):
        raise TypeError('Expected a RED type name')
    leaf, wrappers = split_expression(name)
    result = dict(name=name, baseType=leaf, wrappers=wrappers, known=False, kind=None,
                  inheritance=[], properties=[], flags=False, values=[], scope=SCOPE)
    try:
        with closing(open_readonly(home / 'types' / 'types.sqlite')) as db:
            meta = _read_summary(db)
            result.update(available=True, source=meta['source'], sha256=RED4)
            row = db.execute('SELECT * FROM type_defs WHERE name=?', (leaf,)).fetchone()
            if not row:
                return dict(result, reason='No matching RED declaration in the pinned editor metadata')

            parents = []
            owner = row['parent']
            while owner:
                if owner == leaf or owner in parents:
                    raise ValueError('Inheritance cycle')
                parents.append(owner)
                ancestor = db.execute('SELECT parent FROM type_defs WHERE name=?', (owner,)).fetchone()
                if ancestor is None:
                    raise ValueError('Missing parent declaration')
                owner = ancestor[0]

            properties = []
            for owner in [*reversed(parents), leaf]:
                properties.extend(dict(p) for p in db.execute(
                    '''SELECT owner,name,type,target,ordinal,before,after FROM properties
                       WHERE owner=? AND ignored=0 ORDER BY position''', (owner,)))
            values = [dict(v) for v in db.execute(
                'SELECT name,value FROM enum_values WHERE owner=? ORDER BY position', (leaf,))]
            return dict(result, known=True, kind=row['kind'], managedName=row['managedName'],
                        inheritance=parents, properties=properties, flags=bool(row['flags']),
                        underlyingType=row['underlyingType'], values=values)
    except (OSError, ValueError, KeyError, IndexError, sqlite3.Error):
        return dict(result, **_unavailable())
