"""Scoped controls for native sketch and feature trials in test. All targets are DOM elements."""
import time
from crown import step,require

def n(op='state',target=None,**kw):
    if target is not None:
        if isinstance(target,int):kw['ref']=target
        elif target.startswith('#'):kw['cmd']=target[1:]
        else:kw['label']=target
    return step('native',do=op,**kw)

def batch(*steps):
    return step('native',steps=steps)

def click(target,**kw):return n('click',target,**kw)
def keys(k,ref=None,**kw):return n('keys',ref,key=k,**kw)
def num(ref,v,end='enter',**kw):return n('number',ref,value=v,end=end,**kw)
def panel():return n('page')['page']
def rows_of(group='labels',*words,**kw):
    return n('list',group=group,words=list(words),**kw)['rows']
def dump(rows,coords=False):
    for a in rows:print(a[0],' '.join(str(v) for v in a[1:8] if v!='')[:145],a[-1] if coords else '')
def inspect(t,**kw):
    a=n('inspect',t,**kw);dump(a['chain'][:4]);dump(a['children'])
def summary(s=None):
    if s is None:s=n()
    print('bodies',s.get('bodies'),'tree',s.get('tree',[])[-11:])
    print('dialogs',[(d[0],d[1],d[-1][:350]) for d in s['dialogs'] if 'tooltip' not in d[2]][-5:])
    print('fields',[(v[0],v[2],v[4],v[6],v[7]) for v in s['fields'] if v[6]!='' or v[2]][-14:], 'buttons',s['buttons'])
    print('tail',s['tail'][-155:])
def until(s,cond,attempts=5):
    for i in range(attempts):
        if cond(s):return s
        time.sleep(.23)
        s=n()
    if not cond(s):raise ValueError('界面没有进入目标状态 '+str((s['tree'][-4:],s['buttons'],s['tail'][-200:])))
    return s
def confirm(s=None,**kw):
    if not s:s=n()
    s=until(s,lambda t:any(b[1]=='确定' and not b[2] for b in t['buttons']))
    ids=[b[0] for b in s['buttons'] if b[1]=='确定' and not b[2]]
    require(len(ids)==1,'确定按钮不唯一')
    return click(ids[0],guard='确定',**kw)
def canvas(s=None):
    if s is None:s=n()
    return max(s['canvas'],key=lambda e:e[-1][2]*e[-1][3])
def pick(x,y,s=None,op='pick',**kw):
    target=canvas(s)
    return n(op,target[0],x=x,y=y,**kw)
def sketch():
    s=click('绘制草图')
    require('草图平面' in s['tail'],'需要定位草图')
    s=click('前视基准面')
    require('前视基准面' in s['tail'],'未选平面')
    return confirm(s,wait=1450)

