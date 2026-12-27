"""Build one part of a split job in its own Bell file: features, checks, reference axis, save."""
import json,re,time
from crown import require
from bench_native import PRE,action,c,number,native_tree,confirmable,dialog,fields,canvas
from bell_fit import tools,inspect,one
from bridge_only import surface
from bridge_series import now
from assembly_series import SourceRun
from bell_pages import Stop
from split_job import AXIS,fits,matches

GEAR=r'草图\d+ 草图\d+ 基准面\d+ 草图\d+ 通过XYZ点的三维曲线\d+ 拉伸凸台/基体\d+ 放样凸台/基体\d+ 圆周阵列\d+ 布尔运算\d+'

class SplitRun(SourceRun):
    """The recorded flange run on a file of its own. All stages share one clock."""
    def __init__(self,link,out,title=None,rows=None):
        super().__init__(link,out)
        self.title=title
        if rows:self.plan=rows
    @property
    def begin(self):return getattr(self.con,'t0',None)
    @begin.setter
    def begin(self,value):pass
    def mass_scope(self,txt):return self.title in txt
    def wait(self,pred,label,timeout=12):
        """The inherited wait, naming every long one in the log so that lost time can be traced."""
        start=now()
        s=super().wait(pred,label,timeout)
        if now()-start>2:self.emit('waited',what=label,seconds=round(now()-start,1))
        return s
    def poll(self,read,label,seconds,every=.15):
        end=now()+seconds
        while True:
            value=read(self.s)
            if value:return value
            if now()>end:raise TimeoutError(label+' '+self.s['tail'][-200:])
            time.sleep(every)
            self.call()
    def persist(self,strict=True,seconds=120):
        """Save and wait for a new receipt. Saving again after a missing one is harmless.

        A document without changes gives none (run 6304). Not strict: the caller reopens the file as proof."""
        a=self.con
        s=self.call()
        require(not s['buttons'] and '正在草图' not in s['tail'],'Incomplete command')
        epoch,shown=a.epoch,'保存成功' in s['tail']
        self.call(c(one(tools(a,'labels','fa-save'))[0],100,guard='fa-save'))
        try:self.poll(lambda s:a.epoch>epoch or not shown and '保存成功' in s['tail'],'保存未确认',seconds)
        except TimeoutError:
            if strict:raise
            return False
        return True
    def fresh(self):
        a=self.con
        s=self.call()
        cv=canvas(s)[-1]
        require(cv[2]>=900 and cv[3]>=360 and cv[2]>1.45*cv[3],'画布过小 '+str(cv))
        a.scope=surface(a,s)
        # The view turns without any page signal, so these two waits stay.
        self.call(action('keys',canvas(s)[0],690,key='7',ctrl=True),c(self.fit_id(),460,guard='ZoomToFit'))
    def feature_tab(self):
        self.call(c('特征',160,nth=0,guard='tab-item'))
    def tool(self,label,beside):
        """A ribbon tool, or the entry of the drop-down next to `beside`."""
        a=self.con
        own=lambda word:[r for r in tools(a,'labels',word) if r[5]==word and 'feature-title' not in r[3]]
        if len(own(label))!=1:
            base=one(own(beside))
            for route in ([-1],[-1,-1],[-1,-1,-1]):
                arrows=[r for r in inspect(a,base[0],route)['children'] if re.search('menu-arrow|dropdown-btn',r[3])]
                if arrows:break
            self.call(c(one(arrows)[0],120))
        rows=self.poll(lambda s:len(r:=own(label))==1 and r,'未找到命令 '+label,6)
        self.call(c(rows[0][0],150,guard=label))
    def cylinder(self,want):
        """Values typed into neighbouring fields have been lost or stepped: read all of them back."""
        before,bodies=self.s['tree'],self.s['bodies']
        self.feature_tab()
        self.tool('圆柱体','长方体')
        self.poll(lambda s:dialog(s,'CmdCylinder'),'圆柱体命令未打开',15)
        if 'X坐标' not in dialog(self.s,'CmdCylinder'):self.call(c('点坐标',150))
        boxes=lambda s:fields(s,'variableInputNumber')
        self.poll(lambda s:len(boxes(s))==5 and '半径' in dialog(s,'CmdCylinder'),'圆柱体参数未显示',10)
        def values(s):
            try:return [float(f[6]) for f in boxes(s)]
            except ValueError:return None
        writes=0
        for _ in range(4):
            for i,v in enumerate(want):
                now_=values(self.s)
                if now_ is None or now_[i]!=v:
                    self.call(number(boxes(self.s)[i],v,150))
                    writes+=1
                    end=now()+1.5
                    while (values(self.s) or [None]*5)[i]!=v and now()<end:
                        time.sleep(.12)
                        self.call()
            # Two equal readings, so that a late change of a field is seen as well.
            time.sleep(.4)
            self.call()
            if values(self.s)==want:break
        self.poll(confirmable,'圆柱体预览未就绪',25)
        require(values(self.s)==want,'圆柱体尺寸回读不符，未确认 '+str(values(self.s)))
        self.emit('cylinder.fields',values=want,writes=writes)
        self.call(c('#buttonConfirm',150))
        self.poll(lambda s:s['bodies']==bodies+1 and not s['buttons'] and s['tree'][:-1]==before and re.fullmatch(r'圆柱体\d+',s['tree'][-1]),'圆柱体未生成，勿重复确认',60)
    def gear(self,want):
        """Bell's own 圆柱齿轮 command. It clears the document, so it runs in an empty one only."""
        cmd='CmdCylindricalGear'
        require(self.s['tree']==PRE and self.s['bodies']==0,'圆柱齿轮会清空文档，只能用于空零件')
        self.call(c('快速设计',200,nth=0,guard='tab-item'))
        self.tool('圆柱齿轮','圆柱齿轮')
        self.poll(lambda s:'螺旋角' in dialog(s,cmd) and len(fields(s,'variableInputNumber'))==3 and len(fields(s,'dialogSelect'))==2,'圆柱齿轮命令未打开',30)
        # Modules and pressure angles come from lists of the page.
        for label,i in (('module_mm',0),('pressure_deg',1)):
            text='%g'%want[label]
            title=('模数','压力角')[i]
            shown=lambda s:re.search(title+r'\n([\d.]+)\n',dialog(s,cmd))
            if shown(self.s)[1]!=text:
                self.call(c(fields(self.s,'dialogSelect')[i][0],300))
                item=self.poll(lambda s:len(r:=[x for x in tools(self.con,'labels',text) if 'el-select-dropdown__item' in x[3] and x[4]==text])==1 and r,f'{title}列表中没有 {text}',10)
                self.call(c(item[0][0],250,guard=text))
                self.poll(lambda s:shown(s) and shown(s)[1]==text,title+' 未选中',10)
        numbers=[float(want[k]) for k in('teeth','helix_deg','width_mm')]
        def values(s):
            try:return [float(f[6]) for f in fields(s,'variableInputNumber')]
            except ValueError:return None
        for _ in range(4):
            for i,v in enumerate(numbers):
                if (values(self.s) or [None]*3)[i]!=v:self.call(number(fields(self.s,'variableInputNumber')[i],v,250))
            time.sleep(.4)
            self.call()
            if values(self.s)==numbers:break
        hand={'left':'左旋','right':'右旋'}[want['hand']]
        radios=lambda s:[f[6] for f in s['fields'] if 'el-radio' in f[3]]
        on=[hand=='左旋',hand=='右旋']
        if radios(self.s)!=on:self.call(c(one([r for r in tools(self.con,'panels',hand) if r[5]==hand])[0],250,guard=hand))
        time.sleep(.3)
        self.call()
        ready=lambda s:values(s)==numbers and radios(s)==on and all(re.search(t+r'\n'+re.escape('%g'%want[k])+r'\n',dialog(s,cmd)) for t,k in(('模数','module_mm'),('压力角','pressure_deg')))
        require(ready(self.s) and self.s['tree']==PRE and self.s['bodies']==0,'齿轮参数回读不符，未确认 '+str((values(self.s),radios(self.s))))
        self.emit('gear.fields',**want)
        self.call(c(one([b[0] for b in self.s['buttons'] if b[1]=='确定' and not b[2]]),250,guard='确定'))
        notice=lambda s:[b for b in s['buttons'] if b[1]=='确定' and not b[2]] if any('警告' in d[3] and '清空当前文档' in d[3] for d in s['dialogs']) else None
        self.poll(notice,'未出现清空提示',15)
        self.emit('gear.confirm')
        self.call(c(notice(self.s)[-1][0],250,guard='确定'))
        # The page makes the features one by one, about two and a half minutes for 20 teeth.
        made=lambda s:s['bodies']==1 and s['tree'][:4]==PRE and re.fullmatch(GEAR,' '.join(s['tree'][4:]))
        self.poll(made,'齿轮未生成，勿重复确认',420,.5)
        # The command can open again by itself. Its 确定 would clear the gear.
        time.sleep(1)
        self.call()
        if self.s['buttons']:
            self.call(c('#buttonClose',300))
            self.poll(lambda s:not s['buttons'],'关闭齿轮命令',30)
        self.poll(made,'齿轮特征改变',10)
    def row(self,name):
        """The feature row with exactly this name."""
        return one([r for r in tools(self.con,'tree',name) if r[5]==name and 'feature-title' in r[3]])[0]
    def subtract(self,tool,target):
        """Boolean 减去 of two bodies, both picked by their feature in the tree."""
        before=self.s['tree']
        require(self.s['bodies']==2 and {tool,target}<=set(before),'减去需要两个实体')
        text=lambda s:dialog(s,'CmdBoolean')
        self.feature_tab()
        self.tool('布尔运算','布尔运算')
        self.poll(text,'布尔运算命令未打开',15)
        self.call(c(one([r for r in tools(self.con,'panels','减去') if r[5]=='减去'])[0],200,guard='减去'))
        self.poll(lambda s:'目标' in text(s),'未切换到减去',10)
        require('×' not in text(self.s),'布尔运算已有选择')
        self.call(c(self.row(tool),150,guard=tool))
        self.poll(lambda s:f'工具\n{tool}\n×\n目标' in text(s),'未选中工具 '+tool,12)
        self.call(c(one([r for r in tools(self.con,'panels','目标') if r[5]=='目标'])[0],150,guard='目标'))
        self.call(c(self.row(target),150,guard=target))
        chosen=lambda s:f'工具\n{tool}\n×\n目标\n{target}\n×\n保留工具' in text(s)
        self.poll(chosen,'未选中目标 '+target,12)
        keep=lambda s:one(fields(s,'dialogCheckbox'))[6]
        if keep(self.s):self.call(c(one([r for r in tools(self.con,'panels','保留工具') if r[1]=='LABEL'])[0],200,guard='保留工具'))
        self.poll(lambda s:not keep(s) and chosen(s) and confirmable(s),'减去预览未就绪',60)
        self.call(c('#buttonConfirm',150))
        self.poll(lambda s:s['bodies']==1 and not s['buttons'] and s['tree'][:-1]==before and re.fullmatch(r'布尔运算\d+',s['tree'][-1]),'减去未生成，勿重复确认',150)
    def axis(self):
        """基准线1 from 右视 and 上视 基准面, both picked in the tree."""
        before=self.s['tree']
        self.feature_tab()
        self.tool('基准线','基准面')
        box=lambda s:next((d[3] for d in s['dialogs'] if '两平面' in d[3]),'')
        self.poll(box,'基准线命令未打开',15)
        for plane in ('右视基准面','上视基准面'):
            require(plane not in box(self.s),'基准线命令已有选择')
            row=one([r for r in tools(self.con,'tree',plane) if r[5]==plane and 'feature-title' in r[3]])
            self.call(c(row[0],150,guard=plane))
            self.poll(lambda s:plane in box(s),'未选中 '+plane,12)
        self.poll(confirmable,'基准线预览未就绪',20)
        require(all(p in box(self.s) for p in ('右视基准面','上视基准面')) and '前视基准面' not in box(self.s),'基准线参照不符')
        self.call(c(one([b[0] for b in self.s['buttons'] if b[1]=='确定' and not b[2]]),150,guard='确定'))
        self.poll(lambda s:s['tree']==before+[AXIS] and not s['buttons'],'基准线未生成，勿重复确认',60)
    def shape(self,kind):
        """'blank', 'solid' or 'axis' for a tree that this driver can continue. Gears also 'teeth' and 'tool'."""
        rows=self.s['tree']
        bodies=self.s['bodies']
        if rows==PRE and bodies==0:return 'blank'
        body=rows[:-1] if rows[-1]==AXIS else rows
        if kind=='gear':
            text=' '.join(rows[4:])
            for name,more,count in (('teeth','',1),('tool',r' 圆柱体\d+',2),('solid',r' 圆柱体\d+ 布尔运算\d+',1),('axis',r' 圆柱体\d+ 布尔运算\d+ '+AXIS,1)):
                if rows[:4]==PRE and re.fullmatch(GEAR+more,text) and bodies==count:return name
            raise Stop('零件文件内有未完成或未知的特征，请核对 '+str(rows[4:]))
        good=native_tree(dict(self.s,tree=body),9) if kind=='flange' else body[:4]==PRE and len(body)==5 and re.fullmatch(r'圆柱体\d+',body[4])
        if not good or bodies!=1:raise Stop('零件文件内有未完成或未知的特征，请核对 '+str(rows[4:]))
        return 'axis' if rows[-1]==AXIS else 'solid'

def build(link,out,part,title,tol,mark,reopen=None):
    """Continue from what the file really contains. Never deletes and never builds twice."""
    plan=part['recipe']
    r=SplitRun(link,out,title,plan.get('rows'))
    s=r.call()
    require(not s['buttons'] and '正在草图' not in s['tail'],'有未完成的命令，请先处理')
    found=r.shape(plan['kind'])
    mark('part.start',name=part['name'],found=found)
    r.fresh()
    if plan['kind']=='gear' and found in ('blank','teeth','tool'):
        want=plan['gear']
        if found=='blank':
            r.gear(want)
            mark('gear.teeth',name=part['name'],tree=r.s['tree'][4:])
        if found!='tool':r.cylinder([0.,0.,0.,plan['bore_mm']/2,float(want['width_mm'])])
        r.subtract(*reversed(r.s['tree'][-2:]))
        require(r.shape('gear')=='solid','特征树与预期不符')
    elif found=='blank':
        if plan['kind']=='flange':
            r.feature_tab()
            link.phase='model'
            try:r.run()
            finally:link.phase='prepare'
        else:r.cylinder([float(v) for v in plan['fields']])
        r.call()
        require(r.shape(plan['kind'])=='solid','特征树与预期不符')
    volume,area,centroid=r.properties()
    got=dict(volume_mm3=volume,area_mm2=area,centroid_mm=centroid)
    require(fits(got,part,tol),'零件质量属性不符，未保存 '+str(got))
    if found!='axis':
        r.axis()
        mark('part.axis',name=part['name'])
    # Bell gives no receipt without changes, and sometimes none for a real one (run 6503). Then the
    # reopened file decides.
    if reopen is None:r.persist()
    elif not (r.persist(False,6) if found=='axis' else r.persist(False,40) or r.persist(False,40)):
        mark('save.reopen',name=part['name'])
        reopen()
        r.call()
        r.fresh()
        require(r.shape(plan['kind'])=='axis','保存没有生效，重开后的特征树 '+str(r.s['tree'][4:]))
        again=dict(zip(('volume_mm3','area_mm2','centroid_mm'),r.properties()))
        require(matches(again,got,tol),'重开后质量属性改变 '+str(again))
    r.call()
    require(r.shape(plan['kind'])=='axis','保存后特征树改变')
    mark('part.saved',name=part['name'],part=plan['kind'],tree=r.s['tree'][4:],**got)
    return got
