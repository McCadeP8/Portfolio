"""final.json -> ../joy_tree.html. Run from the folder that holds final.json: python make_page.py <template> <out>"""
import json,sys
M=json.load(open('final.json'))
L={'basketball/nba':'NBA','hockey/nhl':'NHL','baseball/mlb':'MLB','football/nfl':'NFL','football/college-football':'CFB','basketball/mens-college-basketball':'CBB'}
def when(g):
    a=g.get('at');l=L[g['lg']]
    if not a: return 'before the start'
    if 'OVERTURNED' in (a.get('txt') or '') and 'TOUCHDOWN' in a['txt'] and g['win']: a={**a,'us':a['us']-7}  # feed keeps the points from a touchdown wiped out on review
    s=f"{a['them']}–{a['us']}" if a['them']>a['us'] else f"{a['us']}–{a['them']}"
    s=('down ' if a['us']<a['them'] else 'up ' if a['us']>a['them'] else 'tied ')+s
    if l=='MLB': return f"{ {'Top':'top','Bottom':'bottom'}.get(a['half'],'') } {a['per'].replace(' Inning','')}, {s}".strip()
    n=a['per']; c=a['clk']
    if l=='NHL':
        if n>3: return f'overtime, {s}'
        mm,ss=map(int,c.split(':')); r=1200-mm*60-ss; return f"{r//60}:{r%60:02d} left in the {['1st','2nd','3rd'][n-1]}, {s}"
    if a['us']==0==a['them']: return 'early, still 0–0'
    if l in('NFL','CFB'):
        return f'overtime, {s}' if n>4 else f"{c} left in the {['1st','2nd','3rd','4th'][n-1]}, {s}"
    c=c if ':' in c else c+' seconds'
    return f"{c} left in the {n.replace(' Quarter','').lower().replace('half','half')}, {s}"
def thin(q,n):
    if len(q)<=n: return [round(x*100,1) for x in q]
    b=len(q)/(n/2);o=[]
    for k in range(n//2):
        seg=q[int(k*b):max(int((k+1)*b),int(k*b)+1)]; lo,hi=min(seg),max(seg)
        o+=[lo,hi] if seg.index(lo)<=seg.index(hi) else [hi,lo]
    o[0]=q[0];o[-1]=q[-1];return [round(x*100,1) for x in o]
o=[]
for g in M:
    top=g['win'] or g['ext']>.75
    o.append([g['date'],g['team'],L[g['lg']],g['opp'],g['ha'][0],int(g['us']),int(g['them']),int(g['win']),round(g['pre'],4),round(g['ext'],5),g['big'],when(g) if top else '',thin(g['path'],44) if top else 0])
h=next(g for g in M if g['date']=='2026-12-04' and g['team']=='Utah')
t=open(sys.argv[1],encoding='utf-8').read().replace('/*DATA*/','const RAW='+json.dumps(o,ensure_ascii=False,separators=(',',':'))+',HERO='+json.dumps([round(x*100,1) for x in h['path']])+';')
open(sys.argv[2],'w',encoding='utf-8').write(t); print(len(t)//1024,'KB')
