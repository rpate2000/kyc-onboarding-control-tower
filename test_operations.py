import unittest
from collections import Counter
from build import CUTOFF, SQL, DONE, generate, database

class OversightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases,cls.events=generate()
        with database(cls.cases,cls.events) as db:
            cls.snapshot=list(db.execute(SQL))

    def test_case_grain_and_latest_stage(self):
        last={e[0]:e for e in self.events}
        self.assertEqual(len({x['case_id'] for x in self.snapshot}),len(self.cases))
        for x in self.snapshot:
            e=last[x['case_id']]
            self.assertEqual((x['stage'],x['stage_enter_hour']),(e[3],e[2]))

    def test_ledger_and_event_integrity(self):
        case_start={c[0]:c[5] for c in self.cases}
        previous={}
        for cid,seq,t,stage,_ in self.events:
            self.assertLessEqual(t,CUTOFF)
            if cid in previous:
                oldseq,oldtime,oldstage=previous[cid]
                self.assertEqual(seq,oldseq+1)
                self.assertGreater(t,oldtime)
                self.assertNotIn(oldstage,DONE)
            else:
                self.assertEqual((seq,t,stage),(1,case_start[cid],'Received'))
            previous[cid]=(seq,t,stage)

    def test_gold_summary(self):
        self.assertEqual(Counter(r['sla_state'] for r in self.snapshot),
                         {'Closed on time':1117,'Closed late':438,'Overdue':24,'Due within 24h':7,'Within SLA':74})

    def test_deadline_is_inclusive_then_overdue(self):
        cases=[(str(i),'Individual','Digital','Retail desk','Standard review',0,96) for i in range(5)]
        events=[(str(i),1,0,'Received','') for i in range(5)]
        events.extend([('1',2,96,'Activated',''),('2',2,97,'Declined',''),('3',2,103,'Withdrawn','')])
        with database(cases,events,96) as db:
            a={x['case_id']:x for x in db.execute(SQL)}
            self.assertEqual(a['0']['sla_state'],'Due within 24h')
            self.assertEqual(a['1']['sla_state'],'Closed on time')
            self.assertEqual(a['2']['stage'],'Received')
        with database(cases,events,97) as db:
            a={x['case_id']:x for x in db.execute(SQL)}
            self.assertEqual(a['0']['sla_state'],'Overdue')
            self.assertEqual(a['2']['sla_state'],'Closed late')
            self.assertEqual(a['3']['stage'],'Received')

    def test_document_wait_reentry_and_open_time(self):
        cases=[('A','Individual','Digital','Retail desk','Standard review',0,96)]
        events=[('A',1,0,'Received',''),('A',2,10,'Awaiting documents','missing'),
                ('A',3,30,'Document review',''),('A',4,50,'Awaiting documents','incomplete')]
        with database(cases,events,78) as db:
            x=db.execute(SQL).fetchone()
            self.assertEqual((x['doc_requests'],x['doc_wait_hours'],x['stage_age_hours']),(2,48,28))

    def test_documents_wait_does_not_pause_sla(self):
        for x in self.snapshot:
            self.assertLessEqual(x['doc_wait_hours'],x['elapsed_hours'])
            if x['stage']=='Awaiting documents' and x['elapsed_hours']>x['sla_hours']:
                self.assertEqual(x['sla_state'],'Overdue')

if __name__=='__main__':
    unittest.main()
