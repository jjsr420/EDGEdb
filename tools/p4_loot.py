"""Reconcile missing compiled loot and Caliburn slot fields against both TweakDB editions."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, current, open_readonly, exclusive
from tools.selection_equipment import DB, ROOTS, twid

REPORT = ROOT/'planning/p4-loot.json'
VEHICLE_TEMPLATE = '8275158621395845750'
# Apply stock Query.*Query names and the folded outfit template convention.
# Keep a spelling separate from evidence of an actual definition.
CANDIDATES = (
    'Query.GadgetQuery','Query.GrenadeQuery','Query.InhalerQuery','Query.InjectorQuery',
    'Items.sq021_lab_costume_folded','Items.sq021_wraiths_vest_folded',
    'Items.sq023_prisonwear_folded','Items.sq023_switchblade_folded'
)


def require(value,label):
    if not value:
        raise ValueError(label)


def proposed(k, field, candidates=CANDIDATES):
    prefix = {'itemTDBID':'Items.', 'queryTDBID':'Query.'}.get(field)
    hits = {s for s in candidates if prefix and s.startswith(prefix) and twid(s)==k}
    return next(iter(hits)) if len(hits)==1 else None


def record(db,s,k,properties):
    row = db.execute('SELECT name,kind,at,fields FROM definition WHERE s=? AND k=?',(s,k)).fetchone()
    if not row:
        return None
    name, kind, at, rows = row
    fields = {}
    for field, flat, pos, g, i in json.loads(rows):
        if field in properties:
            v, where, size = db.execute('SELECT v,at,size FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
            fields[field] = dict(value=json.loads(v),flat=str(flat),at=pos,valueAt=where,size=size)
    return dict(id=str(k),name=name,kind=kind,at=at,fields=fields)


def vehicle_audit(db,s,cat):
    templates = []
    weapons = {}
    routes = Counter()
    checked = 0
    for k, in db.execute("SELECT k FROM definition WHERE s=? AND kind='Vehicle' ORDER BY k",(s,)):
        checked+=1
        vehicle = record(db,s,k,{'entityTemplatePath','weapons'})
        f = vehicle['fields']
        if f.get('entityTemplatePath',{}).get('value')!=VEHICLE_TEMPLATE:
            continue
        templates.append(vehicle)
        for wid in f['weapons']['value']:
            if wid not in weapons:
                w = record(db,s,int(wid),{'slot','item'})
                require(w and w['kind']=='VehicleWeapon','Missing vehicle weapon record')
                weapons[wid] = w
            routes[weapons[wid]['fields']['slot']['value']]+=1
    slots = []
    for row in db.execute("""SELECT c.k,c.sid,c.ordinal,c.pid,c.obj,c.chunk,c.at,c.field,c.param,h.entitySlotName,h.hits
                        FROM compiled c JOIN slotCheck h ON h.s=? AND h.k=c.k AND h.pid=c.pid
                        AND h.obj=c.obj AND h.at=c.at AND h.sid=c.sid AND h.ordinal=c.ordinal
                        WHERE c.cat=? AND c.role='slot' AND c.provider=? ORDER BY c.at""",(s,cat,'depot:'+VEHICLE_TEMPLATE)):
        key,sid,ordinal,pid,obj,chunk,at,field,param,name,hits = row
        slots.append(dict(id=str(key),sid=sid,ordinal=ordinal,pid=pid,obj=obj,chunk=chunk,
                          at=at,field=field,param=param,physicalName=name,localHits=json.loads(hits),
                          declaredUses=routes[str(key)]))
    require(templates and weapons and slots,'Missing Caliburn evidence')
    require(sum(v['declaredUses'] for v in slots)==sum(routes.values()),'Weapon slot is absent from the parameter list')
    require(all(v['localHits'] for v in slots if v['declaredUses']),'An active weapon requires an absent slot')
    return dict(vehicleRecordsScanned=checked,template=VEHICLE_TEMPLATE,vehicles=templates,
                weapons=list(weapons.values()),slots=slots)


def audit(db,cat,pins):
    require(current(HOME,cat).stem==cat+'-'+pins[cat],'Stale stock catalog')
    caches = {}
    raw = {}
    registry = {}
    script = (ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    for s,edition,file,digest in db.execute('SELECT s,edition,file,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
        raw[edition] = (ROOTS[cat]/'r6/cache'/file).read_bytes()
        require(sha256(raw[edition]).hexdigest()==digest,'Stale gameplay cache')
        caches[edition] = dict(file=file,sha=digest,caliburn=vehicle_audit(db,s,cat))
        registry[edition] = s
    require(set(caches)=={'base','ep1'},'Expected both editions')
    groups = defaultdict(list)
    with closing(open_readonly(current(HOME,cat))) as archive:
        for row in db.execute("SELECT * FROM compiled WHERE cat=? AND role='loot' ORDER BY k,sid,ordinal,at",(cat,)):
            source = {f:row[f] for f in ('sid','ordinal','chunk','pid','obj','provider','at','field')}
            source['paths'] = [p for p, in archive.execute('SELECT name FROM names WHERE k=? ORDER BY name',(row['provider'],))]
            groups[row['k']].append(source)
        sibling = {}
        for name in CANDIDATES:
            if name.startswith('Items.'):
                suffix = '\\'+name.split('.',1)[1]+'.ent'
                urls = [dict(provider=k,path=path) for k,path in archive.execute(
                    'SELECT k,name FROM names WHERE substr(name,?)=? ORDER BY name',(-len(suffix),suffix))]
                sibling[name] = urls
    missing = []
    expanded = []
    unused = {}
    for edition,c in caches.items():
        unused[edition] = {v['id'] for v in c['caliburn']['slots'] if not v['localHits'] and not v['declaredUses']}
    require(unused['base']==unused['ep1'],'Different Caliburn gaps by edition')
    for k,locations in sorted(groups.items()):
        defs = {e:record(db,s,k,set()) for e,s in registry.items()}
        if all(defs.values()):
            continue
        if defs['ep1']:
            expanded.append(dict(id=str(k),definition=defs['ep1'],locations=locations))
            continue
        field = locations[0]['field']
        require(all(p['field']==field for p in locations),'Mixed unresolved roles')
        label = proposed(k,field)
        status = {}
        for e,s in registry.items():
            query = db.execute('SELECT at FROM query WHERE s=? AND k=?',(s,k)).fetchone()
            status[e] = dict(record=defs[e],queryAt=query[0] if query else None,
                             rawIdHits=raw[e].count(struct.pack('<Q',k)))
        missing.append(dict(id=str(k),length=k>>32,field=field,locations=locations,editions=status,
                            spelling=label,siblingTemplates=sibling.get(label,[]),
                            scriptIdHits=script.count(struct.pack('<Q',k))))
    tally = dict(lootUses=sum(map(len,groups.values())),ep1OnlyUses=sum(len(v['locations']) for v in expanded),
                 ep1OnlyIds=len(expanded),missingIds=len(missing),missingUses=sum(len(v['locations']) for v in missing),
                 labelledIds=sum(bool(v['spelling']) for v in missing),
                 labelledUses=sum(len(v['locations']) for v in missing if v['spelling']),
                 unlabelledIds=sum(not v['spelling'] for v in missing),
                 unlabelledUses=sum(len(v['locations']) for v in missing if not v['spelling']),
                 queryLabels=sum(v['field']=='queryTDBID' and bool(v['spelling']) for v in missing),
                 itemLabels=sum(v['field']=='itemTDBID' and bool(v['spelling']) for v in missing),
                 unusedCaliburnSlots=len(unused['ep1']),
                 baseCaliburnRecords=len(caches['base']['caliburn']['vehicles']),
                 ep1CaliburnRecords=len(caches['ep1']['caliburn']['vehicles']))
    require(all(not d['record'] and d['queryAt'] is None for v in missing for d in v['editions'].values()),
            'Review mixed references across editions')
    summary = (f"{tally['unusedCaliburnSlots']} absent Caliburn slots are unused by stock weapon declarations. "
               f"{tally['labelledIds']} of {tally['missingIds']} missing loot IDs have candidate spellings. "
               f"All {tally['missingUses']} occurrences still lack definitions.")
    findings = [
        dict(title='Caliburn uses the two available A slots',
             detail=f"{tally['baseCaliburnRecords']} base and {tally['ep1CaliburnRecords']} EP1 Vehicle records point to this exact template. "
                    "Their weapon arrays select only left A and right A. The seven other animation parameters have no local slots. "
                    "No stock weapon declaration examined here uses them."),
        dict(title='Missing loot query names',
             detail='Matching the stored IDs and lengths gives '+', '.join(v['spelling'] for v in missing if v['spelling'] and v['field']=='queryTDBID')+
                    '. No matching result lists exist in either edition.'),
        dict(title='Missing quest items',
             detail=f"{tally['itemLabels']} item IDs match candidate spellings. "
                    f"{tally['unlabelledIds']} IDs still have no supported spelling. Exact ID matches alone cannot restore a missing item."),
        dict(title='Expansion-only definitions',
             detail=f"{tally['ep1OnlyUses']} more uses of {tally['ep1OnlyIds']} IDs resolve in the expansion cache alone. These remain separate from the unresolved set.")
    ]
    return dict(snapshot=pins[cat],counts=tally,summary=summary,findings=findings,editions=caches,
                missing=missing,expansionOnly=expanded,scriptSha=sha256(script).hexdigest())


def main(check=False):
    with closing(open_readonly(DB)) as db:
        pins = dict(db.execute('SELECT * FROM metadata'))
        data = dict(version='p4-loot-1',generation=pins['generation'],catalogs={cat:audit(db,cat,pins) for cat in ROOTS})
    for cat,c in data['catalogs'].items():
        print(cat,c['counts'])
    if check:
        require(json.loads(REPORT.read_text('utf8'))==data,'Stale loot report')
    else:
        stage = REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    with exclusive(HOME/'structures','p4-loot'):
        main('--check' in sys.argv)
