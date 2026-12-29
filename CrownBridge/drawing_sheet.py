"""Draw one planned sheet in Bell's own 工程图绘制: two views, measured dimensions, gear data, save.

The canvas gives no names, so every pick is judged by the value the page measures. A dimension goes on
the sheet only when that value is the one the part must have. The page stores each step at once."""
import math,re,time
from crown import require
from bench_native import c,action,canvas,dialog,fields
from bell_fit import one,page as page_text
from assembly_series import Trial
from bell_pages import Stop
from bridge_series import now
from part_series import SplitRun

DIM='tool-item-Drawing3dIntelligentDimension'
FILL=.85     # part of the canvas height that the sheet takes after 适合图纸
WHEEL=500    # a wheel step of d changes the scale by 1+.0012 d, measured from -500 to 1000
STEP=1+.0012*WHEEL
FINE=4       # pixels per mm that short arcs need, or their corners are picked instead

def scale(size,sheet):return min(FILL*size[1]/sheet[1],FILL*size[0]/sheet[0])

def pixels(point,size,sheet,zoom=1):
    """Canvas position of a sheet point. Measured on an A3 sheet in a canvas of 1553 x 568."""
    w,h=size
    k=scale(size,sheet)*zoom
    return round(w/2+k*point[0]),round(h/2-k*point[1])

class Sheet(Trial):
    def __init__(self,link,out,pages,plan,state):
        self.a,self.pages,self.plan,self.state=link,pages,plan,state
        self.r=SplitRun(link,out)
        self.s=None
        self.slot=state.file(plan['name'])
        self.where=plan['layout']
        self.steps=0     # wheel steps closer than the whole sheet
    def mark(self,stage,**kw):self.r.emit(stage,sheet=self.plan['name'],**kw)
    def until(self,read,what,seconds,every=.2):
        end=now()+seconds
        while True:
            value=read()
            if value:return value
            if now()>end:raise TimeoutError(what)
            time.sleep(every)
    # Steps. The page keeps each one at once, so a step that was sent is never sent again.
    def step(self,name,work):
        done=self.slot.get('steps',{})
        if done.get(name)=='done':return
        if name in done:raise Stop(f'“{name}”已提交过，但没有收到结果。请看图上是否已有它，再决定是否重画')
        work(lambda:self.note(name,'sent'))
        self.note(name,'done')
        self.mark('step',name=name)
    def note(self,name,value):
        self.state.note(self.plan['name'],steps=dict(self.slot.get('steps',{}),**{name:value}))
        self.slot=self.state.file(self.plan['name'])
    # Pointer
    def at(self,point,view=None):
        x,y=point
        if view:x,y=x+self.where[view][0],y+self.where[view][1]
        cv=canvas(self.s)
        px,py=pixels((x,y),cv[-1][2:],self.where['size'],STEP**self.steps)
        require(0<=px<=cv[-1][2] and 0<=py<=cv[-1][3],'图上位置超出画布')
        return cv[0],dict(x=px,y=py)
    def move(self,point,view=None):
        ref,p=self.at(point,view)
        # Two moves: the sheet follows a pointer only while it really moves.
        self.send(action('move',ref,90,x=max(0,p['x']-9),y=max(0,p['y']-7)),action('move',ref,260,**p))
    def pick(self,point,view=None,wait=350):
        self.move(point,view)
        ref,p=self.at(point,view)
        self.send(action('pick',ref,wait,**p))
    # Commands
    def tab(self,name):self.send(c(name,250,nth=0,guard='tab-item'))
    def close(self):
        """Leave the present command. A dimension just placed shows 确定 instead of 关闭."""
        self.send()
        for _ in range(3):
            names=[b[1] for b in self.s['buttons'] if not b[2]]
            if not names:return
            self.button('关闭' if '关闭' in names else '确定',250)
            end=now()+4
            while self.s['buttons'] and now()<end:
                time.sleep(.15)
                self.send()
        require(not self.s['buttons'],'命令未关闭')
    def open(self,tab,tool,word):
        self.close()
        self.tab(tab)
        self.send(c('#'+tool,350))
        self.wait(lambda s:word in self.panel(),'命令未打开 '+word,15)
    def panel(self):return '\n'.join(d[3] for d in self.s['dialogs'] if 'command-panel' in d[2])
    def image(self,title):
        """A picture button by its title, as (row, chosen)."""
        img=one([r for r in self.rows('panels',title) if r[1]=='IMG' and title in r[4].split()])
        box=one([r for r in self.rows('panels','image-allowed-button') if 'image-allowed-button' in r[3].split() and abs(r[-1][0]-img[-1][0])<8 and abs(r[-1][1]-img[-1][1])<8])
        return img,'image-allowed-button-selected' in box[3]
    def choose(self,title):
        for _ in range(3):
            img,on=self.image(title)
            if on:return
            self.send(c(img[0],300,guard=title))
        require(self.image(title)[1],'未能选择 '+title)
    # Views
    def shown(self,name):return name in page_text(self.a).split('\n')
    def fit(self):
        """The whole sheet in the middle. A reopened file starts with some other view."""
        self.close()
        self.send(c('#tool-item-ZoomToFitForSheet',700))
        self.steps=0
    def closer(self,steps):
        """Zoom about the middle of the canvas, which is the middle of the sheet, also inside a command."""
        while self.steps!=steps:
            on=steps>self.steps
            cv=canvas(self.s)
            mid=dict(x=round(cv[-1][2]/2),y=round(cv[-1][3]/2))
            self.send(action('move',cv[0],120,**mid),action('wheel',cv[0],350,dy=WHEEL if on else (1/STEP-1)/.0012,**mid))
            self.steps+=1 if on else -1
    def visible(self,point,view):
        cv=canvas(self.s)[-1]
        x,y=pixels([a+b for a,b in zip(point,self.where[view])],cv[2:],self.where['size'],STEP**self.steps)
        return 20<x<cv[2]-20 and 20<y<cv[3]-20
    def front(self,sent):
        self.open('视图布局','tool-item-DrawingModelView','视图方向')
        self.wait(lambda s:self.plan['name'] in self.panel(),'模型视图没有引用零件 '+self.plan['name'],20)
        self.choose('主视图')
        require('使用图纸比例' in self.panel(),'视图比例不是图纸比例')
        self.move(self.where['front'])
        sent()
        self.pick(self.where['front'],wait=600)
        self.until(lambda:self.shown('工程图视图1'),'主视图未生成，勿重复放置',120,.5)
        self.close()
    def side(self,sent):
        cut=self.plan['side']=='section'
        if cut:
            self.open('视图布局','tool-item-DrawingSectionView','要剖切的工程视图')
            self.choose('竖直')
        else:self.open('视图布局','tool-item-DrawingProjectionView','要投影的工程视图')
        self.pick(self.where['front'],wait=700)
        self.wait(lambda s:'工程图视图1' in self.panel(),'未选中主视图',15)
        if cut:
            img=one([r for r in self.rows('panels','确定') if r[1]=='IMG'])
            self.send(c(img[0],700,guard='确定'))
            self.wait(lambda s:'切换对齐' in self.panel(),'剖切线未确认',30)
        self.move(self.where['side'])
        sent()
        self.pick(self.where['side'],wait=700)
        name='剖视图A-A' if cut else '工程图视图2'
        self.until(lambda:self.shown(name),name+' 未生成，勿重复放置',120,.5)
        self.close()
    def ratio(self):
        got=re.findall(r'图纸：\s*(\d+:\d+)\s*线型：',page_text(self.a))
        return got[0] if len(got)==1 else None
    def full_size(self):
        """Bell picks a smaller scale by itself for a part it thinks large. Views keep their middle."""
        if self.ratio()=='1:1':return
        self.close()
        self.mark('scale',was=self.ratio())
        left=lambda rows:min(rows,key=lambda r:r[-1][0])
        self.send(c(left(self.rows('labels','el-select__wrapper'))[0],500,guard='el-select__wrapper'))
        def entry():
            rows=[r for r in self.rows('labels','1:1') if r[1]=='SPAN' and r[5]=='1:1']
            items=self.rows('labels','el-select-dropdown__item')
            hits=[i for i in items for r in rows if 0<=r[-1][0]-i[-1][0]<30 and 0<=r[-1][1]-i[-1][1]<i[-1][3]]
            return hits if len(hits)==1 else None
        item=self.until(entry,'图纸比例列表没有 1:1',10)[0]
        self.send(c(item[0],900,guard='el-select-dropdown__item'))
        self.until(lambda:self.ratio()=='1:1','图纸比例未改为 1:1',30,.4)
        time.sleep(1)     # the views are drawn again without any signal
    # Dimensions
    def boxes(self):
        """The two text boxes, upper one first. Their numbers change with every change of the panel page."""
        return sorted((r for r in self.rows('panels','dialogTextInput') if r[1]=='TEXTAREA'),key=lambda r:r[-1][1])
    def reading(self):
        """What the page would write now: (value, text), or None before a full choice is made."""
        text=[r[6] for r in self.boxes()]
        value=[f[6] for f in fields(self.s,'dialogTextInput')]
        if not text or len(value)!=1 or '<DIM>' not in text[0]:return None
        try:return float(value[0]),text[0]
        except ValueError:return None
    def fits(self,want,seconds=1.2,within=.0051):
        end=now()+seconds
        while True:
            got=self.reading()
            if got and abs(got[0]-want)<=within:return got
            if now()>end:return None
            time.sleep(.12)
            self.send()
    def dimension(self,d):
        def work(sent):
            misses=[]
            near=0
            if d['diameter']:near=max(0,math.ceil(math.log(FINE/scale(canvas(self.s)[-1][2:],self.where['size']),STEP)))
            self.closer(near)
            for turn,picks in enumerate(d['tries']):
                if near and not all(self.visible(p,d['view']) for p in picks):continue
                # A fresh command each time: an old value stays in the box when only a corner was hit.
                self.open('注解',DIM,'智能尺寸')
                require('（属性）' not in self.panel(),'智能尺寸停在已有的尺寸上')
                for p in picks:self.pick(p,d['view'])
                self.move((0,0)) if near else self.move(d['at'],d['view'])
                first=self.fits(d['value'],within=d['within']) or d['diameter'] and self.fits(d['value']/2,.4,d['within'])
                if not first:
                    misses.append((self.reading() or [None])[0])
                    continue
                self.closer(0)
                if d['diameter'] and not first[1].startswith('<FDIA>'):
                    self.send(c(one([r for r in self.rows('panels','引线') if r[5]=='引线' and 'tab-item' in r[3]])[0],300,guard='引线'))
                    self.choose('直径')
                    self.send(c(one([r for r in self.rows('panels','数值') if r[5]=='数值' and 'tab-item' in r[3]])[0],300,guard='数值'))
                self.move(d['at'],d['view'])
                got=self.fits(d['value'],3,d['within'])
                require(got,'尺寸读数改变 '+d['name'])
                sent()
                self.pick(d['at'],d['view'],600)
                self.wait(lambda s:'（属性）' in self.panel(),d['name']+' 未放上，勿重复放置',30)
                shown=self.text(d)
                self.state.note(self.plan['name'],hits=dict(self.slot.get('hits',{}),**{d['name']:turn/len(d['tries'])}))
                self.mark('dimension',name=d['name'],value=d['value'],shown=shown,text=d['text'],misses=misses)
                self.close()
                return
            self.fit()
            raise Stop(f"没有量到 {d['name']} = {d['value']}，图上未放这个尺寸。量到的是 {misses}")
        self.step(d['name'],work)
    def text(self,d):
        """Ø or a count in front of the measured number, then both read back from the placed dimension."""
        for _ in range(4):
            got=self.fits(d['value'],3,d['within'])
            require(got,'放上后的读数不符 '+d['name'])
            if got[1]==d['text']:return got[0]
            self.send(action('sheetText',self.boxes()[0][0],400,value=d['text'],guard='dialogTextInput'))
            time.sleep(.3)
            self.send()
        raise Stop('尺寸文字未写上 '+d['name'])
    # Centre lines
    def crosses(self,sent):
        self.open('注解','tool-item-Drawing3dCenterMark','中心符号线')
        for i,p in enumerate(self.plan['marks']):
            self.pick(p,'front',600)
            # 确定 opens with the first round edge.
            if not i:self.wait(lambda s:any(b[1]=='确定' and not b[2] for b in s['buttons']),'中心符号线没有选中圆',10)
        sent()
        self.button('确定',700)
        self.wait(lambda s:not s['buttons'],'中心符号线未完成，勿重复确认',30)
    def axis(self,a):
        """A line between two edges that were already measured. The page gives no receipt for it."""
        def work(sent):
            picks=a.get('picks') or a['either'][self.slot['hits'][a['by']]>=.5]
            self.open('注解','tool-item-Drawing3dCenterLine','选择两条边线')
            self.pick(picks[0],'side',600)
            sent()
            self.pick(picks[1],'side',900)
            self.close()
        self.step(a['name'],work)
    def notes(self,sent):
        text='\n'.join(self.plan['note'])
        self.open('注解','tool-item-Drawing3dLabel','注释')
        self.move(self.where['note'])
        sent()
        self.pick(self.where['note'],wait=700)
        box=lambda:[r for r in self.rows('editors','richText') if r[2]=='richText']
        self.until(lambda:len(box())==1,'文字编辑框未打开',15)
        self.send(action('sheetText',box()[0][0],600,value=text,guard='richText'))
        require(self.a.send(dict(do='noteText'))['text']==text,'注释文字回读不符')
        # A click on the empty sheet ends the editing.
        self.pick(self.where['blank'],wait=600)
        self.until(lambda:not box(),'文字编辑未结束',15)
        self.close()
    def views(self):
        want=['工程图视图1','剖视图A-A' if self.plan['side']=='section' else '工程图视图2']
        got=re.findall(r'(?m)^(工程图视图\d+|剖视图\S+)$',page_text(self.a))
        require(sorted(got)==sorted(want),'视图不符 '+str(got))
        require(self.ratio()=='1:1','图纸比例不是 1:1')
        return got
    def execute(self):
        self.send()
        self.fit()
        self.step('主视图',self.front)
        self.full_size()
        self.step('侧视图',self.side)
        self.full_size()
        for d in self.plan['dims']:self.dimension(d)
        self.step('中心符号线',self.crosses)
        for a in self.plan['axes']:self.axis(a)
        if self.plan['note']:self.step('参数表',self.notes)
        self.mark('save_requested',ack=self.r.persist(strict=False,seconds=5))
