"""Deterministic event simulation and SQLite snapshot. Python 3.10+, stdlib only."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import csv, json, random, sqlite3
ROOT = Path(__file__).resolve().parent
CUTOFF = 24*90
START = datetime(2026,9,2,tzinfo=timezone.utc)
SQL = (ROOT/'sql/operations.sql').read_text()
DONE = ('Activated','Declined','Withdrawn')
TEAMS = ('Retail desk','SME desk','Business desk')
SCHEMA = """
CREATE TABLE settings (cutoff_hour INTEGER NOT NULL);
CREATE TABLE cases (case_id TEXT PRIMARY KEY, segment TEXT NOT NULL, channel TEXT NOT NULL,
 team TEXT NOT NULL, route TEXT NOT NULL, received_hour INTEGER NOT NULL, sla_hours INTEGER NOT NULL CHECK(sla_hours>0));
CREATE TABLE events (case_id TEXT REFERENCES cases(case_id), seq INTEGER, at_hour INTEGER NOT NULL,
 stage TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(case_id,seq));
"""
def stamp(h):
    return (START+timedelta(hours=h)).strftime('%Y-%m-%d %H:%M UTC')

def generate(n=1660):
    r = random.Random(32619)
    cases, events = [], []
    for i in range(n):
        cid=f'KYC-{i+1:05d}'
        h=r.randrange(CUTOFF)
        segment=r.choices(('Individual','Small business','Corporate'), (52,33,15))[0]
        team=TEAMS[('Individual','Small business','Corporate').index(segment)]
        channel=r.choices(('Digital','Branch','Relationship manager'), (53,26,21) if segment!='Corporate' else (12,16,72))[0]
        route='Enhanced review' if r.random()<{'Individual':.12,'Small business':.26,'Corporate':.50}[segment] else 'Standard review'
        sla=96 if route=='Standard review' else 168
        chain=[(h,'Received','')]
        def move(hours,stage,reason=''):
            chain.append((chain[-1][0]+hours,stage,reason))
        move(r.randint(2,22),'Document review')
        p={'Digital':.22,'Branch':.29,'Relationship manager':.39}[channel]
        # Seed a short, intentional document backlog in the incoming cohort.
        if h>=CUTOFF-18*24 and team!='Retail desk': p+=.25
        withdraw=False
        if r.random()<p:
            why=r.choice(('Incomplete application','Expired document','Ownership evidence pending','Unclear proof of address'))
            move(r.randint(4,20),'Awaiting documents',why)
            lag=r.randint(14,85)+(r.randint(24,108) if h>=CUTOFF-18*24 and team!='Retail desk' else 0)
            if r.random()<.075:
                move(lag,'Withdrawn','Customer withdrew');withdraw=True
            else:
                move(lag,'Document review','Resubmission received')
                if r.random()<.16:
                    move(r.randint(4,18),'Awaiting documents','Resubmission incomplete')
                    move(r.randint(16,90),'Document review','Resubmission received')
        if not withdraw:
            move(r.randint(6,30),'Screening')
            if route=='Enhanced review':
                move(r.randint(7,35),'Enhanced review','Second-line review')
                lag = r.randint(24,125)
            else: lag=r.randint(8,46)
            move(lag,'Decision review')
            end='Declined' if r.random()<.025 else 'Activated'
            move(r.randint(2,18),end,'Decision recorded')
        cases.append((cid,segment,channel,team,route,h,sla))
        events.extend((cid,seq,t,stage,why) for seq,(t,stage,why) in enumerate(chain,1) if t<=CUTOFF)
    return cases,events

def database(cases,events,cutoff=CUTOFF):
    db=sqlite3.connect(':memory:')
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript(SCHEMA)
    db.execute('INSERT INTO settings VALUES (?)',(cutoff,))
    db.executemany('INSERT INTO cases VALUES (?,?,?,?,?,?,?)',cases)
    db.executemany('INSERT INTO events VALUES (?,?,?,?,?)',events)
    return db

def write_csv(path,head,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(head);w.writerows(rows)

def build():
    cases,ev=generate()
    with database(cases,ev) as db:
        raw=[dict(x) for x in db.execute(SQL)]
    def to_export(x):
        final=x['resolved_hour'] is not None
        return dict(
            case=x['case_id'],segment=x['segment'],team=x['team'],channel=x['channel'],route=x['route'],
            received=stamp(x['received_hour']),received_hour=x['received_hour'],
            stage=x['stage'],stage_enter=stamp(x['stage_enter_hour']),age=x['elapsed_hours'],
            stageAge=None if final else x['stage_age_hours'],sla=x['sla_hours'],state=x['sla_state'],
            remaining=x['sla_hours']-x['elapsed_hours'],reason=x['reason'],requests=x['doc_requests'],
            wait=x['doc_wait_hours'],closed=stamp(x['resolved_hour']) if final else None)
    fact=list(map(to_export,raw))
    write_csv(ROOT/'data/cases.csv',['case_id','segment','channel','team','route','received_hour','sla_hours'],cases)
    write_csv(ROOT/'data/events.csv',['case_id','seq','at_hour','stage','reason'],ev)
    write_csv(ROOT/'data/case_snapshot.csv',fact[0].keys(),[tuple(x.values()) for x in fact])
    # Compact dashboard key/row encoding keeps the standalone file mobile-friendly.
    payload=json.dumps({'asOf':stamp(CUTOFF),'cutoff':CUTOFF,'cols':list(fact[0]),'rows':[list(x.values()) for x in fact]},separators=(',',':'))
    (ROOT/'index.html').write_text((ROOT/'dashboard.template.html').read_text().replace('__SNAPSHOT__',payload.replace('<','\\u003c')),encoding='utf-8')
    from collections import Counter
    print(len(cases),'cases;',len(ev),'events;',stamp(CUTOFF),Counter(x['state'] for x in fact))
    print('Open by stage:',Counter(x['stage'] for x in fact if not x['closed']))
if __name__=='__main__': build()
