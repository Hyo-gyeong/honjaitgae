"""재학습 없이 행동 판정을 바꾸는 후처리 비교(CPU). 입력: scripts/analyze_behavior.py의 outputs/behavior_analysis/frames.pkl.

현재 조합(YOLO11n dog만·0.10 + a_reg, 보류 0.4)의 YOLO 크롭 확률로 비교한다.
(a) 앞 2장 제외 (b) 기하평균 (c) 클래스 쏠림 보정 (d) 확률 통계(+박스 움직임) 로지스틱 회귀.
(c)·(d)는 파라미터를 맞추므로 (견종, 성별, 나이, 중성화) 그룹 단위 5겹 교차검증으로 채점한다.

사용(저장소 루트, .venv): python scripts/behavior_postprocess.py
"""
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
import pickle,sys,collections,numpy as np,pandas as pd
sys.path.insert(0,'.')
from src.data.dataset import CLASSES
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
F=pickle.load(open('outputs/behavior_analysis/frames.pkl','rb'))
grp=dict(zip(pd.read_csv('data/splits/tune.csv').video,pd.read_csv('data/splits/tune.csv').group))
V=collections.defaultdict(list)
for f in F: V[(f['cls'],f['video'])].append(f)
keys=list(V); y=np.array([CLASSES.index(c) for c,_ in keys]); g=np.array([grp[v] for _,v in keys])
print('groups',len(set(g)))
L=list(range(13)); EPS=1e-6
def agg(fs,skip=0,geo=False):
    ps=[f['p_yolo'] for f in fs[skip:] if f['p_yolo'] is not None]
    if not ps: return None
    ps=np.array(ps)
    if geo:
        p=np.exp(np.log(ps+EPS).mean(0)); return p/p.sum()
    return ps.mean(0)
def score(P,hold=0.4,name=''):
    yp=np.array([-1 if p is None or p.max()<hold else int(p.argmax()) for p in P])
    dec=yp>=0; cor=(yp==y)
    per=[int(((yp==y)&(y==i)).sum()) for i in L]
    r=dict(acc=round(cor.mean(),3),f1=round(f1_score(y,yp,labels=L,average='macro',zero_division=0),3),dec_acc=round(cor[dec].mean(),3),hold=round(((~dec)&np.array([p is not None for p in P])).mean(),3),correct=int(cor.sum()),wrong=int((dec&~cor).sum()))
    print(f'{name:38s}',r); return r,per
base=[agg(V[k]) for k in keys]
R={}
R['base']=score(base,name='base (mean, all frames)')
R['skip2']=score([agg(V[k],2) for k in keys],name='(a) skip first 2')
R['geo']=score([agg(V[k],0,True) for k in keys],name='(b) geometric mean')
# (c) prior correction: p / mean_pred^alpha, alpha chosen by inner CV on train folds (Macro F1 at hold .4)
gkf=GroupKFold(5)
def prior_adj(P,m,a):
    out=[]
    for p in P:
        if p is None: out.append(None); continue
        q=p/(m**a); out.append(q/q.sum())
    return out
Pc=[None]*len(keys)
for tr,te in gkf.split(np.zeros(len(y)),y,g):
    m=np.mean([base[i] for i in tr if base[i] is not None],0)
    best=max((f1_score(y[tr],[ -1 if q is None or q.max()<.4 else int(q.argmax()) for q in prior_adj([base[i] for i in tr],m,a)],labels=L,average='macro',zero_division=0),a) for a in (0,.25,.5,.75,1.0))[1]
    for i,q in zip(te,prior_adj([base[i] for i in te],m,best)): Pc[i]=q
R['prior']=score(Pc,name='(c) prior correction (group CV)')
# (d) motion features + LR (group CV)
def feats(fs):
    ps=np.array([f['p_yolo'] for f in fs if f['p_yolo'] is not None])
    bs=np.array([f['yolo'] for f in fs if f['yolo'] is not None],float)
    if len(ps)==0: return None
    W,H=fs[0]['size']; cx=(bs[:,0]+bs[:,2]/2)/W; cy=(bs[:,1]+bs[:,3]/2)/H; ar=bs[:,2]/bs[:,3]; area=bs[:,2]*bs[:,3]/(W*H)
    sc=np.sqrt(area).mean()+1e-3
    d=np.hypot(np.diff(cx),np.diff(cy))/sc if len(cx)>1 else np.zeros(1)
    mo=[d.mean(),d.max(),np.std(cx)/sc,np.std(cy)/sc,np.std(ar),np.std(np.log(area+1e-6)),np.abs(np.diff(ar)).mean() if len(ar)>1 else 0, len(ps)/len(fs)]
    return np.concatenate([np.log(ps.mean(0)+EPS),ps.std(0),mo])
X=[feats(V[k]) for k in keys]; ok=np.array([x is not None for x in X])
Xa=np.array([x if x is not None else np.zeros(34) for x in X])
for nm,cols in (('(d1) LR on prob stats only',slice(0,26)),('(d2) LR on prob stats + motion',slice(0,34))):
    Pd=[None]*len(keys)
    for tr,te in gkf.split(Xa,y,g):
        tr=tr[ok[tr]]
        clf=make_pipeline(StandardScaler(),LogisticRegression(C=0.1,max_iter=3000,class_weight='balanced')).fit(Xa[tr][:,cols],y[tr])
        for i,p in zip(te,clf.predict_proba(Xa[te][:,cols])): Pd[i]=p if ok[i] else None
    R[nm]=score(Pd,name=nm)
    for h in (0.3,0.25,0.0): score(Pd,h,name=f'   hold {h}')
for h in (0.3,0.25,0.0): score(base,h,name=f'base hold {h}')
print('per-class correct:'); print('cls         ',' '.join(f'{k[:10]:>10s}' for k in R))
for i,c in enumerate(CLASSES): print(f'{c:12s}',' '.join(f'{R[k][1][i]:10d}' for k in R))
