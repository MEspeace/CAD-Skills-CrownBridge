"""Offline tests for the assembly catalogue. A scripted page answers the real operations,
so these check decisions and click counts, not how CrownCAD itself behaves."""
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import assembly_series as mod
import run_report
from test_picks import Clock,CANVAS

PART,DRAW='a'*24,'d'*24

class Page:
    """One part tab, at most one drawing, and a project picker with a search field."""
    pace=.32
    jobs=0
    def __init__(self,clock,listed=0,after_reload=0,others=()):
        """listed / after_reload: seconds after the first query / after the reload until
        the new assembly appears; None means never."""
        self.clock,self.listed,self.after,self.others=clock,listed,after_reload,list(others)
        self.doc,self.instance,self.ui,self.query='part','i1',None,''
        self.asm='法兰装配-6101'
        self.first_query=self.reload_at=None
        self.name='工程图1'
        self.created=self.reloads=self.views=0
        self.opened,self.clicked,self.log=[],[],[]
        self.tabs=['part']
        self.scope=None
        self.phase='prepare'
    # What the page shows
    def names(self):
        start,delay=(self.first_query,self.listed) if self.reload_at is None else (self.reload_at,self.after)
        new=[self.asm] if start is not None and delay is not None and self.clock.t>=start+delay else []
        return [n for n in self.others+new if self.query in n]
    def state(self):
        d,b,f=[],[],[]
        if self.ui in('new','template'):
            d=[[1,'','','新建文档\n'+('GB_A0' if self.ui=='template' else '')]]
            f=[[20,'INPUT','','form-control','','',self.name,'',[]],[21,'INPUT','','','','',False,'',[]]]
            b=[[22,'创建',False]]
        if self.ui in('picker','chosen'):
            d=[[1,'CmdStandardThreeViews','','当前项目\n'+(self.chosen+' 主分支' if self.ui=='chosen' else '')]]
            f=[[30,'INPUT','dialogInputSearch1','','','',self.query,'',[]]]
            b=[[31,'确定',self.ui!='chosen'],[32,'关闭',False]]
        if self.ui=='done':b=[[32,'关闭',False]]
        return dict(doc=PART if self.doc=='part' else DRAW,instance=self.instance,bodies=2 if self.doc=='part' else -1,
            canvas=CANVAS,dialogs=d,buttons=b,fields=f,tail='')
    def text(self):
        return '' if self.doc=='part' else '图纸1\n'+self.name+''.join('\n工程图视图%d'%i for i in range(1,self.views*3+1))
    def rows(self,words):
        w=words[0]
        def row(ref,tag='SPAN',id='',cls='',tip='',own=''):return [ref,tag,id,cls,tip,own,'','',[]]
        if w.startswith('tab-'):
            # The real filter is a substring match, so another tab can be returned as well.
            ids={'part':PART,'drawing':DRAW}
            return [row(40+i,'DIV','tab-'+ids[t]) for i,t in enumerate(self.tabs) if w=='tab-'+ids[t]]+[row(49,'DIV',w+'-close')]
        if w=='工程图':return [row(23,own='工程图')]
        if w=='DrawingStandardThreeViews':return [row(24,'DIV','tool-item-'+w)] if self.doc=='drawing' else []
        if self.ui!='picker':return []
        if w=='装配':return [row(33,id='dialogTabSpan2',cls='active-tab',own='装配')]
        if w=='doc-element-content':return [row(100+i,'DIV',cls=w) for i,_ in enumerate(self.names())]
        return [row(200+i,tip=n) for i,n in enumerate(self.names()) if w in n]
    # What the driver sends
    def call(self,**kw):
        assert kw['action']=='openKnown' and kw['target']=='test' and kw['instance']==self.instance
        assert not self.state()['buttons'],'The extension refuses a route while a command is open'
        self.reloads+=1
        self.reload_at=self.clock.t
        self.instance='i%d'%(self.reloads+1)
        self.doc='part'
        self.tabs=['part']
        return dict(opening='test')
    def send(self,*ops):
        for o in ops:
            self.log.append(o)
            self.clock.t+=o.get('wait',0)/1000
            do,ref=o['do'],o.get('ref')
            if do=='page':return dict(page=self.text())
            if do=='list':return dict(rows=self.rows(o['words']))
            if do=='inspect':
                if ref==1:return dict(chain=[[0,'','','','','','','',[]]]*2+[[2,'DIV','canvas_1','','','','','',CANVAS[0][-1]]])
                return dict(chain=[[ref,'SPAN','','','','','','',[]],[ref-100,'DIV','','doc-element-content','','','','',[]]],children=[])
            if do=='documents':self.ui,self.name='new','工程图%d'%(self.created+1)
            elif do=='cadName':self.name=o['value']
            elif do=='documentSearch':
                self.query=o['value']
                if self.first_query is None:self.first_query=self.clock.t
            elif do=='click':self.click(o,ref)
        return self.state()
    def click(self,o,ref):
        self.clicked.append(o.get('guard'))
        if ref==23:self.ui='template'
        elif ref==22:
            self.created+=1
            self.doc,self.ui='drawing',None
            self.tabs.append('drawing')
        elif ref==24:self.ui,self.query='picker',''
        elif ref in(40,41):self.doc=self.tabs[ref-40]
        elif ref==31:
            self.views+=1
            self.ui='done'
        elif ref==32:self.ui=None
        elif ref and 100<=ref<200:
            self.chosen=self.names()[ref-100]
            self.opened.append(self.chosen)
            self.ui='chosen'

class Catalog(unittest.TestCase):
    def trial(self,catalog_first=True,**kw):
        clock=Clock(self)
        p=patch.object(mod,'TEST',PART)
        p.start()
        self.addCleanup(p.stop)
        self.page=Page(clock,**kw)
        t=mod.Trial(self.page,Path('.'),6101,mod.native_plan(mod.load(mod.source)),catalog_first)
        self.stages=[]
        t.mark=lambda stage,**kw:self.stages.append((stage,kw))
        t.send()
        return t
    def run_picker(self,t):
        if not t.catalog_first:t.refresh_catalog()
        t.new_drawing()
        t.picker()
    def order(self):return [s for s,_ in self.stages]
    def check(self,reloads,views=1,created=None):
        p=self.page
        self.assertEqual((p.reloads,p.created,p.views,p.clicked.count('确定')),(reloads,created or 1+reloads,views,views))
        self.assertEqual(p.opened,[p.asm]*views)
        # Save Bodies belongs to an earlier step and is never touched here.
        self.assertNotIn('保存实体',str(p.log))
    def test_found_at_once_without_reload(self):
        t=self.trial()
        self.run_picker(t)
        self.check(0)
        self.assertEqual(self.order(),['drawing','catalog.query','catalog.match','catalog_ready','views'])
    def test_found_late_without_reload(self):
        t=self.trial(listed=9)
        self.run_picker(t)
        self.check(0)
        self.assertGreaterEqual(dict(self.stages)['catalog.match']['seconds'],9)
    def test_absent_then_found_after_one_reload(self):
        t=self.trial(listed=None)
        self.run_picker(t)
        self.check(1)
        self.assertEqual(self.order(),['drawing','catalog.query','catalog.absent','catalog.reload','drawing','catalog.query','catalog.match','catalog_ready','views'])
        self.assertEqual(self.page.clicked[-5:],['创建','DrawingStandardThreeViews','doc-element-content','确定','关闭'])
        # The second drawing has its own name; the first is left without views.
        self.assertEqual((self.page.name,t.drawing),('视图-6101-2',)*2)
    def test_still_absent_after_reload_stops(self):
        t=self.trial(listed=None,after_reload=None)
        with self.assertRaisesRegex(TimeoutError,'法兰装配-6101 is not listed after one reload'):self.run_picker(t)
        self.check(1,views=0)
        self.assertEqual(self.order().count('catalog.absent'),2)
    def test_similar_old_name_is_never_chosen(self):
        old=['法兰装配-61012','旧法兰装配-6101']
        t=self.trial(listed=None,after_reload=None,others=old)
        with self.assertRaises(TimeoutError):self.run_picker(t)
        self.check(1,views=0)
    def test_exact_name_is_chosen_beside_similar_names(self):
        t=self.trial(listed=3,others=['法兰装配-61012','旧法兰装配-6101'])
        self.run_picker(t)
        self.check(0)
    def test_several_rows_are_not_accepted_early(self):
        t=self.trial(others=['法兰装配-61012'])
        self.run_picker(t)
        self.check(0)
        self.assertGreaterEqual(dict(self.stages)['catalog.match']['seconds'],1)
    def test_two_documents_with_the_same_name_stop(self):
        t=self.trial(others=['法兰装配-6101'])
        with self.assertRaises(TimeoutError):self.run_picker(t)
        self.assertEqual((self.page.opened,self.page.views),([],0))
    def test_default_reloads_first_and_only_once(self):
        t=self.trial(catalog_first=False,listed=None,after_reload=None)
        with self.assertRaises(TimeoutError):self.run_picker(t)
        self.check(1,views=0,created=1)
        self.assertEqual(self.order()[:2],['catalog_ready','drawing'])
    def test_execute_order(self):
        for first,want in [(True,['commit_split','new_drawing','picker']),(False,['commit_split','refresh_catalog','new_drawing','picker'])]:
            t=self.trial(catalog_first=first)
            seen=[]
            for name in ('home','model','start_split','name_split','commit_split','refresh_catalog','new_drawing','picker'):
                setattr(t,name,lambda n=name:seen.append(n))
            t.jump=Mock(side_effect=KeyboardInterrupt)
            with self.assertRaises(KeyboardInterrupt):t.execute()
            self.assertEqual(seen[4:],want)

class Steps(unittest.TestCase):
    """The visible steps next to the picker that now poll instead of waiting."""
    def test_jump_menu_is_polled_and_clicked_once(self):
        clock=Clock(self)
        t=mod.Trial(mod.Link(Path('.'),.32),Path('.'),6101,mod.native_plan(mod.load(mod.source)))
        t.draw_id=DRAW
        sent=[]
        def send(*ops):
            sent.extend(ops)
            t.s=dict(doc=DRAW,buttons=[],tail='')
            return t.s
        def rows(group,word):
            if group=='labels':return [[5,'SPAN','','','','工程图视图1']]
            return [[6,'LI','','','跳转装配','']] if clock.t>=2 else []
        t.send,t.rows,t.change=send,rows,Mock(side_effect=KeyboardInterrupt)
        send()
        with patch.object(mod,'page',return_value=t.asm),self.assertRaises(KeyboardInterrupt):t.jump()
        self.assertEqual([o['ref'] for o in sent if o['do']=='click'],[6])
        self.assertEqual(sum(o['do']=='context' for o in sent),1)
    def test_report_after_a_deferred_catalogue(self):
        def rows(*names):return [dict(stage=n,elapsed=i) for i,n in enumerate(names)]
        early=['bound','complete','saved','cylinder','pair_saved','names','parts','catalog.deferred']
        self.assertEqual(run_report.analyse(rows(*early))['next_step'],'drawing')
        self.assertEqual(run_report.analyse(rows(*early,'drawing','catalog.query'))['next_step'],'views')
        self.assertEqual(run_report.analyse(rows(*early[:-1]))['next_step'],'catalog_ready')

if __name__=='__main__':unittest.main()
