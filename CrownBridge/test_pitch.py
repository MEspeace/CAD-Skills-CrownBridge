"""The bolt circle dimension must not be cancelled while its value editor is still opening."""
import unittest
from unittest.mock import patch
import bridge_only as mod

class Late(mod.NativeBridge):
    def __init__(self,opens_after,opens_on_retry=False):
        self.con=None;self.pace=.32;self.log=[];self.t=0;self.spot=(900.,200.);self.after,self.retry=opens_after,opens_on_retry
        self.s=dict(tree=['草图4'],fields=[],buttons=[],tail='',canvas=[[1,'CANVAS',[0,88,1543,568]]])
    def emit(self,stage,**kw):self.log.append(stage)
    def op(self,kind,x,y,ms=170):return dict(do=kind,x=x,y=y)
    def wait(self,pred,label,timeout=12):
        if not pred(self.s):raise TimeoutError(label)
    def call(self,*ops):
        for o in ops:
            self.log.append(o.get('key') or o['do'])
            if o.get('key')=='Escape':raise StopIteration
            if o['do']=='click':self.s=dict(self.s,fields=[])
            if o['do']=='pick' and self.retry:self.after=self.t
        if self.after is not None and self.t>=self.after and 'click' not in self.log:
            self.s=dict(self.s,fields=[[7,'INPUT','variableInputNumber','','','','D2@草图4','',[]]])

class Pitch(unittest.TestCase):
    def go(self,b):
        ok=dict(children=[[8,'SPAN','','check-btn']])
        real=mod.fields
        def fields(s,k):return [[7,'','variableInputNumber','','','','56','']] if k=='variableInputNumber' and s['fields'] else []
        def nap(v):b.t+=v
        with patch.object(mod,'fields',fields),patch.object(mod,'inspect',lambda *a:ok),patch.object(mod,'dialog',lambda *a:''),\
             patch.object(mod,'now',lambda:b.t),patch.object(mod.time,'sleep',nap),self.assertRaises(StopIteration):b.finish_pitch()
        return b.log
    def test_late_editor_is_accepted_before_escape(self):
        log=self.go(Late(4))
        self.assertLess(log.index('click'),log.index('Escape'))
        self.assertNotIn('pick',log)
    def test_missing_editor_is_placed_once_more(self):
        log=self.go(Late(None,True))
        self.assertEqual(log.count('pick'),1)
        self.assertLess(log.index('click'),log.index('Escape'))
    def test_never_placed_a_third_time(self):
        self.assertEqual(self.go(Late(None)).count('pick'),1)

if __name__=='__main__':unittest.main()
