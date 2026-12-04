#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
python3 - <<'PY'
import json, glob
for pat in ['results_small_learned/t1/S4/B6@learned/seed1/controller.jsonl']:
    print('==',pat)
    t0=None
    for line in open(pat,encoding='utf-8'):
        r=json.loads(line); s=r.get('state')
        if not s: continue
        if t0 is None: t0=s['t']
        tr=s['t']-t0
        if 70<=tr<=72:
            print('t_rel',round(tr,1))
            print('sources:', json.dumps(s.get('sources'), default=str)[:1200])
            print('feedback:', {p:{k:fb.get(k) for k in ('degraded','z','residual_ms')} for p,fb in (s.get('feedback') or {}).items()})
            print('fb_u s2-s6:', s.get('links',{}).get('s2-s6',{}).get('fb_u'))
            break
PY
