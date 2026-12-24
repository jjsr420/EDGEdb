"""T07 and T08 from the Phase 4 verification plan."""
from contextlib import closing
import json
import sqlite3
import unittest

from edgedb.gameplay import gameplay
from edgedb.p4_conditions import _visit
from edgedb.storage import HOME,current
from tools.p4_conditions import DDL
from tools.p4_exit import condition_controls


class PhaseFourVerification(unittest.TestCase):
    @unittest.skipUnless((HOME/'structures/p4-exclusions.sqlite').exists(),'Local stock indexes required')
    def test_t07_overload_callback_and_native(self):
        for cat,wrapper,primitive,at,listener in [('stock25',22513,22511,10072371,10048484),
                                                   ('stock251',22514,22512,10073678,10049791)]:
            def read(group,k, cat=cat):
                return gameplay(current(HOME,cat),cat,group,key=str(k))
            call=next(t for t in read('symbol',wrapper)['calls'] if t['at']==at)
            self.assertEqual(call['kind'],'direct')
            self.assertEqual([x['id'] for x in call['candidates']],[primitive])
            a=read('symbol',wrapper)['symbol']
            b=read('symbol',primitive)['symbol']
            self.assertEqual((a['owner'],b['owner']),('inkWidget','inkWidget'))
            self.assertIn('SetMargin(left: Float',a['signature'])
            self.assertIn('SetMargin(margin: inkMargin)',b['signature'])
            self.assertTrue(a['body'] and not a['native'])
            self.assertTrue(b['native'] and not b['body'])
            row=next(x for x in read('exclusion',listener)['rows'] if x['stage']=='subscription')
            self.assertEqual(row['evidence']['operand'],'OnPlayerTargetChanged')
            self.assertEqual((len(row['kept']),len(row['excluded'])),(1,1))
            kept=read('symbol',row['kept'][0])['symbol']
            removed=read('symbol',row['excluded'][0])['symbol']
            self.assertTrue(kept['callback'] and removed['callback'])
            self.assertEqual((kept['owner'],removed['owner']),('HUDManager','NetworkSystem'))

    def test_condition_controls_require_labelled_true_false_unknown(self):
        examples = []
        for i in range(16):
            item = dict(id=i, scenario={'result': 'true'}, result='true', reason='why')
            for kind in ('alternative', 'absent'):
                item[kind] = dict(scenario={'result': 'false' if kind == 'alternative' else 'unknown'},
                                  result='false' if kind == 'alternative' else 'unknown', reason='why')
            examples.append(item)
        def read(group, key, scenario):
            value = json.loads(scenario)['result']
            return {'result': value, 'reason': 'why'}
        summary = condition_controls({'examples': examples}, read)
        self.assertEqual(summary, dict(examples=16, evaluations=48,
                                       true=16, false=16, unknown=16))
        examples[0]['alternative']['result'] = 'unknown'
        with self.assertRaisesRegex(ValueError, 'label changed'):
            condition_controls({'examples': examples}, read)

    def test_t08_missing_quest_facts(self):
        # A AND (B OR NOT C). Rows manually tabulated in C order 1, 0, missing.
        truth={(1,1):'TTT',(1,0):'FTU',(1,None):'UTU',
               (0,1):'FFF',(0,0):'FFF',(0,None):'FFF',
               (None,1):'UUU',(None,0):'FUU',(None,None):'UUU'}
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row
            db.executescript(DDL)
            def add(k,mode,fields):
                kind='FactValuePrereq' if mode=='fact' else 'MultiPrereq'
                blob=json.dumps([dict(field=f,value=v) for f,v in fields.items()])
                db.execute('insert into node(s,k,name,kind,at,handler,mode,fields) values(0,?,?,?,?,?,?,?)',
                           (k,str(k),kind,100*k,kind,mode,blob))
            add(1,'AND',dict(nestedPrereqs=['3','2']))
            add(2,'OR',dict(nestedPrereqs=['4','5']))
            for k,name in enumerate('ABC',3):
                add(k,'fact',dict(fact=name,comparisonType='Equal',value=1,invert=name=='C'))
            for (a,b),labels in truth.items():
                for c,label in zip([1,0,None],labels):
                    facts={k:v for k,v in zip('ABC',[a,b,c]) if v is not None}
                    result=_visit(db,0,1,{'facts':facts},(),[512])
                    self.assertEqual(result['result'],dict(T='true',F='false',U='unknown')[label],facts)
                    self.assertTrue(result['reason'])
                    self.assertEqual([v['id'] for v in result['children']],['3','2'])
