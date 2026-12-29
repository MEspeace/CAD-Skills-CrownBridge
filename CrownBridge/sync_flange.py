"""Replay the native CAD-Skills Flange on the connected test document."""
import argparse, json, sys, time
from pathlib import Path
from replay import load, plan, require, read_values, ready, step, select, settle, primitive

def uncheck_keep():
    path=[-1,-1,-1,2,0,0]
    def checked():
        tag,cls,_,tip,*_=step('describe',name='目标',path=path)['chain'][0][0]
        require(tag=='LABEL' and tip=='保留工具','保留工具控件已变化')
        return cls
    cls=checked()
    if 'is-checked' in cls:
        step('field',name='目标',path=path,signature=cls)
        require('is-checked' not in checked(),'未取消保留工具')

def fields(s):
    txt=s['dialogText'].rsplit('\n布尔运算\n',1)[-1]
    return txt.split('相交\n')[-1].split('应用')[0].splitlines()

def boolean(mode,base,tool):
    name={'add':'合并','cut':'减去'}[mode]
    s=settle(select('布尔运算'),lambda q:q['dialog'] and name in q['dialogText'])
    require(s['dialog'] and s['bodies']==2 and name in s['dialogText'],'需要双实体布尔命令')
    previous=s['features']
    if mode=='add':
        select(base)
        s=select(tool)
        require(fields(s)==['工具',base,'×',tool,'×'],'合并工具不匹配 '+str(fields(s)))
    else:
        s=settle(select('减去'),lambda q:'目标' in fields(q))
        require('目标' in fields(s),'未切换到减去')
        uncheck_keep()
        s=settle(select(tool),lambda q:tool in fields(q))
        require(fields(s)[:3]==['工具',tool,'×'],'减去工具未选中 '+str(fields(s)))
        select('目标')
        s=select(base)
        require(fields(s)==['工具',tool,'×','目标',base,'×','保留工具'],'减去目标不匹配 '+str(fields(s)))
    for attempt in range(4):
        try:
            result=step('boolean',name=name)
            break
        except RuntimeError as error:
            if str(error)!='不可确认' or attempt==3: raise
            time.sleep(.65)
            current=step()
            require(current['dialog'] and fields(current)==fields(s),'确认前选择发生变化')
    result=settle(result,lambda q:q['bodies']==1 and not q['dialog'])
    diff=[n for n in result['features'] if n not in previous and n.startswith('布尔运算')]
    require(not result['dialog'] and result['bodies']==1 and len(diff)==1,'布尔结果不一致 '+str(result))
    return diff[0]

def cutter(row):
    if row['source'] not in ('Bolt','BoltCircle'):return row
    v=row['values']
    # Overshoot both end faces to avoid coincident cutter / target faces.
    return dict(row,values=dict(v,Z坐标=v['Z坐标']-1,高度=v['高度']+2))

def send(rows,start=0,pending=False,stop=None):
    require([r['source'] for r in rows]==['Disc','Hub','Passage','Bolt']+['BoltCircle']*5,'仅适用 five 的法兰记录')
    require([r['mode'] for r in rows]==['base','add']+['cut']*7 and all(r['tool']=='圆柱体' for r in rows),'法兰工序不匹配')
    require(0<=start<len(rows) and (not pending or start>0),'起始工序有误')
    from bell_result import feature_tab
    state=feature_tab()
    history=state['features'][:]
    require(state['version'] in ('0.4.0','0.4.1','0.5.0','0.5.1','0.5.2','0.5.3','0.6.0','0.6.1','0.7.9'),'需要 0.4.0 扩展')
    require(state['bodies']==int(start>0)+int(pending),'实体数与起始进度不符')
    tool=history.pop() if pending else None
    require(not pending or tool.startswith('圆柱体'),'缺少待处理圆柱')
    types=['圆柱体']+['圆柱体','布尔运算']*(start-1) if start else []
    require(len(history)==len(types) and all(n.startswith(t) for n,t in zip(history,types)),'特征顺序与指定进度不匹配')
    for i in range(start,stop or len(rows)):
        row=cutter(rows[i])
        if not pending:
            tool=primitive(row,True)
        pending=False
        before=ready()
        require(before['features']==history+[tool],'特征发生变化')
        if i:
            result=boolean(row['mode'],history[-1],tool)
            history.extend((tool,result))
        else:
            history.append(tool)
        after=ready()
        require(after['bodies']==1 and after['features']==history,'树与记录不符')
        print(json.dumps(dict(i=i,source=row['source'],values=row['values'],tool=tool,feature=history[-1],bodies=after['bodies']),ensure_ascii=False),flush=True)

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('file')
    a.add_argument('--start',type=int,default=0)
    a.add_argument('--pending',action='store_true')
    a.add_argument('--stop',type=int)
    opts=a.parse_args()
    send(plan(load(opts.file)),opts.start,opts.pending,opts.stop)
    if opts.stop is None:
        from bell_result import save_test
        print(save_test())

