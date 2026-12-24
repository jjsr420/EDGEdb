"""Shared wording for the stock widget atlas trace."""


def _items(n):
    return f"{n} {'item' if n == 1 else 'items'}"


def _libraries(n):
    return f"{n} {'widget library' if n == 1 else 'widget libraries'}"


def _ref(n):
    return 'reference' if n == 1 else 'references'


def _authored_only_items(row):
    return len({(w['owner'], w['item']) for w in row.get('authoredOnly', [])}) or 1


def classification_reason(row):
    """Return the classification reason for one missing atlas ID."""
    a, c, i, l = row['authoredRefs'], row['compiledRefs'], row['itemCount'], row['ownerCount']
    if row['cls'] == 'authored-only':
        text = (f"Stock widget library items directly reference this atlas in textureAtlas fields: "
                f"{a} authored {_ref(a)} across {_items(i)} in {_libraries(l)}. "
                f"The referencing {'item has' if i == 1 else 'items have'} no compiled packageData buffer.")
    else:
        text = (f"Stock widget library items directly reference this atlas in textureAtlas fields: "
                f"{a} authored and {c} compiled {_ref(c)} with equal per-item counts "
                f"for every item with a compiled buffer, across {_items(i)} in {_libraries(l)}.")
        if row['authoredOnlyRefs']:
            n, ni = row['authoredOnlyRefs'], _authored_only_items(row)
            text += (f" {n} authored {_ref(n)} "
                     f"{'occurs' if n == 1 else 'occur'} in {_items(ni)} without a compiled packageData buffer.")
    return text + ' The referencing widget item and active screen must load for a request.'


def reference_summary(row):
    """Return the evidence behavior summary and focus for one missing atlas ID."""
    a, c, i, l = row['authoredRefs'], row['compiledRefs'], row['itemCount'], row['ownerCount']
    if row['cls'] == 'authored-only':
        text = (f"Stock widget library items directly reference this atlas in textureAtlas fields: "
                f"{a} authored {_ref(a)} across {_items(i)} in {_libraries(l)}, "
                f"with no compiled packageData buffer in the referencing {'item' if i == 1 else 'items'}.")
    else:
        text = (f"Stock widget library items directly reference this atlas in textureAtlas fields: "
                f"{a} authored and {c} compiled {_ref(c)} across {_items(i)} in "
                f"{_libraries(l)}, with equal per-item counts for every item with a compiled buffer.")
        if row['authoredOnlyRefs']:
            n, ni = row['authoredOnlyRefs'], _authored_only_items(row)
            text += (f" {n} authored {_ref(n)} "
                     f"{'occurs' if n == 1 else 'occur'} in {_items(ni)} without a compiled packageData buffer.")
    return text + ' The active screen, runtime activation and visible outcome remain unverified.'
