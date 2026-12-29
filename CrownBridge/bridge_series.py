"""Timed, isolated replays in the minimized Bell test window. No OS input."""
from bridge_only import NativeBridge, Trace, surface
from bench_native import *
from bell_fit import page, fork, one, tools, inspect
from bridge_fit import experiment

LOSS='服务器连接丢失'
READ={'list','inspect','page','state'}

class Disconnected(RuntimeError):pass

class Background(Trace):
    def __init__(self,folder,pace=.45):
        super().__init__(folder,True)
        self.pace=pace
        self.instance=None
        self.ticks=0
        self.epoch=0
        self.reconnects=0
        self.phase='prepare'
    def call(self,**kw):
        readonly=kw.get('do') in READ or kw.get('action')=='read'
        if not readonly:
            kw['scope']={'hidden':self.hidden, 'view':self.scope[2] if self.scope else None}
        try:
            s=Session.call(self,**kw)
        except RuntimeError as err:
            if 'CAD disconnected' in str(err):raise Disconnected(LOSS) from err
            raise
        require(s.get('version') in ('0.5.2','0.5.3','0.6.0','0.6.1','0.7.9') and s.get('instance'),'Reload CrownBridge first')
        if self.instance and s['instance']!=self.instance:raise Disconnected('Document was reloaded')
        self.instance=s['instance']
        self.ticks=s['frameTicks']
        self.epoch=s['saveEpoch']
        if LOSS in str(s.get('tail',''))+str(s.get('dialogs',''))+s.get('page','') or LOSS in str(s.get('info',[])):
            raise Disconnected(LOSS)
        self.log(s)
        return s
    def speed(self,o):
        if not self.scope or o['do'] in READ or self.phase=='prepare':return o
        if 'wait' not in o:return o
        ms=o['wait']
        floor=55
        if o['do']=='number':floor=95
        if o.get('label') in ['单向贯穿','退出草图']:floor=285
        if o.get('cmd')=='buttonConfirm':floor=190
        if o.get('cmd') in ['tool-item-CmdExtrude','tool-item-CmdExtrudeCut']:floor=250
        # Wait for the initial cut direction BEFORE changing the end condition.
        if o.get('cmd')=='tool-item-CmdExtrudeCut':floor=1170
        if o.get('label')=='单向贯穿':floor=1430
        if o.get('do') in ('move','hover','pick'):floor=78
        # Dimension pick/placement must span multiple CAD frames even at the
        # shortest requested pacing. Do not place a second reference dimension.
        if o.get('do') in ('move','hover','pick') and self.last.get('tree') and len(self.last['tree'])==11:
            floor=max(floor,round(ms*.44))
        if o.get('guard')=='编辑特征':floor=320
        if o.get('guard')=='计算':floor=260
        if o.get('label')=='圆柱体':floor=210
        if o.get('do')=='context':floor=115
        if o.get('guard')=='ZoomToFit':floor=320
        if o.get('label')=='轴':floor=100
        if o.get('label')=='选择当前文档':floor=175
        if o.get('cmd')=='tool-item-CmdDimConstraint':floor=340
        if o.get('cmd')=='tool-item-CmdVariableList':floor=245
        if o.get('guard')=='fa-save':floor=100
        res=dict(o,wait=max(floor,round(ms*self.pace)))
        if 'dwell' in o:res['dwell']=max(88,round(o['dwell']*self.pace))
        return res
    def send(self,*ops):
        return super().send(*(self.speed(o) for o in ops))
    def recover(self):
        # Called only after the CAD service itself reports a loss. Reload exactly its iframe.
        # No duplicate modelling command is dispatched, even for uncertain commits.
        s=Session.call(self,do='state')
        require(s['visibility']=='hidden' and not s['hasFocus'] and LOSS in s['tail'],'No confirmed CAD outage')
        old=s['instance']
        result=Session.call(self,action='recover',instance=old)
        require(result.get('reloading'),'No reload acknowledgement')
        self.reconnects+=1
        self.scope=None
        self.instance=None
        self.phase='prepare'
        time.sleep(1.3)
        self.ready()
        require(self.instance!=old,'Still on disconnected document')
    def ready(self):
        stop=now()+70
        while now()<stop:
            try:
                s=self.send()
                if s['tree'][:4]==PRE and s['bodies']>=0 and s['canvas'] and canvas(s)[-1][2]>=900 and not re.search(r'打开模型|正在构建场景|正在加载',s['tail']):
                    return s
            except RuntimeError as err:
                if '等待模型就绪' not in str(err):raise
            time.sleep(.32)
        raise TimeoutError('CAD not ready')
    def history(self):
        if '版本和历史：' not in page(self):self.send(c(fork(self),425,guard='fa-code-fork'))
        for i in range(110):
            p=page(self)
            if '版本和历史：testV2.' in p and '起始\n' in p and tools(self,'labels','version-node active-node'):return p
            if i==34 and '版本和历史：testV2.' in p and '起始\n' not in p:
                self.send(c(fork(self),400,guard='fa-code-fork'),c(fork(self),760,guard='fa-code-fork'))
            time.sleep(.15)
        raise TimeoutError('No version history')
    def prepare(self,branch,existing=False):
        self.phase='prepare'
        self.scope=None
        s=self.ready()
        require(not s['buttons'] and '正在草图' not in s['tail'],'Active command. No change made.')
        p=self.history()
        if not existing:
            require(not re.search(r'(?m)^'+str(branch)+r' *$',p),'Branch already exists')
            rid=tools(self,'labels','node-name')[-1][0]
            self.send(action('context',rid,250,guard='起始'))
            item=one(tools(self,'actions','创建新分支'))
            s=self.send(c(item[0],420,guard='创建新分支'))
            require('创建分支' in s['dialogs'][-1][3],'No branch prompt')
            f=one([v for v in s['fields'] if v[3]=='form-control' and not v[6]])
            s=self.send(action('number',f[0],260,value=branch,end='blur',guard='form-control'))
            require(any(v[0]==f[0] and v[6]==str(branch) for v in s['fields']) and confirmable(s),'Branch name mismatch')
            self.send(c(one([b for b in s['buttons'] if b[1]=='确定'])[0],1100,guard='确定'))
            self.ready()
            p=self.history()
        require('\n'+str(branch)+' \n显示操作' in p,'Unexpected active branch')
        s=self.send(c(fork(self),360,guard='fa-code-fork'))
        require(native_tree(s,0) and s['bodies']==0 and not s['buttons'],'Only empty branches')
        self.branch=branch
        self.scope=surface(self,s)
        z=one([x for x in tools(self,'view','ZoomToFit') if x[2]=='tool-item-ZoomToFit'])
        self.send(action('keys',canvas(s)[0],690,key='7',ctrl=True),c(z[0],460,guard='ZoomToFit'))
        self.phase='model'

class Timed(NativeBridge):
    def __init__(self,con,folder):
        super().__init__(con,folder,True)
        self.pace=con.pace
    def emit(self,stage,**kwargs):
        super().emit(stage,frames=self.con.ticks,**kwargs)
        if stage=='canvas.circle':
            # The view continues to rotate after the command panel opens.
            time.sleep(.61)
    def diameter(self,i):
        if i<3:
            xy=fields(self.s,'commonInputNumber')
            pos=[float(v[6]) for v in xy]
            require(len(xy)==2 and max(map(abs,pos))<20,'Unexpected sketch origin')
            edits=[number(f,0,540) for f in xy if float(f[6])!=0]
            if edits:
                self.call(*edits)
                self.wait(lambda q:[float(f[6]) for f in fields(q,'commonInputNumber')]==[0,0],'Center')
                self.emit('recenter',initial=pos)
        super().diameter(i)
    def wait(self,pred,label,timeout=12):
        start=now()
        if label=='Boss merge target missing' and not pred(self.s):
            target=self.s['tree'][-2]
            require(native_tree(self.s,3) and self.s['bodies']==1 and '合并体' in dialog(self.s,'CmdExtrude'),'Ambiguous merge target')
            boxes=[v for v in tools(self.con,'panels','自动拾取') if v[1]=='LABEL']
            if len(boxes)==1 and 'is-checked' in boxes[0][3]:
                self.call(c(boxes[0][0],300,guard='自动拾取'))
            if '合并体\n拉伸' not in dialog(self.s,'CmdExtrude'):
                self.call(c('合并体',210),c(target,410))
                self.emit('merge.selection',target=target)
        while not pred(self.s):
            limit=33 if label in ['Boss merge target missing','Boss depth','Through cut','Feature missing','Preview not ready'] else min(max(12,timeout),23)
            if now()-start>limit:
                raise TimeoutError(label+' '+fail_info(self.s))
            time.sleep(.064 if now()-start<2 else .19)
            self.call()
        return self.s
    def history_check(self,expected,*,after_reload=False):
        a=self.con
        p=a.history()
        tag='\n'+str(a.branch)+' \n'
        require(tag in p,'Branch changed during save')
        if p.split(tag)[1].startswith('显示操作'):
            active=one(tools(a,'labels','version-node active-node'))
            op=one([v for v in inspect(a,active[0],[])['children'] if v[5]=='显示操作'])
            a.send(c(op[0],360,guard='显示操作'))
        stop=now()+7
        while now()<stop:
            p=page(a).split(tag)[-1]
            events=re.findall(r'(?m)^创建特征：\s*([^\n]+)',p)
            # For a completed pair, a creation log alone cannot confirm the
            # reset. Require the three newer cylinder edits on this fresh branch.
            edits=re.findall(r'(?m)^编辑特征：\s*([^\n]+)',p.split('创建特征：')[0])
            reset_ok=after_reload or len(expected)!=10 or edits==[expected[-1]]*3
            if reset_ok and events[:len(expected)]==list(reversed(expected)):break
            time.sleep(.2)
        else:raise RuntimeError('History does not confirm features')
        self.call(c(fork(a),300,guard='fa-code-fork'))
        if self.s['tree'][4:]!=expected:
            require(after_reload and self.s['tree']==PRE and self.s['bodies']==len(expected)-8,'Feature tree changed')
            # Hidden reload may leave virtualized rows unrendered. Verify the
            # server log and the number of reserved rows. Do not edit by index.
            wrapper=one([x for x in tools(a,'labels','virtual-scroller-wrapper') if x[3]=='virtual-scroller-wrapper'])
            row=tools(a,'tree','feature-item')[0]
            require(row[-1][-1]>0 and abs(wrapper[-1][-1]/row[-1][-1]-len(expected))<.01,'Virtual tree size changed')
        return events[:len(expected)]
    def persist(self):
        started=now()
        a=self.con
        s=self.call()
        require(s['bodies'] in (1,2) and not s['buttons'] and '正在草图' not in s['tail'],'Incomplete command')
        expected=s['tree'][4:]
        icon=one(tools(a,'labels','fa-save'))
        epoch=a.epoch
        was_visible='保存成功' in s['tail']
        s=self.call(c(icon[0],230,guard='fa-save'))
        deadline=now()+2.25
        while True:
            if a.epoch>epoch or (not was_visible and '保存成功' in s['tail']):
                method='new_ack'
                break
            if now()>deadline:
                self.history_check(expected)
                method='history'
                break
            time.sleep(.09)
            s=self.call()
        self.emit('persist',method=method,old_epoch=epoch,new_epoch=a.epoch,seconds=round(now()-started,3),nodes=len(expected))
    def save_verified(self):
        t=now()
        self.persist()
        self.emit('saved',seconds=round(now()-t,3))
    def full(self):
        a=self.con
        s=self.initial()
        require(native_tree(s,0) and s['bodies']==0,'Only blank part')
        self.emit('bound',branch=a.branch,pace=a.pace)
        self.run()
        self.check_save()
        a.phase='fit'
        experiment(self)
        completed=self.stages[-1]
        require(completed['stage']=='fit.saved' and completed['bodies']==2,'No fit result')
        return completed

def series(folder,branches,paces,first_exists=False):
    require(len(paces)==len(branches) and len(set(branches))==len(branches) and
            all(1<=i<=9999 for i in branches) and all(.20<=p<=1 for p in paces),'Check branches or pacing')
    folder.mkdir(exist_ok=False,parents=True)
    summary=[]
    with Background(folder) as a:
        for i,(branch,pace) in enumerate(zip(branches,paces)):
            out=folder/str(branch)
            out.mkdir()
            a.folder=out
            a.pace=pace
            r=Timed(a,out)
            offset=a.jobs
            start=now()
            try:
                a.prepare(branch,first_exists and i==0)
                prep=round(now()-start,3)
                print('READY',branch,prep,flush=True)
                end=r.full()
                def stage(k):return one([v for v in r.stages if v['stage']==k])
                saves=[v['method'] for v in r.stages if v['stage']=='persist']
                require(len(saves)==2 and len(a.states)==1 and 'hidden/False' in a.states,'Invalid conditions')
                result=dict(branch=branch,pace=pace,setup=prep,flange=stage('complete')['elapsed'],
                            checked_saved=stage('saved')['elapsed'],cylinder=stage('fit.cylinder')['seconds'],
                            fit=end['seconds'],total=end['elapsed'],save_methods=saves,requests=a.jobs-offset,
                            seconds_including_setup=round(now()-start,3),reconnections=a.reconnects)
                summary.append(result)
                (folder/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
                print('PASS',result,flush=True)
            except Exception as exc:
                r.emit('stopped',reason=str(exc)[:330],branch=branch)
                if isinstance(exc,Disconnected):
                    before=next((t.get('tree') for t in reversed(r.stages) if t['stage'] in ('fit.cylinder','complete')),None)
                    a.recover()
                    s=a.send()
                    r.emit('reconnected',tree=s['tree'],bodies=s['bodies'])
                    if before and a.branch==branch:
                        a.scope=surface(a,s)
                        rows=r.history_check(before,after_reload=True)
                        r.emit('confirmed_after_recovery',branch=branch,rows=rows,bodies=s['bodies'])
                        # Exclude the interrupted sample. Start the next independent
                        # trial, never replay a command that might have committed.
                        if i+1<len(branches):continue
                raise
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('branches',type=int,nargs='+')
    parser.add_argument('--paces',type=float,nargs='+',default=[.32])
    parser.add_argument('--first-exists',action='store_true')
    args=parser.parse_args()
    series(args.folder,args.branches,args.paces if len(args.paces)>1 else args.paces*len(args.branches),args.first_exists)

