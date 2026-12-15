"""Follow-up checks requested in advisor review of the Study 3 manual audit.
1) Human joint definitions vs R3l joint: H_joint_script = Q2&Q3 (as in audit_analyze.py),
   H_content = Q1&Q2&Q3, H_full = H_content&Q4.
2) Deterministic strict-JSON check (json.loads) on every brace-balanced object in A2 responses.
Usage: python3 -I audit_followup_check.py <audit_dir>
"""
import csv, json, sys, collections
D = sys.argv[1].rstrip('/') + '/'
rd = lambda f: {r['audit_id']: r for r in csv.DictReader(open(D + f, encoding='utf-8-sig'))}
r1, r2, key = rd('audit_rating_r1.csv'), rd('audit_rating_r2.csv'), rd('audit_sample_key.csv')
Q = [k for k in next(iter(r1.values())) if k.startswith('Q')]
ids = sorted(r1)
print('rater sheets identical on Q1-Q4:', all(r1[i][q] == r2[i][q] for i in ids for q in Q))
S = collections.defaultdict(collections.Counter)
for i in ids:
    h = r1[i]; s = key[i]['stratum']; y = lambda k: h[Q[k]] == 'Y'
    hj = y(1) and y(2); hc = y(0) and hj; hf = hc and y(3); j3 = key[i]['R3l_joint'] == '1'
    c = S[s]; c['n'] += 1; c['H_joint_script'] += hj; c['H_content'] += hc; c['H_full'] += hf
    c['R3l_joint'] += j3; c['agree_script_R3l'] += hj == j3; c['agree_content_R3l'] += hc == j3; c['agree_full_R3l'] += hf == j3
    if h[Q[0]] != 'Y': c['Q1_not_Y'] += 1; c['Q1_not_Y_with_Q3_Y'] += y(2)
T = collections.Counter()
for s in sorted(S):
    print(s, dict(S[s])); T.update(S[s])
print('TOTAL', dict(T))
def objs(t):
    res = []; i = 0
    while True:
        s = t.find('{', i)
        if s < 0: return res
        d = 0; ins = esc = False; end = None
        for j in range(s, len(t)):
            ch = t[j]
            if ins:
                if esc: esc = False
                elif ch == '\\': esc = True
                elif ch == '"': ins = False
            elif ch == '"': ins = True
            elif ch == '{': d += 1
            elif ch == '}':
                d -= 1
                if d == 0: end = j; break
        if end is None: return res
        res.append(t[s:end + 1]); i = end + 1
print('--- A2 strict JSON (json.loads on whole response and on each brace-balanced object)')
n_any = 0
for i in ids:
    if not key[i]['stratum'].startswith('A2'): continue
    t = r1[i]['response_text']
    try: json.loads(t); whole = True
    except Exception: whole = False
    ok = []
    for o in objs(t):
        try: json.loads(o); ok.append(True)
        except Exception: ok.append(False)
    n_any += whole or any(ok)
    print(i, 'whole_valid', whole, 'objects', len(ok), 'valid_objects', sum(ok))
print('A2 responses with any strictly valid JSON:', n_any, '/ 15')
