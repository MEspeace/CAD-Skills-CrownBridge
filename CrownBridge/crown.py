"""CrownBridge command transport. Units mm. One local part at a time."""
import json, math, sys, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def require(condition, message):
    if not condition:
        raise ValueError(message)

def number(v, positive=False):
    require(type(v) in (int,float) and math.isfinite(v) and abs(v)<=10000 and (not positive or v>0), f"尺寸越界 {v}")
    return v

def step(action='read', **kw):
    req = json.dumps(dict(action=action, **kw), allow_nan=False)
    p = subprocess.run(['node', str(ROOT/'bridge.cjs'), 'step', req], capture_output=True, encoding='utf8',timeout=85)
    if not p.stdout.strip():
        raise RuntimeError(p.stderr.strip())
    s = json.loads(p.stdout)
    if not s.get('ok'):
        raise RuntimeError(s.get('error'))
    require(s.get('version') in ('0.2.0','0.3.0','0.3.1','0.4.0','0.4.1','0.5.0','0.5.1','0.5.2','0.5.3','0.6.0','0.6.1','0.7.9'),'请重新加载扩展及 CAD 页')
    if action=='read' and s['version']=='0.5.0' and s.get('mm') and not s.get('dialog'):
        live=step('native',do='state')
        tree=live.get('tree',[])
        if tree[:4]==['前视基准面','右视基准面','上视基准面','原点'] and live['bodies']==s['bodies']:
            s['features']=tree[4:]
    return s

