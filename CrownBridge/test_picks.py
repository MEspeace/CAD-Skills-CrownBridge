"""Offline tests for canvas-pick retries. A scripted dialog stands in for the CAD page,
so these check the decisions only, not whether a coordinate hits real geometry."""
import unittest
from pathlib import Path
from unittest.mock import Mock
import assembly_series as mod

class Clock:
    """Replace waiting with a clock that only sleep() advances."""
    def __init__(self,case):
        self.t=0
        saved=mod.now,mod.time
        mod.now=lambda:self.t
        mod.time=Mock(sleep=self.sleep)
        case.addCleanup(lambda:(setattr(mod,'now',saved[0]),setattr(mod,'time',saved[1])))
    def sleep(self,s):self.t+=s

RECT=[0,0,1200,568]
CANVAS=[[1,'CANVAS','','','','','','',RECT]]

class MatePicks(unittest.TestCase):
    refs=['flange-face@F<1>','shaft-edge@P<1>']
    points=[(86,-55),(78,-50),(82,-52)]
    def trial(self,hits,delay=0,have=1):
        """hits: point -> list of references that the page adds, after `delay` seconds."""
        clock=Clock(self)
        t=mod.Trial(mod.Link(Path('.'),.32),Path('.'),6101,mod.native_plan(mod.load(mod.source)))
        lines=self.refs[:have]
        later=[]
        self.picks=[]
        def state():
            for item in [i for i in later if i[0]<=clock.t]:
                lines.extend(item[1])
                later.remove(item)
            return dict(canvas=CANVAS,dialogs=[[1,'CmdMate','','零件\n'+'\n'.join(lines)]],buttons=[],tail='')
        def send(*ops):
            t.s=state()
            return t.s
        def pick(x,y):
            self.picks.append((x,y))
            later.append((clock.t+delay,hits.get((x,y),[])))
            return send()
        t.send,t.pick,t.view,t.mark=send,pick,Mock(),Mock()
        send()
        return t
    def stage(self,t):return t.mark.call_args.args[0]
    def test_first_hit(self):
        t=self.trial({(86,-55):[self.refs[1]]})
        t.choose(self.refs,1,self.points,7)
        self.assertEqual((self.picks,self.stage(t)),([(86,-55)],'mate.picked'))
        t.view.assert_not_called()
    def test_miss_then_next_point(self):
        t=self.trial({(78,-50):[self.refs[1]]})
        t.choose(self.refs,1,self.points,7)
        self.assertEqual(self.picks,self.points[:2])
        self.assertEqual([r['got'] for r in t.mark.call_args.kwargs['tries']],[[],[self.refs[1]]])
    def test_late_reply_is_not_picked_twice(self):
        t=self.trial({p:[self.refs[1]] for p in self.points},delay=1.1)
        t.choose(self.refs,1,self.points,7)
        self.assertEqual(self.picks,[(86,-55)])
    def test_wrong_reference_stops_at_once(self):
        t=self.trial({(86,-55):['shaft-face@P<1>']})
        with self.assertRaisesRegex(ValueError,'shaft-face'):t.choose(self.refs,1,self.points,7)
        self.assertEqual((self.picks,self.stage(t)),([(86,-55)],'mate.failed'))
    def test_duplicate_reference_stops(self):
        t=self.trial({(86,-55):[self.refs[1]]*2})
        with self.assertRaises(ValueError):t.choose(self.refs,1,self.points,7)
    def test_misses_are_bounded(self):
        t=self.trial({})
        with self.assertRaises(TimeoutError):t.choose(self.refs,1,self.points,7)
        self.assertEqual(self.picks,self.points*2)
        t.view.assert_called_once_with(7)
        self.assertEqual(self.stage(t),'mate.failed')
    def test_steady_waits_for_resize(self):
        t=self.trial({})
        sizes=[[0,0,900,500],[0,0,1100,560],RECT,RECT]
        def send(*ops):
            t.s=dict(t.s,canvas=[CANVAS[0][:-1]+[sizes.pop(0)]])
            return t.s
        t.send=send
        t.steady()
        self.assertEqual(sizes,[])
    def commit(self,after):
        t=self.trial({},have=2)
        clock=mod.now
        self.clicks=0
        def state():
            done=self.clicks and clock()>=after
            return dict(canvas=CANVAS,tail='距离1' if done else '',
                buttons=[] if done else [[1,'确定',False],[2,'关闭',False]],
                dialogs=[] if done else [[1,'CmdMate','','零件\n'+'\n'.join(self.refs)]])
        def send(*ops):
            self.clicks+=sum(o.get('guard')=='确定' for o in ops)
            t.s=state()
            return t.s
        t.send=send
        send()
        return t
    def test_slow_commit_is_not_clicked_twice(self):
        t=self.commit(60)
        t.finish_mate('距离1')
        self.assertEqual((self.clicks,self.stage(t)),(1,'mate.committed'))
    def test_commit_wait_is_bounded(self):
        t=self.commit(10000)
        with self.assertRaisesRegex(TimeoutError,'Commit 距离1'):t.finish_mate('距离1')
        self.assertEqual(self.clicks,1)

class ArrayAxis(unittest.TestCase):
    good='拉伸切除1的面[0]'
    def runner(self,answers):
        """answers: axis text after each pick; '' is a miss."""
        Clock(self)
        r=mod.SourceRun(mod.Link(Path('.'),.32),Path('.'))
        self.axis=''
        self.picks=0
        def state():
            ready=bool(self.axis)
            return dict(canvas=CANVAS,buttons=[[1,'确定',not ready]],tail='',tree=[],
                dialogs=[[1,'CmdCircularPattern','','轴\n'+(self.axis+'\n' if ready else '')+'角度']])
        def call(*ops):
            if any(o.get('do')=='pick' for o in ops):
                self.picks+=1
                self.axis=answers.pop(0) if answers else ''
            r.s=state()
            return r.s
        def viewport():r.x,r.y,r.z,r.ref=600,284,1,1
        r.call,r.viewport,r.fit_id,r.emit=call,viewport,lambda:2,Mock()
        call()
        return r
    def wait(self,r):
        return r.wait(lambda q:mod.confirmable(q) and self.good in mod.dialog(q,'CmdCircularPattern'),'Waiting for array axis',55)
    def test_retry_until_hit(self):
        r=self.runner(['',self.good])
        self.wait(r)
        self.assertEqual(self.picks,2)
        self.assertEqual([t['empty'] for t in r.emit.call_args.kwargs['tries']],[True,False])
        self.assertEqual(r.con.phase,'prepare')
    def test_wrong_face_is_not_replaced(self):
        r=self.runner(['拉伸凸台/基体1的面[2]',self.good])
        with self.assertRaisesRegex(ValueError,'基体1'):self.wait(r)
        self.assertEqual(self.picks,1)
    def test_retries_are_bounded(self):
        r=self.runner([])
        r.reselect_axis()
        self.assertEqual(self.picks,3)

if __name__=='__main__':unittest.main()
