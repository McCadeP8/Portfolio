import json,math
from collections import defaultdict
P=lambda k,l: math.exp(-l)*l**k/math.factorial(k)
def dv(a,b):
    f=lambda m: 100/(m+100) if m>0 else -m/(-m+100)
    return f(a)/(f(a)+f(b))
def pwin(lead,lu,lt):
    w=t=0
    for i in range(14):
        for j in range(14):
            p=P(i,lu)*P(j,lt); d=lead+i-j
            w+=p*(d>0); t+=p*(d==0)
    return w+t/2
G=[g for g in json.load(open('games.json')) if g['done']]
def fitsplit(p,tot):
    lo,hi=.1,.9
    for _ in range(30):
        m=(lo+hi)/2
        if pwin(0,tot*m,tot*(1-m))<p: lo=m
        else: hi=m
    return lo
out=[]
for g in G:
    d=json.load(open(f"g/{g['id']}.json")); home=g['ha']=='home'
    pre=None; tot=6.0
    for p in d['pickcenter'] or []:
        h=(p.get('homeTeamOdds')or{}).get('moneyLine');a=(p.get('awayTeamOdds')or{}).get('moneyLine')
        if h and a:
            x=dv(h,a); pre=x if home else 1-x; tot=p.get('overUnder') or 6.0; break
        if p.get('spread') is not None and pre is None: g['spread']=p['spread']*(1 if home else -1)
    plays={}
    for p in d['plays'] or []: plays[str(p['id'])]=p
    for dr in ((d['drives'] or {}).get('previous') or []):
        for p in dr.get('plays',[]): plays[str(p['id'])]=p
    def lab(p):
        if not p: return None
        x,y=p.get('homeScore'),p.get('awayScore')
        return dict(per=(p.get('period')or{}).get('displayValue') or (p.get('period')or{}).get('number'),half=(p.get('period')or{}).get('type'),clk=(p.get('clock')or{}).get('displayValue'),us=x if home else y,them=y if home else x,txt=(p.get('text')or'')[:220])
    path=[];meta=[]
    if g['lg']!='hockey/nhl':
        for w in d['winprobability']:
            v=w['homeWinPercentage']; path.append(v if home else 1-v); meta.append(plays.get(str(w['playId'])))
    else:
        m=fitsplit(pre,tot); path=[pre]; meta=[None]
        for p in d['plays']:
            per=p['period']['number']; mm,ss=p['clock']['displayValue'].split(':') if ':' in p['clock']['displayValue'] else (0,p['clock']['displayValue'])
            el=(per-1)*20+int(mm)+float(ss)/60
            if per>3: v=.5
            else:
                r=max(0,60-el)/60; hs,as_=p['homeScore'],p['awayScore']; v=pwin((hs-as_)*(1 if home else -1),tot*m*r,tot*(1-m)*r)
            path.append(v);meta.append(p)
        path.append(float(g['win']));meta.append(None)
    q=[x for x in path]
    ex=min if g['win'] else max
    i=q.index(ex(q)); srt=sorted(q) if g['win'] else sorted(q,reverse=True)
    med=[sorted(q[max(0,k-1):k+2])[len(q[max(0,k-1):k+2])//2] for k in range(len(q))]
    cr={}
    for t in(.05,.1,.2):
        cr[t]=(next((x for x in q if x<=t),None),next((x for x in q if x>=1-t),None))
    g.update(pre=pre,ext=q[i],extmed=ex(med),n=len(q),at=lab(meta[i]),cross={str(k):v for k,v in cr.items()},path=q,last=q[-1],late=max((abs(b-a) for a,b in zip(q,q[1:])),default=0)); out.append(g)
json.dump(out,open('m.json','w'))
if __name__=='__main__':
    print('missing pre',[(g['date'],g['team'],g['opp'],g.get('spread'),round(g['path'][0],3)) for g in out if g['pre'] is None])
    print('WP end contradicts result',[(g['date'],g['team'],g['opp'],g['last'],g['win'],g['lg']) for g in out if (g['last']>.5)!=g['win']])
    A=defaultdict(lambda:[0,0,0.])
    for g in out:
        p=g['pre'] if g['pre'] is not None else g['path'][0]
        for k in ((g['team'],g['lg'][-8:]),('ALL','')): a=A[k];a[0]+=1;a[1]+=g['win'];a[2]+=p
    for k,a in A.items(): print(k,a[0],a[1],round(a[2],1),round(a[1]-a[2],1))
    for t in('0.05','0.1','0.2'):
        for s,nm in((0,'down'),(1,'up')):
            r=[(g['cross'][t][s],g['win'],g['lg'][:3]) for g in out if g['cross'][t][s] is not None]
            print(nm,t,len(r),'wins',sum(x[1] for x in r),'exp',round(sum(x[0] for x in r),1),{l:(sum(1 for x in r if x[2]==l),sum(x[1] for x in r if x[2]==l),round(sum(x[0] for x in r if x[2]==l),1)) for l in{x[2] for x in r}})
    for w in(True,False):
        print('WIN' if w else 'LOSS')
        for g in sorted([g for g in out if g['win']==w],key=lambda g:g['ext'] if w else -g['ext'])[:32]: print(g['date'],g['team'],g['lg'][-6:],g['opp'],g['us'],g['them'],round(g['ext'],4),round(g['extmed'],3),g['pre'] and round(g['pre'],2),g['at'])
