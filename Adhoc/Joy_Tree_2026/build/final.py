import json,math,datetime as dt,numpy as np
from collections import defaultdict,Counter
import metrics as m
M=m.out
mult=json.load(open('nhlmult.json'))
K=8;l=np.arange(-K,K+1)
def table(ru,rt):
    V=np.zeros((3601,17));V[0]=(l>0)+.5*(l==0)
    mm=[]
    for lo,hi,L,tr,le in mult: mm.append((lo,hi,L,tr,le))
    cache={}
    for r in range(1,3601):
        key=next(((lo,hi) for lo,hi,*_ in mm if lo<r<=hi),None)
        if key not in cache:
            mu=np.ones(17);mt=np.ones(17)
            for lo,hi,L,tr,le in mm:
                if (lo,hi)==key:
                    s=np.minimum(abs(l),3)==L
                    mu[s&(l<0)]=tr;mt[s&(l<0)]=le;mu[s&(l>0)]=le;mt[s&(l>0)]=tr
            cache[key]=(mu,mt)
        mu,mt=cache[key];a,b=ru*mu,rt*mt
        V[r]=(1-a-b)*V[r-1]+a*np.append(V[r-1][1:],1)+b*np.append(0,V[r-1][:-1])
    return V
for g in M:
    if g['lg']!='hockey/nhl': continue
    d=json.load(open(f"g/{g['id']}.json")); tot=6.03; pre=g['pre']
    # split total so that the opening value matches the betting line
    lo,hi=.3,.7
    for _ in range(9):
        s=(lo+hi)/2; V=table(tot*s/3600,tot*(1-s)/3600)
        if V[3600][K]<pre: lo=s
        else: hi=s
    sg=1 if g['ha']=='home' else -1; q=[pre];lab=[None]
    for p in d['plays']:
        per=p['period']['number'];c=p['clock']['displayValue'];mm,ss=c.split(':') if ':' in c else (0,c)
        r=3600-int((per-1)*1200+int(mm)*60+float(ss))
        v=.5 if per>3 else V[max(r,0)][int(np.clip(sg*(p['homeScore']-p['awayScore']),-K,K))+K]
        q.append(float(v));lab.append(p)
    q.append(float(g['win'])); g['path']=q; i=q.index(min(q) if g['win'] else max(q)); g['ext']=q[i]
    p=lab[i]; g['at']=p and dict(per=p['period']['number'],clk=p['clock']['displayValue'],us=p['homeScore' if sg>0 else 'awayScore'],them=p['awayScore' if sg>0 else 'homeScore'],txt=p['text'][:120])
N={'basketball/nba':82,'hockey/nhl':82,'baseball/mlb':162,'football/nfl':17,'football/college-football':12,'basketball/mens-college-basketball':31}
for g in M:
    g['big']=int(g['st'] in(3,5) or any('Championship' in (x or '') for x in g['note']))
    if g['pre'] is None: g['pre']=g['path'][0]
    # ESPN paths can miss the final shot: finish every path at the real result
    if (g['path'][-1]>.5)!=g['win'] or abs(g['path'][-1]-g['win'])>.02: g['path'].append(float(g['win']))
    g['flips']=-math.log2(max(g['ext'],1e-4)) if g['win'] else 0
    g['joy']=g['flips']*(82/N[g['lg']])**.5*(2 if g['big'] else 1)
W=sorted([g for g in M if g['win']],key=lambda g:-g['joy'])
json.dump(M,open('final.json','w'))
if __name__=='__main__':
    print('games',len(M),'unique',len({g['id'] for g in M}),'wins',len(W)); fam=[(g['date'],g['team'],g['opp'],g['us'],g['them']) for g in M if Counter(x['id'] for x in M)[g['id']]>1]; print(fam)
    for i,g in enumerate(W[:30],1): print(i,g['date'],g['team'],g['lg'][-6:],g['ha'],g['opp'],int(g['us']),int(g['them']),'ext',round(g['ext'],4),'fl',round(g['flips'],1),'joy',round(g['joy'],1),g['big'],g['at'])
    for e,b in((0,1),(0,2),(.5,1),(.5,2),(.5,3),(1,1),(1,2)):
        r=sorted([g for g in M if g['win']],key=lambda g:-g['flips']*(82/N[g['lg']])**e*(b if g['big'] else 1))[:6]; print(e,b,[(g['date'][5:],g['team']) for g in r])
    T=defaultdict(list)
    for g in M:T[g['team']].append(g)
    for t,x in T.items(): print(t,len(x),sum(g['win'] for g in x),'exp',round(sum(g['pre'] for g in x),1),'joy',round(sum(g['joy'] for g in x)),'per game',round(sum(g['joy'] for g in x)/len(x),2))
    days=defaultdict(list)
    for g in M: days[g['date']].append(g)
    span=(dt.date(2026,12,23)-dt.date(2026,1,1)).days+1
    print('span',span,'days w game',len(days),'days w win',sum(any(g['win'] for g in v) for v in days.values()),'last',max(days))
    print('best days',[(d,round(sum(g['joy'] for g in v)),[(g['team'],g['win']) for g in v]) for d,v in sorted(days.items(),key=lambda kv:-sum(g['joy'] for g in kv[1]))[:6]])
    print('perfect days>=3',[(d,[(g['team'],round(g['pre'],2)) for g in v],round(math.prod(g['pre'] for g in v),4)) for d,v in days.items() if len(v)>=3 and all(g['win'] for g in v)])
    print('all lost>=3',[(d,[g['team'] for g in v]) for d,v in days.items() if len(v)>=3 and not any(g['win'] for g in v)])
    D=[dt.date(2026,1,1)+dt.timedelta(i) for i in range(span)]
    j=[sum(g['joy'] for g in days.get(d.isoformat(),[])) for d in D]; w=sorted(((sum(j[i:i+7]),D[i]) for i in range(span-6)),reverse=True)[:4]; print('week',w)
    s=b=0;be=None
    for d in D:
        s=0 if any(g['win'] for g in days.get(d.isoformat(),[])) else s+1
        if s>b:b,be=s,d
    print('longest winless days',b,be)
    s=b=0
    for d in D:
        s=s+1 if any(g['win'] for g in days.get(d.isoformat(),[])) else 0
        if s>b:b,be=s,d
    print('longest streak w win',b,be)
    uf=[g for g in M if g['team']=='Utah' and 'football' in g['lg']]; print('utah 13-0 prob',math.prod(g['pre'] for g in uf),[round(g['pre'],2) for g in uf])
    for t in(.05,.1,.2):
        r=[(next((x for x in g['path'][:-1] if x<=t),None),g['win'],g) for g in M]; r=[x for x in r if x[0] is not None]; sd=sum(x[0]*(1-x[0]) for x in r)**.5; print('down',t,len(r),sum(x[1] for x in r),round(sum(x[0] for x in r),1),'sd',round(sd,1),Counter(x[2]['team'] for x in r if x[1]))
        r=[(next((x for x in g['path'][:-1] if x>=1-t),None),g['win'],g) for g in M]; r=[x for x in r if x[0] is not None]; sd=sum(x[0]*(1-x[0]) for x in r)**.5; print('up blown',t,len(r),sum(not x[1] for x in r),round(sum(1-x[0] for x in r),1),'sd',round(sd,1),Counter(x[2]['team'] for x in r if not x[1]))
    print('exp total',sum(g['pre'] for g in M),'sd',sum(g['pre']*(1-g['pre']) for g in M)**.5)
    print('coal'); 
    for g in sorted([g for g in M if not g['win']],key=lambda g:-(-math.log2(1-min(g['ext'],.9999)))*(82/N[g['lg']])**.5*(2 if g['big'] else 1))[:6]: print(g['date'],g['team'],g['opp'],g['us'],g['them'],round(g['ext'],3),g['at'])
    print([ (g['date'],g['when'][11:16],g['team'],g['opp'],g['ha']) for g in json.load(open('games.json')) if not g['done'] and 'SCHED' in g['status']])
