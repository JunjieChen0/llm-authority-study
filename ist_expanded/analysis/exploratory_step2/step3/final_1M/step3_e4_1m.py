# A-27: E4 paired rule-vs-R0e policy-contrast differences, 1,000,000 bootstrap resamples,
# batched, one deterministic RNG stream per cell: default_rng([20261212, tier, model_index, family_index]).
import csv,sys,json,numpy as np
from collections import defaultdict
P,OUT=sys.argv[1],sys.argv[2]
RULES=["R0e","R0l","R1e","R1l","R2e","R2l","R3e","R3l"]
A=["gpt-6-luna","Claude Haiku 5.5","GLM-5.4","Kimi K3.1 Pro","DeepSeek-V4.1-Flash","Doubao"]
B=["GPT-6.2-Sol","Claude Sonnet 5.5","Claude Opus 5.5"]
FAM=["T1","T2","T3"]; NB=1_000_000; BATCH=10_000
T=defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
for r in csv.DictReader(open(P)):
    if r["status"]!="completed" or r["mode"]!="M0_plain" or r["condition"]!="correction": continue
    T[(r["model"],r["family"],r["policy"])][r["task_id"]][r["rule"]].append(r["joint_correct"]=="True")
def mat(k):
    ts=sorted(T[k]); return ts,np.array([[np.mean(T[k][t][ru]) for ru in RULES] for t in ts])
rows=[]
for ti,(tier,models) in enumerate((("A",A),("B",B))):
    ncmp=len(models)*len(FAM)*7; lvl=1-0.05/ncmp; a=(1-lvl)/2
    for mi,m in enumerate(models):
        for fi,fam in enumerate(FAM):
            tb,Mb=mat((m,fam,"binding")); ta,Ma=mat((m,fam,"boundary")); assert tb==ta
            D=Mb-Ma; I=D[:,1:]-D[:,[0]]; n=len(tb)
            rng=np.random.default_rng([20261212,ti,mi,fi])
            bs=np.empty((NB,7))
            for s in range(0,NB,BATCH):
                bs[s:s+BATCH]=I[rng.integers(0,n,(BATCH,n))].mean(1)
            q=np.quantile(bs,[a,1-a],axis=0)
            # Monte Carlo check: endpoints in 10 disjoint chunks of 100,000
            ch=np.array([np.quantile(bs[c*100_000:(c+1)*100_000],[a,1-a],axis=0) for c in range(10)])
            for j in range(7):
                lo,hi=q[:,j]
                rows.append(dict(tier=tier,model=m,family=fam,rule=RULES[j+1],n_tasks=n,
                    D_R0e=round(100*D[:,0].mean(),2),D_rule=round(100*D[:,j+1].mean(),2),
                    I=round(100*I[:,j].mean(),2),lo=round(100*lo,2),hi=round(100*hi,2),
                    level=lvl,tail_per_side=round(NB*a,1),
                    lo_chunk_sd=round(100*ch[:,0,j].std(ddof=1),3),hi_chunk_sd=round(100*ch[:,1,j].std(ddof=1),3),
                    excludes0=bool(lo>0 or hi<0)))
json.dump(rows,open(OUT+".json","w"),indent=1)
w=csv.DictWriter(open(OUT+".csv","w"),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
