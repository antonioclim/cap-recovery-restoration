"""Independent second domain: a transactional inventory ledger (SQLite, not DSL)."""
import sqlite3,json,csv,sys
from pathlib import Path

def need(ok,msg):
    if not ok:raise ValueError(msg)
SCHEMA='''CREATE TABLE events(seq INTEGER PRIMARY KEY, sku TEXT NOT NULL, delta INTEGER NOT NULL);
CREATE TABLE stock(sku TEXT PRIMARY KEY, qty INTEGER NOT NULL CHECK(qty>=0));'''

def create(path):
    with sqlite3.connect(path) as db:db.executescript(SCHEMA)

def post(path,sku,delta,variant):
    need(type(sku) is str and type(delta) is int,'type')
    with sqlite3.connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        if variant=='aggregate':before=db.execute('SELECT COALESCE(SUM(delta),0) FROM events WHERE sku=?',(sku,)).fetchone()[0]
        else:
            row=db.execute('SELECT qty FROM stock WHERE sku=?',(sku,)).fetchone();before=row[0] if row else 0
        if before+delta<0:return False
        db.execute('INSERT INTO events(sku,delta) VALUES (?,?)',(sku,delta));db.execute('INSERT INTO stock(sku,qty) VALUES (?,?) ON CONFLICT(sku) DO UPDATE SET qty=excluded.qty',(sku,before+delta));return True

def inspect(path,variant):
    with sqlite3.connect(path) as db:
        need(db.execute('PRAGMA integrity_check').fetchone()==('ok',),'sqlite integrity')
        events=[list(row) for row in db.execute('SELECT seq,sku,delta FROM events ORDER BY seq')]
        if variant=='aggregate':stock=dict(db.execute('SELECT sku,SUM(delta) FROM events GROUP BY sku ORDER BY sku'))
        else:stock=dict(db.execute('SELECT sku,qty FROM stock ORDER BY sku'))
        if variant=='invalid' and stock:stock[min(stock)]+=1
        return {'events':events,'stock':stock}

def from_events(path,events):
    create(path)
    for i,sku,delta in events:
        need(post(path,sku,delta,'aggregate'),'bad event')
        with sqlite3.connect(path) as db:need(db.execute('SELECT MAX(seq) FROM events').fetchone()[0]==i,'event sequence')

def from_checkpoint(path,checkpoint):
    create(path)
    with sqlite3.connect(path) as db:
        db.executemany('INSERT INTO events(seq,sku,delta) VALUES (?,?,?)',checkpoint['events']);db.executemany('INSERT INTO stock(sku,qty) VALUES (?,?)',checkpoint['stock'].items())

def restore(recipe,source,dest):
    source=Path(source);dest=Path(dest);need(source.is_file(),'backup unavailable');need(not dest.exists(),'destination exists')
    if recipe=='event_json':from_events(dest,json.loads(source.read_text())['events'])
    elif recipe=='audit_csv':
        with open(source,newline='',encoding='utf-8') as f:rows=list(csv.DictReader(f));events=[[int(x['seq']),x['sku'],int(x['delta'])] for x in rows if x['kind']=='event'];stock={x['sku']:int(x['qty']) for x in rows if x['kind']=='stock'}
        from_events(dest,events);need(inspect(dest,'materialized')['stock']==stock,'CSV snapshot mismatch')
    elif recipe=='sqlite_snapshot':
        with sqlite3.connect(f'{source.resolve().as_uri()}?mode=ro',uri=True) as db,sqlite3.connect(dest) as out:db.backup(out)
    elif recipe in ('checkpoint_json','shared_checkpoint'):from_checkpoint(dest,json.loads(source.read_text()))
    else:raise ValueError('unknown recipe')

def cli():
    op=sys.argv[1];p=Path(sys.argv[2]);v=sys.argv[3]
    if op=='create':create(p);print('true')
    elif op=='post':print(json.dumps(post(p,sys.argv[4],int(sys.argv[5]),v)))
    elif op=='inspect':print(json.dumps(inspect(p,v),sort_keys=True))
    else:raise ValueError('bad operation')
if __name__=='__main__':cli()
