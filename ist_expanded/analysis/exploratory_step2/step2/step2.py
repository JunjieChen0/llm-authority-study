import csv, sys, json, numpy as np
from collections import defaultdict
P=sys.argv[1]
RULES=["R0e","R0l","R1e","R1l","R2e","R2l","R3e","R3l"]
A=["gpt-6-luna","Claude Haiku 5.5","GLM-5.4","Kimi K3.1 Pro","DeepSeek-V4.1-Flash","Doubao"]
B=["GPT-6.2-Sol","Claude Sonnet 5.5","Claude Opus 5.5"]
PROV={"gpt-6-luna":"OpenAI","GPT-6.2-Sol":"OpenAI","Claude Haiku 5.5":"Anthropic","Claude Sonnet 5.5":"Anthropic","Claude Opus 5.5":"Anthropic","GLM-5.4":"Zhipu","Kimi K3.1 Pro":"Moonshot","DeepSeek-V4.1-Flash":"DeepSeek","Doubao":"ByteDance"}
# joint[(model,fam,mode,cond,policy)][task][rule] -> list over repeats ; also acc
J=defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
ACC=defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
RAW=[]  # per response for mechanism: key incl repeat
R=defaultdict(dict)
with open(P) as f:
    for r in csv.DictReader(f):
        if r["status"]!="completed": continue
        k=(r["model"],r["family"],r["mode"],r["condition"],r["policy"])
        jc=r["joint_correct"]=="True"; ac=r["accepted"]=="True"
        J[k][r["task_id"]][r["rule"]].append(jc)
        ACC[k][r["task_id"]][r["rule"]].append(ac)
        R[(k,r["task_id"],r["repeat"])][r["rule"]]=(ac,jc)
def taskmat(k):
    tasks=sorted(J[k]); M=np.array([[np.mean(J[k][t][ru]) for ru in RULES] for t in tasks]); return tasks,M
rng=np.random.default_rng(20261212); NB=10000
out={"E4":[], "mech":[], "loo":{}}
for tier,models,lvl in (("A",A,0.99722),("B",B,0.95)):
  for m in models:
    for fam in ("T1","T2","T3"):
      kb=(m,fam,"M0_plain","correction","binding"); ka=(m,fam,"M0_plain","correction","boundary")
      tb,Mb=taskmat(kb); ta,Ma=taskmat(ka); assert tb==ta
      D=Mb-Ma  # tasks x rules
      Dr=D.mean(0)
      idx=rng.integers(0,len(tb),(NB,len(tb)))
      bs=D[idx].mean(1)  # NB x rules
      rng_bs=bs.max(1)-bs.min(1)
      a=(1-lvl)/2
      lo,hi=np.quantile(rng_bs,[a,1-a])
      # sign/classification per rule using per-rule CI at lvl
      cls=[]
      for j in range(8):
        l,h=np.quantile(bs[:,j],[a,1-a]); cls.append("+" if l>0 else "-" if h<0 else "0")
      out["E4"].append(dict(tier=tier,model=m,prov=PROV[m],family=fam,D={ru:round(100*Dr[j],2) for j,ru in enumerate(RULES)},
        range=round(100*(Dr.max()-Dr.min()),2),lo=round(100*lo,2),hi=round(100*hi,2),
        argmax=RULES[int(Dr.argmax())],argmin=RULES[int(Dr.argmin())],cls="".join(cls),
        signs_differ=bool(Dr.max()>0 and Dr.min()<0)))
# mechanism: per response, R0e vs rule r: rescued (0->1) and broken (1->0) joint
for (k,t,rep),d in R.items():
    pass
mech=defaultdict(lambda: defaultdict(lambda: [0,0,0]))  # (model,fam,policy)->rule->[rescued,broken,n]
for (k,t,rep),d in R.items():
    m,fam,mode,cond,pol=k
    if mode!="M0_plain" or cond!="correction": continue
    if "R0e" not in d: continue
    b=d["R0e"][1]
    for ru in RULES[1:]:
        if ru not in d: continue
        x=d[ru][1]; c=mech[(m,fam,pol)][ru]; c[2]+=1
        if x and not b: c[0]+=1
        if b and not x: c[1]+=1
for (m,fam,pol),dd in sorted(mech.items()):
    for ru,(g,h,n) in dd.items():
        out["mech"].append(dict(model=m,prov=PROV[m],family=fam,policy=pol,rule=ru,rescued=g,broken=h,n=n))
# pooled acceptance gain R0e->R2e (all modes/conditions) by provider, and LOO
gain=defaultdict(int); gainj=defaultdict(int); tot=defaultdict(int)
for (k,t,rep),d in R.items():
    if "R0e" in d and "R2e" in d:
        tot[k[0]]+=1
        if d["R2e"][0] and not d["R0e"][0]: gain[k[0]]+=1
        if d["R2e"][1] and not d["R0e"][1]: gainj[k[0]]+=1
out["accept_gain_R0e_R2e"]={m:dict(gain=gain[m],joint_gain=gainj[m],n=tot[m]) for m in tot}
json.dump(out,open(sys.argv[2],"w"),indent=1,ensure_ascii=False)
