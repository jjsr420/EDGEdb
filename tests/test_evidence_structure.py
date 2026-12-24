"""Only use the local receipts. No game or private index required."""
from collections import Counter
import unittest

from tools import evidence_structure as es


class StructuralRules(unittest.TestCase):
    def test_family_does_not_cross_lists(self):
        first,i=es.family('sets[0].anims[1].set')
        self.assertEqual((first,i),('sets[0].anims[].set',1))
        self.assertEqual(first,es.family('sets[0].anims[8].set')[0])
        self.assertNotEqual(first,es.family('sets[1].anims[1].set')[0])
        self.assertEqual(es.family('sets.name'),(None,None))
        self.assertEqual(es.normalize(first),'sets[].anims[].set')

    def test_layout_preserves_type_and_multiplicity(self):
        fields=[('a[2].b','Ref'),('a[4].b','Ref'),('c','Async')]
        self.assertEqual(es.shape(fields),es.shape([('c','Async'),('a[3].b','Ref'),('a[1].b','Ref')]))
        self.assertNotEqual(es.shape(fields),es.shape(fields[1:]))
        self.assertNotEqual(es.shape(fields),es.shape(fields[1:]+[('a[2].b','Async')]))

    def test_distinct_owners_and_stable_ties(self):
        table={}
        for row in (('a',0),('a',1),('b',2),('c',3)):
            es.choose(table,'sample',row)
        self.assertEqual(table['sample'],[('a',0),('b',2)])
        self.assertIsNone(es.neighbor([],2))
        self.assertEqual(es.neighbor([(1,'before'),(3,'after')],2),'before')
        self.assertEqual(es.neighbor([(1,'before'),(3,'after')],8),'after')


@unittest.skipUnless(all((es.PLAN/(name+'.json')).is_file()
                        for name in ('evidence-structure','fresh-imports','classify-imports')),
                     'Needs the three published 2.51 receipts')
class StructuralReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=es.load('evidence-structure')
        cls.refs=es.load('classify-imports')
        cls.fresh=es.load('fresh-imports')
        cls.by_id=cls.doc['byID']
        cls.physical={k:v['physical'] for k,v in cls.by_id.items() if 'physical' in v}

    def test_union_and_coverage(self):
        for field in ('catalog','snapshot','generation'):
            self.assertEqual(self.doc[field],self.fresh[field])
            self.assertEqual(self.doc[field],self.refs[field])
        self.assertEqual(set(self.physical),{r['key'] for r in self.fresh['physical']})
        self.assertEqual(set(self.by_id),set(self.physical)|self.refs['byID'].keys())
        self.assertEqual(len(self.by_id),27530)
        self.assertEqual(len(set(self.physical)&self.refs['byID'].keys()),67)
        self.assertEqual(Counter(v['state'] for v in self.by_id.values()),self.doc['counts']['states'])
        counts=Counter()
        for key,t in self.refs['byID'].items():
            r=self.by_id[key]
            counts.update(r['coverage'])
            counts['fields']+=r['fields']
            counts['broadFile']+=r['broadFile']
            self.assertEqual(r['fields'],sum(len(s[-1]) for s in t['slots']))
            self.assertEqual(r['broadFile'],t['controls'])
        self.assertEqual(counts,self.doc['counts']['coverage'])
        self.assertEqual(counts,dict(fields=66884,array=31058,file=34968,position=12360,layout=39830,
                                     role=65818,broad=65894,coMissing=49564,broadFile=35287))

    def test_all_archive_witnesses_are_recoverable(self):
        seen=set()
        for key,entry in self.refs['byID'].items():
            case=self.by_id[key]
            slot,binding,role,fields=case['example']
            origin,sid,n,_,_,_,bindings=entry['slots'][slot]
            chunk,_,path,_,refrole=bindings[binding]
            self.assertEqual(role,refrole)
            self.assertGreater(fields,0)
            state=case['state']
            if state=='none':
                self.assertNotIn('control',case)
                continue
            self.assertGreater(case['coverage'][state],0)
            seen.add(case['control'])
            other,aid,m,_,obj,field,_,target=self.doc['controls'][case['control']]
            self.assertNotIn(target,self.by_id)
            self.assertEqual(es.normalize(path),es.normalize(field))
            if state in ('array','file'):
                self.assertEqual((origin,sid,n),(other,aid,m))
            else:
                self.assertNotEqual(origin,other)
            if state=='array':
                self.assertEqual((chunk,es.family(path)[0]),(obj,es.family(field)[0]))
                self.assertNotEqual(path,field)
            if state=='position':
                self.assertEqual(path,field)
        self.assertEqual(seen,set(range(len(self.doc['controls']))))

    def test_physical_coverage_and_edition_differences(self):
        def total(kind,column):
            return sum(v.get(column,0) for v in self.physical.values() if v['kind']==kind)
        for kind,fields in {
            'origin':dict(uses=38173,shared=22109,sameType=0),
            'inplace':dict(uses=28),
            'mesh':dict(uses=1329,sameChunk=1196,sameLook=1191),
            'animation':dict(hits=133),
            'parent':dict(uses=477,sameStorage=280,sameNames=8),
            'cache':dict(uses=553,role=277,otherEdition=2),
            'package':dict(uses=41350,worldFields=40)
        }.items():
            for field,value in fields.items():
                self.assertEqual(total(kind,field),value,(kind,field))
        alternates={key:v['alternate'] for key,v in self.physical.items() if 'alternate' in v}
        self.assertEqual(set(alternates),{'depot:16106537288591666266','depot:3421534579524472270'})
        for source,_,_,dest,peer,_ in alternates.values():
            self.assertEqual((source,dest),('ep1','base'))
            self.assertNotIn(peer,self.by_id)
        packages=[v for v in self.physical.values() if v['kind']=='package']
        self.assertEqual(Counter((r['packages'],r['together']) for r in packages),
                         {(1949,1949):9,(10935,10888):1,(10888,10888):1,(1985,1945):1})


if __name__=='__main__':
    unittest.main()

