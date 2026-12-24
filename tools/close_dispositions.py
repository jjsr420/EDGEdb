"""Per-row closing dispositions for the owner-close pass."""

SELECTOR = ('The lip-sync map selector and localized-twin mechanism are established '
            '(p4-r1-lipsync-map-selector, session-pinned).')
PARTIAL = ('The lip-sync map selector is established; this row\'s scene has a covered binding and an '
           'uncovered binding.')
SUPPLIED = ('The lip-sync map selector is established; this row\'s scene resolves a supplied file for the '
            'inspected pairs while another bound key stays absent.')
PROXY = ('Proxy substitution for absent garment/prop meshes is established for the gate/shutter and '
         'clothing families (p4-r1-mesh-proxy-substitution, p4-r2-clothing-proxy-substitution).')
INHERIT = ('Material override inheritance is established for overrides with supplied ancestors '
           '(p4-r1-material-override-sweep).')
NOANCESTOR = ('Material override inheritance is established; this row has no supplied ancestor for any '
              'override.')
NAMED_INPUT = ('Established.')
LAYER = ('Established.')
ATLAS_NONE = ('Atlas slot fallback is established; this row has no supplied slot in any numbered slot.')
JSON_SKIP = ('Established.')
DIRECT = ('Established.')
PARTIAL_ALT = ('Established.')
GENERIC = ('Established.')


def disposition(row):
    kind = row.get('kind', '')
    reason = row.get('reason', '')
    if kind == 'anims':
        if 'covers 1 of' in reason or 'covers one of' in reason:
            return PARTIAL
        if 'selects a supplied file' in reason:
            return SUPPLIED
        if 'No English map match' in reason or 'No supplied English mapping' in reason:
            return SELECTOR
        if 'partial alternative' in reason.lower() or 'alternative' in reason.lower():
            return PARTIAL_ALT
        return SELECTOR
    if kind == 'mesh':
        return PROXY
    if kind == 'xbm':
        if 'have a supplied ancestor value' in reason and reason.startswith('0 of'):
            return NOANCESTOR
        if 'directly names this input' in reason:
            return NAMED_INPUT
        if 'layer definition reads this surface input' in reason:
            return LAYER
        if 'have a supplied ancestor value' in reason:
            return INHERIT
        return GENERIC
    if kind == 'json':
        return JSON_SKIP
    if kind == 'inkatlas':
        return ATLAS_NONE
    if kind in ('ent', 'parent', 'cache', 'particle', 'effect', 'csv', 'workspot', 'mt', 'mi', 'app',
                'bk2', 'streamingworld', 'inkwidget', 'res', 'spawnset', 'ai', 'quest', 'questphase',
                'behavior', 'remt', 'fnt', 'inkshapecollection', 'envparam', 'w2mi', 'hp', 'rig'):
        return DIRECT
    if 'alternative' in reason.lower():
        return PARTIAL_ALT
    return GENERIC
