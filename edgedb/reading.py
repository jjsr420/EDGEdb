"""Human-facing interpretation of the same scoped facts used by the JSON clients."""
from .plain import describe_thing
from .vocabulary import describe


_AUDIO = {
    'opus.audio': ('Opus sound ID', 'An Opus index associates this number with a range of bytes in an audio package.'),
    'wwise.bank': ('Wwise sound bank ID', 'This number identifies a sound bank in a Wwise audio table.'),
    'wwise.media': ('Wwise clip ID', 'A Wwise bank uses this number to identify an audio entry stored inside it.'),
}


def describe_resource(key, name):
    namespace, _, value = key.partition(':')
    if namespace not in _AUDIO:
        return describe(key, name)
    kind, role = _AUDIO[namespace]
    return dict(title=f'{kind} {value}', kind=kind, role=role, basis='audio identifier')


def label(info):
    if info['kind'] == 'fixture':
        return 'Scenario lab'
    version = {'3.0.5813403':'2.5','3.0.5832351':'2.51'}.get(info['build'])
    return 'Cyberpunk 2077 ' + version if version else info['title']


def amount(n, word, many=None):
    return f'{n:,} {word if n == 1 else many or word+"s"}'


def reference_chain(reader, data):
    """Use one verified example path, otherwise follow unique incoming steps."""
    chain = []
    key = data['key']
    incoming = data['usedBy']
    more = data['cursors']['usedBy']
    seen = {key}
    step = key
    anchors = [r['key'] for r in reader.info['examples'][:8]] if reader.info.get('deep') else []
    for _ in range(3):
        parents = {edge['source'] for edge in incoming}
        if more or len(parents) != 1:
            edge = None
            if incoming:
                for candidate in anchors:
                    if candidate in seen:
                        continue
                    match = reader.db.execute(
                        "SELECT rowid,* FROM edges WHERE src=? AND dst=? AND verb='imports' LIMIT 1",
                        (candidate,step)).fetchone()
                    if match:
                        edge = reader._edge(match)
                        break
            if not edge:
                break
        else:
            edge = incoming[0]
        parent = edge['source']
        if parent in seen:
            break
        seen.add(parent)
        chain.insert(0,dict(key=parent, title=edge['sourceTitle'], via=edge['evidence'],
                            location=edge['location'], condition=edge['condition']))
        if len(chain) == 3:
            break
        page = reader.neighbors(parent,'usedBy',limit=10)
        step = parent
        incoming, more = page['matches'], page['truncated']
    if chain:
        chain.append(dict(key=key, title=describe_resource(key,data['name'])['title']))
    return chain


def scenario_note(data):
    scenario = data['scenario']
    key = data['key']
    if data['issueDetails']:
        return 'One record could not be read. Its other connections are unknown.'
    if key in ('event:smg','effect:dodge','effect:missing'):
        return {
            'smg':'The SMG set is active in this example. The animation requests the dodge effect, which lists the missing trail twice.',
            'civilian':'The civilian set is active. It excludes the SMG request in this example. The two trail references still exist in the data.'
        }.get(scenario,'The example needs the active animation set. Choose Civilian or SMG to see how the answer changes.')
    if key in ('vehicle:coupe','material:sport','material:base','texture:stripe'):
        return {
            'sport':'Sport trim and the paint pack are enabled. The coupe selects sport paint, which references a stripe texture.',
            'base':'The base trim selects factory paint. The sport paint route is excluded in this example.',
            'sport-incomplete':'The coupe has sport trim. We still need to know whether the paint pack is enabled.'
        }.get(scenario,'Choose a vehicle trim to test which paint the coupe selects. Sport paint also requires the paint pack.')
    return 'This small example demonstrates how EDGEdb keeps similarly named things and duplicate entries separate.'


def _check_text(row):
    """Report the evidence from this archive row, including unsuccessful reads."""
    state = row['status']
    if state == 'other':
        return row.get('reason') or 'This file uses another format. No CR2W reference list was read.'
    if state == 'failed':
        return 'The stored copy could not be read. Its internal references remain unknown.'
    if state != 'decoded':
        return 'The file’s internal reference list has not been checked.'
    if not row['imports']:
        return 'The header was read and its reference list is empty. Other links may exist in fields or scripts.'
    result = 'The file’s own reference list contains ' + amount(row['imports'], 'entry', 'entries') + '.'
    if row.get('embedded'):
        result += ' It also identifies ' + amount(row['embedded'], 'object') + ' stored inside the file.'
    return result


def file_checks(data):
    """Match physical copies by archive and ordinal. Older catalogs store one header."""
    rows = data.get('headerRows') or []
    if not rows and data.get('header'):
        rows = [dict(data['header'], status='decoded', kind='CR2W')]
    indexed = {(r['source'],r['ordinal']): r for r in rows}
    for copy in data['providers']:
        key = copy['source'], copy['ordinal']
        indexed.setdefault(key,dict(source=key[0],ordinal=key[1],status='unchecked'))
    checks = [dict(row, explanation=_check_text(row)) for row in indexed.values()]
    if not checks:
        return '', []
    if len(checks) == 1:
        return checks[0]['explanation'], checks
    decoded = [c for c in checks if c['status']=='decoded']
    parts = [f"EDGEdb read the reference lists of {len(decoded):,} of {len(checks):,} copies shown."]
    if decoded:
        empty = sum(r['imports'] == 0 for r in decoded)
        total = sum(r['imports'] for r in decoded)
        parts.append(f"The total across those lists is {amount(total,'entry','entries')}.")
        if empty:
            parts.append(f"{amount(empty,'list')} {'is' if empty == 1 else 'are'} empty.")
    for status, reason in [('other','in another format'), ('failed','unreadable during this check'),
                           ('unchecked','unchecked')]:
        count = sum(c['status']==status for c in checks)
        if count:
            parts.append(f"{amount(count,'copy','copies')} {'is' if count == 1 else 'are'} {reason}.")
    return ' '.join(parts), checks


def read_resource(reader, data):
    role = describe_resource(data['key'],data['name'])
    incoming, outgoing = data['usedBy'], data['uses']
    copies = data['providers']
    stock = reader.info['kind']=='stock'
    chain = reference_chain(reader, data)
    state = data['resolution']
    title = label(reader.info)
    if state == 'selected':
        if len(copies) > 1:
            winner = next(c['source'] for c in copies if c['selected'])
            summary = f'This example gives {winner} priority. Changing the load order can select another copy.'
        else:
            summary = f'We found one copy in {title}.'
    elif state == 'absent-in-scope':
        summary = ('The scanned archives contain no file at this exact path.' if stock and data['name']
                   else 'No matching copy was found in this catalog.')
        if incoming and not data['cursors']['usedBy'] and len(incoming)==1:
            summary = f"The reference comes from “{incoming[0]['sourceTitle']}”. " + summary
    elif state == 'embedded':
        summary = 'This item lives inside another file. It does not need its own archive entry.'
    elif state == 'audio-id':
        summary = 'This number belongs to an audio table. Look at the files that list it to see where it was recorded.'
    else:
        summary = (f'This result lists {amount(len(copies),"entry","entries")} for the same thing. '
                   'The available rules do not establish which copy takes priority.')
    counts = []
    for items, field in [(incoming,'usedBy'),(outgoing,'uses')]:
        totals = data.get('totals',{}).get(field)
        targets = totals['distinct'] if totals else len({e['source' if field=='usedBy' else 'target'] for e in items})
        minimum = 'at least ' if data['cursors'][field] and not totals else ''
        if items:
            what = 'thing' if stock else 'record'
            if field == 'usedBy':
                count = f'{minimum}{amount(targets,what)} {"mentions" if targets==1 else "mention"} it'
                if totals and totals['entries']>targets:
                    count += f" across {totals['entries']:,} entries"
                counts.append(count)
            else:
                counts.append(f'it mentions {minimum}{amount(targets,what)}')
    if state == 'absent-in-scope' and len(incoming)==1 and not outgoing and not data['truncated']:
        connections = 'Additional references may exist inside files or scripts.' if stock else 'This search covers the example only.'
    elif counts:
        connections = 'In the data checked so far, ' + ' and '.join(counts) + '.'
    else:
        connections = 'No references are recorded in the data checked so far. Other files or scripts could still use it.'
    scan, checks = file_checks(data) if stock else ('', [])
    if stock:
        if state == 'audio-id':
            when = 'An audio table alone cannot tell us which event triggers a sound, when it plays or what it sounds like.'
        elif state == 'absent-in-scope':
            when = ('A reference alone cannot tell us whether the game requests this file while playing, '
                    'uses a substitute or skips it. Keep the reference under review.')
        else:
            when = ('This scan shows file references. It cannot establish the gameplay conditions that activate them '
                    'or what the game displays.')
    else:
        when = scenario_note(data)
    if data.get('classification'):
        if role.get('basis')=='unknown':
            role=dict(role,kind='Classified reference',
                      role='The stock evidence identifies this reference by its exact depot ID.')
        when='These checks describe possible selection and lookup paths. Live activation and visible effects remain unverified.'
        if not incoming and not outgoing and data['key'].startswith('depot:'):
            connections='This ID is tracked through compiled data or supplemental checks outside the direct archive edge list.'
    totals = data.get('totals') or {}
    mentioned_by = (totals.get('usedBy') or {}).get('distinct', len(incoming))
    mentions = (totals.get('uses') or {}).get('distinct', len(outgoing))
    plain_sentences = describe_thing(role.get('kind'), role.get('role'),
                                     mentions, mentioned_by, len(copies))
    return dict(role, catalog=title, summary=summary, connections=connections, when=when,
                scan=scan, checks=checks, chain=chain, stock=stock, plain=plain_sentences)


def path_report(data):
    """Explain this route page, the scope of a negative result and how to resume."""
    labels = {'true':'Rule satisfied','false':'Rule excluded','unknown':'Activation unknown'}
    reverse = data['direction']=='usedBy'
    arrow = ' ← ' if reverse else ' → '
    lines = ['# EDGEdb · Reference paths', '', data['start']+arrow+data['end'],
             'Snapshot · '+data['snapshot'],data['coverage']]
    if data['scenario']:
        lines.append('Scenario · '+data['scenario']+' · Load order · '+data['profile'])
    lines += ['', f"{amount(data['totalPaths'],'path')} found · {amount(data['totalExamined'],'link check')}"
              f" including repeated prefixes · {amount(data['totalCycles'],'cycle')} skipped"]
    for i, result in enumerate(data['paths'], data['totalPaths']-len(data['paths'])+1):
        edges = result['edges']
        titles = [edges[0]['targetTitle' if reverse else 'sourceTitle']]
        titles.extend(e['sourceTitle' if reverse else 'targetTitle'] for e in edges)
        lines += ['',f"## Path {i} · {labels[result['condition']]}", arrow.join(titles)]
        for arc in edges:
            lines.append(f"- {arc['source']} → {arc['target']} · {arc['evidence']} · {arc['location']}")
    if data['cycleWitness']:
        lines.extend(['','One cycle encountered during the search'])
        lines.extend(f"- {arc['sourceTitle']} → {arc['targetTitle']} · {arc['location']}"
                     for arc in data['cycleWitness'])
    lines.append('')
    if data['truncated']:
        why = {'budget':'Link budget reached.', 'results':'Path limit reached.',
               'depth':'Step limit reached.', 'time':'Time limit reached.', 'cancelled':'Cancelled.'}
        lines.append('Search incomplete. '+why[data['limits'][0]])
        p = data['pending']
        if p['branches']:
            lines.append(f"{amount(p['branches'],'branch','branches')} at step {p['depth']} could extend farther.")
        if data['nextCursor']:
            if 'depth' in data['limits']:
                lines.append(f"Increase --depth to at least {data['depth']+1}.")
            lines.extend(['Run the same search with this option to continue.', '--continuation '+data['nextCursor']])
        else:
            lines.append('The maximum supported depth is 64 steps.')
    elif not data['totalPaths']:
        lines.append('No path found in the recorded references for this search. Other fields may add links.')
    else:
        lines.append('Finished searching the recorded references.')
    return '\n'.join(lines)+'\n'


def markdown(data):
    """An inspect result can be saved or printed without a running service."""
    story = data['reading']
    lines = ['# '+story['title'], '', story['catalog']+' · '+story['kind'], '',
             story['role'], '', story['summary'], '', story['connections']]
    if data.get('classification'):
        item=data['classification']
        lines.extend(['','## Reference classification','', ' · '.join(item['labels']), '', item['reason']])
        if item['path']:lines.append('Path evidence · '+item['pathBasis']+' · '+item['path'])
        lines.append('Evidence · '+', '.join(item['studies']))
    if story.get('scan'):
        lines.extend(['', '## What did the file check find?', '', story['scan']])
    lines.extend(['', '## When is it used?', '', story['when']])
    if story['chain']:
        lines.extend(['','## One path through the files','',
                      ' → '.join(item['title'] for item in story['chain']), ''])
    for key, heading, end in [('usedBy','What mentions this thing?','sourceTitle'),('uses','What does it mention?','targetTitle')]:
        lines.extend(['','## '+heading,''])
        for edge in data[key]:
            lines.append(f"- {edge[end]} · {edge['evidence']}")
        if not data[key]:
            lines.append('No links recorded within the checked scope.')
        if data['cursors'][key]:
            lines.append('This list is partial. More references are available in the explorer.')
    lines.extend(['','## How to verify this result','', data['coverage'],'',
                  '- File or record · '+(data['name'] or 'Name unknown'),
                  '- Resource ID · '+data['key'],'- Catalog snapshot · '+data['snapshot']])
    if data['scenario']:
        lines.extend(['- Scenario · '+data['scenario'],'- Load order · '+data['profile']])
    for p in story.get('checks') or data['providers']:
        lines.append(f"- {p['source']} · row {p['ordinal']}")
        if p.get('status'):
            lines.append(f"  - {p['explanation']}")
            if p['status'] == 'decoded':
                lines.append(f"  - CR2W {p.get('version')} · flags {p.get('flags')} · "
                             f"{amount(p['imports'],'import')} · {amount(p['embedded'],'embedded object')}")
            elif p.get('kind'):
                lines.append('  - Format · '+p['kind'])
            if p.get('reason') and p['reason'] != p['explanation']:
                lines.append('  - '+p['reason'])
    for item in story['chain'][:-1]:
        lines.append('- '+item['title']+' · '+item['location'])
    linked = {item['location'] for item in story['chain'][:-1]}
    for edge in data['usedBy'] + data['uses']:
        if edge['location'] not in linked:
            lines.append(f"- {edge['sourceTitle']} → {edge['targetTitle']} · {edge['location']}")
    for issue in data['issueDetails']:
        lines.append('- '+issue['reason'])
    return '\n'.join(lines)+'\n'
