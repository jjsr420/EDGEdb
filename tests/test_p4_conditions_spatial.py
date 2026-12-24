import json
import unittest
from contextlib import closing
from edgedb.storage import open_readonly
from edgedb.p4_conditions import DB,evaluate,search,TRUE,FALSE,UNKNOWN,_visit,_source
from edgedb.p4_conditions_spatial import SPATIAL, Checks, vector, supported,values,role,attach
from tools.p4_spatial import REPORT


class SpatialInputs(unittest.TestCase):
    def test_coordinates_are_strict(self):
        self.assertTrue(vector([1,-2.5,3]))
        for bad in ([1,2],[True,4,5],[1,2,float('nan')],[1,2,1e18],{'x':0}):
            self.assertFalse(vector(bad))

    def test_missing_observation_and_decisive_exclusion(self):
        a=Checks()
        a.eq('wallHit',None,False)
        self.assertEqual(a.finish({})[0],UNKNOWN)
        a.eq('pathFound',False,True)
        self.assertEqual(a.finish({})[0],FALSE)

    def test_random_duration_is_held_back(self):
        self.assertFalse(supported('TemporalPrereq',dict(duration=7,randRange=1)))


@unittest.skipUnless(DB.exists() and SPATIAL.exists() and REPORT.exists(),'Local stock condition evidence required')
class SpatialStock(unittest.TestCase):
    def check(self,name,scenario):
        return evaluate('stock251','ep1','Condition.'+name,scenario)['result']

    def test_whole_game_audit(self):
        data=json.loads(REPORT.read_text('utf8'))
        for cat,info in data['catalogs'].items():
            self.assertLess(info['world']['nearDistance'],10)
            self.assertGreater(info['world']['farDistance'],10)
            for edition,r in info['editions'].items():
                c=r['counts']
                self.assertEqual(c['newlyModelled']+c['remainingBoundary'],c['previousBoundary'])
                self.assertEqual(c['remainingBoundary'],sum(map(len,r['remainingIds'].values())))
                self.assertEqual(c['remainingBoundary'],search(cat,edition,'boundary',decisions=False)['total'])
                self.assertEqual(c['controls'],len(r['examples'])*3)
                for ex in r['examples']:
                    for v in (ex,ex['alternative'],ex['absent']):
                        replay=evaluate(cat,edition,ex['id'],v['scenario'])
                        self.assertEqual((replay['result'],replay['reason']),(v['result'],v['reason']))
                        self.assertEqual(replay['source']['sha'],r['sha'])

    def test_whole_spatial_scope(self):
        with closing(open_readonly(SPATIAL)) as db:
            for s, in db.execute('SELECT s FROM source'):
                for h in ('AISpatialCond','AIOptimalDistanceCond','AICalculatePathCond','AIValidCoversCond','AICoverCond','AITargetCond'):
                    with closing(open_readonly(DB)) as old:
                        before=old.execute("SELECT count(*) FROM node WHERE s=? AND handler=? AND mode='boundary'",(s,h)).fetchone()[0]
                    self.assertEqual(db.execute('SELECT count(*) FROM mapping WHERE s=? AND newMode=?',(s,h)).fetchone()[0],before)

    def test_full_distance_and_equality(self):
        def distance(xyz):
            return self.check('TargetBelow10m',dict(positions=dict(Owner=[0,0,0],CombatTarget=xyz)))
        self.assertEqual(distance([6,8,0]),TRUE)
        self.assertEqual(distance([6,8,1]),FALSE)
        self.assertEqual(distance([6,8]),UNKNOWN)

    def test_every_spatial_and_path_record(self):
        # Supply a vector inside every stored interval. These are synthetic witnesses,
        # separate from the real world-coordinate example in the published report.
        for cat in ('stock25','stock251'):
            for edition in ('base','ep1'):
                with closing(open_readonly(DB)) as db:
                    s,src=_source(db,cat,edition)
                    self.assertTrue(attach(db,s,src))
                    for k,n,h,fields in db.execute("""SELECT k,name,handler,fields FROM node WHERE s=?
                        AND handler IN ('AISpatialCond','AIOptimalDistanceCond','AICalculatePathCond','AIIsOnNavmeshCond')""",(s,)):
                        f=values(json.loads(fields))
                        expected=FALSE if f['invert'] else TRUE
                        if h in ('AICalculatePathCond','AIIsOnNavmeshCond'):
                            obs=dict(pathFound=True,wallHit=False,dynamicClear=True,center=True,behind=True,right=True,left=True)
                            sc={'navigation':{n or str(k):obs}}
                            self.assertEqual(_visit(db,s,k,sc,(),[512],True)['result'],expected,(k,h))
                            obs.update(center=False,pathFound=False)
                            self.assertEqual(_visit(db,s,k,sc,(),[512],True)['result'],TRUE if f['invert'] else FALSE)
                            continue
                        if h=='AISpatialCond':
                            lo,hi=f['distance']
                            gap=(max(0,lo)+hi)/2 if hi>0 else max(1,lo+1)
                            low,high=f['coneAngle']
                            angle=(max(0,low)+high)/4 if high>0 else max(0,low/2)
                            z=max(0,f['zDiff'][0]+.125)
                            sc={'distanceMultiplier':1,'signedAngle':angle*(-1 if f['angleDirection']<0 else 1)}
                        else:
                            ring=(f['checkRings'] or ['AIRingType.Far'])[0]
                            gap=db.execute('SELECT distance FROM spatial.ring WHERE s=? AND name=?',(s,ring)).fetchone()[0]
                            z=0
                            sc={'activeRing':ring}
                        positions={role(f,'source'):[0,0,0],role(f,'target'):[gap,0,z]}
                        if f.get('targetOpt','0')!='0':
                            positions[role(f,'targetOpt')]=None
                        if f['predictionTime']>0:
                            sc['prediction']={'seconds':f['predictionTime'],'positions':positions}
                        else:
                            sc['positions']=positions
                        r=_visit(db,s,k,sc,(),[512],True)
                        self.assertEqual(r['result'],expected,(n,r['reason']))

    def test_cone_and_optional_cover(self):
        sc=dict(positions=dict(Owner=[0,0,0],CombatTarget=[1,0,0]),uprightForward={'Owner':[1,0,0]})
        self.assertEqual(self.check('TargetBelow90deg',sc),TRUE)
        self.assertEqual(self.check('TargetToOptSelectedCoverBelow160deg',sc),UNKNOWN)
        sc['positions']['SelectedCover']=None
        self.assertEqual(self.check('TargetToOptSelectedCoverBelow160deg',sc),TRUE)
        sc['positions']['SelectedCover']=[0,1,0]
        sc['upright']=True
        self.assertEqual(self.check('TargetToOptSelectedCoverBelow160deg',sc),FALSE)

    def test_path_and_navmesh_require_specific_observations(self):
        name='CalculatePathStraightFullCheckToItem'
        self.assertEqual(self.check(name,{'positions':{'Owner':[0,0,0],'TargetItem':[0,1,0]}}),UNKNOWN)
        self.assertEqual(self.check(name,{'navigation':{'Condition.'+name:dict(pathFound=True,wallHit=False)}}),UNKNOWN)
        self.assertEqual(self.check(name,{'navigation':{'Condition.'+name:dict(pathFound=False)}}),FALSE)
        self.assertEqual(self.check('IsPlayerOnNavmesh',{'navigation':{'Condition.IsPlayerOnNavmesh':dict(center=True)}}),UNKNOWN)

    def test_cover_availability_and_owner(self):
        obs={'covers':{'CurrentCover':{'kind':'Low'}}}
        self.assertEqual(self.check('InLowCover',obs),UNKNOWN)
        obs['covers']['CurrentCover']['available']=True
        self.assertEqual(self.check('InLowCover',obs),TRUE)
        self.assertEqual(self.check('TargetInCover',obs),UNKNOWN)
        self.assertEqual(self.check('TargetInCover',{'actors':{'CombatTarget':obs}}),TRUE)
        self.assertEqual(self.check('ValidCoversWithLOSFar',{'selectedCovers':[]}),FALSE)
        self.assertEqual(self.check('ValidCoversWithLOSFar',{'selectedCovers':[{'id':2}]}),UNKNOWN)

    def test_detection_percent_and_multiplier(self):
        def detect(pct):
            return self.check('StimTargetMinDetectionValue1',{'actors':{'StimTarget':dict(present=True,detectionPercent=pct)}})
        self.assertEqual(detect(99.9),FALSE)
        self.assertEqual(detect(100),TRUE)
        obs={'movement':dict(distanceToDestination=13)}
        self.assertEqual(self.check('IsDistanceToDestinationInFarRange',obs),UNKNOWN)
        obs['distanceMultiplier']=1.5
        self.assertEqual(self.check('IsDistanceToDestinationInFarRange',obs),TRUE)
        obs['distanceMultiplier']=1
        self.assertEqual(self.check('IsDistanceToDestinationInFarRange',obs),FALSE)
