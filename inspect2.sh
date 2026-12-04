#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
python3 - <<'PY'
import json
p='results_small_learned/t1/S11/B6@learned/seed1/controller.jsonl'
st=[]
for line in open(p,encoding='utf-8'):
    r=json.loads(line); s=r.get('state')
    if s: st.append(s)
t0=st[0]['t']
print('state keys:', sorted(st[len(st)//2].keys()))
for s in st:
    tr=s['t']-t0
    if 68<=tr<=72:
        print('--- t_rel', round(tr,1))
        print('flows:', [(f.get('src'), f.get('path')) for f in s['flows'].values()])
        for lid in ('s2-s6','s6-s2','s1-s6','s6-s1','s3-s6','s4-s6'):
            lk=s['links'].get(lid,{})
            print(' ', lid, {k: lk.get(k) for k in ('util','fb_u','delay_ms','q')})
        print('fb_degraded:', s.get('fb_degraded'))
        print('feedback:')
        for pr,fb in (s.get('feedback') or {}).items():
            print('  ', pr, {k: fb.get(k) for k in ('degraded','z','residual_ms','why')})
        break
PY
