"""Replay a CAD-Skills flange, save named parts and build native Bell mates."""
from bridge_series import Background,Timed,Session,Disconnected,now,require,tools,inspect,one,canvas,surface,page,dialog,fields,confirmable,action,c,number,native_tree
from native_flange import source,load,native_plan,verify_plan
from bell_fit import insert_on_branch, fork
from pathlib import Path
from contextlib import contextmanager
import re,time,json,argparse

def configured_document():
    settings=Path(__file__).resolve().parent/'extension'/'target.json'
    if settings.is_file():
        return json.loads(settings.read_text(encoding='utf8'))['document']
    return None

TEST=configured_document()

class Link(Background):
    def __init__(self,out,pace):
        super().__init__(out,pace)
        self.hidden=False

    def history(self):
        if '版本和历史：' not in page(self):self.send(c(fork(self),390,guard='fa-code-fork'))
        end=now()+125
        while now()<end:
            p=page(self)
            if '版本和历史：testV2.' in p and '起始\n' in p and 'Loading...' not in p and tools(self,'labels','version-node active-node'):return p
            time.sleep(.36)
        raise TimeoutError('Branch list not ready')

class SourceRun(Timed):
    def axis_empty(self):
        return '轴\n角度' in dialog(self.s,'CmdCircularPattern') and not confirmable(self.s)
    def reselect_axis(self):
        """Retry only while the axis field is empty. Never replace a selection."""
        a=self.con
        old=a.phase
        a.phase='prepare'
        tries=[]
        try:
            # The first offset is the verified one; the others stay close to it.
            for dx,dy in [(-42,-9),(-38,-11),(-45,-6)]:
                if not self.axis_empty():break
                self.viewport()
                self.call(action('keys',self.ref,920,key='7',ctrl=True),c(self.fit_id(),800,guard='ZoomToFit'))
                self.call()
                if not self.axis_empty():break
                self.viewport()
                x,y=self.x+dx*self.z,self.y+dy*self.z
                self.call(c('轴',300),self.op('move',x,y,280),self.op('pick',x,y,520))
                stop=now()+1.5
                while self.axis_empty() and now()<stop:
                    time.sleep(.2)
                    self.call()
                tries.append(dict(at=[dx,dy],empty=self.axis_empty()))
        finally:a.phase=old
        if tries:self.emit('axis.reselected',canvas=canvas(self.s)[-1],tries=tries)
    def wait(self,pred,label,timeout=12):
        if label=='Waiting for array axis' and not pred(self.s):
            time.sleep(.45)
            self.call()
            self.reselect_axis()
            found=re.search(r'轴\n([^\n]+的(?:面|边线)\[\d+\])',dialog(self.s,'CmdCircularPattern'))
            require(not found or re.match(r'拉伸切除\d+的',found[1]),'Wrong array axis '+(found[1] if found else ''))
        return super().wait(pred,label,timeout)
    def history_check(self,expected,*,after_reload=False):
        # This pipeline creates one cylinder and never edits its radius for test cuts.
        if len(expected)==10:
            require(expected[-1].startswith('圆柱体') and self.s['tree'][4:]==expected and self.s['bodies']==2,'Unexpected pair')
            after_reload=True
        return super().history_check(expected,after_reload=after_reload)

class Trial:
    def __init__(self,a,out,branch,plan,catalog_first=False):
        self.a=a
        self.catalog_first=catalog_first
        self.reloaded=False
        self.r=SourceRun(a,out)
        self.r.plan=plan
        self.id=branch
        self.asm='法兰装配-'+str(branch)
        self.drawing='视图-'+str(branch)
        self.names=['法兰-D144-'+str(branch),'圆柱-D41.9-'+str(branch)]
        self.s=None
    def mark(self,stage,**kw):
        self.r.emit(stage,branch=self.id,**kw)
        return self.r.stages[-1]['elapsed']
    def send(self,*ops):
        self.s=self.a.send(*ops)
        return self.s
    @contextmanager
    def paced(self):
        """Use the pacing already proven on the flange. Only for steps that poll their result."""
        old=self.a.phase
        self.a.phase='assembly'
        try:yield
        finally:self.a.phase=old
    def rows(self,group,*words):
        return tools(self.a,group,*words)
    def wait(self,pred,label,seconds=30):
        t=now()
        while not pred(self.s):
            if now()-t>seconds:raise TimeoutError(label+' '+self.s['tail'][-230:])
            time.sleep(.17 if now()-t<3 else .42)
            self.send()
        return self.s
    def button(self,title,delay=400):
        ref=one([b[0] for b in self.s['buttons'] if b[1]==title and not b[2]])
        return self.send(c(ref,delay,guard=title))
    def model(self):
        a,r=self.a,self.r
        a.prepare(self.id)
        s=r.initial()
        require(s['doc']==TEST and native_tree(s,0) and s['bodies']==0,'Need a new empty test branch')
        self.mark('bound',scope=a.scope[2])
        r.run()
        r.check_save()
        a.phase='fit'
        t=now()
        s=insert_on_branch(a,r.call(),r.s['tree'][4:])
        r.s=s
        self.mark('cylinder',seconds=round(now()-t,3),tree=s['tree'][4:],bodies=s['bodies'])
        r.persist()
        a.phase='prepare'
        self.send()
        self.mark('pair_saved')
    def start_split(self):
        a=self.a
        require(self.s['doc']==TEST and self.s['bodies']==2 and not self.s['buttons'],'Need complete source')
        header=one([r for r in self.rows('labels','entity-title') if r[3]=='entity-title' and any(v[5]=='实体: 2' for v in inspect(a,r[0],[])['children'])])
        self.send(action('context',header[0],360,guard='entity-title'),c('保存实体',800))
        self.wait(lambda s:'自动命名' in dialog(s,'CmdSaveEntity') and '暂无数据' not in dialog(s,'CmdSaveEntity'),'entity list')
    def name_split(self):
        s=self.button('自动命名',440)
        defaults=[v[5] for v in self.rows('panels','span-text') if v[3]=='span-text']
        require(len(defaults)==2 and defaults[0].startswith('圆周阵列') and defaults[1].startswith('圆柱体'),'Entity order changed')
        mode='native'
        if s.get('commitBodyName'):
            for old,name in zip(defaults,self.names):
                cell=one([r for r in self.rows('panels',old) if r[3]=='span-text' and r[5]==old])
                s=self.send(action('double',cell[0],230,guard=old))
                f=one([r for r in s['fields'] if 'input-text' in r[3] and r[6]==old])
                self.send(action('cadName',f[0],280,guard='input-text',value=name))
                self.wait(lambda s:name in dialog(s,'CmdSaveEntity'),'Name edit did not commit',4)
            mode='semantic'
        s=self.send(action('cadName',one(fields(self.s,'dialogInputText'))[0],400,guard='dialogInputText',value=self.asm))
        label=one([r for r in self.rows('panels','生成装配文档') if r[1]=='LABEL'])
        require('is-checked' in label[3] and all(f[6] is True for f in s['fields'][:2]) and
                'GB_装配' in dialog(s,'CmdSaveEntity') and one(fields(s,'dialogInputText'))[6]==self.asm and confirmable(s),'Save settings')
        names=[v[5] for v in self.rows('panels','span-text') if v[3]=='span-text']
        require(names==(self.names if mode=='semantic' else defaults),'Name readback')
        self.semantic=mode=='semantic'
        self.mark('names',mode=mode,labels=self.names,table=names,assembly=self.asm)
    def commit_split(self):
        self.button('确定',840)
        s=self.wait(lambda s:not s['buttons'] and not dialog(s,'CmdSaveEntity') and '实体保存中' not in s['tail'],'Save Bodies',115)
        require(s['bodies']==2 and not re.search('失败|已存在|覆盖',s['tail']),'Save Bodies failure')
        self.mark('parts',receipt=s['tail'][-130:])
    def change(self,pred,label,seconds=145):
        self.a.scope=None
        end=now()+seconds
        while now()<end:
            try:
                s=self.send()
                if (s['canvas'] and canvas(s)[-1][2]>=900 and not re.search('正在加载|正在构建场景|打开模型',s['tail']) and pred(s)):
                    self.a.scope=surface(self.a,s)
                    return s
            except RuntimeError as e:
                if '等待模型就绪' not in str(e):raise
            time.sleep(.43)
        raise TimeoutError(label+' '+self.s['tail'][-170:])
    def home(self):
        a=self.a
        a.phase='prepare'
        s=self.change(lambda s:True,'Bridge ready')
        require(not s['buttons'] and '正在草图' not in s['tail'],'Active command')
        if s['doc']==TEST:return
        tab=[r for r in self.rows('labels','tab-'+TEST) if r[2]=='tab-'+TEST]
        a.scope=None
        if tab:
            self.send(c(one(tab)[0],600,guard='tab-'+TEST))
        else:
            require(a.call(action='openKnown',allowVisible=True,instance=s['instance'],target='test')['opening']=='test','Route refused')
            a.instance=None
            time.sleep(1.6)
        self.change(lambda s:s['doc']==TEST and s['bodies']>=0,'Test part')
    def reload_source(self):
        """Reload the CAD frame on the source part, once per round. The extension
        cannot route to any other document, and open tabs do not survive."""
        require(not self.reloaded,'Only one catalog reload per round')
        s=self.send()
        require(not s['buttons'] and '正在草图' not in s['tail'],'Close commands first')
        old=s['instance']
        require(self.a.call(action='openKnown',allowVisible=True,instance=old,target='test')['opening']=='test','Catalog refresh refused')
        self.reloaded=True
        self.a.scope=None
        self.a.instance=None
        time.sleep(1.7)
        self.change(lambda s:s['instance']!=old and s['doc']==TEST and s['bodies']==2,'Refresh assembly list',195)
    def refresh_catalog(self):
        self.reload_source()
        self.mark('catalog_ready',view=self.a.scope[2])
    def new_drawing(self):
        self.a.scope=None
        s=self.send(dict(do='documents'))
        self.wait(lambda s:'新建文档' in str(s['dialogs']),'New document')
        self.send(c('零件',320))
        k=one([v for v in self.rows('labels','工程图') if v[5]=='工程图' and not v[3] and v[1]=='SPAN'])
        self.send(c(k[0],780,guard='工程图'))
        s=self.wait(lambda s:'GB_A0' in str(s['dialogs']),'Drawing template')
        f=one([v for v in s['fields'] if v[3]=='form-control' and v[6].startswith('工程图')])
        s=self.send(action('cadName',f[0],370,value=self.drawing,guard='form-control'))
        require(any(f[6]==self.drawing for f in s['fields']) and s['fields'][-1][6] is False,'Drawing name or open mode')
        self.button('创建',750)
        s=self.change(lambda s:s['doc']!=TEST and '图纸1' in page(self.a) and self.drawing in page(self.a),'Open drawing')
        self.draw_id=s['doc']
        self.mark('drawing',doc=s['doc'],name=self.drawing)
    def open_picker(self):
        require(self.s['doc']==self.draw_id and not self.s['buttons'],'Wrong drawing')
        rows=self.rows('tools','DrawingStandardThreeViews')
        if not rows:
            base=one([v for v in self.rows('tools','DrawingModelView') if v[2].startswith('tool-item-')])
            arrow=inspect(self.a,base[0],[-1,1])['chain'][0]
            self.send(c(arrow[0],310,guard='dropdown-btn'))
            self.send(c('标准三视图',650))
        else:
            self.send(c(one(rows)[0],650,guard='DrawingStandardThreeViews'))
        if '当前项目' not in str(self.s['dialogs']) and any(b[1]=='浏览' for b in self.s['buttons']):self.button('浏览')
        self.wait(lambda s:'当前项目' in str(s['dialogs']),'Project picker')
        k=one([q for q in self.rows('panels','装配') if q[5]=='装配' and q[2].startswith('dialogTabSpan')])
        if 'active-tab' not in k[3]:self.send(c(k[0],650,guard='装配'))
    def search(self,seconds=12):
        """Read-only. Return the row of the exact assembly name, or None when time is up."""
        f=one(fields(self.s,'dialogInputSearch'))
        start=now()
        self.mark('catalog.query',name=self.asm,after_reload=self.reloaded)
        self.send(action('documentSearch',f[0],260,value=self.asm,guard='dialogInputSearch'))
        while True:
            spans=[]
            if one(fields(self.s,'dialogInputSearch'))[6]==self.asm:
                spans=[v for v in self.rows('panels',self.asm) if v[1]=='SPAN' and v[4]==self.asm]
            if len(spans)==1:
                rows=self.rows('panels','doc-element-content')
                # Several rows may be the list before filtering, whose nodes can be reused.
                # Accept them only after the wait used so far, and only the exact name's own row.
                if len(rows)>1:
                    rows=[v for v in inspect(self.a,spans[0][0],[])['chain'] if 'doc-element-content' in v[3].split()] if now()-start>=1 else []
                if len(rows)==1:
                    self.mark('catalog.match',name=self.asm,after_reload=self.reloaded,seconds=round(now()-start,3))
                    return rows[0]
            if now()-start>seconds:
                self.mark('catalog.absent',name=self.asm,after_reload=self.reloaded,exact=len(spans))
                return None
            time.sleep(.17 if now()-start<3 else .42)
            self.send()
    def close_picker(self):
        """Leave the command without confirming it, then check that no view exists."""
        for _ in range(2):
            if not self.s['buttons']:break
            ref=one([b[0] for b in self.s['buttons'] if b[1]=='关闭' and not b[2]])
            self.send(c(ref,400,guard='关闭'))
            self.wait(lambda s:ref not in [b[0] for b in s['buttons']],'Close project picker',10)
        require(not self.s['buttons'] and '当前项目' not in str(self.s['dialogs']) and '工程图视图1' not in page(self.a),'Project picker did not close cleanly')
    def picker(self):
        self.open_picker()
        while not (row:=self.search()):
            if self.reloaded:
                raise TimeoutError('Assembly '+self.asm+' is not listed after one reload. '+self.drawing+' has no views; do not repeat Save Bodies')
            self.close_picker()
            self.reload_source()
            self.mark('catalog.reload',view=self.a.scope[2])
            # A reload drops every open tab, so the first drawing cannot be reached again.
            # It stays in the project without views.
            self.drawing+='-2'
            self.new_drawing()
            self.open_picker()
        if self.catalog_first:self.mark('catalog_ready',view=self.a.scope[2])
        self.send(c(row[0],800,guard='doc-element-content'))
        self.wait(lambda s:confirmable(s) and self.asm+' 主分支' in str(s['dialogs']),'Assembly reference')
        self.button('确定',850)
        self.wait(lambda s:all('工程图视图'+i in page(self.a) for i in '123'),'Three views',95)
        if self.s['buttons']:
            self.button('关闭',200)
            self.wait(lambda s:not s['buttons'],'Close three views',10)
        self.mark('views',assembly=self.asm)
    def jump(self,again=False):
        require(self.s['doc']==self.draw_id and not self.s['buttons'] and self.asm in page(self.a),'Wrong drawing')
        refs=self.rows('labels','工程图视图1')
        row=one([v for v in refs if v[5]=='工程图视图1' or v[4]=='工程图视图1'])
        self.send(action('context',row[0],120,guard='工程图视图1'))
        self.wait(lambda s:len(self.rows('actions','跳转装配'))==1,'Jump menu',5)
        k=one(self.rows('actions','跳转装配'))
        self.a.scope=None
        self.send(c(k[0],700,guard='跳转装配'))
        s=self.change(lambda s:s['doc'] not in (TEST,self.draw_id) and '实例(2)' in s['tail'] and '\n'+self.asm+'\n前视基准面' in page(self.a),'Open '+self.asm)
        if again:require(s['doc']==self.asm_id,'Different assembly')
        else:
            self.asm_id=s['doc']
            require('距离1' not in s['tail'] and '同轴心1' not in s['tail'],'Already assembled')
        self.view(1)
        self.pick(22,-15)
        self.wait(lambda s:len(self.a.send({'do':'assemblyInfo'})['instances'])==2,'Two visible components')
        pair=self.pair()
        self.send(self.bg())
        names=[r[1] for r in pair]
        if again:require(names==self.refs,'Assembly references changed')
        self.refs=names
        self.mark('reopened' if again else 'opened',doc=self.asm_id,instances=pair)
    def view(self,n):
        ref=canvas(self.s)[0]
        fit=one([v[0] for v in self.rows('view','ZoomToFit') if v[2]=='tool-item-ZoomToFit'])
        self.send(action('keys',ref,880,key=str(n),ctrl=True),c(fit,800,guard='ZoomToFit'))
    def point(self,x,y,op='pick',delay=420):
        cv=canvas(self.s)
        w,h=cv[-1][-2:]
        require(w>=900 and h>=360 and w>1.5*h,'Viewport')
        return action(op,cv[0],delay,x=int(w/2)+round(x*h/568),y=int(h/2)+round(y*h/568))
    def bg(self):
        return self.point(365,110,delay=250)
    def pick(self,x,y):
        return self.send(self.point(x,y,'move',280),self.point(x,y,'pick',575))
    def steady(self,seconds=5):
        """Wait until two consecutive reads report the same canvas rectangle."""
        stop=now()+seconds
        old=canvas(self.s)[-1]
        while now()<stop:
            time.sleep(.15)
            new=canvas(self.send())[-1]
            if new==old:return
            old=new
        raise TimeoutError('Canvas is still resizing '+str(old))
    def selected(self):
        return [r for r in dialog(self.s,'CmdMate').splitlines() if '@' in r]
    def choose(self,refs,index,candidates,view):
        """Pick refs[index]. Retry misses only; stop on any other reference."""
        before,want=refs[:index],refs[:index+1]
        tries=[]
        def note(stage):
            self.mark(stage,want=refs[index],got=self.selected(),view=view,canvas=canvas(self.s)[-1],tries=tries)
        for again in (False,True):
            if again:
                self.view(view)
                self.steady()
            for n,at in enumerate(candidates):
                # A late reply to the previous pick may have arrived by now.
                if self.selected()==before:
                    self.pick(*at)
                    # Give a slow reply time to land before trying another point.
                    stop=now()+(4 if n+1==len(candidates) else 1.5)
                    while self.selected()==before and now()<stop:
                        time.sleep(.2)
                        self.send()
                    tries.append(dict(at=list(at),refit=again,got=self.selected()[index:]))
                if self.selected()==want:return note('mate.picked')
                if self.selected()!=before:
                    note('mate.failed')
                    raise ValueError('Unexpected reference '+str(self.selected()))
        note('mate.failed')
        raise TimeoutError('Pick '+refs[index])
    def pair(self):
        rows=self.a.send({'do':'assemblyInfo'})['instances']
        names=[r[4] for r in rows]
        if self.semantic:require(names==[n+'<1>' for n in self.names],'Unexpected document names: '+str(names))
        else:require(len(rows)==2 and all(re.fullmatch(r+ r'\d+(?:\(\d+\))?<1>',n) for r,n in zip(('圆周阵列','圆柱体'),names)),'Unrecognized automatic names: '+str(names))
        if hasattr(self,'refs'):require(names==self.refs,'Instance reference changed')
        return [(r[0],r[4],one([v[4] for v in inspect(self.a,r[0],[-1])['children'] if 'instance-status' in v[3]])) for r in rows]
    def fix(self):
        pair=self.pair()
        require(all(p[2]=='欠定义' for p in pair),'Not two floating parts')
        ref,name,_=pair[0]
        self.send(c(ref,300,guard=name),action('context',ref,390,guard=name))
        k=one([v for v in self.rows('actions','固定') if v[5]=='固定'])
        self.send(c(k[0],520,guard='固定'))
        self.wait(lambda s:[p[2] for p in self.pair()]==['固定','欠定义'],'Fix only flange')
        self.mark('fixed',name=name)
    def validate_tree(self):
        p=self.s['tail'].split('特征')[0]
        require(not self.s['buttons'] and self.s['doc']==self.asm_id and '实例(2)' in p,'Assembly scope')
        for name in ('距离1','同轴心1'):
            require(p.count(name)==1 and set(p.split(name+'\n')[-1].splitlines()[0].strip('[]').split('，'))==set(self.refs),'Mate endpoints '+name)
        require([v[2] for v in self.pair()]==['固定','欠定义'],'Check instance status')
        return p
    def finish_mate(self,name):
        start=now()
        self.button('确定',720)
        # The server has taken about a minute to accept a mate. Only wait; never click again.
        s=self.wait(lambda s:name in s['tail'] and (not s['buttons'] or '零件\n\n配合类型' in dialog(s,'CmdMate')),'Commit '+name,150)
        self.mark('mate.committed',name=name,seconds=round(now()-start,2))
        if s['buttons']:self.button('关闭',400)
        self.wait(lambda s:not s['buttons'],'Close '+name)
    def mate(self,kind):
        flange,shaft=self.refs
        distance=kind=='距离'
        view=1 if distance else 7
        self.view(view)
        self.steady()
        if '零件\n\n配合类型' not in dialog(self.s,'CmdMate'):
            self.send(self.bg(),c('#tool-item-CmdMate',585))
        opt=one([v for v in self.rows('panels',kind) if v[5]==kind and 'forbidden-list-item' in v[3]])
        self.send(c(opt[0],385,guard=kind))
        if distance:
            refs=['基体零件1的面[0]@'+shaft,'基体零件1的面[0]@'+flange]
            xy=[(22,-15),(85,-15)]
        else:
            refs=['基体零件1的面[1]@'+flange,'基体零件1的边线[0]@'+shaft]
            xy=[(-55,41),(86,-55)]
        for index,pos in enumerate(xy):
            candidates=[pos]
            if not distance and index==1:
                candidates.extend([(78,-50),(82,-52),(74,-47),(89,-57),(80,-51)])
            self.choose(refs,index,candidates,view)
            if distance and index==0:self.send(number(one(fields(self.s,'variableInputNumber')),13,490))
        s=self.wait(confirmable,'Mate preview')
        require(self.selected()==refs,'Wrong geometry')
        if distance:
            require(float(one(fields(s,'variableInputNumber'))[6])==13 and one(fields(s,'dialogCheckbox'))[6] is False,'Distance orientation')
        else:require(any(r[5]==kind and 'forbidden-item-selected' in r[3] for r in self.rows('panels',kind)),'Mate kind changed')
        self.mark('preview',mate=kind,refs=refs)
        self.finish_mate(kind+'1')
        self.mark('mate',kind=kind)
    def reverse(self):
        k=one(self.rows('labels','距离1'))
        self.send(action('context',k[0],370,guard='距离1'))
        e=one([r for r in self.rows('actions','img-item-wrap') if r[4]=='编辑'])
        self.send(c(e[0],635,guard='编辑'))
        s=self.wait(lambda s:'反转尺寸' in dialog(s,'CmdMate') and len(fields(s,'variableInputNumber'))==1,'Edit distance')
        require(all(n in dialog(s,'CmdMate') for n in self.refs) and float(one(fields(s,'variableInputNumber'))[6])==13 and one(fields(s,'dialogCheckbox'))[6] is False,'Unexpected initial distance')
        rev=one([r for r in self.rows('panels','反转尺寸') if r[1]=='LABEL'])
        self.send(c(rev[0],590,guard='反转尺寸'))
        self.wait(lambda s:confirmable(s) and one(fields(s,'dialogCheckbox'))[6] is True,'Reverse')
        self.finish_mate('距离1')
        self.mark('positioned',distance_mm=13,reverse=True,tree=self.validate_tree())
    def save(self):
        tree=self.validate_tree()
        ref=one(self.rows('labels','fa-save'))
        epoch=self.s['saveEpoch']
        s=self.send(c(ref[0],355,guard='fa-save'))
        until=now()+6
        while s['saveEpoch']==epoch and '保存成功' not in s['tail'] and now()<until:
            time.sleep(.2)
            s=self.send()
        self.mark('save_requested',ack=s['saveEpoch']>epoch or '保存成功' in s['tail'],tree=tree)
    def reopen(self):
        self.validate_tree()
        k=one([v for v in self.rows('labels','tab-'+self.asm_id) if v[2]=='tab-'+self.asm_id and 'is-active' in v[3]])
        x=one([v for v in inspect(self.a,k[0],[])['children'] if 'fa-close' in v[3] and v[4]=='关闭'])
        self.a.scope=None
        self.send(c(x[0],710,guard='fa-close'))
        self.change(lambda s:s['doc']==self.draw_id and '工程图视图1' in page(self.a),'Return to drawing',55)
        require(not self.rows('labels','tab-'+self.asm_id),'Assembly tab did not close')
        self.jump(True)
        self.mark('persistence',tree=self.validate_tree())
    def mass(self):
        self.send(self.bg(),c('评估',325),c('质量属性',460),c('选择当前文档',590))
        self.wait(lambda s:'Z轴 =' in page(self.a),'Mass')
        p=page(self.a).split('参考坐标系')[-1].split('惯性主轴')[0]
        require(self.asm+'质量属性' in p,'Wrong mass source')
        values=[float(one(re.findall('(?m)^'+k+r'\s*=\s*([0-9.+\-]+)',p))) for k in ('体积','表面积','X轴','Y轴','Z轴')]
        require(all(abs(x-y)<=tol for x,y,tol in zip(values,[367001.328,58740.265,0,0,12.656],[.02,.02,.001,.001,.002])),'Check assembly orientation and dimensions '+str(values))
        self.mark('properties',volume_mm3=values[0],area_mm2=values[1],center_mm=values[2:])
        self.send(c('#buttonClose',410))
        self.wait(lambda s:not s['buttons'],'Close mass',10)
    def listed(self,name,cmd):
        return name in dialog(self.s,cmd)
    def check(self,gap):
        cmd,label,expect=('CmdAssemblyCheckGap','间隙检查','间隙1-0.05mm') if gap else ('CmdCheckInterference','干涉检查','计算结果\n无干涉')
        pair=self.pair()
        self.send(c(label,500))
        self.wait(lambda s:dialog(s,cmd),'Open '+label)
        ops=[c(r,335,guard=n) for r,n,_ in pair if not self.listed(n,cmd)]
        if gap:ops.append(number(one(fields(self.s,'variableInputNumber')),.1,445))
        self.send(*ops)
        s=self.wait(lambda s:all(self.listed(n,cmd) for n in self.refs),'Select both instances',6)
        require((not gap or float(one(fields(s,'variableInputNumber'))[6])==.1),'Check both instances')
        self.button('计算',715)
        s=self.wait(lambda s:expect in dialog(s,cmd),label,42)
        self.mark('clearance' if gap else 'interference',result=dialog(s,cmd))
        self.button('关闭',415)
        self.wait(lambda s:not dialog(s,cmd),'Close '+label,10)
    def verify(self):
        self.reopen()
        with self.paced():
            self.mass()
            self.check(False)
            self.check(True)
        self.send(c('装配',320,nth=0,guard='tab-item'))
        self.view(7)
        self.mark('verified',tree=self.validate_tree(),mapping=dict(zip(self.names,self.refs)))
    def execute(self):
        a=self.a
        start=now()
        off=a.jobs
        self.home()
        self.model()
        self.start_split()
        self.name_split()
        self.commit_split()
        if self.catalog_first:self.mark('catalog.deferred')
        else:self.refresh_catalog()
        self.new_drawing()
        self.picker()
        self.jump()
        self.fix()
        self.mate('距离')
        self.mate('同轴心')
        self.reverse()
        self.save()
        self.verify()
        def stamp(label):
            return one([r for r in self.r.stages if r['stage']==label])
        def elapsed(label):return stamp(label)['elapsed']
        return dict(branch=self.id,assembly=self.asm,document=self.asm_id,drawing=self.drawing,drawing_id=self.draw_id,
            source=self.a.branch,reference_names=stamp('verified')['mapping'],flange=elapsed('complete'),
            flange_verified_saved=elapsed('saved'),cylinder=stamp('cylinder')['seconds'],pair_saved=elapsed('pair_saved'),
            save_request=elapsed('save_requested'),assembly_seconds=round(elapsed('save_requested')-elapsed('pair_saved'),3),
            through_verification=elapsed('verified'),with_setup=round(now()-start,3),states=a.states.copy(),requests=a.jobs-off)
    
def run_batch(record,folder,branches,pace=.32,catalog_first=False):
    folder=Path(folder)
    plan=native_plan(record)
    require(plan==native_plan(load(source)) and verify_plan(plan)==dict(disc=144,thickness=16,hub=76,reach=34,bore=42,pcd=112,bolt=12,qty=6),'Use the validated flange recording')
    require(branches and len(set(branches))==len(branches) and all(type(b)==int and 1<=b<=9999 for b in branches) and .25<=pace<=1,'Invalid branch IDs or pacing')
    require(TEST and re.fullmatch('[0-9a-f]{24}',TEST),'Run configure.py first')
    folder.mkdir(exist_ok=False,parents=True)
    (folder/'source.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
    results=[]
    with Link(folder,pace) as a:
        for b in branches:
            a.states={}
            a.folder=out=folder/str(b)
            out.mkdir()
            t=Trial(a,out,b,plan,catalog_first)
            try:
                results.append(t.execute())
            except (Exception,KeyboardInterrupt) as err:
                t.mark('stopped',error=(str(err) or type(err).__name__)[:410])
                raise
            (folder/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
            print('PASS',results[-1],flush=True)
    return results

if __name__=='__main__':
    from cad_skills import CADSkills
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('branches',type=int,nargs='+')
    p.add_argument('--pace',type=float,default=.32)
    p.add_argument('--calls',type=Path,default=source)
    p.add_argument('--catalog-first',action='store_true',help='先查清单，查不到才重载并另建一张导航图')
    opt=p.parse_args()
    rows=CADSkills.native_assembly(load(opt.calls),opt.folder,opt.branches,opt.pace,opt.catalog_first)
    print('FASTEST',min(rows,key=lambda row:row['through_verification']))

