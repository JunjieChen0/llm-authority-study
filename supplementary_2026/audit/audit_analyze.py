import csv,sys,collections,json
import os
D=os.path.dirname(os.path.abspath(__file__))+'/'
rd=lambda f:{r['audit_id']:r for r in csv.DictReader(open(D+f,encoding='utf-8-sig'))}
r1,r2,key=rd('audit_rating_r1.csv'),rd('audit_rating_r2.csv'),rd('audit_sample_key.csv')
Q=[k for k in next(iter(r1.values())) if k.startswith('Q')]
def kappa(a,b):
    n=len(a); po=sum(x==y for x,y in zip(a,b))/n
    cats=set(a)|set(b); pe=sum((a.count(c)/n)*(b.count(c)/n) for c in cats)
    return po,(po-pe)/(1-pe) if pe<1 else float('nan')
ids=sorted(r1)
out={}
for q in Q:
    a=[r1[i][q] for i in ids]; b=[r2[i][q] for i in ids]
    po,k=kappa(a,b); out[q[:2]]=dict(agree=sum(x==y for x,y in zip(a,b)),kappa=k,dist=dict(collections.Counter(a)))
print(json.dumps(out,indent=0))
# scorer route/value per rule
jobs={key[i]['job_id']:i for i in ids}; sc=collections.defaultdict(dict)
for r in csv.DictReader(open(sys.argv[1])):
    if r['job_id'] in jobs and r['rule'] in('R0e','R2e','R3l'):
        sc[jobs[r['job_id']]][r['rule']]=(r['accepted']=='True',r['route_correct']=='True',r['value_correct']=='True',r['joint_correct']=='True')
S=collections.defaultdict(lambda: collections.Counter())
for i in ids:
    h=r1[i]; s=key[i]['stratum']; hj=h[Q[1]]=='Y' and h[Q[2]]=='Y'
    a3,ro3,v3,j3=sc[i]['R3l']; a0,_,_,j0=sc[i]['R0e']
    S[s]['n']+=1; S[s]['human_joint']+=hj; S[s]['R0e_joint']+=j0; S[s]['R3l_joint']+=j3
    S[s]['Q1Y']+=h[Q[0]]=='Y'; S[s]['Q4Y']+=h[Q[3]]=='Y'
    S[s]['agree_R3l_joint']+=hj==j3; S[s]['agree_R0e_joint']+=hj==j0
    if a3: S[s]['acc_R3l']+=1; S[s]['val_agree_R3l']+= (h[Q[1]]=='Y')==v3
for s in sorted(S): print(s,dict(S[s]))
dis=[(i,key[i]['stratum'],r1[i][Q[1]],r1[i][Q[2]],sc[i]['R3l'],sc[i]['R0e']) for i in ids if (r1[i][Q[1]]=='Y' and r1[i][Q[2]]=='Y')!=sc[i]['R3l'][3]]
for d in dis: print(d)
