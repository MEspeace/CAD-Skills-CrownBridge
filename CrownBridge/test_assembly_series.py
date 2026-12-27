"""Offline tests. No live Bridge calls or model changes."""
import unittest
from pathlib import Path
from unittest.mock import patch
import assembly_series as mod
from cad_skills import CADSkills

class TestNative(unittest.TestCase):
    def setUp(self):
        self.doc=mod.load(mod.source)
        self.a=mod.Link(Path('.'),.32)
        self.t=mod.Trial(self.a,Path('.'),5701,mod.native_plan(self.doc))
    def test_record_and_unique_names(self):
        self.assertEqual(self.t.names,['法兰-D144-5701','圆柱-D41.9-5701'])
        other=mod.Trial(self.a,Path('.'),5702,self.t.r.plan)
        self.assertFalse(set(self.t.names)&set(other.names))
        self.assertEqual(len(self.t.r.plan),9)
    def test_reject_unsafe_inputs_before_connect(self):
        with patch.object(mod.Link,'__enter__',side_effect=AssertionError):
            for ids in ([],[1,1],[10000],[0],[True]):
                with self.assertRaises(ValueError):
                    CADSkills.native_assembly(self.doc,'.',ids)
            self.doc['calls'][1]['args'][2]=148
            with self.assertRaises(ValueError):
                CADSkills.native_assembly(self.doc,'.',[123])
    def test_window_changes_keep_document_scope(self):
        self.a.scope=[123,'DIV','canvas_test']
        for vis,focus in [('hidden',False),('visible',False),('visible',True),('hidden',False)]:
            reply=dict(version='0.5.3',instance='abc',frameTicks=0,saveEpoch=0,visibility=vis,hasFocus=focus)
            with patch.object(mod.Session,'call',return_value=reply) as request:
                self.a.send(mod.c(123))
                self.assertEqual(request.call_args.kwargs['scope'],dict(view='canvas_test',hidden=False))
        self.assertEqual(sum(self.a.states.values()),4)
    def test_changed_document_stops(self):
        self.a.instance='first'
        with patch.object(mod.Session,'call',return_value=dict(version='0.5.3',instance='second')):
            with self.assertRaises(mod.Disconnected):self.a.send()
    def test_mate_references(self):
        t=self.t
        t.refs=['F<1>','P<1>']
        t.asm_id='asm'
        t.pair=lambda:[(1,t.refs[0],'固定'),(2,t.refs[1],'欠定义')]
        t.s=dict(buttons=[],doc='asm',tail='实例(2)\n配合\n距离1\n[P<1>，F<1>]\n同轴心1\n[F<1>，P<1>]\n特征')
        self.assertIn('同轴心1',t.validate_tree())
        t.s['tail']=t.s['tail'].replace('P<1>','Q<1>',1)
        with self.assertRaises(ValueError):t.validate_tree()
    def test_changed_instance_name_stops(self):
        self.t.semantic=True
        with patch.object(self.a,'send',return_value=dict(instances=[[2,0,0,0,'其他<1>']])):
            with self.assertRaises(ValueError):self.t.pair()

if __name__=='__main__':unittest.main()

