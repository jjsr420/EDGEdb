"""Shared population and wording for the stock widget dependency trace."""


def select_keys(missing, traces):
    """Return non-atlas missing IDs whose .inkwidget root indexes a widget dependency."""
    rows = missing.items() if isinstance(missing, dict) else ((x['key'], x) for x in missing)
    selected = {}
    for key, item in rows:
        if item['kind'] == 'inkatlas':
            continue
        trace = traces['byID'][key]
        trace_slots = {tuple(slot[:6]): slot for slot in trace['slots']}
        if len(trace_slots) != len(trace['slots']) or len(item['slots']) != len(trace['slots']):
            raise ValueError('Import slot coverage differs for ' + key)
        hit = False
        for raw in item['slots']:
            slot = tuple(raw)
            if slot not in trace_slots:
                raise ValueError('Fresh import slot differs for ' + key)
            owner_path = traces['owners'].get(slot[0], '')
            if not owner_path.lower().endswith('.inkwidget'):
                continue
            for binding in trace_slots[slot][6]:
                if (binding[1] == 'inkWidgetLibraryResource' and
                        (binding[2].startswith('externalDependenciesForInternalItems[') or
                         binding[2] == 'animationLibraryResRef')):
                    hit = True
        if hit:
            selected[key] = item
    return selected


def _items(n):
    return f"{n} {'item' if n == 1 else 'items'}"


def _libraries(n):
    return f"{n} {'widget library' if n == 1 else 'widget libraries'}"


def _ref(n):
    return 'reference' if n == 1 else 'references'


def _join(values):
    values = sorted(values)
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return values[0] + ' and ' + values[1]
    return ', '.join(values[:-1]) + ', and ' + values[-1]


def _item_field_names(row):
    return {f"{item['widgetType']}.{item['field']}" for item in row['itemFields']}


def _root_field_names(row):
    return {f"{item['objectType']}.{item['field']}" for item in row['rootTypedFields']}


def _body(row):
    if row['cls'] == 'root-only':
        fields = _join(_root_field_names(row))
        n = row['rootTypedRefs']
        return (f"The stock widget library root directly references this resource in {fields} fields: "
                f"{n} authored root {_ref(n)} across {_libraries(row['libraryCount'])}. "
                "No library item contains a reference.")
    fields = _join(_item_field_names(row))
    a, c, i, l = row['authoredRefs'], row['compiledRefs'], row['itemCount'], row['libraryCount']
    text = (f"Stock widget library items directly reference this resource in {fields} fields: "
            f"{a} authored and {c} compiled {_ref(c)} with equal per-item counts across "
            f"{_items(i)} in {_libraries(l)}.")
    if row['rootTypedRefs']:
        n = row['rootTypedRefs']
        names = _join(_root_field_names(row))
        prefix = ('The animation root adds' if all(item['objectType'] == 'inkanimPlayVideoEvent'
                                                   for item in row['rootTypedFields'])
                  else 'The root package adds')
        text += f" {prefix} {n} authored {_ref(n)} in {names}."
    return text


def classification_reason(row):
    """Return the classification reason for one missing widget dependency."""
    tail = ('The referencing widget library and active screen must load for a request.'
            if row['cls'] == 'root-only' else
            'The referencing widget item and active screen must load for a request.')
    return _body(row) + ' ' + tail


def reference_summary(row):
    """Return the evidence behavior summary and focus for one missing widget dependency."""
    return _body(row) + ' The active screen, runtime activation and visible outcome remain unverified.'
