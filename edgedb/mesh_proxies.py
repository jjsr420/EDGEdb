"""Shared population and wording for the unexplained stock 2.51 mesh trace."""


def classify_mesh_role(cr_row, cp_row):
    """Classify a single unexplained mesh ID from classify-resources / classify-physical."""
    if cr_row is not None:
        roles = cr_row.get('roles') or {}
        if 'appearanceAppearanceDefinition.proxyMesh' in roles:
            proxy = cr_row.get('proxy') or {}
            fields = int(proxy.get('fields', roles.get('appearanceAppearanceDefinition.proxyMesh', 0)))
            other_mesh = int(proxy.get('otherMesh', 0))
            if 'appearanceAppearanceDefinition.resolvedDependencies[]' in roles:
                return 'proxy-and-resolved', fields, other_mesh
            return ('proxy-with-peer' if other_mesh > 0 else 'proxy-no-peer'), fields, other_mesh
        return 'resolved-dependency', int(cr_row.get('bindings', 0)), 0
    if cp_row is not None and cp_row.get('group') == 'world' and cp_row.get('kind') == 'mesh':
        align = cp_row.get('alignment') or {}
        placed = int(align.get('placed', cp_row.get('uses', 0)))
        hidden = int(align.get('hidden', 0))
        return 'cooked-visibility-off' if placed > 0 and hidden >= placed else 'cooked-mesh', placed, hidden
    return 'other', 0, 0


def classification_reason(row):
    """Human-readable classification sentence matching the trace-mesh-proxies evidence."""
    cls = row['cls']
    slots = row.get('slotCount', 0)
    bindings = row.get('bindings', 0)
    if cls == 'proxy-with-peer':
        f, o = row['proxyFields'], row['otherMesh']
        return (f"Stock appearances directly request this missing proxy mesh in appearanceAppearanceDefinition.proxyMesh "
                f"({f} proxy field{'s' if f != 1 else ''}; {o} share an appearance with a supplied mesh dependency). "
                "The peer mesh is not established as a replacement for the proxy, and proxy skip behavior is unverified.")
    if cls == 'proxy-no-peer':
        f = row['proxyFields']
        return (f"Stock appearances directly request this missing proxy mesh in appearanceAppearanceDefinition.proxyMesh "
                f"({f} proxy field{'s' if f != 1 else ''}; none shares an appearance with a supplied mesh dependency). "
                "No fallback mesh or skip rule is established.")
    if cls == 'proxy-and-resolved':
        f, o = row['proxyFields'], row['otherMesh']
        return (f"Stock assets directly reference this missing mesh in both appearanceAppearanceDefinition.proxyMesh "
                f"({f} field{'s' if f != 1 else ''}; {o} with a supplied peer mesh) and resolvedDependencies[] "
                f"({bindings} total bindings). No replacement or skip rule is established.")
    if cls == 'resolved-dependency':
        roles = ', '.join(sorted(row.get('roles', {})))
        return (f"Stock entities or appearances directly list this missing mesh in {roles} "
                f"({bindings} binding{'s' if bindings != 1 else ''} across {slots} import slot{'s' if slots != 1 else ''}). "
                "Active selection and runtime handling remain unverified.")
    if cls == 'cooked-visibility-off':
        placed, hidden = row['placed'], row['hidden']
        return (f"Cooked world sectors place this missing mesh in {placed} slot{'s' if placed != 1 else ''}; "
                f"explicit visibility is off on {hidden} placement{'s' if hidden != 1 else ''}. "
                "No archive import requests it, and whether hidden placements suppress loading is unverified.")
    return row.get('priorReason', 'Missing mesh with stored structural evidence.')
