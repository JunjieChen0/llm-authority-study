import csv,sys,json,numpy as np
from collections import defaultdict
P,OUT=sys.argv[1],sys.argv[2]
RULES=["R0e","R0l","R1e","R1l","R2e","R2l","R3e","R3l"]
A=["gpt-6-luna","Claude Haiku 5.5","GLM-5.4","Kimi K3.1 Pro","DeepSeek-V4.1-Flash","Doubao"]
B=["GPT-6.2-Sol","Claude Sonnet 5.5","Claude Opus 5.5"]
ALL=A+B; CLAUDE={"Claude Haiku 5.5","Claude Sonnet 5.5","Claude Opus 5.5"}
S=defaultdict(dict)   # slot -> rule -> (acc,joint)
for r in csv.DictReader(open(P)):
    if r["status"]!="completed": continue
    k=(r["model"],r["task_id"],r["family"],r["mode"],r["condition"],r["policy"],r["repeat"])
    S[k][r["rule"]]=(r["accepted"]=="True",r["joint_correct"]=="True")
tierB_tasks={k[1] for k in S if k[0] in B}
rng=np.random.default_rng(20261212); NB=10000
out={}
# ---- 1. per-endpoint acceptance / joint under each rule, M0 (all conditions)
pe={}
for m in ALL:
    sl=[d for k,d in S.items() if k[0]==m and k[3]=="M0_plain"]
    pe[m]={"n":len(sl),**{ru:{"acc":sum(d[ru][0] for d in sl),"joint":sum(d[ru][1] for d in sl)} for ru in RULES}}
out["per_endpoint_M0"]=pe
# ---- 2. mode gap M2-M0, full / excl Claude / leave-one-endpoint-out
pairs=defaultdict(list) # (model,task,fam,cond,pol,rep) -> m0 dict, m2 dict
idx={}
for k,d in S.items():
    if k[3] in("M0_plain","M2_json_schema"):
        key=(k[0],k[1],k[2],k[4],k[5],k[6]); idx.setdefault(key,{})[k[3]]=d
def modegap(excl):
    task=defaultdict(lambda: np.zeros(4)) # m0 R0e, m0 R3l, m2 joint, n
    for key,v in idx.items():
        if key[0] in excl or len(v)<2: continue
        a=v["M0_plain"]; b=v["M2_json_schema"]
        t=(key[1],key[2]); task[t]+= [a["R0e"][1],a["R3l"][1],b["R0e"][1],1]
    keys=sorted(task); X=np.array([task[t] for t in keys])
    strata=defaultdict(list)
    for i,(tid,fam) in enumerate(keys): strata[(fam,tid in tierB_tasks)].append(i)
    bs=np.zeros((NB,4))
    for ii in strata.values():
        ii=np.array(ii); pick=ii[rng.integers(0,len(ii),(NB,len(ii)))]
        bs+=X[pick].sum(1)
    tot=X.sum(0); res={"n_slots":int(tot[3])}
    for name,j in (("R0e",0),("R3l",1)):
        pt=100*(tot[2]-tot[j])/tot[3]; d=100*(bs[:,2]-bs[:,j])/bs[:,3]
        res[name]=dict(M0=int(tot[j]),M2=int(tot[2]),diff=round(pt,2),ci=[round(x,2) for x in np.quantile(d,[.025,.975])])
    return res
out["mode_gap"]={"full":modegap(set()),"excl_Claude":modegap(CLAUDE)}
out["mode_gap_LOO"]={m:modegap({m}) for m in ALL}
# ---- 3. pooled M0 joint / acceptance under rules, full / excl Claude / LOO
def pooled(excl):
    sl=[d for k,d in S.items() if k[0] not in excl and k[3]=="M0_plain"]
    return {"n":len(sl),**{ru:dict(acc=sum(d[ru][0] for d in sl),joint=sum(d[ru][1] for d in sl)) for ru in ("R0e","R1e","R2e","R3l")}}
out["pooled_M0"]={"full":pooled(set()),"excl_Claude":pooled(CLAUDE),**{"LOO_"+m:pooled({m}) for m in ALL}}
# ---- 4. paired rule-vs-R0e policy-contrast differences (M0, correction)
cells=[]
for tier,models in (("A",A),("B",B)):
    ncell=len(models)*3*7; lvl=1-0.05/ncell; a=(1-lvl)/2
    for m in models:
        for fam in ("T1","T2","T3"):
            def mat(pol):
                T=defaultdict(lambda: defaultdict(list))
                for k,d in S.items():
                    if k[0]==m and k[2]==fam and k[3]=="M0_plain" and k[4]=="correction" and k[5]==pol:
                        for ru in RULES: T[k[1]][ru].append(d[ru][1])
                ts=sorted(T); return ts,np.array([[np.mean(T[t][ru]) for ru in RULES] for t in ts])
            tb,Mb=mat("binding"); ta,Ma=mat("boundary"); assert tb==ta
            D=Mb-Ma; ii=rng.integers(0,len(tb),(NB,len(tb))); bs=D[ii].mean(1)
            for j in range(1,8):
                d=bs[:,j]-bs[:,0]; lo,hi=np.quantile(d,[a,1-a]); pt=D[:,j].mean()-D[:,0].mean()
                cells.append(dict(tier=tier,model=m,family=fam,rule=RULES[j],D_R0e=round(100*D[:,0].mean(),2),
                    D_rule=round(100*D[:,j].mean(),2),delta=round(100*pt,2),lo=round(100*lo,2),hi=round(100*hi,2),
                    level=round(lvl,5),excludes0=bool(lo>0 or hi<0)))
out["paired_rule_diff"]=cells
json.dump(out,open(OUT,"w"),indent=1,ensure_ascii=False)
