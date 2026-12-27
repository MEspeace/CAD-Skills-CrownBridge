"""Both ways to Bell, without SolidWorks or a browser."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import gear_run
from split_job import load_job

GEAR=dict(teeth=30,module_mm=2.5,pressure_deg=20,helix_deg=12,width_mm=20)
GOOD='\n'.join(['TURN|first 5|second -5|expected -5|interferences 0','TURN|first 2|second -2|expected -2|interferences 0',
    'PAIR|x|with teeth=30 hand=right|centre 76.85|theory 76.67|phase 174|interferences 0']+
    ['CLASH|meshing|first at 5|second at 169|count 0|volume 0.00000']*5+['CLASH|control, one gear only|first at 1|second at 174|count 4|volume 2.1','DONE',''])

class Ways(unittest.TestCase):
    def go(self,via,log=GOOD,code=0):
        """Run prepare with a stand-in for the CAD-Skills program."""
        self.calls=[]
        class Done:pass
        def run(cmd,cwd=None,**kw):
            r=Done()
            r.returncode,r.stderr,r.stdout=code,b'',log.encode('utf8')
            _,name,mode,*fields=cmd
            self.calls.append((mode,dict(f.split('=') for f in fields)))
            hands=['left','right'] if mode=='helical-pair' else [self.calls[-1][1]['hand']]
            (Path(cwd)/name).mkdir()
            for h in hands:
                rec=dict(schema='cad-skills-ops/1',units='mm',calls=[dict(op='Start',args=[]),dict(op='Gear',args=[dict(GEAR,hand=h)]),dict(op='Round',args=['Passage','Bore',20,None,10,0,0,None,None])])
                (Path(cwd)/name/f'Gear-{h}.calls.json').write_text(json.dumps(rec),encoding='utf8')
            return r
        with patch.object(gear_run,'gear_folder',lambda f:None),patch.object(gear_run,'program',lambda *a:'Native.exe'),\
             patch.object(gear_run,'session_free',lambda:None),patch.object(gear_run.subprocess,'run',run):
            return gear_run.prepare('7001',GEAR,20,via,self.out,say=lambda *a,**k:None)
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out=Path(d.name)
    def test_direct(self):
        j=load_job(self.go('bell'))
        self.assertEqual(self.calls,[])   # no CAD-Skills and no SolidWorks
        self.assertEqual(j['mates'][5]['value'],76.85)
    def test_record_equals_the_one_from_cad_skills(self):
        for hand in ('left','right'):
            sample=json.loads((Path(gear_run.__file__).parent.parent/'Gear'/f'Gear-Z24-{hand}.calls.json').read_text(encoding='utf8'))
            self.assertEqual(json.loads(gear_run.record(dict(teeth=24,module_mm=3,pressure_deg=20,helix_deg=15,width_mm=24),24,hand)),sample)
    def test_solidworks_uses_the_same_centre_distance(self):
        j=load_job(self.go('solidworks'))
        self.assertEqual([c[0] for c in self.calls],['helical-pair'])
        self.assertEqual(float(self.calls[0][1]['centre_mm']),j['mates'][5]['value'])
    def test_failed_check_writes_no_job(self):
        clash=GOOD.replace('phase 174|interferences 0','phase 174|interferences 2')
        moved=GOOD.replace('second at 169|count 0','second at 169|count 1',1)
        for n,(log,code) in enumerate(((clash,0),(moved,0),(GOOD.replace('count 4','count 0'),0),(GOOD.replace('DONE',''),0),('',0),(GOOD,1))):
            with self.subTest(n),tempfile.TemporaryDirectory() as d:
                self.out=Path(d)
                with self.assertRaises(ValueError):self.go('solidworks',log,code)
                self.assertFalse(list(self.out.glob('job-*')))
    def test_refused_size_does_not_use_the_number(self):
        with patch.dict(GEAR,teeth=14),self.assertRaisesRegex(ValueError,'根切'):self.go('bell')
        self.go('bell')
    def test_number_is_used_once(self):
        self.go('bell')
        with self.assertRaisesRegex(ValueError,'已用过'):self.go('bell')

if __name__=='__main__':unittest.main()
