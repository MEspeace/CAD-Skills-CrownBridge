"""CrownBridge-only CAD-Skills replay in a minimized Bell test window."""
from bench_native import *
from bell_fit import tools, inspect, page, one, fork

def surface(a,s):
    view=canvas(s)
    shell=inspect(a,view[0],[])['chain'][2]
    require(shell[2].startswith('canvas_') and shell[-1]==view[-1],'Unknown CAD canvas')
    return shell

class Trace(Session):
    def __init__(self,folder,hidden=True):
        self.folder=folder
        self.hidden=hidden
        self.scope=None
        self.states={}
        self.last={}
    def call(self,**kw):
        if self.scope and kw.get('do') not in ('inspect','list','page','state') and not kw.get('action')=='read':
            check=super().call(do='inspect',ref=self.scope[0])
            self.log(check)
            require(check['chain'][0][2]==self.scope[2],'Active branch changed')
        reply=super().call(**kw)
        self.log(reply)
        return reply
    def log(self,s):
        status=s['visibility']+'/'+str(s['hasFocus'])
        self.states[status]=self.states.get(status,0)+1
        if 'tree' in s:self.last=s
        if self.hidden:require(status=='hidden/False','Window visibility or focus changed: '+status)
        require('服务器连接丢失' not in str(s.get('tail',''))+str(s.get('dialogs',''))+s.get('page',''),'CAD disconnected')
    def bind(self,branch):
        if '版本和历史：' not in page(self):self.send(c(fork(self),560,guard='fa-code-fork'))
        for _ in range(50):
            p=page(self)
            if '起始\n' in p and 'active-node' in str(tools(self,'labels','version-node active-node')):break
            time.sleep(.15)
        require('版本和历史：testV2.' in p and '\n'+str(branch)+' \n显示操作' in p,'Branch is not active')
        s=self.send(c(fork(self),380,guard='fa-code-fork'))
        self.scope=surface(self,s)
        self.branch=branch
        return s

class NativeBridge(Run):
    pace=1.0
    dimension_end="blur"
    axis_kind=r"(?:面|边线)"
    def emit(self,stage,**kw):
        super().emit(stage,**kw,states=self.con.states.copy())
    def wait(self,pred,label,timeout=12):
        start=now()
        milestone=12
        while not pred(self.s):
            if now()-start>milestone:
                self.emit('waiting',command=label,seconds=round(now()-start,2),state=fail_info(self.s))
                milestone+=20
                if label=='front plane' and milestone==32 and '前视基准面' in dialog(self.s,'CmdSketch') and not confirmable(self.s):
                    before=self.s['tree']
                    self.call(c('#buttonClose',950))
                    require(not self.s['buttons'] and self.s['tree']==before,'Sketch changed')
                    self.call(c('绘制草图',850),c('前视基准面',850))
                    continue
            if now()-start>max(74,timeout):
                raise TimeoutError(label+' '+str([(f[2],f[6],f[7]) for f in self.s['fields'] if 'Number' in f[2]])+' '+fail_info(self.s))
            time.sleep(.125 if now()-start<4 else .42)
            self.call()
        return self.s
    def viewport(self):
        shell=surface(self.con,self.s)
        require(shell[2]==self.con.scope[2],'Different view')
        w,h=shell[-1][2:]
        require(w>=900 and w>1.45*h and h>=360,'Canvas too small')
        self.x,self.y,self.z=int(w/2),int(h/2),h/568
        self.ref=canvas(self.s)[0]
        return shell[3]
    def op(self,kind,x,y,ms=170):
        return action(kind,self.ref,ms,x=round(x),y=round(y),dwell=125)
    def cursor(self,pattern,timeout=4):
        stop=now()+timeout
        while True:
            name=surface(self.con,self.s)[3]
            if re.search(pattern,name,re.I):return name
            if now()>stop:raise RuntimeError('Snap not seen: '+pattern+' / '+name)
            time.sleep(.085)
    def pick(self,x,y):
        self.call(self.op('move',x,y,115))
        self.call(self.op('pick',x,y,310))
    def sketch(self,i):
        name=super().sketch(i)
        s=self.s
        require(fields(s,'dialogCheckbox')[-1][6] and fields(s,'variableInputNumber')[0][7]=='disabled','Circle is not ready')
        self.viewport()
        x,y,z=self.x,self.y,self.z
        cy=y-(round(172*z) if i==3 else 0)
        dx,dy=[(62,-36),(39,-27),(32,-23),(18,8)][i]
        self.call(self.op('hover',x,y,180),self.op('move',x,cy,170))
        self.cursor('centerCircle')
        self.call(self.op('pick',x,cy,480),self.op('move',x+dx*z,cy+dy*z,300),self.op('pick',x+dx*z,cy+dy*z,540))
        def ready(q):
            f=fields(q,'variableInputNumber')
            return len(f)==1 and not f[0][7] and float(f[0][6] or 0)>0 and len(fields(q,'commonInputNumber'))==2
        self.wait(ready,'Bridge circle',5)
        center=[float(v[6]) for v in fields(self.s,'commonInputNumber')]
        if i==3:
            require(15<center[1]<180 and abs(center[0])<1.5,'Pitch calibration failed')
            self.qy=round(y-56*(y-cy)/center[1])
            if center[0]!=0:
                self.call(number(fields(self.s,'commonInputNumber')[0],0,700))
                self.wait(lambda q:abs(float(fields(q,'commonInputNumber')[0][6]))<.001,'X coordinate')
        time.sleep(.36*self.pace)
        self.emit('picked',xy=center,d=float(fields(self.s,'variableInputNumber')[0][6]))
        return name
    def finish_pitch(self):
        sketch=self.s['tree'][-1]
        pitch='D2@'+sketch
        def editor(s):
            return any(v[6]==pitch for v in s['fields']) and not dialog(s,'CmdVariableList')
        def accept(s):
            f=one(fields(s,'variableInputNumber'))
            require(abs(float(f[6])-56)<.01,'Unexpected pitch value')
            ok=one([b for b in inspect(self.con,f[0],[-1,-1,-1])['children'] if 'check-btn' in b[3]])
            self.call(c(ok[0],740,guard='check-btn'))
            self.wait(lambda q:not editor(q),'Pitch editor close')
        # The value editor normally opens at once but was late in runs 5207 and 6301. Escape before
        # it opens drops the dimension and leaves only its preview, so wait, then place it once more.
        for place in (False,True):
            if place:
                self.emit('pitch.place.again')
                self.call(self.op('move',*self.spot,520),self.op('pick',self.spot[0]+2,self.spot[1],1130))
            start=now()
            while not editor(self.s) and now()-start<10:
                time.sleep(.18)
                self.call()
            if editor(self.s):break
        if editor(self.s):accept(self.s)
        require(not fields(self.s,'variableInputNumber'),'Unexpected dimension editor')
        self.call(action('keys',canvas(self.s)[0],500,key='Escape'),c('退出草图',1250))
        self.wait(lambda q:'正在草图' not in q['tail'] and not q['buttons'],'Sketch exit')
        if editor(self.s):accept(self.s)
        self.call(c('#tool-item-CmdVariableList',930))
        self.wait(lambda q:'尺寸管理' in dialog(q,'CmdVariableList'),'Dimension table')
        entries=[v for v in tools(self.con,'labels','@'+sketch) if v[2].startswith('variable-manager__D') and v[2].endswith('@'+sketch)]
        require([v[2].split('__')[-1] for v in entries]==['D1@'+sketch,pitch],'Expected one diameter and one pitch dimension')
        data=[]
        for item in entries:
            children=inspect(self.con,item[0],[])['children']
            data.append(float(one([f for f in children if 'column--evaluation' in f[3]])[4]))
        require(data==[12.,56.],'Incorrect diameter or pitch')
        self.call(c('#buttonClose',710))
        if editor(self.s):accept(self.s)
        self.emit('pitch',mm=56,readback=dict(zip(['D1@'+sketch,pitch],data)))
    def solid(self,i,name):
        self.commit_sent=False
        try:
            super().solid(i,name)
        except TimeoutError:
            # Only reopen an uncommitted preview. Never repeat a dispatched commit.
            cmd='CmdExtrude' if i<2 else 'CmdExtrudeCut'
            if not (native_tree(self.s,2*i+1) and name in dialog(self.s,cmd)
                    and not confirmable(self.s) and not self.commit_sent):raise
            self.emit('reopen.preview',name=name)
            self.call(c('#buttonClose',1200))
            self.wait(lambda q:not q['buttons'] and native_tree(q,2*i+1),'Cancel inactive preview')
            super().solid(i,name)
        if i==0:
            self.call(c('评估',285),c('质量属性',625))
            self.wait(lambda q:'选择当前文档' in q['tail'],'Disc properties')
            self.call(c('选择当前文档',620))
            stop=now()+32
            while now()<stop:
                txt=page(self.con)
                if '体积 =' in txt and 'Z轴 =' in txt:break
                time.sleep(.175)
            m=re.search(r'体积\s*=\s*([\d.]+)',txt)
            require(m and self.mass_scope(txt),'Disc volume missing')
            actual=float(m[1])
            expected=math.pi*(self.plan[0]['diameter_mm']/2)**2*self.plan[1]['depth_mm']
            self.emit('disc.checked',mm3=actual,expected=round(expected,3))
            self.call(c('#buttonClose',420),c('特征',260,nth=0,guard='tab-item'))
            require(abs(actual-expected)<.5,'Disc volume mismatch')
    def call(self,*ops):
        if any(o.get('cmd') in ('tool-item-CmdExtrude','tool-item-CmdExtrudeCut') for o in ops):
            self.commit_sent=False
        if self.s and len(ops)==1 and ops[0].get('cmd')=='buttonConfirm' and any(dialog(self.s,v) for v in ['CmdExtrude','CmdExtrudeCut','CmdCircularPattern']):
            original=self.s['tree']
            cmd=next(v for v in ['CmdExtrude','CmdExtrudeCut','CmdCircularPattern'] if dialog(self.s,v))
            time.sleep(.62*self.pace)
            self.call()
            self.wait(lambda q:confirmable(q) and q['tree']==original and dialog(q,cmd),'Preview not ready')
            self.commit_sent=True
            try:
                return super().call(*ops)
            except RuntimeError as error:
                if str(error).strip()!='当前不可用 确定':raise
                # The extension checks the disabled flag before dispatching this one action.
                self.call()
                self.wait(lambda q:confirmable(q) and q['tree']==original and dialog(q,cmd),'Preview still busy')
                return super().call(*ops)
        if self.s and dialog(self.s,'C') and any(o.get('do')=='number' for o in ops):
            ops=[dict(o,wait=1250) for o in ops]
        if self.s and dialog(self.s,'C') and any(o.get('guard')=='关闭' for o in ops):
            time.sleep(.45*self.pace)

        ops=[dict(o,wait=1620) if o.get('label')=='单向贯穿' else dict(o,wait=1250) if o.get('cmd') in ('tool-item-CmdExtrude','tool-item-CmdExtrudeCut') or o.get('label')=='退出草图' else o for o in ops]
        result=super().call(*ops)
        if any(o.get('cmd')=='tool-item-CmdDimConstraint' for o in ops):
            x,y,z=self.x,self.y,self.z
            px,py=self.spot=x+151*z,(y+self.qy)/2
            require('bg-color23' in one(tools(self.con,'labels','CmdDimConstraint'))[3],'Dimension tool inactive')
            result=self.call(self.op('hover',x,self.qy,330),self.op('move',x,self.qy+1,380),
                self.op('pick',x,self.qy,670),self.op('move',x,y,520),self.op('pick',x,y,770),
                self.op('move',px,py,520),self.op('pick',px+2,py,1130))
        elif any(o.get('label')=='轴' for o in ops):
            self.viewport()
            result=self.call(self.op('pick',self.x-42*self.z,self.y-9*self.z,420))
        return result

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('branch',type=int)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--fit',action='store_true')
    cli.add_argument('--expect-view')
    args=cli.parse_args()
    folder=args.folder
    folder.mkdir(parents=True,exist_ok=False)
    with Trace(folder) as a:
        r=NativeBridge(a,folder,fast=True)
        try:
            if args.expect_view:
                s=a.send()
                a.scope=surface(a,s)
                require(a.scope[2]==args.expect_view,'View ID changed')
                a.branch=args.branch
            else:s=a.bind(args.branch)
            r.emit('bound',branch=a.branch,canvas=a.scope[2])
            s=r.initial()
            require(native_tree(s,0) and s['bodies']==0,'Only start with a blank branch')
            r.run()
            r.check_save()
            if args.fit:
                from bridge_fit import experiment
                experiment(r)
        except Exception as exc:
            r.emit('stopped',error=str(exc)[:520],tree=a.last.get('tree'))
            raise
if __name__=='__main__':main()

