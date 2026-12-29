"""Offline tests of the assembly driver. A scripted assembly page keeps real positions, so a wrong
distance side or a wrong part shows up in the mass properties as it does in Bell."""
import re,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import assembly_split,run_report,split_job
from assembly_split import SplitAssembly,owned,read_mates
from bell_pages import State,Stop
from test_split_parts import CANVAS,Clock,JOB,folder

F,R='法兰-D144-7001<1>','圆柱-D41.9-7001<1>'
PLANES=['材质','前视基准面','右视基准面','上视基准面','原点']
BODY={F:['草图1','拉伸凸台/基体1','圆周阵列1','基准线1'],R:['圆柱体1','基准线1']}
OWN={F:(284270.156,48084.596,11.392),R:(82731.172,10655.670,30.)}

class Asm:
    """One assembly document and its library dialog."""
    pace=.32
    jobs=ticks=0
    t0=0
    states={}
    epoch=0
    def __init__(self,clock,stale=False,drop=0,partial=False,first=R,checked=True,off_side=-1,slow=0,fault=(),lines=60,ack=True,rotated=False,wrong_volume=False,stuck_dialog=False,hidden=0,silent=False):
        self.hidden,self.silent=hidden,silent   # seconds until the tab comes to the front
        self.stuck_dialog=stuck_dialog
        self.clock,self.stale,self.drop,self.partial,self.first,self.checked=clock,stale,drop,partial,first,checked
        self.off_side,self.slow,self.fault,self.lines,self.ack,self.rotated=off_side,slow,list(fault),lines,ack,rotated
        self.wrong_volume=wrong_volume
        self.server=[]            # what a fresh page load shows
        self.shown=[]
        self.fixed=None
        self.saved=dict(mates={},fixed=None)
        self.mates={}             # name -> (picks, 反转尺寸)
        self.pos={F:[330.,330.,300.],R:[90.,410.,250.]}
        self.open,self.y=set(),0
        self.cmd=None
        self.menu=()
        self.confirms,self.library,self.clicked,self.edits=[],[],[],0
        self.dialog_open=False
        self.due=[]
        self.scope=None
        self.phase='prepare'
        self.loads=0
        self.ready_at=0
    def tick(self):
        for item in [d for d in self.due if self.clock.t>=d[0]]:
            self.due.remove(item)
            item[1]()
    # Tree lines: text, class, x, then status and open state, or the ends of a mate
    def content(self):
        out=[('前视基准面','name',20),('右视基准面','name',20),('原点','name',20)]
        ready=self.clock.t>=self.ready_at
        for n in self.shown:
            out.append((n,'item-name',40,('固定' if self.fixed==n else '欠定义') if ready else '',n in self.open))
            if n in self.open:
                if self.mates:out.append(('法兰装配-7001 中的配合','name',60))
                out+=[(t,'name',60) for t in PLANES+BODY[n]]
        out.append(('配合','name',20))
        for m,(picks,on) in self.mates.items():out.append((m,'mate',40,'['+'，'.join(p.split('@')[1] for p in picks)+']'))
        return out
    def rows(self):
        out=[]
        def row(ref,cls,x,y,text,w=80):return [ref,'SPAN','',cls,'',text,'','',[x,y,w,20]]
        for i,l in enumerate(self.content()):
            y=100+24*i-self.y
            if not 0<=i-self.y/24<self.lines:continue
            if l[1]=='item-name':
                out.append(row(1000+i,'node-expander fa '+('fa-minus-square-o' if l[4] else 'fa-plus-square-o'),l[2]-20,y,'',12))
                if l[3]:out.append(row(2000+i,'instance-status',l[2]-6,y,l[3],10))
            out.append(row(3000+i,l[1],l[2],y,l[0]))
            if l[1]=='mate':out.append(row(4000+i,'operationObj',l[2]+50,y,l[3]))
        return out
    def solve(self):
        for name,(picks,on) in self.mates.items():
            if name.startswith('重合'):self.pos[R][:2]=self.pos[F][:2]
            else:self.pos[R][2]=self.pos[F][2]+(-1 if on else 1)*self.off_side*13
    def fresh(self):return dict(picks=[],on=self.checked,kind='重合',value=57.3)
    def commit(self):
        cmd=self.cmd
        name=cmd.get('edit')
        self.confirms.append((name or cmd['kind'],list(cmd['picks']),cmd['value'],cmd['on']))
        def land():
            self.mates[name or cmd['kind']+'1']=(list(cmd['picks']),cmd['on'])
            self.solve()
            self.cmd=None if name else self.fresh()
        self.due.append((self.clock.t+(self.slow or .3),land))
    def values(self,n):
        v,a,z=OWN[n]
        x,y,h=self.pos[n]
        turned=self.rotated and n==R
        if turned:y,z=y+17-11.392-z+z,0
        return (v+(9 if self.wrong_volume and n==R else 0),a,x,y,self.pos[F][2]+11.392 if turned else h+z)
    # Native operations
    def state(self):
        self.tick()
        d,b,f=[],[],[]
        cmd=self.cmd
        if isinstance(cmd,dict):
            d=[[1,'CmdMate','','零件\n'+'\n×\n'.join(cmd['picks'])+'\n反转尺寸']]
            b=[[60,'确定',len(cmd['picks'])<2],[61,'关闭',False]]
            if cmd['kind']=='距离':f=[[50,'INPUT','variableInputNumber1','','','',str(cmd['value']),'',[]],[51,'INPUT','dialogCheckbox1','','','',cmd['on'],'',[]]]
        elif cmd=='mass':b=[[61,'关闭',False]]
        elif cmd in ('gap','hit'):
            body='\n×\n'.join(self.sel)+('\n计算结果\n'+('间隙1-0.05mm' if cmd=='gap' else '无干涉') if self.done else '')
            d=[[1,'CmdAssemblyCheckGap' if cmd=='gap' else 'CmdCheckInterference','',body or '待检查']]
            b=[[63,'计算',False],[61,'关闭',False]]
            f=[[50,'INPUT','variableInputNumber1','','','',str(self.gap),'',[]]] if cmd=='gap' else []
        self.clock.t+=.02
        return dict(doc='d'*24,tree=[],bodies=-1,dialogs=d,buttons=b,fields=f,canvas=CANVAS,tail='',visibility='hidden' if self.clock.t<self.hidden else 'visible',hasFocus=True,saveEpoch=self.epoch)
    def panel(self,word):
        def r(ref,own,cls='',tag='SPAN'):return [ref,tag,'',cls,'',own,'','',[0,0,1,1]]
        cmd=self.cmd
        if isinstance(cmd,dict):
            if word=='@':return [r(500+i,p) for i,p in enumerate(cmd['picks'])]
            if word in ('重合','距离'):return [r(510+(word=='距离'),word,'forbidden-list-item'+(' forbidden-item-selected' if cmd['kind']==word and cmd['picks'] else ''))]
            if word=='反转尺寸':return [r(520,word,tag='LABEL')]
            if word in ('标准','机械'):return [r(521,word,'tab-item'+(' active-tab' if word=='标准' else ''))]
        if cmd in ('mass','gap','hit'):
            if word=='×':return [r(530+i,'×') for i,_ in enumerate(self.sel)]
            return [r(540+i,n) for i,n in enumerate(self.sel) if word in n]
        return []
    def send(self,*ops):
        for o in ops:
            self.clock.t+=o.get('wait',0)/1000
            self.tick()
            do,ref=o['do'],o.get('ref')
            rows=self.rows()
            if do=='assemblyInfo':
                dark=self.clock.t<self.hidden or self.silent
                return dict(assembly=len(self.shown),visibility='hidden' if self.clock.t<self.hidden else 'visible',instances=[] if dark else [r for r in rows if r[3]=='item-name'],commands=[[1,'DIV','tool-item-CmdMate']] if self.clock.t>=self.ready_at else [])
            if do=='treeRows':return dict(rows=rows[o['offset']:o['offset']+7],count=len(rows),scroll=[self.y,24*self.lines,24*len(self.content())])
            if do=='treeScroll':
                self.y=min(o['top'],max(0,24*(len(self.content())-self.lines)))
                return dict(rows=[],count=0,scroll=None)
            if do=='page':
                if self.cmd!='mass':return dict(page='')
                v='参考坐标系\n体积 = %s\n表面积 = %s\nX轴 = %s\nY轴 = %s\nZ轴 = %s\n惯性主轴'%self.values(self.sel[0]) if self.sel else ''
                return dict(page='选择当前文档\n'+v)
            if do=='inspect':
                if ref==1:return dict(chain=[[0]*8+[[]]]*2+[[2,'DIV','canvas_1','','','','','',CANVAS[0][-1]]],children=[])
                return dict(chain=[],children=[r for r in rows if r[0]==ref-1000])
            if do=='list':
                w=o['words'][0]
                if o['group']=='panels':return dict(rows=self.panel(w))
                if w=='fa-save':return dict(rows=[[71,'I','','fa fa-save','','','','',[]]])
                if o['group']=='actions':return dict(rows=[[600,'LI','','',w,'','','',[]]] if w in self.menu else [])
                raise AssertionError(o)
            text=next((r[5] for r in rows if r[0]==ref),None)
            if do=='number':
                fault=self.fault.pop(0) if self.fault else None
                if self.cmd=='gap':self.gap=o['value']
                elif fault!='lost':self.cmd['value']=o['value']+(.01 if fault else 0)
            if do=='context':
                self.on=text
                self.menu=('编辑',) if text in self.mates else ('活动',) if self.fixed==text else ('固定',)
            if do=='click':self.click(o,ref,text)
        return self.state()
    def click(self,o,ref,text):
        self.clicked.append(o.get('guard') or o.get('cmd') or o.get('label'))
        cmd,lab,sent=self.cmd,o.get('label'),o.get('cmd')
        if sent=='tool-item-CmdMate':self.cmd=self.fresh()
        elif sent=='buttonClose' or ref==61:self.cmd=None
        elif lab in ('质量属性','间隙检查','干涉检查'):
            self.cmd={'质量属性':'mass','间隙检查':'gap','干涉检查':'hit'}[lab]
            self.sel,self.done,self.gap=[],False,1
        elif ref is None:pass
        elif 1000<=ref<2000:self.open^={self.content()[ref-1000][0]}
        elif ref==600:
            if o['guard']=='编辑':
                self.edits+=1
                picks,on=self.mates[self.on]
                self.cmd=dict(picks=list(picks),on=on,kind='距离',value=13,edit=self.on)
            else:self.fixed=self.on if o['guard']=='固定' else None
            self.menu=()
        elif ref==71:
            if self.ack:
                self.epoch+=1
                self.saved=dict(mates=dict(self.mates),fixed=self.fixed)
        elif ref==60:self.commit()
        elif ref==63:self.done=True
        elif ref in (510,511):cmd['kind']='距离' if ref==511 else '重合'
        elif ref==520:cmd['on']=not cmd['on']
        elif 530<=ref<540:self.sel.pop(ref-530)
        elif isinstance(cmd,dict) and text in ('前视基准面','基准线1'):
            owner=next((l[0] for l in reversed(self.content()[:ref-3000]) if l[1]=='item-name'),'装配')
            cmd['picks'].append(text+'@'+owner)
        elif text in self.shown and cmd in ('mass','gap','hit') and text not in self.sel:self.sel.append(text)
    # Bell page
    def live(self,*a):return {}
    def shell(self,do,kind,ref,**kw):
        self.clock.t+=.05
        self.tick()
        self.library.append(do)
        if do=='libraryOpen':self.dialog_open=True
        if do=='cancel':self.dialog_open=False
        if do=='library':return dict(cards=[dict(texts=['法兰',F[:-3]],quantity=0),dict(texts=[R[:-3]],quantity=0)])
        if do=='status':return dict(open=self.dialog_open)
        if do=='libraryConfirm':
            assert self.dialog_open
            if self.drop:self.drop-=1
            else:self.server=self.server+([R] if self.partial else [R,F])
            def land():
                if self.stuck_dialog:return
                self.dialog_open=False
                if not self.stale:self.load(False)
            self.due.append((self.clock.t+5,land))
        return {}
    def load(self,fresh=True):
        self.shown=list(self.server)
        if fresh:
            self.mates,self.fixed=dict(self.saved['mates']),self.saved['fixed']
            self.cmd,self.open,self.y=None,set(),0
            self.loads+=1
        if self.shown and not self.fixed:self.fixed=self.first
        self.ready_at=self.clock.t+3

class Assembly(unittest.TestCase):
    def driver(self,sent=False,**kw):
        self.clock=Clock(self,assembly_split)
        p=patch('builtins.print')
        p.start()
        self.addCleanup(p.stop)
        self.page=Asm(self.clock,**kw)
        self.dir=folder(self)
        state=State(self.dir/'state.json','j')
        for n in (F,R):state.note(n[:-3],title=n[:-3],saved=True)
        state.set(insert_sent=sent)
        pages=Mock(at=('assembly','5'))
        pages.reload=lambda *a:self.page.load()
        pages.cad=lambda *a,**k:self.page.send()
        return SplitAssembly(self.page,self.dir,pages,split_job.load_job(JOB),state)
    def stages(self):return run_report.read(self.dir/'progress.jsonl')
    def count(self,name):return self.page.library.count(name)
    def test_complete_run(self):
        self.driver().execute()
        p=self.page
        self.assertEqual([c[:2] for c in p.confirms],[('重合',['基准线1@'+R,'基准线1@'+F]),('距离',['前视基准面@'+R,'前视基准面@'+F])])
        self.assertEqual((p.confirms[1][2:],self.count('libraryConfirm'),p.edits,p.loads,p.fixed),((13,False),1,0,1,F))
        self.assertAlmostEqual(p.pos[R][2]-p.pos[F][2],-13)
        self.assertEqual(self.stages()[-1]['stage'],'verified')
        # Both mates share one dialog.
        self.assertEqual(p.clicked.count('tool-item-CmdMate'),1)
    def test_no_canvas_operation(self):
        code=Path(assembly_split.__file__).read_text(encoding='utf8')
        self.assertFalse(re.search(r"\.pick\(|\.view\(|\.point\(|\.bg\(|\.choose\(|'(pick|move|hover)'",code))
    def test_flange_already_fixed_is_left(self):
        self.driver(first=F).execute()
        self.assertFalse({'固定','活动'}&set(self.page.clicked))
    def test_reversed_result_is_corrected_once(self):
        self.driver(off_side=1).execute()
        self.assertEqual((self.page.edits,len(self.page.confirms)),(1,3))
        self.assertEqual([r['side'] for r in self.stages() if r['stage']=='properties'],['reversed','ok','ok'])
    def test_rotated_or_wrong_part_never_passes(self):
        with self.assertRaisesRegex(ValueError,'旋转'):self.driver(rotated=True).execute()
        self.assertEqual(self.page.epoch,0)
        with self.assertRaisesRegex(ValueError,'体积'):self.driver(wrong_volume=True).execute()
        self.assertEqual(self.page.epoch,0)
    def test_stale_page_is_reloaded_not_confirmed_again(self):
        self.driver(stale=True).execute()
        self.assertEqual((self.count('libraryConfirm'),self.page.loads),(1,2))
    def test_dialog_that_stays_open_is_settled_by_a_reload(self):
        self.driver(stuck_dialog=True).execute()
        self.assertEqual((self.count('libraryConfirm'),self.page.loads),(1,2))
        with self.assertRaisesRegex(Stop,'对话框未关闭'):self.driver(stuck_dialog=True,drop=1).execute()
        self.assertEqual(self.count('libraryConfirm'),1)
    def test_lost_insert_is_repeated_only_after_an_empty_reload(self):
        self.driver(drop=1).execute()
        self.assertEqual((self.count('libraryConfirm'),self.page.loads),(2,2))
        with self.assertRaisesRegex(Stop,'仍为空'):self.driver(drop=9).execute()
        self.assertEqual((self.count('libraryConfirm'),self.page.loads),(2,2))
    def test_background_tab_is_never_taken_for_an_empty_assembly(self):
        d=self.driver(sent=True,hidden=200)
        self.page.server=[R,F]
        d.execute()
        self.assertEqual(self.count('libraryConfirm'),0)
        d=self.driver(sent=True,hidden=5000)
        self.page.server=[R,F]
        with self.assertRaisesRegex(Stop,'后台'):d.execute()
        self.assertEqual(self.count('libraryConfirm'),0)
    def test_count_without_names_stops(self):
        d=self.driver(silent=True)
        self.page.server=self.page.shown=[R,F]
        with self.assertRaisesRegex(Stop,'名称没有显示'):d.execute()
        self.assertEqual(self.count('libraryConfirm'),0)
    def test_partial_set_stops(self):
        with self.assertRaisesRegex(Stop,'部分'):self.driver(partial=True).execute()
        self.assertEqual(self.count('libraryConfirm'),1)
    def test_resume_after_confirm_reads_the_server_first(self):
        d=self.driver(sent=True)
        self.page.server=[R,F]
        d.execute()
        self.assertEqual(self.count('libraryConfirm'),0)
    def test_resume_keeps_existing_mates(self):
        d=self.driver(sent=True)
        self.page.server=[R,F]
        self.page.saved=dict(mates={'重合1':(['基准线1@'+R,'基准线1@'+F],False)},fixed=F)
        self.page.load()
        self.page.solve()
        d.execute()
        self.assertEqual([c[0] for c in self.page.confirms],['距离'])
    def test_foreign_mate_stops(self):
        d=self.driver(sent=True)
        self.page.server=[R,F]
        self.page.saved=dict(mates={'距离2':(['前视基准面@'+R,'前视基准面@'+F],False)},fixed=F)
        self.page.load()
        with self.assertRaisesRegex(ValueError,'其他配合'):d.execute()
        self.assertEqual(self.page.confirms,[])
    def test_slow_server_is_waited_for(self):
        self.driver(slow=70).execute()
        self.assertEqual(len(self.page.confirms),2)
        with self.assertRaisesRegex(TimeoutError,'勿重复'):self.driver(slow=900).execute()
        self.assertEqual(len(self.page.confirms),1)
    def test_lost_and_stepped_distance(self):
        self.driver(fault=['lost','step']).execute()
        self.assertEqual(self.page.confirms[1][2],13)
        with self.assertRaisesRegex(Stop,'距离值'):self.driver(fault=['lost']*20).execute()
        self.assertEqual(len(self.page.confirms),1)
    def test_late_preview_that_overwrites_the_distance(self):
        # Run 6504: the box went back to the present distance after it had been read back correctly.
        def late(times):
            d=self.driver()
            flip,left=d.flip_box,[times]
            def after(on):
                flip(on)
                if left[0]:
                    left[0]-=1
                    d.page_cmd()['value']=489.48
            d.page_cmd=lambda:self.page.cmd
            d.flip_box=after
            return d
        late(2).execute()
        self.assertEqual([c[2] for c in self.page.confirms if c[0]=='距离'],[13])
        with self.assertRaisesRegex(Stop,'改回'):late(99).execute()
        self.assertNotIn('距离',[c[0] for c in self.page.confirms])
    def test_checkbox_is_set_from_either_state(self):
        for on in (True,False):
            self.driver(checked=on).execute()
            self.assertIs(self.page.confirms[1][3],False)
    def test_short_tree_window_is_scrolled(self):
        self.driver(lines=13).execute()
        self.assertEqual(self.stages()[-1]['stage'],'verified')
    def test_lost_save_is_found_after_reopening(self):
        # No receipt, and the page really forgets the work: the reopened file must not pass.
        with self.assertRaisesRegex(ValueError,'实例状态不符'):self.driver(ack=False).execute()
        self.assertNotIn('verified',[r['stage'] for r in self.stages()])

class Tree(unittest.TestCase):
    def row(self,text,y,cls='name',x=60,tip=''):return [y,'SPAN','',cls,tip,text,'','',[x,y,50,20]]
    def test_datum_belongs_to_its_instance(self):
        rows=[self.row('前视基准面',0),self.row(R,24,'item-name'),self.row('前视基准面',48),self.row(F,72,'item-name'),self.row('前视基准面',96),self.row('配合',120)]
        self.assertEqual([owned(rows,[R,F],n,'前视基准面')[1][0] for n in (R,F)],[48,96])
        self.assertIsNone(owned(rows[:4],[R,F],F,'前视基准面')[1])
        with self.assertRaises(ValueError):owned(rows+[self.row('前视基准面',108)],[R,F],F,'前视基准面')
        with self.assertRaises(ValueError):owned(rows+[self.row(R,200,'item-name')],[R,F],R,'前视基准面')
    def test_mates(self):
        rows=[self.row('重合1',0),self.row('[A<1>，A<2>]',0,'operationObj'),self.row('距离10 [B<1>，A<1>]',24),self.row('前视基准面',48)]
        self.assertEqual(read_mates(rows),{'重合1':{'A<1>','A<2>'},'距离10':{'A<1>','B<1>'}})
    def test_shortened_text_uses_the_title(self):
        self.assertEqual(assembly_split.label(self.row('圆柱-D41.9-70...',0,tip=R)),R)
        self.assertEqual(assembly_split.label(self.row('固定',0,tip='状态')),'固定')

if __name__=='__main__':unittest.main()
