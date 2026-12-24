"""Shared population and wording for the unexplained stock 2.51 TweakDB cache ref trace."""


def summarize_cache_row(cp_row):
    """Extract normalized edition, ownership, table prefix and flat details for one cache ID."""
    eds = cp_row.get('editions') or {}
    ed_summary = {}
    prefixes = set()
    has_owner = False
    has_archive_consumer = False
    total_fields = 0
    for ed in sorted(eds):
        info = eds[ed]
        fields = info.get('fields') or []
        total_fields += len(fields)
        owners = int(info.get('owners', 0))
        consumers = int(info.get('consumerArchiveUses', 0))
        sel_roots = int(info.get('selectionRoots', 0))
        if owners > 0:
            has_owner = True
        if consumers > 0:
            has_archive_consumer = True
        labels = []
        for f in fields:
            lbl = f.get('label') or ''
            if '.' in lbl:
                prefixes.add(lbl.split('.', 1)[0])
            if lbl and lbl not in labels:
                labels.append(lbl)
        ed_summary[ed] = {
            'state': info.get('state'),
            'owners': owners,
            'selectionRoots': sel_roots,
            'consumerArchiveUses': consumers,
            'fieldCount': len(fields),
            'labels': labels[:6],
        }
    if has_owner and has_archive_consumer:
        cls = 'owned-with-archive-consumer'
    elif has_owner:
        cls = 'owned-record-field'
    else:
        cls = 'unowned-flat'
    return {
        'cls': cls,
        'hasOwner': has_owner,
        'hasArchiveConsumer': has_archive_consumer,
        'prefixes': sorted(prefixes),
        'editions': ed_summary,
        'totalFields': total_fields,
        'editionNames': sorted(eds),
    }


def classification_reason(row):
    """Human-readable classification sentence matching the trace-cache-refs evidence."""
    eds = ', '.join(row['editionNames'])
    prefixes = ', '.join(row['prefixes']) or 'unclassified'
    sample_labels = []
    for ed in row['editionNames']:
        for lbl in row['editions'][ed]['labels']:
            if lbl not in sample_labels:
                sample_labels.append(lbl)
    lbl_text = ', '.join(sample_labels[:2])
    if len(sample_labels) > 2:
        lbl_text += f" (+{len(sample_labels) - 2} more)"
    if row['cls'] == 'owned-with-archive-consumer':
        return (f"Owned TweakDB record field{'s' if row['totalFields'] != 1 else ''} ({prefixes}; {lbl_text}) "
                f"in {eds} request this missing resource, with matching archive consumer uses. "
                "The upstream runtime selector and missing-load behavior remain unverified.")
    if row['cls'] == 'owned-record-field':
        return (f"Owned TweakDB record field{'s' if row['totalFields'] != 1 else ''} ({prefixes}; {lbl_text}) "
                f"in {eds} directly store this missing resource ID. "
                "No upstream selector or archive consumer proves live activation.")
    return (f"Unowned TweakDB flat{'s' if row['totalFields'] != 1 else ''} ({prefixes}; {lbl_text}) "
            f"in {eds} store this missing resource ID without an owning record row. "
            "No live record selection follows from the flat label alone.")
