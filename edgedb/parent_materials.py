"""Shared population and wording for the unexplained stock 2.51 missing parent material trace."""


def summarize_parent_row(state_counts, uses_rows):
    """Classify one missing material parent from trace-materials parentStates and uses."""
    assigned = int(state_counts.get('assigned', 0))
    unselected = int(state_counts.get('unselected', 0))
    standalone = int(state_counts.get('standalone', 0))
    particle = int(state_counts.get('particle', 0))
    unresolved = int(state_counts.get('unresolved', 0))
    total = sum(int(v) for v in state_counts.values())
    hosts = sorted({u.get('name') for u in uses_rows if u.get('name')})
    every_look = sum(1 for u in uses_rows if u.get('allLooks'))
    embedded = sum(1 for u in uses_rows if u.get('embedded') is not None)
    if assigned > 0:
        cls = 'assigned-mesh-slot'
    elif particle > 0:
        cls = 'particle-only'
    elif standalone > 0:
        cls = 'standalone-only'
    elif unselected > 0:
        cls = 'unselected-only'
    else:
        cls = 'unresolved'
    return {
        'cls': cls,
        'states': dict(sorted(state_counts.items())),
        'assigned': assigned,
        'unselected': unselected,
        'standalone': standalone,
        'particle': particle,
        'unresolved': unresolved,
        'totalUses': total,
        'hostCount': len(hosts),
        'sampleHosts': hosts[:5],
        'everyLookUses': every_look,
        'embeddedUses': embedded,
    }


def classification_reason(row):
    """Human-readable classification sentence matching the trace-parent-materials evidence."""
    if row['cls'] == 'assigned-mesh-slot':
        parts = [f"{row['assigned']} assigned mesh material use{'s' if row['assigned'] != 1 else ''}"]
        if row['everyLookUses']:
            parts.append(f"{row['everyLookUses']} in every look")
        if row['embeddedUses']:
            parts.append(f"{row['embeddedUses']} embedded")
        if row['unselected']:
            parts.append(f"{row['unselected']} unselected")
        detail = '; '.join(parts)
        return (f"Child materials directly inherit this missing parent across {detail} "
                f"({row['hostCount']} host file{'s' if row['hostCount'] != 1 else ''}). "
                "The parent remains absent; live visibility and shading fallback are unverified.")
    if row['cls'] == 'unselected-only':
        return (f"Child materials reference this missing parent in {row['unselected']} unselected appearance "
                f"slot{'s' if row['unselected'] != 1 else ''} with no assigned slot in the stock scan. "
                "Whether any runtime selector reaches it remains unverified.")
    return (f"Child materials reference this missing parent ({row['totalUses']} stored use"
            f"{'s' if row['totalUses'] != 1 else ''}) without an assigned mesh appearance slot. "
            "Runtime reachability remains unverified.")
