"""Offline tests of the drawings: layout, and the driver on a scripted sheet that measures real geometry.

A pick on the scripted sheet hits an edge only within a few pixels, and takes a corner near the end of
a tooth arc, as the page does. A wrong place therefore gives a wrong or empty value here too."""
import math,re,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import bell_pages,drawing_plan,drawing_run,drawing_sheet
from bell_pages import Pages,State,Stop
from drawing_plan import plan,plans,SHEETS,TITLE
from drawing_sheet import Sheet,pixels
from split_job import load_job
from test_split_parts import CANVAS,Clock,JOB,Site,folder

GEARS=Path(__file__).resolve().parent.parent/'Gear/gear-pair-job.json'

class Layout(unittest.TestCase):
    def test_values_come_from_the_job(self):
        got={k:{d['name']:(d['value'],d['text']) for d in p['dims']} for k,p in plans(load_job(JOB)).items()}
        o='<FDIA><DIM>'
        self.assertEqual(got['flange'],{'外圆':(144,o),'中心孔':(42,o),'螺栓孔':(12,'6×'+o),'分布圆':(112,o),'总高':(34,'<DIM>'),'盘厚':(16,'<DIM>'),'凸台':(76,o)})
        self.assertEqual(got['rod'],{'直径':(41.9,o),'长度':(60,'<DIM>')})
        g=plans(load_job(GEARS))
        self.assertEqual({d['name']:d['value'] for d in g['gear-left']['dims']},{'中心孔':24,'齿顶圆':80.54,'齿宽':24})
        self.assertIn('螺旋方向 左旋',g['gear-left']['note'])
        self.assertIn('螺旋方向 右旋',g['gear-right']['note'])
        self.assertIn('中心距 a = 74.73',g['gear-left']['note'])
    def test_everything_stays_on_the_sheet_and_off_the_title_block(self):
        gear=lambda z,m,b:dict(kind='gear',bore_mm=20,gear=dict(teeth=z,module_mm=m,pressure_deg=20,helix_deg=15,hand='left',width_mm=b))
        parts=[gear(24,3,24),gear(60,2,40),gear(40,4,80),gear(80,5,120)]+[p['recipe'] for p in load_job(JOB)['parts'].values()]
        used=set()
        for part in parts:
            p=plan('件',part,**(dict(centre=100.,mate=24) if part['kind']=='gear' else {}))
            at=p['layout']
            w,h,edge=SHEETS[at['sheet']]
            used.add(at['sheet'])
            points=[(at[d['view']][0]+x,at[d['view']][1]+y) for d in p['dims'] for x,y in [d['at']]]
            points+=[(at[v][0]+s*p['diameter' if v=='front' else 'length']/2,at[v][1]+t*p['diameter']/2) for v in('front','side') for s in(-1,1) for t in(-1,1)]
            if p['note']:points.append(at['note'])
            for x,y in points:
                self.assertTrue(-w/2+25<x<w/2-edge and -h/2+edge<y<h/2-edge,(at['sheet'],x,y))
                self.assertFalse(x>w/2-edge-TITLE[0] and y<-h/2+edge+TITLE[1],(at['sheet'],x,y))
            self.assertGreater(at['side'][0]-p['length']/2,at['front'][0]+p['diameter']/2+30)
        self.assertGreater(len(used),1)
    def test_too_large_is_refused(self):
        big=dict(kind='cylinder',fields=[0,0,0,500,100])
        with self.assertRaisesRegex(ValueError,'放不下'):plan('件',big)
        with self.assertRaisesRegex(ValueError,'A3'):plan('件',dict(kind='cylinder',fields=[0,0,0,140,100]),sheet='A3')
    def test_measured_scale(self):
        # Sheet corners and the middle, read from a screenshot of an A3 sheet.
        self.assertEqual(pixels((0,0),(1553,568),(420,297)),(776,284))
        x,y=pixels((-210,148.5),(1553,568),(420,297))
        self.assertTrue(abs(x-435)<2 and abs(y-42)<2)

class Paper:
    """The drawing editor with one part. Dimensions, notes and views count what was put on the sheet."""
    pace=.32
    jobs=ticks=t0=0
    states={}
    def __init__(self,clock,p,corner=.3,lost=(),wrong=None,shift=0,small=0):
        self.clock,self.plan,self.corner,self.lost,self.wrong,self.shift=clock,p,corner,set(lost),wrong,shift
        self.views,self.placed,self.written,self.axes,self.crossed=[],[],[],[],[]
        self.scope=None
        self.phase='prepare'
        self.epoch=0
        self.zoom,self.tabs,self.small,self.list=1,0,small,False
        self.reset()
    def reset(self):self.cmd,self.picks,self.got,self.text,self.done,self.line,self.radius,self.box,self.cut=None,[],None,None,False,False,False,None,False
    def sheet(self,op):
        """Sheet point of a pointer operation."""
        w,h=CANVAS[0][-1][2:]
        W,H=self.plan['layout']['size']
        k=.85*h/H*self.zoom
        return (op['x']-w/2)/k,(h/2-op['y'])/k+self.shift
    def hit(self,q):
        """The edge under a point: ('circle',centre,d), ('arc',d), ('v',x), ('h',y) or None."""
        at,p=self.plan['layout'],self.plan
        near=1.2/self.zoom
        if '1:2'==self.scale():return None
        x,y=q[0]-at['front'][0],q[1]-at['front'][1]
        r=math.hypot(x,y)
        value={d['name']:d['value'] for d in p['dims']}
        for name in ('外圆','中心孔','直径'):
            if name in value and abs(r-value[name]/2)<near:return 'circle',(0,0),value[name]
        if '齿顶圆' in value and abs(r-value['齿顶圆']/2)<near:
            part=(math.degrees(math.atan2(y,x))%15)/15
            return ('arc',value['齿顶圆']) if self.zoom>2 and self.corner<part<1-self.corner else ('corner',)
        if '螺栓孔' in value:
            for i in range(6):
                cx,cy=(round(v,6) for v in drawing_plan.on(value['分布圆']/2,90+60*i))
                if abs(math.hypot(x-cx,y-cy)-value['螺栓孔']/2)<near:return 'circle',(cx,cy),value['螺栓孔']
        x,y=q[0]-at['side'][0],q[1]-at['side'][1]
        H=p['length']/2
        if '盘厚' in value:   # the flat side is on the right here
            if abs(x+H)<near and value['中心孔']/2<abs(y)<value['凸台']/2:return 'v',-H
            if abs(x-H)<near and value['中心孔']/2<abs(y)<72:return 'v',H
            if abs(x-H+value['盘厚'])<near and value['凸台']/2<abs(y)<72:return 'v',H-value['盘厚']
            if -H<x<H-value['盘厚'] and abs(abs(y)-value['凸台']/2)<near:return 'h',math.copysign(value['凸台']/2,y)
        elif abs(abs(x)-H)<near and abs(y)<p['diameter']/2:return 'v',math.copysign(H,x)
    def scale(self):return '1:2' if self.small and len(self.views)>=self.small else '1:1'
    def edge(self,q):
        """The level edge of the side view under a point, as its height."""
        at,p=self.plan['layout'],self.plan
        value={d['name']:d['value'] for d in p['dims']}
        x,y=q[0]-at['side'][0],q[1]-at['side'][1]
        H=p['length']/2
        ends=[(-H,H,s*(value.get('中心孔') or value.get('直径'))/2) for s in(1,-1)]
        if '盘厚' in value:ends+=[(H-value['盘厚'],H,s*value['分布圆']/2+t*value['螺栓孔']/2) for s in(1,-1) for t in(1,-1)]
        got=[h for a,b,h in ends if a<x<b and abs(y-h)<1.2]
        return got[0] if len(got)==1 else None
    def measure(self):
        """(value, text) for the present picks."""
        a=self.picks
        if len(a)==1 and a[0] and a[0][0]=='circle':return a[0][2],'<FDIA><DIM>'
        if len(a)==1 and a[0] and a[0][0]=='arc':return (round(a[0][1]/2+1e-9,2),'R<DIM>') if not self.radius else (a[0][1],'<FDIA><DIM>')
        if len(a)==1 and a[0] and a[0][0] in 'vh':return 11.11,'<DIM>'
        if len(a)==2 and all(a) and a[0][0]==a[1][0]:
            if a[0][0]=='circle':return math.dist(a[0][1],a[1][1]),'<DIM>'
            if a[0][0] in 'vh':return abs(a[0][1]-a[1][1]),'<DIM>'
    def now(self):
        got=self.measure()
        if got and self.wrong:got=(got[0]+self.wrong,got[1])
        return got
    def pick(self,q):
        near=lambda v:math.dist(q,self.plan['layout'][v])<.6
        if self.cmd=='视图方向':
            assert near('front')
            self.views.append('工程图视图1')
        elif self.cmd in('要剖切的工程视图','要投影的工程视图'):
            if not self.picks:
                assert near('front')
                self.picks=['工程图视图1']
            else:
                assert near('side') and (self.cut or '投影' in self.cmd)
                self.views.append('剖视图A-A' if self.cut else '工程图视图2')
        elif self.cmd=='智能尺寸':
            at=[self.plan['layout'][d['view']] for d in self.plan['dims']]
            spots=[(o[0]+d['at'][0],o[1]+d['at'][1]) for o,d in zip(at,self.plan['dims'])]
            if self.now() and any(math.dist(q,s)<.6 for s in spots):
                self.done=True
                v,t=self.now()
                self.placed.append([round(v,2),t])
            else:self.picks.append(self.hit(q))
        elif self.cmd=='中心符号线':self.picks.append(self.hit(q))
        elif self.cmd=='选择两条边线':
            self.picks.append(self.edge(q))
            if len(self.picks)==2:self.axes.append(self.picks)
        elif self.cmd=='注释':
            if self.box is None:self.box=''
            else:
                self.written.append(self.box)
                self.box=None
    def panel(self):
        if not self.cmd:return ''
        if self.cmd=='视图方向':return self.plan['name']+'(1)\n视图方向主视图\n视图比例\n使用图纸比例'
        if self.cmd=='智能尺寸':return '智能尺寸'+('（属性）' if self.done else '')
        return self.cmd+('\n工程图视图1' if self.picks else '')+('\n切换对齐' if self.cut else '')
    def state(self):
        self.clock.t+=.02
        f=[]
        if self.cmd=='智能尺寸':
            got=self.placed[-1] if self.done else self.now()
            f=[[70,'INPUT','dialogTextInput%d'%(self.tabs*3+1),'','','','%g'%round(got[0],2) if got else '','disabled',[]]]
        b=[[60,'确定' if self.done else '关闭',False]] if self.cmd else []
        if self.cmd=='中心符号线':b.append([61,'确定',not (self.picks and self.picks[0])])
        return dict(doc='d'*24,tree=[],bodies=-1,dialogs=[[1,'X','command-panel',self.panel()]] if self.cmd else [],buttons=b,fields=f,canvas=CANVAS,tail='')
    def rows(self,group,word):
        def r(ref,own='',cls='',tag='SPAN',tip='',value='',id='',at=(0,0,1,1)):return [ref,tag,id,cls,tip,own,value,'',list(at)]
        if word=='dialogTextInput':
            got=self.placed[-1] if self.done else self.now()
            n=self.tabs*3
            return [r(73,tag='TEXTAREA',id='dialogTextInput%d'%(n+3),at=(0,90,1,1)),r(71,tag='TEXTAREA',id='dialogTextInput%d'%(n+2),value=got[1] if got else '',at=(0,20,1,1))]
        if word=='richText':return [r(72,tag='TEXTAREA',id='richText',value=self.box)] if self.box is not None else []
        if word in('引线','数值'):return [r(80+(word=='引线'),word,'tab-item pb-1')]
        if word in('主视图','竖直','直径','确定'):return [r(90,cls='img-button',tag='IMG',tip=word+' '+word,at=(10,10,24,24))]
        if word=='image-allowed-button':return [r(91,cls='image-allowed-button'+(' image-allowed-button-selected' if self.cmd!='智能尺寸' or self.radius else ''),at=(9,9,26,26))]
        if word=='el-select__wrapper':return [r(97,cls=word,at=(1224,657,141,28)),r(96,cls=word,at=(1040,657,141,28))]
        if word=='1:1':return [r(98,'1:1',at=(1050,419,17,16))] if self.list else []
        if word=='el-select-dropdown__item':return [r(99,cls=word,tag='LI',at=(1040,412+30*i,131,30)) for i in range(3)][:3 if self.list else 0]
        if word=='fa-save':return [r(95,cls='fa fa-save')]
        raise AssertionError(word)
    def send(self,*ops):
        out=None
        for o in ops:
            self.clock.t+=o.get('wait',0)/1000
            out=self.run(o)
        return out or self.state()
    def run(self,o):
        do=o['do']
        if do=='list':return dict(rows=self.rows(o['group'],*o['words']))
        if do=='page':return dict(page='\n'.join(['图纸1',self.plan['name']]+self.views+['图纸：',self.scale(),'线型：','1:2']))
        if do=='noteText':return dict(text=self.box)
        if do=='pick':self.pick(self.sheet(o))
        elif do=='wheel':
            assert (o['x'],o['y'])==(round(CANVAS[0][-1][2]/2),284)
            self.zoom*=1+.0012*o['dy']
        elif do=='sheetText':
            if o['guard']=='richText':self.box=o['value']
            elif 'text' in self.lost:self.lost.remove('text')
            else:self.placed[-1][1]=o['value']
        elif do=='click':
            cmd=o.get('cmd')
            tools={'tool-item-DrawingModelView':'视图方向','tool-item-DrawingSectionView':'要剖切的工程视图','tool-item-DrawingProjectionView':'要投影的工程视图',drawing_sheet.DIM:'智能尺寸','tool-item-Drawing3dLabel':'注释','tool-item-Drawing3dCenterMark':'中心符号线','tool-item-Drawing3dCenterLine':'选择两条边线'}
            if cmd in tools:
                assert not self.cmd,'命令还开着'
                self.reset()
                self.cmd=tools[cmd]
            elif cmd=='tool-item-ZoomToFitForSheet':self.zoom=1
            elif o.get('ref')==61:
                self.crossed+=self.picks
                self.reset()
            elif o.get('ref')==60:self.reset()
            elif o.get('ref') in(80,81):self.tabs+=1
            elif o.get('ref')==90 and o['guard']=='直径':self.radius=True
            elif o.get('ref')==90 and o['guard']=='确定':self.cut=True
            elif o.get('ref')==96:self.list=True
            elif o.get('ref')==99:self.list,self.small=False,0
            elif o.get('ref')==95:self.epoch+=1

class Drawing(unittest.TestCase):
    def sheet(self,job=JOB,key='flange',state=None,**kw):
        self.clock=Clock(self,drawing_sheet)
        p=plans(load_job(job))[key]
        self.dir=folder(self)
        self.paper=Paper(self.clock,p,**kw)
        self.state=state or State(self.dir/'state.json','j')
        with patch('builtins.print'):
            sheet=Sheet(self.paper,self.dir,None,p,self.state)
            sheet.r.con.epoch=0
        return sheet
    def draw(self,sheet):
        with patch('builtins.print'):sheet.execute()
    def test_every_dimension_once_with_its_own_text(self):
        for job,key in((JOB,'flange'),(JOB,'rod'),(GEARS,'gear-left')):
            with self.subTest(key):
                s=self.sheet(job,key)
                self.draw(s)
                self.assertEqual(self.paper.placed,[[d['value'],d['text']] for d in s.plan['dims']])
                self.assertEqual(self.paper.written,['\n'.join(s.plan['note'])] if s.plan['note'] else [])
                self.assertEqual(s.views(),self.paper.views)
                self.assertTrue(all(c and c[0]=='circle' for c in self.paper.crossed))
                self.assertEqual(len(set(self.paper.crossed)),{'flange':7}.get(key,1))
                self.assertTrue(all(None not in a and a[0]!=a[1] for a in self.paper.axes),self.paper.axes)
                self.assertEqual(sorted(round(sum(a)/2,3) for a in self.paper.axes),[-56,0,56] if key=='flange' else [0])
    def test_wrong_size_is_never_placed(self):
        s=self.sheet(wrong=.02)
        with self.assertRaisesRegex(Stop,'没有量到 外圆'):self.draw(s)
        self.assertEqual(self.paper.placed,[])
        self.assertNotIn('外圆',self.state.file(s.plan['name'])['steps'])
    def test_only_the_tip_circle_has_a_little_more_room(self):
        s=self.sheet(GEARS,'gear-left')
        exact=self.paper.measure
        def off(by):
            def f():
                got=exact()
                return got and (got[0]+by*(1 if self.paper.radius else .5),got[1]) if self.paper.picks and self.paper.picks[0] and self.paper.picks[0][0]=='arc' else got
            return f
        self.paper.measure=off(.01)
        self.draw(s)
        self.assertIn([80.55,'<FDIA><DIM>'],self.paper.placed)
        s=self.sheet(GEARS,'gear-left')
        exact=self.paper.measure
        self.paper.measure=off(.05)
        with self.assertRaisesRegex(Stop,'齿顶圆'):self.draw(s)
    def test_corners_on_tooth_arcs_are_tried_past(self):
        s=self.sheet(GEARS,'gear-right',corner=.45)
        self.draw(s)
        self.assertIn([80.54,'<FDIA><DIM>'],self.paper.placed)
    def test_scale_chosen_by_the_page_is_put_back(self):
        for small in(1,2):
            s=self.sheet(small=small)
            self.draw(s)
            self.assertEqual((s.ratio(),len(self.paper.placed)),('1:1',7))
    def test_lost_text_is_written_again(self):
        s=self.sheet(lost=['text'])
        self.draw(s)
        self.assertIn([12,'6×<FDIA><DIM>'],self.paper.placed)
    def test_resume_repeats_nothing(self):
        s=self.sheet()
        self.draw(s)
        again=Sheet(self.paper,self.dir,None,s.plan,self.state)
        before=[list(d) for d in self.paper.placed]
        self.draw(again)
        self.assertEqual((self.paper.placed,len(self.paper.views)),(before,2))
    def test_step_without_a_result_is_left_to_a_person(self):
        s=self.sheet()
        self.state.note(s.plan['name'],steps={'主视图':'sent'})
        s.slot=self.state.file(s.plan['name'])
        with self.assertRaisesRegex(Stop,'已提交过'):self.draw(s)
        self.assertEqual(self.paper.views,[])

class DrawingSite(Site):
    def shell(self,do,kind,ref=None,**kw):
        if do=='sourcePrepare':
            self.log.append(do)
            self.typed=kw['name']
            return dict(name=kw['name'],sheet=kw['sheet'])
        if do=='sourceConfirm':
            self.log.append(do)
            if not self.drop:
                self.files.insert(0,(self.typed,'9100'))
                self.go_at=(self.clock.t+self.delay,'drawing','9100')
            return {}
        if do=='open':
            self.log.append(do)
            self.go_at=(self.clock.t+1,'drawing',next(i for f,i in self.files if f==kw['name']))
            return {}
        return super().shell(do,kind,ref,**kw)

class Files(unittest.TestCase):
    def pages(self,site,path):
        site.kind,site.ref,site.go_at='drawingList',None,None
        site.new()
        p=Pages(site,State(path/'state.json','j'),Mock())
        p.attach()
        return p
    def site(self,**kw):
        self.clock=Clock(self)
        return DrawingSite(self.clock,**kw),folder(self)
    def test_created_once_and_opened_by_id(self):
        site,d=self.site()
        self.assertEqual(self.pages(site,d).drawing('件','A3'),'9100')
        self.assertEqual(self.pages(site,d).drawing('件','A3'),'9100')
        self.assertEqual(site.log.count('sourceConfirm'),1)
    def test_existing_drawing_is_left_alone(self):
        site,d=self.site(files=[('件','5')])
        with self.assertRaisesRegex(Stop,'已有工程图'):self.pages(site,d).drawing('件','A3')
        self.assertNotIn('sourcePrepare',site.log)
    def test_lost_confirm_is_never_repeated(self):
        site,d=self.site(drop=True)
        with self.assertRaises(TimeoutError):self.pages(site,d).drawing('件','A3')
        with self.assertRaisesRegex(Stop,'已提交创建一次'):self.pages(site,d).drawing('件','A3')
        self.assertEqual(site.log.count('sourceConfirm'),1)

if __name__=='__main__':unittest.main()
