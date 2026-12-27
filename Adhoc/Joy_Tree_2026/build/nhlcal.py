import pandas as pd,numpy as np,json,sys
SP=sys.argv[1]
R='NHL_State_Lab/data/processed/'
P=pd.concat([pd.read_parquet(R+f'plays_{s}.parquet',columns=['game_id','game_type','event_type','period','elapsed_seconds','home_score_before','away_score_before','home_score_after','away_score_after','home_team','away_team','scoring_team']) for s in('20252026','20262027')])
GM=pd.concat([pd.read_parquet(R+f'games_{s}.parquet') for s in('20252026','20262027')])
P=P[P.game_type.isin([2,3])]; print(P.elapsed_seconds.describe()[['min','max']].tolist(), P.event_type.unique()[:25], GM.game_state.value_counts().to_dict())
goals=P[(P.event_type=='goal')&(P.period<=3)].copy()
if goals.elapsed_seconds.max()<=1200: goals['t']=(goals.period-1)*1200+goals.elapsed_seconds
else: goals['t']=goals.elapsed_seconds
fin=GM[GM.game_state.isin(['OFF','FINAL'])&GM.game_id.isin(P.game_id)].set_index('game_id')
N=len(fin); print('games',N,'goals/gm reg',len(goals)/N)
D=np.zeros((N,3601),int); ix={g:i for i,g in enumerate(fin.index)}
goals=goals[goals.game_id.isin(ix)]
for g,t,h,a in zip(goals.game_id,goals.t,goals.home_team==goals.scoring_team,goals.away_team==goals.scoring_team): D[ix[g],int(t):]+=int(h)-int(a)
win=(fin.home_score.astype(int)>fin.away_score.astype(int)).values
base=len(goals)/N/2/3600
# goal rates by lead state in final windows
bins=[(0,60),(60,120),(120,180),(180,300),(300,600)]
M={}
for lo,hi in bins:
    for L in(1,2,3):
        exp=tr=le=0
        s,e=3600-hi,3600-lo
        for sg in(1,-1): exp+=(D[:,s:e]==sg*L).sum()
        gg=goals[(goals.t>s)&(goals.t<=e)]
        for g,t,h in zip(gg.game_id,gg.t,gg.home_team==gg.scoring_team):
            d=D[ix[g],int(t)-1]
            if abs(d)==L:
                if (d>0)==h: le+=1
                else: tr+=1
        M[(lo,hi,L)]=(tr/exp/base,le/exp/base); print(lo,hi,L,'sec',exp,'trail x%.2f lead x%.2f'%M[(lo,hi,L)],tr,le)
json.dump([[k[0],k[1],k[2],*v] for k,v in M.items()],open(SP+'/nhlmult.json','w'))
def table(ru,rt,ot=.5):
    K=8; V=np.zeros((3601,2*K+1)); l=np.arange(-K,K+1); V[0]=(l>0)+ot*(l==0)
    for r in range(1,3601):
        mu=np.ones(17);mt=np.ones(17)
        for (lo,hi,L),(tr,le) in M.items():
            if lo<r<=hi:
                for i,x in enumerate(l):
                    if min(abs(x),3)==L: 
                        if x<0: mu[i],mt[i]=tr,le
                        else: mu[i],mt[i]=le,tr
        up=np.append(V[r-1][1:],1);dn=np.append(0,V[r-1][:-1]); a,b=ru*mu,rt*mt
        V[r]=(1-a-b)*V[r-1]+a*up+b*dn
    return V
if __name__=='__main__':
    V=table(base,base)
    print('calibration: remaining sec, trail by, n, actual, model')
    for r in(30,60,120,300,600,1200,2400):
        for L in(1,2,3):
            d=D[:,3600-r]; m=abs(d)==L; w=np.where(d[m]>0,~win[m],win[m]); print(r,L,m.sum(),round(w.mean(),3),round(V[r][8-L],3),'(naive)' )
