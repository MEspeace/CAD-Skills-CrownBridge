"""Replay native/FeaturePlan.cs output. This adapter never opens the source part."""
import argparse,json,math,time
from pathlib import Path
from crown import step,number,require

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def model_steps(model,count=None):
    """Consume model.json measured dimensions (always mm, even when unit is in)."""
    d=model['dimensions']
    seq=[x for x in model['features'] if not x.endswith('Sketch')]
    out=[]
    span=0
    def emit(name,tool,mode,depth,x=0,y=0,z=0,**kw):
        nonlocal span
        if mode=='add': span=max(span,depth)
        out.append(dict(source=name,tool=tool,mode=mode if out else 'base',
                        values={'X坐标':x,'Y坐标':y,'Z坐标':z,'高度':depth,**kw}))
    for name in seq:
        def dim(key):
            return number(d[key+'@'+name+'Sketch'],True)
        def depth(key):
            return number(d[key+'@'+name],True)
        def disc(dia,h,mode='add',x=0,y=0):
            emit(name,'圆柱体',mode,h,x,y,半径=dia/2)
        if name in ('Journal','Shoulder','Collar','Hub'):
            dia,key={'Journal':('JournalDia','Overall'),'Shoulder':('ShoulderDia','ShoulderReach'),
                     'Collar':('CollarDia','CollarLength'),'Hub':('HubDia','TotalDepth')}[name]
            disc(dim(dia),depth(key))
        elif name=='Base':
            h=depth('Thickness')
            if 'Outside@BaseSketch' in d: disc(dim('Outside'),h)
            else: emit(name,'长方体','add',h,长度=dim('Length'),宽度=dim('Width'))
        elif name=='Cavity':
            emit(name,'长方体','cut',depth('CavityDepth'),长度=dim('CavityLength'),宽度=dim('CavityWidth'))
        elif name=='BoreCut':
            disc(dim('CentralDia'),span,'cut')
        elif name in ('MountCut','Recess'):
            seat=name=='Recess'
            x=dim('RecessX' if seat else 'PitchX')/2
            y=dim('RecessY' if seat else 'PitchY')/2
            for i,j in [(1,1),(1,-1),(-1,1),(-1,-1)]:
                disc(dim('RecessDia' if seat else 'MountDia'),depth('SeatDepth') if seat else span,'cut',i*x,j*y)
        elif name=='BoltCut':
            disc(dim('BoltDia'),span,'cut',0,dim('BoltRadius'))
        elif name=='BoltCircle':
            require(type(count)==int and 2<=count<=512,'本地 model.json 未记录阵列数，请传 --jobs 或 --count')
            r=d['BoltRadius@BoltCutSketch']
            for i in range(1,count):
                a=2*math.pi*i/count
                disc(d['BoltDia@BoltCutSketch'],span,'cut',round(-r*math.sin(a),10),round(r*math.cos(a),10))
        else: raise ValueError('没有映射的本地特征 '+name)
    return out

def plan(doc,count=None):
    rows=doc['steps'] if doc.get('schema')=='bell-replay/1' else model_steps(doc,count)
    require(0<len(rows)<=1024,'工序数量无效')
    for i,row in enumerate(rows):
        require(row['mode'] in (('add','cut') if i else ('base',)),'工序类型错误')
        require(row['tool'] in ('长方体','圆柱体') and row['source'],'缺少工序来源或工具')
        axes={'X坐标','Y坐标','Z坐标'}
        require(set(row['values'])==axes|{'高度'}|({'半径'} if row['tool']=='圆柱体' else {'长度','宽度'}),'字段不完整')
        for key,v in row['values'].items(): number(v,key not in axes)
    return rows

def ready():
    s=step()
    require(s['mm'] and s['bodies']>=0 and not s['dialog'],'模型未就绪或有活动命令')
    require(s['bodies'] or not s['features'],'特征树尚未恢复')
    return s

def select(name):
    return step('select',name=name)

def settle(s,test):
    for i in range(4):
        if test(s): break
        time.sleep(.35)
        s=step()
    return s

def open_tool(s,tool):
    alt={'圆柱体':'长方体','长方体':'圆柱体'}[tool]
    if tool not in s['tools']:
        require(alt in s['tools'],'工具栏缺少基础实体')
        menu=step('menu',name=alt)
        require(tool in menu['tools'],'工具菜单未展开')
    s=settle(select(tool), lambda q:q['dialog'] and tool in q['dialogText'] and q['fields'])
    require(s['dialog'] and tool in s['dialogText'],'没有打开目标对话框')
    return s

def read_values(s):
    return {x['label']:float(x['value']) for x in s['fields']}

def dialog_matches(values,received):
    # CrownCAD formats coordinate fields to two decimal places on blur.
    # Send the original value, compare only its displayed representation.
    return set(values)==set(received) and all(
        x==received[k] or (k.endswith('坐标') and round(x,2)==received[k])
        for k,x in values.items())

def primitive(row,apply=False):
    before=ready()
    if apply:
        require(before['bodies']==(0 if row['mode']=='base' else 1),'目标文档状态不符')
    s=open_tool(before,row['tool'])
    own=True
    try:
        if 'X坐标' not in [x['label'] for x in s['fields']]:
            s=settle(select('点坐标'),lambda q: any(x['label']=='X坐标' for x in q['fields']))
        v=row['values']
        require(set(v)==set(x['label'] for x in s['fields']),'参数框与本地命令不符')
        s=step('write',values=v)
        require(s['dialog'] and dialog_matches(v,read_values(s)),'网页输入值不一致')
        if apply:
            own=False
            after=settle(step('commit',expect=read_values(s)),lambda q:not q['dialog'] and q['bodies']==before['bodies']+1)
            require(not after['dialog'] and after['bodies']==before['bodies']+1,'创建后状态不明，请先检查特征树')
            diff=[f for f in after['features'] if f not in before['features'] and f.startswith(row['tool'])]
            require(len(diff)==1,'未识别新特征，停止后续操作')
            return diff[0]
        return read_values(s)
    finally:
        if own:
            after=settle(step('cancel'),lambda q:not q['dialog'] and q['bodies']==before['bodies'])
            require(not after['dialog'] and after['bodies']==before['bodies'] and after['features']==before['features'],'关闭预览后未恢复原状态')

def combine(mode,base,tool):
    from sync_flange import boolean
    return boolean(mode,base,tool)

def replay(rows,apply=False):
    if apply:
        s=ready()
        require(s['version'] in ('0.4.0','0.4.1','0.5.0','0.5.1','0.5.2','0.5.3','0.6.0','0.6.1','0.7.9') and s['bodies']==0 and not s['features'],'提交只允许 0.4.0 的空文档')
    for i,row in enumerate(rows):
        result=primitive(row,apply)
        if apply:
            base=result if not i else combine(row['mode'],base,result)
        yield dict(index=i,source=row['source'],mode=row['mode'],result=base if apply else result,submitted=apply)

def main():
    a=argparse.ArgumentParser()
    a.add_argument('action',choices=['status','plan','preview','apply'])
    a.add_argument('file',nargs='?')
    a.add_argument('--count',type=int)
    a.add_argument('--jobs')
    a.add_argument('--index',type=int)
    opts=a.parse_args()
    def show(x): print(json.dumps(x,ensure_ascii=False,indent=2),flush=True)
    if opts.action=='status': return show(step())
    require(opts.file,'需要 model.json 或 bell-replay/1 文件')
    doc=load(opts.file)
    count=opts.count
    if opts.jobs:
        match=[j for j in load(opts.jobs) if j['id']==doc['id'] and j.get('sourceHash')==doc.get('sourceHash')]
        require(len(match)==1,'本地任务必须唯一匹配')
        nums={s['mm'].get('count') for s in match[0]['states']}
        require(len(nums)==1,'不同配置的阵列数不同，请指定 --count')
        count=nums.pop()
        if count is not None:
            require(float(count).is_integer(),'阵列数需要整数')
            count=int(count)
    rows=plan(doc,count)
    if opts.action=='plan': return show({'schema':'bell-replay/1','steps':rows})
    if opts.index is not None:
        require(opts.action=='preview' and 0<=opts.index<len(rows),'仅预览允许指定工序')
        rows=[rows[opts.index]]
    for result in replay(rows,opts.action=='apply'): show(result)

if __name__=='__main__': main()

