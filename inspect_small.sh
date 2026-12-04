#!/bin/bash
cd '/mnt/c/Users/HP/rx project/rx-split-d160'
d=results_small_learned/t1/S11/B6@learned/seed1
echo '--- predictor ---'
grep -E 'predictor|learned_' "$d/config.yaml"
echo '--- progress ---'
tail -n 4 results_small_learned/small.log
echo '--- samples with prediction ---'
python3 - <<'PY'
import json
p='results_small_learned/t1/S11/B6@learned/seed1/controller.jsonl'
t0=None; n=0; deg=0; shown=0
for line in open(p,encoding='utf-8'):
    r=json.loads(line); s=r.get('state')
    if not s: continue
    if t0 is None: t0=s['t']
    for pair,fb in (s.get('feedback') or {}).items():
        if fb.get('predicted_ms') is not None:
            n+=1
            if fb.get('degraded'): deg+=1
            if shown<8:
                print(round(s['t']-t0,1), pair, 'rtt',round(fb['rtt_p50_ms'],1),
                      'pred',round(fb['predicted_ms'],1),'res',round(fb['residual_ms'],1),
                      'z',round(fb.get('z') or 0,2),'deg',fb.get('degraded'),'why',fb.get('why'))
                shown+=1
print('judged windows',n,'degraded',deg)
PY
