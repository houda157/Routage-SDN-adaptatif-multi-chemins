#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
python3 - <<'PY'
import json
p='results_small_guard2/t1/S10/B6@learned3/seed1/controller.jsonl'
t0=None
for line in open(p,encoding='utf-8'):
    r=json.loads(line); s=r.get('state')
    if not s: continue
    if t0 is None: t0=s['t']
    tr=s['t']-t0
    if 94<=tr<=97:
        print('--- t_rel',round(tr,1))
        for pr,fb in (s.get('feedback') or {}).items():
            if fb.get('predicted_ms') is not None:
                print(' ',pr,'rtt',round(fb['rtt_p50_ms'],1),'pred',round(fb['predicted_ms'],1),
                      'res',round(fb['residual_ms'],1),'z',round(fb.get('z') or 0,1),
                      'deg',fb.get('degraded'))
        fus={k:v.get('fb_u') for k,v in (s.get('links') or {}).items() if v.get('fb_u')}
        print('  fb_u:',fus)
PY
