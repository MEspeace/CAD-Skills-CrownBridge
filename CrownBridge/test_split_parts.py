"""Offline tests: job file, file pages and part building. Scripted pages stand in for Bell,
so these check decisions, readbacks and click counts, not how CrownCAD behaves."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import assembly_series,bell_pages,bench_native,bridge_only,bridge_series,part_series,split_job,split_run
from bell_pages import Pages,State,Stop
from bench_native import PRE
from fastlink import NotDelivered

HERE=Path(__file__).resolve().parent
JOB=HERE.parent/'Flange/assembly-job.json'
CANVAS=[[1,'CANVAS','','','','','','',[0,88,1543,568]]]

class Clock:
    """Time that only sleep() and page operations advance."""
    def __init__(self,case,*modules):
        self.t=0
        for m in {assembly_series,bell_pages,bench_native,bridge_only,bridge_series,part_series,*modules}:
            for name,value in (('now',lambda:self.t),('time',Mock(sleep=self.sleep))):
                if hasattr(m,name):
                    p=patch.object(m,name,value)
                    p.start()
                    case.addCleanup(p.stop)
    def sleep(self,s):self.t+=s

def folder(case):
    d=tempfile.TemporaryDirectory()
    case.addCleanup(d.cleanup)
    return Path(d.name)

class JobFile(unittest.TestCase):
    def setUp(self):
        self.dir=folder(self)
        for f in ('Flange-CN-M.calls.json','Rod-D41.9.calls.json'):(self.dir/f).write_bytes((JOB.parent/f).read_bytes())
        self.job=json.loads(JOB.read_text(encoding='utf8'))
    def load(self,job):
        (self.dir/'job.json').write_text(json.dumps(job),encoding='utf8')
        return split_job.load_job(self.dir/'job.json')
    def test_example(self):
        j=self.load(self.job)
        self.assertEqual([(m['name'],m['picks']) for m in j['mates']],[('重合1',[('rod-1','基准线1'),('flange-1','基准线1')]),('距离1',[('rod-1','前视基准面'),('flange-1','前视基准面')])])
        self.assertEqual(j['parts']['rod']['recipe']['fields'],[0,0,0,20.95,60])
        right,wrong=split_job.offsets(j)
        self.assertEqual([round(v,3) for v in right+wrong],[0,0,5.608,0,0,31.608])
    def test_refused_before_any_write(self):
        def change(f):
            j=copy.deepcopy(self.job)
            f(j)
            with self.assertRaises((ValueError,KeyError)):self.load(j)
        a=lambda j:j['assembly']
        change(lambda j:j.update(extra=1))
        change(lambda j:j['parts'][1].update(name=j['parts'][0]['name']))
        change(lambda j:j['parts'][1].update(name='a/b'))
        change(lambda j:j['parts'][1].update(calls='none.json'))
        change(lambda j:j['parts'][1]['expect'].update(volume_mm3=82000))
        change(lambda j:a(j)['mates'][0].update(type='gear'))
        change(lambda j:a(j)['mates'][0]['a'].pop('datum'))
        change(lambda j:a(j)['mates'][0]['a'].update(datum='面1'))
        change(lambda j:a(j)['mates'][1].update(value_mm=12))
        change(lambda j:a(j)['mates'][1]['a'].update(instance='flange-1'))
        change(lambda j:a(j)['mates'].pop(0))
        change(lambda j:a(j)['instances'][1].update(fixed=True))
        change(lambda j:j['checks']['mass'].update(centroid_from_reference_mm=[0,0,18.517]))
        change(lambda j:j['checks'].update(far_end={}))
        change(lambda j:j['checks']['tolerance'].update(centroid_mm=1))

class Direction(unittest.TestCase):
    right,wrong=[0,0,5.608],[0,0,31.608]
    def side(self,d,at=(330.674,330.674,300),tol=.005):
        return split_job.judge(list(at),[a+b for a,b in zip(at,d)],self.right,self.wrong,tol)
    def test_independent_of_position(self):
        for at in ((0,0,0),(330.674,-5,318.561),(-1000,20,3)):
            self.assertEqual((self.side((0,0,5.608),at),self.side((0,0,31.608),at)),('ok','reversed'))
    def test_tolerance(self):
        self.assertEqual(self.side((.004,-.004,5.612)),'ok')
        with self.assertRaisesRegex(ValueError,'不同轴'):self.side((.006,0,5.608))
        with self.assertRaisesRegex(ValueError,'轴向距离'):self.side((0,0,5.62))
    def test_rotated_is_reported_not_passed(self):
        for d in ((5.608,0,0),(0,0,-5.608),(0,31.608,0)):
            with self.assertRaisesRegex(ValueError,'旋转'):self.side(d)
    def test_combined_centroid(self):
        a=dict(volume_mm3=284270.153,area_mm2=1,centroid_mm=[0,0,11.392])
        for z,want in ((17,12.656),(43,18.517)):
            c=split_job.combined(a,dict(volume_mm3=82731.172,area_mm2=1,centroid_mm=[0,0,z]))['centroid_mm'][2]
            self.assertAlmostEqual(c,want,2)
    def test_mass_text(self):
        text='体积 = 1.5\n表面积 = 2\n重心\nX轴 = 330.674\nY轴 = -3\nZ轴 = 0.000\n惯性主轴\nX轴 = 9'
        self.assertEqual(split_job.read_mass(text),dict(volume_mm3=1.5,area_mm2=2.0,centroid_mm=[330.674,-3.0,0.0]))
        self.assertIsNone(split_job.read_mass(text.replace('Z轴 = 0.000','')))
        self.assertIsNone(split_job.read_mass(''))

class Site:
    """Bell lists and design pages, one tab. Creating opens the new file after a delay."""
    def __init__(self,clock,files=(),delay=8,empty_first=0,drop=False,cad_delay=12,stuck=0):
        self.clock,self.files,self.delay=clock,list(files),delay
        self.kind,self.ref,self.inst='partList',None,'s0'
        self.empty_until=empty_first
        self.drop,self.cad_delay,self.stuck=drop,cad_delay,stuck
        self.log,self.go_at,self.opened=[],None,clock.t
        self.instance=self.scope=self.page=None
        self.jobs=0
        self.t0=0
        self.n=100
    def tick(self):
        if self.go_at and self.clock.t>=self.go_at[0]:
            _,self.kind,self.ref=self.go_at
            self.go_at=None
            self.new()
    def new(self):
        self.n+=1
        self.inst='s%d'%self.n
        self.opened=self.clock.t
    def allow(self,*a):pass
    def aim(self,kind,ref):self.page=dict(kind=kind,id=ref)
    def live(self,surface,kind=None,ref=None):
        self.tick()
        if kind not in (None,self.kind) or ref not in (None,self.ref):return {}
        if surface=='cad' and (self.kind.endswith('List') or self.clock.t<self.opened+self.cad_delay or self.stuck):return {}
        return {self.inst+surface:dict(kind=self.kind,id=self.ref)}
    def shell(self,do,kind,ref=None,**kw):
        self.tick()
        self.clock.t+=.05
        assert (kind,ref)==(self.kind,self.ref),'wrong page'
        self.log.append(do)
        if do=='files':
            shown=[] if self.clock.t<self.empty_until else self.files
            return dict(counts={n:sum(f==n for f,_ in shown) for n in kw['names']},rows=len(shown),more=False)
        if do=='status':return dict(open=False,spinning=False)
        if do=='createPrepare':self.typed=kw['name']
        elif do=='createConfirm':
            if self.drop:return {}
            self.files.insert(0,(self.typed,str(9000+len(self.files))))
            self.go_at=(self.clock.t+self.delay,'part',self.files[0][1])
        elif do=='open':self.go_at=(self.clock.t+1,'part',next(i for f,i in self.files if f==kw['name']))
        elif do=='goto':self.go_at=(self.clock.t+1,kw['to']['kind'],kw['to']['id'])
        elif do=='reload':
            self.stuck=max(0,self.stuck-1)
            self.new()
        else:raise AssertionError(do)
        return {}

class Files(unittest.TestCase):
    def pages(self,**kw):
        self.clock=Clock(self)
        self.site=Site(self.clock,**kw)
        self.dir=folder(self)
        p=Pages(self.site,State(self.dir/'state.json','j'),Mock())
        p.attach()
        return p
    def again(self):
        """The next process, with the state on disk and the list page open."""
        self.site.kind,self.site.ref,self.site.go_at='partList',None,None
        self.site.new()
        p=Pages(self.site,State(self.dir/'state.json','j'),Mock())
        p.attach()
        return p
    def test_create_once_and_reopen_by_id(self):
        p=self.pages(files=[('旧','1')])
        ref=p.file('part','新')
        self.assertEqual((ref,self.site.log.count('createConfirm')),('9001',1))
        self.assertEqual(self.again().file('part','新'),ref)
        self.assertEqual(self.site.log.count('createConfirm'),1)
    def test_existing_name_is_refused(self):
        p=self.pages(files=[('新','1')])
        with self.assertRaisesRegex(Stop,'已存在'):p.file('part','新')
        self.assertNotIn('createPrepare',self.site.log)
    def test_empty_reading_while_loading_is_not_believed(self):
        p=self.pages(files=[('新','1'),('b','2')],empty_first=4)
        with self.assertRaisesRegex(Stop,'已存在'):p.file('part','新')
    def test_really_empty_list(self):
        self.assertEqual(self.pages().file('part','新'),'9000')
        self.assertGreaterEqual(self.clock.t,5)
    def test_lost_confirm_is_never_repeated(self):
        p=self.pages(files=[('旧','1')],drop=True)
        with self.assertRaises(TimeoutError):p.file('part','新')
        with self.assertRaisesRegex(Stop,'已提交过一次'):self.again().file('part','新')
        self.assertEqual(self.site.log.count('createConfirm'),1)
    def test_resume_after_a_stop_between_confirm_and_opening(self):
        p=self.pages(files=[('旧','1')],delay=500)
        with self.assertRaises(TimeoutError):p.file('part','新')
        self.assertEqual(self.again().file('part','新'),'9001')
        self.assertEqual((self.site.log.count('createConfirm'),self.site.log.count('open')),(1,1))
    def test_user_page_is_not_left(self):
        self.clock=Clock(self)
        site=Site(self.clock)
        site.kind,site.ref='part','55'
        with self.assertRaisesRegex(Stop,'列表页'):Pages(site,State(folder(self)/'s.json','j'),Mock()).attach()
        self.assertEqual(site.log,[])
    def test_changed_job_is_refused(self):
        self.pages()
        with self.assertRaises(ValueError):State(self.dir/'state.json','other')
    def load(self,**kw):
        p=self.pages(files=[('件','7')],**kw)
        p.state.note('件',id='7')
        p.go('part','7')
        p.cad_ready=lambda kind:dict(doc='d'*24)
        p.title=lambda n:n
        return p
    def test_slow_page_is_not_reloaded(self):
        p=self.load(cad_delay=50)
        p.cad('part','7','件')
        self.assertNotIn('reload',self.site.log)
    def test_stuck_page_is_reloaded_at_most_twice(self):
        p=self.load(stuck=1)
        p.cad('part','7','件')
        self.assertEqual(self.site.log.count('reload'),1)
        p=self.load(stuck=5)
        with self.assertRaises(TimeoutError):p.cad('part','7','件')
        self.assertEqual(self.site.log.count('reload'),2)

class CAD:
    """An editor with the cylinder, axis, mass and save commands. Counts every 确定."""
    pace=.32
    volume=82731.172
    jobs=ticks=0
    states={}
    t0=0
    def __init__(self,clock,tree=(),faults=(),title='件'):
        self.clock,self.nodes,self.faults,self.name=clock,list(tree),list(faults),title
        self.cmd,self.vals,self.picks=None,[],[]
        self.epoch=0
        self.scope=None
        self.phase='prepare'
        self.confirms=[]
        self.menu=None
        self.ack=True
        self.late=None
    def state(self):
        if self.late and self.clock.t>=self.late[0]:
            self.vals[self.late[1]]=self.late[2]
            self.late=None
        d,b,f=[],[],[]
        if self.cmd=='cyl':
            d=[[1,'CmdCylinder','','X坐标 半径 高度']]
            f=[[50+i,'INPUT','variableInputNumber%d'%i,'','','',str(v),'',[]] for i,v in enumerate(self.vals)]
            b=[[60,'确定',self.vals[3]<=0]]
        if self.cmd=='axis':
            d=[[1,'CmdRefLine','','类型\n两平面\n'+'\n×\n'.join(self.picks)]]
            b=[[62,'应用',True],[60,'确定',len(self.picks)<2],[61,'关闭',False]]
        if self.cmd=='mass':b=[[61,'关闭',False]]
        self.clock.t+=.02
        return dict(tree=PRE+self.nodes,bodies=int(bool(self.nodes)),dialogs=d,buttons=b,fields=f,canvas=CANVAS,
            tail='选择当前文档' if self.cmd=='mass' else '',visibility='visible',hasFocus=True,version='0.6.0',saveEpoch=self.epoch)
    def rows(self,group,words):
        w=words[0]
        def r(ref,own='',cls='',id=''):return [ref,'SPAN',id,cls,'',own,'','',[0,0,1,1]]
        if w=='ZoomToFit':return [r(70,id='tool-item-ZoomToFit')]
        if w=='fa-save':return [r(71,cls='fa fa-save')]
        if group=='tree':return [r(80+i,n,'feature-title') for i,n in enumerate(PRE+self.nodes) if w in n]
        if w=='长方体':return [r(72,'长方体')]
        if w=='圆柱体':return [r(80+i,n,'feature-title') for i,n in enumerate(PRE+self.nodes) if w in n]+([r(73,'圆柱体')] if self.menu=='body' else [])
        if w=='基准面':return [r(80+i,n,'feature-title') for i,n in enumerate(PRE) if w in n]+[r(74,'基准面')]
        if w=='基准线':return [r(75,'基准线')] if self.menu=='datum' else []
        raise AssertionError((group,words))
    def send(self,*ops):
        for o in ops:
            self.clock.t+=o.get('wait',0)/1000
            do,ref,cmd=o['do'],o.get('ref'),o.get('cmd')
            if do=='list':return dict(rows=self.rows(o['group'],o['words']))
            if do=='page':
                v=self.volume
                return dict(page=self.name+'\n'+('参考坐标系\n体积 = %.3f\n表面积 = 10655.670\nX轴 = 0.000\nY轴 = 0.000\nZ轴 = 30.000\n惯性主轴'%v if self.cmd=='mass' and self.nodes else ''))
            if do=='inspect':
                if ref==1:return dict(chain=[[0]*8+[[]]]*2+[[2,'DIV','canvas_1','','','','','',CANVAS[0][-1]]],children=[])
                return dict(chain=[],children=[[76 if ref==72 else 77,'I','','menu-arrow','','','','',[]]] if len(o['route'])>1 else [])
            if do=='number':
                i=ref-50
                fault=self.faults.pop(0) if self.faults else None
                if fault=='late':self.late=(self.clock.t+.3,i,o['value']+.01)
                self.vals[i]=self.vals[i] if fault=='lost' else o['value']+(.01 if fault=='step' else 0)
            if do=='click':
                if ref==76:self.menu='body'
                elif ref==77:self.menu='datum'
                elif ref==73:self.cmd,self.vals='cyl',[0,0,0,10,20]
                elif ref==75:self.cmd,self.picks='axis',[]
                elif o.get('label')=='质量属性':self.cmd='mass'
                elif cmd=='buttonClose':self.cmd=None
                elif ref==71 and self.ack:self.epoch+=1
                elif self.cmd=='axis' and ref and 80<=ref<84:self.picks.append(PRE[ref-80])
                elif cmd=='buttonConfirm' or ref==60:
                    self.confirms.append((self.cmd,list(self.vals)))
                    self.nodes.append('圆柱体1' if self.cmd=='cyl' else '基准线1')
                    self.cmd=None
        return self.state()

class Parts(unittest.TestCase):
    def build(self,key='rod',reopen=None,**kw):
        self.clock=Clock(self)
        self.cad=CAD(self.clock,**kw)
        job=split_job.load_job(JOB)
        self.marks=[]
        with patch('builtins.print'):
            return part_series.build(self.cad,folder(self),job['parts'][key],'件',job['tol'],lambda s,**kw:self.marks.append(s),reopen and (lambda:reopen(self.cad)))
    def test_cylinder_axis_and_save(self):
        self.build()
        self.assertEqual(self.cad.nodes,['圆柱体1','基准线1'])
        self.assertEqual([c for c,_ in self.cad.confirms],['cyl','axis'])
        self.assertEqual((self.cad.epoch,self.marks),(1,['part.start','part.axis','part.saved']))
    def test_lost_stepped_and_late_values_are_corrected_before_the_only_confirm(self):
        for faults in (['lost'],['step'],['lost','step','lost'],['late'],[None,'late']):
            self.build(faults=faults)
            self.assertEqual(self.cad.confirms[0],('cyl',[0,0,0,20.95,60]),faults)
    def test_values_that_never_hold_are_not_confirmed(self):
        with self.assertRaisesRegex(ValueError,'未确认'):self.build(faults=['lost']*40)
        self.assertEqual(self.cad.confirms,[])
    def test_resume_continues_from_the_tree(self):
        self.build(tree=['圆柱体1'])
        self.assertEqual([c for c,_ in self.cad.confirms],['axis'])
        self.build(tree=['圆柱体1','基准线1'])
        self.assertEqual((self.cad.confirms,self.cad.epoch),([],1))
    def test_unknown_tree_is_left_alone(self):
        for tree in (['草图1'],['圆柱体1','圆柱体2'],['圆柱体1','基准线2']):
            with self.assertRaises(Stop):self.build(tree=tree)
            self.assertEqual((self.cad.confirms,self.cad.epoch),([],0))
    def test_wrong_size_is_not_saved(self):
        with patch.object(CAD,'volume',82740.),self.assertRaisesRegex(ValueError,'未保存'):self.build(tree=['圆柱体1'])
        self.assertEqual(self.cad.epoch,0)
    def test_unconfirmed_save_is_not_reported(self):
        with patch.object(CAD,'__init__',lambda s,*a,_i=CAD.__init__,**k:(_i(s,*a,**k),setattr(s,'ack',False))[0]):
            with self.assertRaisesRegex(TimeoutError,'保存未确认'):self.build(tree=['圆柱体1','基准线1'])
        self.assertNotIn('part.saved',self.marks)
    def test_missing_receipt_is_settled_by_the_reopened_file(self):
        silent=lambda s,*a,_i=CAD.__init__,**k:(_i(s,*a,**k),setattr(s,'ack',False))[0]
        opened=[]
        with patch.object(CAD,'__init__',silent):
            self.build(tree=['圆柱体1'],reopen=lambda cad:opened.append(1))
            self.assertEqual((opened,self.marks[-2:]),([1],['save.reopen','part.saved']))
            # The server never got the axis: the reopened file shows it, and nothing is reported as saved.
            with self.assertRaisesRegex(ValueError,'保存没有生效'):self.build(tree=['圆柱体1'],reopen=lambda cad:cad.nodes.pop())
            self.assertNotIn('part.saved',self.marks)
    def test_flange_uses_the_recorded_run_once(self):
        nodes=['草图1','拉伸凸台/基体1','草图2','拉伸凸台/基体2','草图3','拉伸切除1','草图4','拉伸切除2','圆周阵列1']
        native=json.loads((HERE.parent/'Flange/bell-native.json').read_text(encoding='utf8'))
        ran=[]
        def run(r):
            ran.append(r.con.phase)
            self.assertEqual(r.plan[0]['diameter_mm'],144)
            r.con.nodes.extend(nodes)
        with patch.object(part_series.SplitRun,'run',run),patch.object(part_series.SplitRun,'properties',lambda r:(native['volume_mm3'],native['area_mm2'],native['centroid_mm'])):
            self.build('flange')
            self.assertEqual((ran,self.cad.nodes,self.cad.phase),(['model'],nodes+['基准线1'],'prepare'))
            self.build('flange',tree=nodes)
            self.assertEqual(len(ran),1)

class Command(unittest.TestCase):
    """split_run.run with scripted pages and drivers: order, separate files and resume."""
    def go(self,d,fail=None,**kw):
        calls=[]
        class Link:
            t0=0
            jobs=0
            def __init__(self,*a):pass
            def __enter__(self):return self
            def __exit__(self,*a):pass
        class P:
            def __init__(self,link,state,mark):self.state=state
            at=('assembly','9')
            def attach(self):calls.append('attach')
            def starting(self,at):
                self.at=at
                return self
            def file(self,kind,name):
                slot=self.state.file(name)
                if not slot.get('id'):
                    calls.append(('create',kind,name))
                    self.state.note(name,id=str(len(calls)))
                return slot['id']
            def cad(self,kind,ref,name):self.state.note(name,title=name,document=ref)
        def build(link,folder,part,title,tol,log,reopen):
            calls.append(('build',part['recipe']['kind'],title))
            if fail==part['recipe']['kind']:raise Stop('x')
            return {}
        class A:
            def __init__(self,link,folder,pages,job,state):pass
            def execute(self):
                calls.append('assemble')
                if fail=='assembly':raise Stop('y')
        import assembly_split
        with patch.object(split_run,'PageLink',Link),patch.object(split_run,'Pages',P),patch.object(split_run,'build',build),patch.object(assembly_split,'SplitAssembly',A),patch('builtins.print'):
            try:split_run.run(JOB,d,**kw)
            except Stop:calls.append('stop')
        return calls
    F,R,A='法兰-D144-7001','圆柱-D41.9-7001','法兰装配-7001'
    def test_each_part_has_its_own_file(self):
        self.assertEqual(self.go(folder(self)/'x'),['attach',('create','part',self.F),('build','flange',self.F),('create','part',self.R),('build','cylinder',self.R),('create','assembly',self.A),'assemble'])
    def test_resume_never_creates_again(self):
        d=folder(self)/'x'
        self.assertEqual(self.go(d,fail='cylinder')[-1],'stop')
        self.assertEqual(self.go(d,resume=True,fail='assembly'),['attach',('build','cylinder',self.R),('create','assembly',self.A),'assemble','stop'])
        self.assertEqual(self.go(d,resume=True),['attach','assemble'])
    def test_single_part_and_existing_file(self):
        d=folder(self)/'x'
        self.assertEqual(self.go(d,parts=['rod'],assemble=False,use={self.R:'77'}),['attach',('build','cylinder',self.R)])
        # Without the flange there is no assembly.
        self.assertNotIn('assemble',self.go(folder(self)/'y',parts=['rod']))
    def test_drawings_follow_the_assembly(self):
        import drawing_run
        def draw(link,pages,folder,todo,log):self.drawn=(folder.name,[p['name'] for p in todo.values()],pages.at)
        self.drawn=None
        d=folder(self)/'x'
        with patch.object(drawing_run,'draw',draw):
            self.assertEqual(self.go(d,drawing=True)[-1],'assemble')
            self.assertEqual(self.drawn[:2],('drawing',[self.F,self.R]))
            self.drawn=None
            self.assertEqual(self.go(folder(self)/'y',drawing=True,fail='assembly')[-1],'stop')
        self.assertIsNone(self.drawn)
        with self.assertRaisesRegex(ValueError,'--drawing'):split_run.run(JOB,folder(self)/'z',parts=['rod'],drawing=True)
    def test_new_folder_and_resume_are_explicit(self):
        d=folder(self)
        with self.assertRaisesRegex(ValueError,'没有可继续'):split_run.run(JOB,d/'x',resume=True)
        with self.assertRaises(FileExistsError):split_run.run(JOB,d)
        with self.assertRaisesRegex(ValueError,'use'):split_run.run(JOB,d/'x',use={'别的':'1'})
        self.assertFalse((d/'x').exists())
    def test_report(self):
        import run_report
        rows=[dict(stage='split.start',elapsed=0)]
        for i,(name,_) in enumerate(run_report.SPLIT):
            stage,_,more=name.partition(':')
            rows.append(dict(stage=stage,elapsed=i+1,**({'part':more} if stage=='part.saved' else {'kind':more} if stage=='mate' else {})))
        self.assertEqual(run_report.analyse(rows)['outcome'],'verified')
        stopped=rows[:3]+[dict(stage='stopped',elapsed=9,error='e')]
        r=run_report.analyse(stopped)
        self.assertEqual((r['outcome'],r['next_step']),('stopped','inserted'))
        r=run_report.analyse(stopped+[dict(stage='split.start',elapsed=0)]+rows[3:])
        self.assertEqual((r['outcome'],r['next_step']),('verified',None))
        code=''.join((HERE/f).read_text(encoding='utf8') for f in ('part_series.py','assembly_split.py'))
        for name,_ in run_report.SPLIT:self.assertIn("'"+name.split(':')[0]+"'",code)

if __name__=='__main__':unittest.main()
