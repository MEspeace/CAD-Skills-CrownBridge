"""Insert the saved parts into one assembly file, mate them by tree datums and prove the result.

No canvas picks: every reference is a row of the assembly tree, tied to the instance that owns it."""
import re,time
from crown import require
from bench_native import c,action,number,confirmable,dialog,fields
from bell_fit import inspect,one,page as page_text
from bridge_only import surface
from bridge_series import now,Disconnected
from fastlink import NotDelivered
from assembly_series import Trial
from bell_pages import Stop,in_front
from part_series import SplitRun
from split_job import matches,combined,offsets,judge,read_mass

MATE=r'(?:重合|平行|垂直|相切|同轴心|距离|角度|齿轮)\d+'
OWN=None   # owner of the assembly's own planes

def label(row):
    """Full name of a row. The text on screen can be shortened, the title is not."""
    tip,own=row[4].strip(),row[5].strip()
    return tip if tip and (not own or own.rstrip('.…') in tip) else own

def top(row):return row[-1][1]
def middle(row):return row[-1][1]+row[-1][3]/2

def owned(rows,names,owner,datum):
    """(header row, datum row) of one instance, by position in the tree. Missing rows are None.

    Datum names occur once per instance and once more for the assembly itself."""
    heads={}
    for r in rows:
        if 'item-name' in r[3].split() and label(r) in names:
            require(label(r) not in heads,'实例名称在装配树中不唯一 '+label(r))
            heads[label(r)]=r
    if owner is OWN:
        first=min(map(top,heads.values()),default=0)
        hits=[r for r in rows if label(r)==datum and top(r)<first-4]
        require(len({round(middle(r)/8) for r in hits})<2,'装配的 '+datum+' 不唯一')
        return None,(hits[-1] if hits else None)
    head=heads.get(owner)
    if not head:return None,None
    ends=[top(h) for h in heads.values()]+[top(r) for r in rows if label(r)=='配合']
    limit=min((y for y in ends if y>top(head)+4),default=float('inf'))
    hits=[r for r in rows if label(r)==datum and top(head)+4<top(r)<limit-4]
    # A row can report its name twice, for the icon and for the text.
    require(len({round(middle(r)/8) for r in hits})<2,datum+' 在 '+owner+' 下不唯一')
    return head,(hits[-1] if hits else None)

def expander(rows,head):
    """The + before an instance, or None when it is already open."""
    near=[r for r in rows if 'node-expander' in r[3] and abs(middle(r)-middle(head))<=9 and r[-1][0]<head[-1][0]]
    require(near,'未找到实例的展开按钮')
    r=max(near,key=lambda r:r[-1][0])
    return r if 'plus' in r[3] else None

def read_mates(rows):
    """Mate names under 配合, each with its set of ends."""
    out={}
    for r in rows:
        m=re.match('('+MATE+r')\s*(?:\[(.*)\])?$',label(r))
        if not m:continue
        ends=m[2] or next((label(q).strip('[]') for q in rows if 'operationObj' in q[3] and abs(middle(q)-middle(r))<=9),'')
        out[m[1]]=out.get(m[1]) or {s.strip() for s in re.split('[，,]',ends) if s.strip()}
    return out

class SplitAssembly(Trial):
    def __init__(self,link,out,pages,job,state):
        self.a,self.pages,self.job,self.state=link,pages,job,state
        self.r=SplitRun(link,out)
        self.s=None
        title=lambda i:state.file(job['parts'][job['instances'][i]]['name'])['title']
        # Observed: an instance is named after its document, first copy <1>.
        self.inst={i:title(i)+'<1>' for i in job['instances']}
        self.base,self.moving=self.inst[job['base']],self.inst[job['moving']]
        self.refs=[self.base,self.moving]
        if 'origin' in job:self.right,self.wrong=offsets(job)
        self.changed=False   # an unchanged document gives no save receipt
    def mark(self,stage,**kw):
        self.r.emit(stage,**kw)
    def until(self,read,what,seconds,every=.2):
        """Poll any reading. Nothing is clicked while waiting."""
        end=now()+seconds
        while True:
            value=read()
            if value:return value
            if now()>end:raise TimeoutError(what+' '+(self.s or {}).get('tail','')[-200:])
            time.sleep(every)
    def appear(self,group,word,test,what,seconds=6):
        def found():
            rows=[v for v in self.rows(group,word) if test(v)]
            return rows[0] if len(rows)==1 else None
        return self.until(found,what,seconds)
    def tab(self,name):
        self.send(c(name,160,nth=0,guard='tab-item'))
    # Tree
    def rendered(self):
        got=self.a.send({'do':'assemblyInfo'})
        # The count comes before the names, and in the background they need the extension's own clock.
        end=now()+20
        while got.get('assembly') and not got['instances']:
            if now()>end:
                if got.get('visibility')!='hidden':break
                in_front(self.a)     # the last resort
                end=now()+20
            time.sleep(.5)
            got=self.a.send({'do':'assemblyInfo'})
        rows=got['instances']
        names=[label(r) for r in rows]
        require(len(set(names))==len(names),'实例名称重复 '+str(names))
        return dict(zip(names,rows))
    def instances(self):
        """Names of all instances. Scrolls only while an expected one is out of the rendered part."""
        out=set(self.rendered())
        if not set(self.refs)<=out:
            for _ in self.windows():
                out|=set(self.rendered())
                if set(self.refs)<=out:break
        return out
    def header(self,name):
        """The row of one instance, brought into the rendered part when needed."""
        row=self.rendered().get(name)
        if not row:
            for _ in self.windows():
                row=self.rendered().get(name)
                if row:break
        require(row,'装配树中没有实例 '+name)
        return row
    def status(self):
        out={}
        for name in self.instances():
            marks=[label(v) for v in inspect(self.a,self.header(name)[0],[-1])['children'] if 'instance-status' in v[3]]
            out[name]=marks[0] if len(marks)==1 else ''
        return out
    def pair(self):
        """As the inherited interference and clearance checks expect it."""
        state=self.status()
        require(set(state)==set(self.refs),'装配实例不符 '+str(sorted(state)))
        return [(self.header(n)[0],n,state[n]) for n in self.refs]
    def settle(self):
        """Marks and part of the toolbar come seconds after the tree. Earlier clicks have no effect."""
        def ready():
            tools=self.a.send({'do':'assemblyInfo'})['commands']
            return any(r[2]=='tool-item-CmdMate' for r in tools) and all(self.status().values())
        self.until(ready,'装配状态标记或工具栏未就绪',60,.35)
        self.send()
        require(not self.s['buttons'],'有未完成的命令，请先处理')
        self.a.scope=surface(self.a,self.s)
    def tree(self):
        out=[]
        while True:
            r=self.a.send(dict(do='treeRows',offset=len(out)))
            out+=r['rows']
            if len(out)>=r['count'] or not r['rows']:return out,r['scroll']
    def windows(self):
        """The rendered rows, then those of every scroll position, for a tree longer than its box."""
        rows,scroll=self.tree()
        yield rows
        if scroll and scroll[2]>scroll[1]+2:
            step=max(60,int(scroll[1]*.6))
            for y in range(0,scroll[2]-scroll[1]+step,step):
                self.a.send(dict(do='treeScroll',top=y))
                yield self.tree()[0]
    def datum(self,name,what):
        """The row of one instance's datum. Listed again for every click, because mates add rows."""
        for attempt in range(3):
            shown=None
            for rows in self.windows():
                head,hit=owned(rows,self.refs,name,what)
                if hit:return hit
                if head:
                    shown=expander(rows,head)
                    # An open instance may continue below the box, so go on scrolling.
                    if shown:break
            if shown:self.send(c(shown[0],150,guard='node-expander'))
            end=now()+7
            while now()<end:
                time.sleep(.3)
                head,hit=owned(self.tree()[0],self.refs,name,what)
                if hit:return hit
        raise Stop(f'{name or "装配"} 下没有 {what}。请确认零件已保存该基准')
    def mates(self):
        out={}
        for rows in self.windows():
            for k,v in read_mates(rows).items():out[k]=out.get(k) or v
        return out
    # Insertion
    def missing(self):
        """True for an empty assembly, False for the exact set. Anything else needs a person."""
        got=self.instances()
        if got==set(self.refs):return False
        if got:raise Stop('装配中只有部分或其他实例，未继续调入 '+str(sorted(got)))
        # No names is not yet empty: the page also gives the number of instances.
        info=self.a.send({'do':'assemblyInfo'})
        if info.get('assembly') or info['instances']:raise Stop('装配中已有 '+str(info.get('assembly'))+' 个实例，但名称没有显示，未再次调入。请刷新后用 --resume 继续')
        self.mark('insert.empty',count=info.get('assembly'))
        return True
    def insert(self):
        kind,ref=self.pages.at
        names=[self.job['parts'][self.job['instances'][i]]['name'] for i in (self.job['base'],self.job['moving'])]
        shell=lambda do,**kw:self.a.shell(do,kind,ref,**kw)
        if self.missing() and self.state.data['insert_sent']:self.reload()
        for attempt in (1,2):
            # Every 确认 is preceded by a tree read from a fresh page load.
            if not self.missing():break
            shell('libraryOpen')
            try:self.until(lambda:all(sum(n in card['texts'] for card in shell('library')['cards'])==1 for n in names),'零件库中没有唯一的 '+str(names),20,.6)
            except TimeoutError:
                shell('cancel')
                raise
            shell('librarySet',names=names)
            self.state.set(insert_sent=True)
            self.changed=True
            self.mark('insert.confirm',names=names,attempt=attempt)
            shell('libraryConfirm',names=names)
            def closed_now():
                # Keep the CAD frame awake: Bell closes the dialog only after an answer from it.
                try:self.a.send({'do':'assemblyInfo'})
                except (NotDelivered,Disconnected):pass
                return not shell('status')['open']
            try:self.until(closed_now,'',90,.5)
            except TimeoutError:
                # Seen in run 6701: both instances had arrived, only the dialog stayed in the hidden tab.
                self.mark('insert.dialog_open')
                self.reload()
                if self.missing():raise Stop('调入对话框未关闭，重载后装配仍为空。请稍后核对，再用 --resume 继续') from None
                break
            closed=now()
            # The two instances may arrive one after the other, so a part of the set is not final here.
            try:self.until(lambda:self.instances()==set(self.refs),'',30,.5)
            except TimeoutError:
                # Seen live: the server had inserted them and only this page was stale.
                self.mark('insert.stale',shown=sorted(self.instances()),seconds=round(now()-closed,1))
                self.reload()
        if self.missing():raise Stop('两次调入并重载后装配仍为空，请核对')
        self.settle()
        self.mark('inserted',status=self.status())
    def reload(self):
        kind,ref=self.pages.at
        old=self.a.live('cad',kind,ref)
        self.pages.reload(kind,ref)
        self.s=self.pages.cad(kind,ref,self.job['name'],after_reload=old)
        # Instances come after the assembly's own planes. An empty list needs time to be believed.
        end=now()+15
        while self.instances()!=set(self.refs) and now()<end:time.sleep(.5)
    def menu(self,name,entry):
        self.changed=True
        ref=self.header(name)[0]
        self.send(c(ref,120,guard=name),action('context',ref,120,guard=name))
        k=self.appear('actions',entry,lambda v:entry in (v[4],v[5]),'右键菜单没有 '+entry)
        self.send(c(k[0],150,guard=entry))
    def fix(self):
        """Only the reference part is fixed. Bell fixes whichever part it inserted first."""
        if self.status()[self.moving]=='固定':
            self.menu(self.moving,'活动')
            self.until(lambda:self.status()[self.moving] not in ('','固定'),'未能解除固定 '+self.moving,20)
        if self.status()[self.base]!='固定':
            self.menu(self.base,'固定')
            self.until(lambda:self.status()[self.base]=='固定','未能固定 '+self.base,20)
        self.mark('fixed',status=self.status())
    # Mates
    def selected(self):
        """References in the mate box, by their full text, in order."""
        out=[]
        for r in self.rows('panels','@','基准'):
            text=label(r)
            if ('@' in text or 'text-ellipsis' in r[3]) and text not in out:out.append(text)
        return out
    def flip_box(self,on):
        box=lambda s:one(fields(s,'dialogCheckbox'))[6]
        if box(self.s) is not on:
            row=one([r for r in self.rows('panels','反转尺寸') if r[1]=='LABEL'])
            # The preview is recomputed after this click without any page signal.
            self.send(c(row[0],590,guard='反转尺寸'))
        self.wait(lambda s:box(s) is on and confirmable(s),'反转尺寸未按要求设置',20)
    def shown_value(self):
        return float(one(fields(self.s,'variableInputNumber'))[6] or 'nan')
    def value(self,want):
        """Typed values have been lost or stepped, so write until two readings agree."""
        for _ in range(4):
            if self.shown_value()!=want:self.send(number(one(fields(self.s,'variableInputNumber')),want,300))
            time.sleep(.4)
            self.send()
            if self.shown_value()==want:return
        raise Stop('距离值回读不符，未确认')
    def settled(self,want,flip=None):
        """Write a value and see that it stays. A slow preview can put the present distance back
        after the value was read back correctly (run 6504), so look again once it is ready."""
        for _ in range(5):
            self.value(want)
            if flip is not None:self.flip_box(flip)
            self.wait(confirmable,'配合预览未就绪',30)
            time.sleep(.5)
            self.send()
            if self.shown_value()==want and confirmable(self.s):return
            self.mark('value.overwritten',want=want,shown=self.shown_value())
        raise Stop('配合数值一直被网页改回，未确认')
    def confirm(self,name,present=False):
        """One click. A red notice was seen beside a correctly created mate, so only the tree counts."""
        start=now()
        self.changed=True
        self.button('确定',150)
        # The dialog empties itself and stays open, also after an edit. The server has once taken a minute.
        def done():
            self.send()
            return (not self.s['buttons'] or '@' not in dialog(self.s,'CmdMate')) and (present or name in self.mates())
        self.until(done,'配合 '+name+' 未确认，勿重复提交',150,.3)
        self.mark('mate.committed',name=name,seconds=round(now()-start,2))
    def close(self):
        self.send()
        if self.s['buttons']:
            self.button('关闭',120)
            self.wait(lambda s:not s['buttons'],'关闭配合命令',15)
    def open_mates(self,page='标准'):
        """The mate command with an empty box, on the page 标准 or 机械."""
        if not dialog(self.s,'CmdMate'):
            self.tab('装配')
            self.send(c('#tool-item-CmdMate',150))
            self.wait(lambda s:dialog(s,'CmdMate'),'配合命令未打开',20)
        require(self.selected()==[],'配合框中已有选择')
        row=lambda:one([r for r in self.rows('panels',page) if r[5]==page and 'tab-item' in r[3]])
        if 'active-tab' not in row()[3]:
            self.send(c(row()[0],200,guard=page))
            self.until(lambda:'active-tab' in row()[3],'未切换到 '+page,10)
    def joins(self,mate,ends):
        """True when the list shows the instances of this mate, or shows no ends at all."""
        want={self.inst[i] for i,_ in mate['picks'] if i}
        return not ends or want<=ends and not (ends-want)&set(self.refs)
    def ref(self,inst,datum):
        """How the mate box names a reference. The assembly's own planes have no owner there."""
        return datum+'@'+self.inst[inst] if inst else datum
    def add(self,mate):
        have=self.mates()
        if mate['name'] in have:
            require(self.joins(mate,have[mate['name']]),'已有配合连接了其他实例 '+str(have))
            return
        require(set(have)<={m['name'] for m in self.job['mates']},'装配中有其他配合 '+str(sorted(have)))
        want=[self.ref(i,d) for i,d in mate['picks']]
        self.send()
        self.open_mates()
        for n,(inst,what) in enumerate(mate['picks']):
            for again in (False,True):
                row=self.datum(self.inst.get(inst),what)
                # A late reply to the first click may have arrived while the tree was read.
                if self.selected()==want[:n]:self.send(c(row[0],150,guard=what))
                try:
                    self.until(lambda:self.selected()!=want[:n],'',8)
                    break
                except TimeoutError:
                    if again:raise TimeoutError('未选中 '+want[n])
            require(self.selected()==want[:n+1],'选中的参照不符 '+str(self.selected()))
        option=lambda:one([v for v in self.rows('panels',mate['kind']) if v[5]==mate['kind'] and 'forbidden-' in v[3]])
        chosen=lambda:'forbidden-item-selected' in option()[3]
        if not chosen():
            self.send(c(option()[0],150,guard=mate['kind']))
            self.until(chosen,'未能选择配合类型 '+mate['kind'],10)
        self.send()
        if mate['kind'] in ('距离','角度'):
            self.wait(lambda s:len(fields(s,'variableInputNumber'))==1,'距离输入框未显示',10)
            # The page has no fixed default for the side. Set it, then prove it from the result.
            self.settled(mate['value'],False)
        self.wait(confirmable,'配合预览未就绪',30)
        require(self.selected()==want and chosen(),'确认前参照或类型改变')
        require('value' not in mate or self.shown_value()==mate['value'],'确认前距离改变')
        self.mark('preview',mate=mate['name'],refs=want)
        self.confirm(mate['name'])
        self.mark('mate',kind=mate['kind'],name=mate['name'])
    def reverse(self):
        """Put the distance on the other side."""
        mate=next(m for m in self.job['mates'] if m['kind']=='距离')
        self.tab('装配')
        row=None
        for rows in self.windows():
            row=next((r for r in rows if re.match(re.escape(mate['name'])+r'(\D|$)',label(r))),None)
            if row:break
        require(row,'装配树中没有 '+mate['name'])
        self.send(action('context',row[0],120,guard=mate['name']))
        e=self.appear('actions','编辑',lambda v:'编辑' in (v[4],v[5]),'配合菜单没有编辑')
        self.send(c(e[0],150,guard='编辑'))
        self.wait(lambda s:'反转尺寸' in dialog(s,'CmdMate') and len(fields(s,'variableInputNumber'))==1,'编辑配合未打开',30)
        require(set(self.selected())=={d+'@'+self.inst[i] for i,d in mate['picks']} and self.shown_value()==mate['value'],'编辑的配合不符')
        self.flip_box(not one(fields(self.s,'dialogCheckbox'))[6])
        require(self.shown_value()==mate['value'],'确认前距离改变')
        self.confirm(mate['name'],True)
        self.mark('mate.reversed',name=mate['name'])
    # Proof
    def structure(self):
        """Names, fixed state and mates, from the tree."""
        state=self.status()
        require(set(state)==set(self.refs) and state[self.base]=='固定' and state[self.moving] not in ('','固定') and
            not re.search('过定义|错误|冲突|失败',''.join(state.values())),'实例状态不符 '+str(state))
        have=self.mates()
        require(set(have)=={m['name'] for m in self.job['mates']} and all(v==set(self.refs) for v in have.values()),'配合列表不符 '+str(have))
        return dict(status=state,mates=sorted(have))
    def mass_values(self):
        texts=[page_text(self.a)]+[d[3] for d in self.send()['dialogs']]
        return next((v for v in map(read_mass,texts) if v),None)
    def masses(self):
        """Mass properties of each instance alone. Proves the right parts."""
        self.tab('评估')
        self.send(c('质量属性',200))
        self.until(lambda:'选择当前文档' in page_text(self.a),'质量属性未打开',20)
        chosen=lambda:[n for n in self.refs if any(label(r)==n for r in self.rows('panels',n))]
        got={}
        for inst,name in self.inst.items():
            for _ in range(3):
                if not chosen():break
                x=[r for r in self.rows('panels','×') if r[5]=='×']
                require(x,'质量属性选择无法清除')
                self.send(c(x[0][0],150,guard='×'))
                time.sleep(.3)
            require(not chosen(),'质量属性选择无法清除')
            self.send(c(self.header(name)[0],150,guard=name))
            part=self.job['parts'][self.job['instances'][inst]]
            # A gear without given values is held to what its own file measured.
            want=part['expect'] or self.state.file(part['name'])['properties']
            last=None
            def own():
                # The numbers of the row before may still be shown. Volume and area tell the parts apart.
                nonlocal last
                last=self.mass_values() if chosen()==[name] else None
                return last if last and matches(dict(last,centroid_mm=want['centroid_mm']),want,self.job['tol']) else None
            try:got[inst]=self.until(own,name,45)
            except TimeoutError:raise ValueError(name+' 的体积或表面积不符 '+str(last)) from None
        self.send(c('#buttonClose',150))
        self.wait(lambda s:not s['buttons'],'关闭质量属性',15)
        return got
    def measure(self):
        """The parts, coaxiality and the side of the distance."""
        got=self.masses()
        base,moving=got[self.job['base']],got[self.job['moving']]
        side=judge(base['centroid_mm'],moving['centroid_mm'],self.right,self.wrong,self.job['tol']['centroid_mm'])
        self.mark('properties',side=side,reference=base,moving=moving)
        if side=='ok':
            # The whole assembly in the reference part's own frame, computed from the two readings.
            own=self.job['parts'][self.job['instances'][self.job['base']]]['expect']['centroid_mm']
            both=combined(base,moving)
            both['centroid_mm']=[a-b+o for a,b,o in zip(both['centroid_mm'],base['centroid_mm'],own)]
            require(matches(both,self.job['mass'],self.job['tol']),'装配质量属性不符 '+str(both))
        return side,got
    def listed(self,name,cmd):
        return name in dialog(self.s,cmd) or any(label(r)==name for r in self.rows('panels',name))
    def execute(self):
        self.insert()
        self.fix()
        for mate in self.job['mates']:self.add(mate)
        self.close()
        side,before=self.measure()
        if side=='reversed':
            self.reverse()
            self.close()
            side,before=self.measure()
            if side!='ok':raise Stop('反转一次后方向仍不正确，请核对配合')
        self.tab('装配')
        self.mark('positioned',**self.structure())
        # Reopening proves the save: structure and positions are compared below.
        self.mark('save_requested',ack=self.r.persist(strict=False,seconds=60 if self.changed else 6))
        self.reload()
        self.settle()
        self.mark('persistence',**self.structure())
        side,after=self.measure()
        tol=self.job['tol']['centroid_mm']
        require(side=='ok' and all(abs(a-b)<=tol for i in after for a,b in zip(after[i]['centroid_mm'],before[i]['centroid_mm'])),'重开后位置改变')
        with self.paced():
            self.check(False)
            self.check(True)
        self.tab('装配')
        self.mark('verified',**self.structure())
        self.state.set(verified=True)
