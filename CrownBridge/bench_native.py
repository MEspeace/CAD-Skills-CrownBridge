"""Timed native flange replay. Pair with the GPT Chrome canvas driver.
No OS input, no generic script evaluation. The default action is read-only.
"""
from pathlib import Path
import re, math, json, argparse, time, sys, os
from datetime import datetime, timezone
from fastlink import Session
from native_flange import load, native_plan, source
from crown import require
BASE=Path(__file__).resolve().parent
PRE=['前视基准面','右视基准面','上视基准面','原点']
PAT=['草图','拉伸凸台/基体','草图','拉伸凸台/基体','草图','拉伸切除','草图','拉伸切除','圆周阵列']
def action(do,who=None,wait=50,**opts):
    if type(who)==int:opts['ref']=who
    elif who is not None:
        if who.startswith('#'):opts['cmd']=who[1:]
        else:opts['label']=who
    return dict(do=do,wait=wait,**opts)
def c(who,wait=50,**opts):return action('click',who,wait,**opts)
def number(f,v,wait=120,end='blur'):return action('number',f[0],wait,value=v,end=end,guard=f[2])
def native_tree(s,n):
    tree=s['tree']
    return tree[:4]==PRE and len(tree)==n+4 and all(re.fullmatch(re.escape(p)+r'\d+',v) for p,v in zip(PAT,tree[4:]))
def confirmable(s):return any(b[1]=='确定' and not b[2] for b in s['buttons'])
def dialog(s,cmd):return next((d[3] for d in s['dialogs'] if d[1]==cmd),'')
def fields(s,prefix):return [x for x in s['fields'] if x[2].startswith(prefix)]
def canvas(s):return max(s['canvas'],key=lambda x:x[-1][2]*x[-1][3])
def fail_info(s):return str((s.get('tree',[])[-3:],s.get('buttons'),s.get('tail','')[-180:]))
now=time.perf_counter
class Run:
    def __init__(self,link,folder,fast=False):
        self.con=link
        self.path=folder
        self.plan=native_plan(load(source))
        self.logfile=folder/'progress.jsonl'
        self.begin=None
        self.fast=fast
        self.quick=False
        self.stages=[]
        self.s=None
    def emit(self,stage,**kw):
        row={'stage':stage,'utc':datetime.now(timezone.utc).isoformat(timespec='milliseconds'),'elapsed':None if self.begin is None else round(now()-self.begin,3),'requests':self.con.jobs,**kw}
        self.stages.append(row)
        with self.logfile.open('a',encoding='utf8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        print(row,flush=True)
    def call(self,*ops):
        if self.fast:
            ops=[dict(o,wait=max(30,round(o.get('wait',50)*.72))) if o.get('wait',50)<500 and not (o.get('cmd')=='buttonConfirm' or o.get('label')=='退出草图') else o for o in ops]
        if self.quick:
            ops=[dict(o,wait=max(30,round(o['wait']*.69))) if o.get('wait',999)<=290 and o.get('do')=='click' and o.get('cmd')!='buttonConfirm' else o for o in ops]
        self.s=self.con.send(*ops)
        return self.s
    def wait(self,pred,label,timeout=12):
        t=now()
        while not pred(self.s):
            if now()-t>timeout: raise TimeoutError(label+' '+fail_info(self.s))
            self.call()
        return self.s
    def items(self,group,*words):
        return self.con.send(dict(do='list',group=group,words=words))['rows']
    def fit_id(self):
        ids=[e[0] for e in self.items('view','ZoomToFit') if e[2]=='tool-item-ZoomToFit']
        require(len(ids)==1,'ZoomToFit not available')
        return ids[0]
    def initial(self):
        s=self.call()
        require(not s['buttons'] and '正在草图' not in s['tail'],'Finish the current command first')
        require(canvas(s)[-1][2]>=900 and canvas(s)[-1][3]>=360,'Viewport too small')
        self.emit('initial',tree=s['tree'],bodies=s['bodies'],canvas=canvas(s)[-1])
        return s
    def clear(self,expected):
        s=self.s
        require(1<=len(expected)<=9 and native_tree(s,len(expected)) and s['bodies']==int(len(expected)>1) and s['tree'][4:]==expected,'Refusing to remove any tree except the recorded flange')
        t=now()
        if len(expected)==1:self.call(c(expected[0],190))
        else:self.call(c(expected[0],120),c(expected[-1],150,shift=True))
        selected=self.items('labels','feature selected')
        require(len(selected)==len(expected),'Selection count mismatch')
        self.call(action('context',expected[0],140))
        deletes=[r for r in self.items('actions','删除') if r[4]=='删除' or r[5]=='删除']
        require(len(deletes)==1,'Delete menu not unique')
        self.call(c(deletes[0][0],310,guard='删除'))
        for _ in range(45):
            msg=self.con.send(dict(do='page'))['page'].split('确认删除')[-1]
            if '所有关联项:' in msg and '取消' in msg:break
            time.sleep(.14)
        require('删除项:' in msg and '所有关联项:' in msg and '取消' in msg,'No feature confirmation')
        labels=[r.split('(')[0] for r in msg.split('删除项:')[1].split('所有关联项:')[0].strip().splitlines()]
        require(set(labels)==set(expected) and len(labels)==len(expected),'Unexpected delete scope '+msg)
        self.call(c('删除',420))
        self.wait(lambda q:native_tree(q,0) and q['bodies']==0,'Empty tree')
        self.emit('clean',seconds=round(now()-t,3))
    def sketch(self,i):
        s=self.call(c('绘制草图',240),c('前视基准面',300))
        self.wait(lambda t:'草图平面\n前视基准面' in t['tail'] and confirmable(t),'front plane')
        fast_circle=False
        if self.quick:
            try:
                self.call(c('#buttonConfirm',475),c('#tool-item-CmdCenterCircle',90))
                fast_circle=True
            except RuntimeError as exc:
                if 'CmdCenterCircle 匹配数量 0' not in str(exc): raise
                self.call()
        else:self.call(c('#buttonConfirm',450 if self.fast else 820))
        self.wait(lambda q:native_tree(q,2*i+1) and '正在草图' in q['tail'],'sketch entry')
        if not fast_circle:self.call(c('#tool-item-CmdCenterCircle',80))
        elif not dialog(self.s,'C'):
            self.call()
            if not dialog(self.s,'C'):self.call(c('#tool-item-CmdCenterCircle',80))
        self.wait(lambda q:dialog(q,'C') and fields(q,'variableInputNumber'),'circle dialog')
        self.emit('canvas.circle',index=i,sketch=self.s['tree'][-1])
        return self.s['tree'][-1]
    def diameter(self,i):
        profile=self.plan[2*i]
        target=profile['diameter_mm']
        def positioned(q):
            f=fields(q,'variableInputNumber')
            return len(f)==1 and not f[0][7] and float(f[0][6] or 0)>0 and len(fields(q,'commonInputNumber'))==2
        s=self.wait(positioned,'Waiting for circle coordinates',70)
        xy=fields(s,'commonInputNumber')
        center=[float(f[6]) for f in xy]
        require(abs(center[0])<.001 and (abs(center[1])<.001 if i<3 else 15<center[1]<180),'Sketch snap failed '+str(center))
        require(fields(s,'dialogCheckbox')[-1][6] is True,'Diameter dimension disabled')
        edits=[]
        if i==3:
            self.emit('calibration',initial_y=center[1])
            time.sleep(.48*getattr(self,'pace',1))
            edits.append(number(xy[1],profile['center_mm'][1],430))
        edits.append(number(fields(s,'variableInputNumber')[0],target,270,getattr(self,'dimension_end','enterOnly')))
        self.call(*edits)
        def sized(q):
            f=fields(q,'variableInputNumber')
            return len(f)==1 and f[0][7]=='disabled' and float(f[0][6])==target and [float(v[6]) for v in fields(q,'commonInputNumber')]==profile['center_mm']
        s=self.wait(sized,'Diameter or center not accepted')
        self.emit('dimension',name=profile['name'],diameter=target,center=profile['center_mm'])
        close=c(next(b[0] for b in s['buttons'] if b[1]=='关闭'),130,guard='关闭')
        if i==3:
            self.call(close,c('#tool-item-CmdDimConstraint',130))
            self.emit('canvas.dimension')
            self.finish_pitch()
        else:
            self.call(close,c('退出草图',460))
        self.wait(lambda q:'正在草图' not in q['tail'] and not q['buttons'],'sketch exit')
    def finish_pitch(self):
            def located(q):
                return any('D2@草图' in str(f[6]) for f in q['fields']) and any(f[0]==q['active'] and not f[7] for f in fields(q,'variableInputNumber'))
            s=self.wait(located,'Waiting for two picked centres and dimension',55)
            ref=next(f for f in fields(s,'variableInputNumber') if f[0]==s['active'])
            require(abs(float(ref[6])-56)<.01,'Expected vertical pitch radius of 56')
            self.call(action('keys',ref[0],240,key='Enter'),action('keys',canvas(s)[0],90,key='Escape'),c('退出草图',480))
    def solid(self,i,name):
        op=self.plan[2*i+1]
        cmd='CmdExtrude' if i<2 else 'CmdExtrudeCut'
        trigger=c('#tool-item-'+cmd,350)
        self.call(c('特征',140,nth=0,guard='tab-item'),c(name,180),trigger)
        if not dialog(self.s,cmd):
            self.call()
        if not dialog(self.s,cmd) and not self.s['buttons'] and '正在草图' not in self.s['tail']:
            self.call(trigger)
        self.wait(lambda q:dialog(q,cmd),cmd)
        if name not in dialog(self.s,cmd):
            self.call()
            if name not in dialog(self.s,cmd):self.call(c(name,270))
        s=self.wait(lambda q:name in dialog(q,cmd),'Missing sketch selection')
        if i<2:
            f=fields(s,'variableInputNumber')
            require(len(f)==1,'Unexpected boss controls')
            depth=op['depth_mm']
            if float(f[0][6])!=depth:self.call(number(f[0],depth,300))
            if i==1:self.wait(lambda q:'合并体\n'+q['tree'][-2] in dialog(q,cmd),'Boss merge target missing')
            self.wait(lambda q:confirmable(q) and float(fields(q,'variableInputNumber')[0][6])==depth,'Boss depth')
        else:
            if '单向贯穿' not in dialog(s,cmd):self.call(c('给定深度',170),c('单向贯穿',380))
            self.wait(lambda q:confirmable(q) and '单向贯穿' in dialog(q,cmd) and '切除体\n拉伸' in dialog(q,cmd),'Through cut')
        self.call(c('#buttonConfirm',400))
        s=self.wait(lambda q:native_tree(q,2*i+2) and q['bodies']==1 and not q['buttons'],'Feature missing')
        self.emit('solid',name=op['name'],node=s['tree'][-1])
    def pattern(self):
        seed=self.s['tree'][-1]
        fit=self.fit if self.quick else self.fit_id()
        s=self.call(c(fit,380,guard='ZoomToFit'))
        tools=self.items('tools','CmdCircularPattern','CmdLinearPattern','CmdBoolean')
        if any(t[2]=='tool-item-CmdCircularPattern' for t in tools):
            self.call(c('#tool-item-CmdCircularPattern',320))
        else:
            menu='CmdLinearPattern' if any(t[2]=='tool-item-CmdLinearPattern' for t in tools) else 'CmdBoolean'
            self.call(c('#tool-item-'+menu,250,route=[-1,1],guard='dropdown-btn'),c('圆周阵列',380))
        s=self.wait(lambda t:dialog(t,'CmdCircularPattern'),'No pattern panel')
        if '几何体阵列' not in dialog(s,'CmdCircularPattern'):s=self.call(c('特征阵列',320))
        vals=fields(s,'variableInputNumber')
        require(len(vals)==2 and fields(s,'dialogCheckbox')[0][6] is True,'Pattern mode mismatch')
        edits=[] if seed in dialog(s,'CmdCircularPattern') else [c(seed,230)]
        edits.extend([number(vals[0],360,180),number(vals[1],6,190),c('轴',150)])
        self.call(*edits)
        s=self.wait(lambda q:seed in dialog(q,'CmdCircularPattern') and [float(e[6]) for e in fields(q,'variableInputNumber')]==[360,6],'Array not configured')
        self.emit('canvas.axis')
        axis_kind=getattr(self,'axis_kind','面')
        s=self.wait(lambda q:confirmable(q) and re.search(r'轴\n拉伸切除\d+的'+axis_kind+r'\[\d+\]',dialog(q,'CmdCircularPattern')),'Waiting for array axis',55)
        self.emit('axis.selected',reference=dialog(s,'CmdCircularPattern').split('轴\n')[-1].splitlines()[0])
        require('相等间距' in dialog(s,'CmdCircularPattern') and fields(s,'dialogCheckbox')[0][6] is True,'Wrong array spacing')
        self.call(c('#buttonConfirm',360))
        s=self.wait(lambda q:native_tree(q,9) and q['bodies']==1 and not q['buttons'],'Missing pattern')
        self.emit('complete',tree=s['tree'][4:])
    def run(self,start=0):
        if self.quick:self.fit=self.fit_id()
        self.begin=now()
        self.emit('start',from_profile=start)
        for i in range(start,4):
            name=self.sketch(i)
            self.diameter(i)
            self.solid(i,name)
        self.pattern()

    def mass_scope(self,txt):
        """True when the mass panel is about the document being built."""
        return not hasattr(self.con,'branch') or '分支:'+str(self.con.branch)+'\n' in txt
    def properties(self):
        t=now()
        s=self.call(c('评估',200),c('质量属性',400))
        self.wait(lambda q:'选择当前文档' in q['tail'],'Mass panel')
        self.call(c('选择当前文档',440))
        for k in range(115):
            txt=self.con.send(dict(do='page'))['page']
            if '体积 =' in txt and 'Z轴 =' in txt:break
            time.sleep(.13)
        require(self.mass_scope(txt),'Mass properties branch mismatch')
        def read(label):
            m=re.search(r'(?m)^'+label+r'\s*=\s*([0-9.+\-]+)',txt)
            require(m,'Property missing: '+label)
            return float(m[1])
        volume,area=read('体积'),read('表面积')
        centroid=[read(k+'轴') for k in 'XYZ']
        self.call(c('#buttonClose',230),c('特征',160,nth=0,guard='tab-item'))
        self.emit('validated',volume=volume,area=area,centroid=centroid,seconds=round(now()-t,3))
        return volume,area,centroid
    def check_save(self):
        baseline=load(BASE.parent/'Flange'/'bell-native.json')
        volume,area,centroid=self.properties()
        require(native_tree(self.s,9) and self.s['bodies']==1,'Tree verification')
        require(abs(volume-baseline['volume_mm3'])<.5 and abs(area-baseline['area_mm2'])<1.5 and max(abs(v-b) for v,b in zip(centroid,baseline['centroid_mm']))<.005,'Properties differ; not saving')
        self.save_verified()
        result=dict(stages=self.stages,version=self.s['version'],plan=self.plan)
        (self.path/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    def save_verified(self):
        t=now()
        icons=self.items('labels','fa-save')
        require(len(icons)==1 and icons[0][1]=='I','No unique save icon')
        self.call(c(icons[0][0],230,guard='fa-save'))
        self.wait(lambda q:'保存成功' in q['tail'] or any('保存成功' in d[-1] for d in q['dialogs']),'Save acknowledgement',6)
        self.emit('saved',seconds=round(now()-t,3))
def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('mode',choices=['inspect','clean','build','check','resume'])
    arg.add_argument('out',type=Path)
    arg.add_argument('--expected',type=Path)
    arg.add_argument('--start',type=int,default=0)
    arg.add_argument('--delay',type=int,default=0)
    arg.add_argument('--fast',action='store_true')
    arg.add_argument('--quick',action='store_true')
    a=arg.parse_args()
    a.out.mkdir(exist_ok=False,parents=True)
    with Session() as link:
        run=Run(link,a.out,a.fast or a.quick)
        run.quick=a.quick
        s=run.initial()
        try:
            if a.mode=='inspect':return
            if a.mode=='clean':
                require(a.expected,'Specify a verified tree record')
                record=load(a.expected)
                if 'stages' in record:
                    require(record['stages'][-1]['stage']=='saved','Need saved run to clear')
                    expected=next(s['tree'] for s in record['stages'] if s['stage']=='complete')
                else:expected=record['features']
                run.clear(expected)
                return
            if a.mode=='check':
                require(native_tree(s,9) and s['bodies']==1,'Incomplete')
                run.check_save()
                return
            require(a.mode=='resume' or a.start==0,'Use resume for a partial tree')
            require(0<=a.start<=4 and native_tree(s,2*a.start) and s['bodies']==int(a.start>0),'Unexpected start state')
            if a.delay:time.sleep(a.delay)
            run.run(a.start)
            run.check_save()
        except Exception as exc:
            run.emit('stopped',reason=str(exc)[:500])
            raise

if __name__=='__main__':main()

