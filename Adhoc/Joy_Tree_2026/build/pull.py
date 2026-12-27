import json,os,time,datetime as dt
from concurrent.futures import ThreadPoolExecutor as T
from collections import Counter
import requests
from zoneinfo import ZoneInfo
B='https://site.api.espn.com/apis/site/v2/sports/'
S=requests.Session()
def get(u):
    for i in range(4):
        try:
            r=S.get(u,timeout=25)
            if r.status_code==200:return r.json()
        except Exception: pass
        time.sleep(1+i)
    return None
L=[('Jazz','basketball/nba','utah'),('Mammoth','hockey/nhl','utah'),('Red Sox','baseball/mlb','bos'),('Packers','football/nfl','gb')]
for n,i in(('BYU',252),('Utah',254),('Ohio State',194)):
    L+=[(n,'football/college-football',i),(n,'basketball/mens-college-basketball',i)]
jobs=[(t,l,i,s,st) for t,l,i in L for s in(2025,2026,2027) for st in(2,3,5)]
def sch(j):
    t,l,i,s,st=j; d=get(f'{B}{l}/teams/{i}/schedule?season={s}&seasontype={st}'); o=[]
    if d is None: print('FAILED',j)
    for e in (d or {}).get('events',[]):
        c=e['competitions'][0]
        when=dt.datetime.fromisoformat(e['date'].replace('Z','+00:00')).astimezone(ZoneInfo('America/Denver'))
        if when.year!=2026: continue
        me=next((x for x in c['competitors'] if x['team']['id']==str(d['team']['id'])),None)
        if not me: continue
        op=next(x for x in c['competitors'] if x is not me)
        sc=lambda x:(x.get('score') or {}).get('value') if isinstance(x.get('score'),dict) else x.get('score')
        o.append(dict(id=e['id'],team=t,lg=l,st=(e.get('seasonType')or{}).get('type'),when=when.isoformat(),date=when.date().isoformat(),opp=op['team']['displayName'],oppAb=op['team'].get('abbreviation'),ha=me['homeAway'],neutral=c.get('neutralSite'),us=sc(me),them=sc(op),win=me.get('winner'),status=c['status']['type']['name'],done=c['status']['type']['completed'],note=[n.get('headline') for n in c.get('notes',[])]))
    return o
with T(8) as p: G=[g for o in p.map(sch,jobs) for g in o]
G=list({(g['team'],g['lg'],g['id']):g for g in G}.values()); G.sort(key=lambda g:g['when'])
json.dump(G,open('games.json','w'))
print(Counter((g['team'],g['lg'],g['status']) for g in G))
def summ(g):
    f=f"g/{g['id']}.json"
    if os.path.exists(f): return
    d=get(f"{B}{g['lg']}/summary?event={g['id']}")
    if d is None: print('FAILED',g['id']);return
    keep={k:d.get(k) for k in('winprobability','plays','drives','scoringPlays','pickcenter','predictor','header','gameInfo','againstTheSpread','article','odds')}
    json.dump(keep,open(f,'w'))
t=time.time(); done=list({g['id']:g for g in G if g['done']}.values())
with T(8) as p: list(p.map(summ,done))
print(len(done),time.time()-t)
