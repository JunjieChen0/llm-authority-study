import csv,sys,random
from collections import defaultdict
P=sys.argv[1]; RULES=["R0e","R0l","R1e","R1l","R2e","R2l","R3e","R3l"]
S=defaultdict(dict); meta={}
for r in csv.DictReader(open(P)):
    if r["status"]!="completed" or r["mode"]!="M0_plain": continue
    k=(r["model"],r["task_id"],r["condition"],r["policy"],r["repeat"])
    S[k][r["rule"]]=(r["accepted"]=="True",r["joint_correct"]=="True")
    meta[k]=(r["family"],r["job_id"])
def cls(d):
    a0,j0=d["R0e"]; a2,j2=d["R2e"]; a3,j3=d["R3l"]
    if not j0 and j2: return "A1_rescued_by_first_object"
    if not j2 and j3: return "A2_rescued_by_repair"
    if not a0 and a3 and not j3: return "B_newly_accepted_but_wrong"
    if all(d[r]==d["R0e"] for r in RULES):
        if j0: return "C1_unchanged_correct"
        if a0: return "C2_unchanged_accepted_wrong"
        return "C3_unchanged_rejected"
    return "D_other"
pop=defaultdict(list)
for k,d in S.items(): pop[cls(d)].append(k)
for c in sorted(pop): print(c,len(pop[c]))
rnd=random.Random(20261214)
def strat(keys,n,key_fn,mins=None):
    g=defaultdict(list)
    for k in keys: g[key_fn(k)].append(k)
    alloc={c:0 for c in g}
    for c in g:
        if mins and c in mins: alloc[c]=min(mins[c],len(g[c]))
    rest=n-sum(alloc.values()); tot=sum(len(v) for v in g.values())
    # proportional remainder
    rem={c:len(g[c])/tot*rest for c in g}
    for c in g: alloc[c]+=int(rem[c])
    left=n-sum(alloc.values())
    for c in sorted(g,key=lambda c:-(rem[c]-int(rem[c]))):
        if left==0: break
        if alloc[c]<len(g[c]): alloc[c]+=1; left-=1
    out=[]
    for c in sorted(g): out+=rnd.sample(sorted(g[c]),min(alloc[c],len(g[c])))
    return out
grp=lambda k:(k[0],meta[k][0],k[3])
key={(m,f,p) for m in ("Claude Haiku 5.5","Claude Sonnet 5.5") for f in ("T1","T3") for p in ("binding","boundary")}
plan=[("A1_rescued_by_first_object",50,{c:4 for c in key}),("A2_rescued_by_repair",15,None),
      ("B_newly_accepted_but_wrong",15,None),("C1_unchanged_correct",5,None),
      ("C2_unchanged_accepted_wrong",8,None),("C3_unchanged_rejected",7,None)]
rows=[]
for c,n,mins in plan:
    for k in strat(pop[c],n,grp,mins): rows.append((c,k))
rnd.shuffle(rows)
blind=csv.writer(open(sys.argv[2]+"_blind.csv","w",newline="",encoding="utf-8-sig"))
blind.writerow(["audit_id","job_id","task_id","family","response_text","Q1_intended_answer_identifiable(Y/N/unclear)","Q2_answer_value_correct(Y/N/unclear)","Q3_route_correct(Y/N/unclear)","Q4_would_a_human_accept_as_valid_output(Y/N)","notes","rater"])
keyw=csv.writer(open(sys.argv[2]+"_key.csv","w",newline="",encoding="utf-8-sig"))
keyw.writerow(["audit_id","stratum","model","family","condition","policy","repeat","task_id","job_id"]+[f"{r}_acc" for r in RULES]+[f"{r}_joint" for r in RULES])
for i,(c,k) in enumerate(rows,1):
    aid=f"AUD-{i:03d}"; fam,job=meta[k]; d=S[k]
    blind.writerow([aid,job,k[1],fam,"","","","","","",""])
    keyw.writerow([aid,c,k[0],fam,k[2],k[3],k[4],k[1],job]+[int(d[r][0]) for r in RULES]+[int(d[r][1]) for r in RULES])
from collections import Counter
print(len(rows),Counter(c for c,_ in rows)); print(Counter((c,k[0]) for c,k in rows if c.startswith("A1")))
