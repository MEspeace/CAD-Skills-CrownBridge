"""Helical gears: numbers against live measurements, refused jobs, continued parts, checked picks."""
import json,math,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import gear_assembly,helical,make_gear_job,part_series
from bell_pages import Stop
from gear_assembly import GearAssembly
from split_job import fits,load_job

ROOT=Path(__file__).resolve().parent.parent/'Gear'
def template():return json.loads((ROOT/'gear-pair-job.json').read_text(encoding='utf8'))

class Numbers(unittest.TestCase):
    def test_measured_corners(self):
        # z 20, m 2, width 20, left hand, read in Bell on 2026-12-27
        g=helical.gear(20,2,20,15,20)
        self.assertAlmostEqual(g['tip_diameter_mm']/2,math.hypot(22.311,4.214),delta=.001)
        half=(math.degrees(math.atan2(.342,22.703))+math.degrees(math.atan2(1.132,22.677)))/2
        start=math.degrees(math.atan2(4.214,22.311))+half-18
        end=(math.degrees(math.atan2(.342,22.703))-math.degrees(math.atan2(1.132,22.677)))/2
        self.assertAlmostEqual(g['first_tooth_deg'],start,delta=.005)
        # The corners read at the two ends belong to different teeth, so compare modulo one tooth.
        self.assertAlmostEqual((start-g['twist_deg']-end+9)%18-9,0,delta=.01)
        self.assertLess(abs(g['volume_mm3']/26251.187-1),.004)
    def test_volumes_measured_in_bell(self):
        for z,m,b,w,h,v in ((20,2,15,20,0,26251.187),(24,3,15,24,24,92071.133),(30,2.5,12,20,20,84990.367),(36,2,15,18,16,74175.336),(28,2.5,20,22,20,87511.023)):
            self.assertLess(abs(v/helical.bell_volume(z,m,20,b,w,h)-1),.0004,(z,m))
        # A gear with one tooth more, or 1 mm wider, must not slip through.
        for wrong in ((25,3,20,15,24,24),(24,3,20,15,25,24),(24,3,20,15,24,23)):
            self.assertGreater(abs(92071.133/helical.bell_volume(*wrong)-1),.001)
    def test_pair(self):
        p=helical.pair(24,3,20,15)
        self.assertAlmostEqual(p['centre_mm'],74.5399,delta=.0001)
        self.assertAlmostEqual(p['turn_deg'],1.8854,delta=.0001)
        with self.assertRaises(ValueError):helical.pair(25,3,20,15)

class Jobs(unittest.TestCase):
    def load(self,change=lambda job:None,left=None,right=None):
        job=template()
        change(job)
        with tempfile.TemporaryDirectory() as d:
            for side,extra in (('left',left),('right',right)):
                rec=json.loads((ROOT/f'Gear-Z24-{side}.calls.json').read_text(encoding='utf8'))
                rec['calls'][1]['args'][0].update(extra or {})
                (Path(d)/f'Gear-Z24-{side}.calls.json').write_text(json.dumps(rec),encoding='utf8')
            f=Path(d)/'job.json'
            f.write_text(json.dumps(job),encoding='utf8')
            return load_job(f)
    def test_mates_follow_from_the_gears(self):
        j=self.load()
        self.assertEqual([m['name'] for m in j['mates']],['重合1','重合2','重合3','重合4','重合5','距离1','角度1','齿轮1'])
        self.assertEqual([m.get('value') for m in j['mates'][5:]],[74.73,1.89,[24,24]])
        self.assertAlmostEqual(j['backlash_mm'],.13,delta=.001)
    def refuse(self,text,*a,**k):
        with self.assertRaisesRegex(ValueError,text):self.load(*a,**k)
    def test_pairs_that_cannot_mesh(self):
        self.refuse('左旋',right=dict(hand='left'))
        self.refuse('不符|相同',right=dict(teeth=30))
        self.refuse('相同|不符',right=dict(helix_deg=20))
        for v in (74.54,74.5,75.2,74.735):self.refuse('中心距',lambda j,v=v:j['assembly']['gear_pair'].update(centre_mm=v))
    def test_turn_test_must_not_hide_a_standing_gear(self):
        for v in (15,30,1):self.refuse('整齿',lambda j,v=v:j['checks'].update(turn_test_deg=v))
    def test_undercut(self):
        self.assertEqual([z for z in range(12,30) if not helical.undercut(z,3,20,15)][0],17)   # as CAD-Skills refuses
        self.refuse('根切',left=dict(teeth=14),right=dict(teeth=14))
    def test_wrong_volume(self):
        self.refuse('理论体积',lambda j:j['parts'][0]['expect'].update(volume_mm3=93000))

class FromRecords(unittest.TestCase):
    def test_reference_pair_gives_the_proven_job(self):
        with tempfile.TemporaryDirectory() as d:
            f=make_gear_job.make(ROOT/'Gear-Z24-left.calls.json',ROOT/'Gear-Z24-right.calls.json','7001',d)
            j=load_job(f)
            self.assertEqual([m.get('value') for m in j['mates'][5:]],[74.73,1.89,[24,24]])
            low,high=j['clearance']['range_mm']
            self.assertTrue(low<=.06<=high)
            part=j['parts']['gear-left']
            self.assertTrue(fits(dict(volume_mm3=92071.133,area_mm2=1,centroid_mm=[.001,0,12]),part,j['tol']))
            self.assertFalse(fits(dict(volume_mm3=92200,area_mm2=1,centroid_mm=[0,0,12]),part,j['tol']))
            self.assertFalse(fits(dict(volume_mm3=92071,area_mm2=1,centroid_mm=[0,0,12.1]),part,j['tol']))
            with self.assertRaisesRegex(ValueError,'已用过'):make_gear_job.make(ROOT/'Gear-Z24-left.calls.json',ROOT/'Gear-Z24-right.calls.json','7001',d)
    def test_refused_pair_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'右旋'):make_gear_job.make(ROOT/'Gear-Z24-left.calls.json',ROOT/'Gear-Z24-left.calls.json','7001',d)
            rec=json.loads((ROOT/'Gear-Z24-right.calls.json').read_text(encoding='utf8'))
            rec['calls'][1]['args'][0]['teeth']=30
            odd=Path(d)/'odd.json'
            odd.write_text(json.dumps(rec),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'相同'):make_gear_job.make(ROOT/'Gear-Z24-left.calls.json',odd,'7001',d)
            self.assertEqual([x.name for x in Path(d).iterdir()],['odd.json'])

T=['草图1','草图2','基准面1','草图3','通过XYZ点的三维曲线3','拉伸凸台/基体1','放样凸台/基体1','圆周阵列1','布尔运算1']
class Parts(unittest.TestCase):
    def shape(self,rows,bodies):
        r=part_series.SplitRun.__new__(part_series.SplitRun)
        r.s=dict(tree=part_series.PRE+rows,bodies=bodies)
        return r.shape('gear')
    def test_continue(self):
        self.assertEqual(self.shape([],0),'blank')
        self.assertEqual(self.shape(T,1),'teeth')
        self.assertEqual(self.shape(T+['圆柱体1'],2),'tool')
        self.assertEqual(self.shape(T+['圆柱体1','布尔运算2'],1),'solid')
        self.assertEqual(self.shape(T+['圆柱体1','布尔运算2','基准线1'],1),'axis')
    def test_unfinished_gear_stops(self):
        for rows,n in ((T[:5],0),(T[:8],21),(T,21),(T+['圆柱体1'],1)):
            with self.assertRaises(Stop):self.shape(rows,n)
    def test_gear_command_only_in_an_empty_part(self):
        r=part_series.SplitRun.__new__(part_series.SplitRun)
        r.s=dict(tree=part_series.PRE+['草图1'],bodies=0)
        with self.assertRaisesRegex(ValueError,'清空文档'):r.gear({})

TOOTH='布尔运算2的边线[3]@左<1>'
class Bore(unittest.TestCase):
    def pick(self,answers):
        """Each canvas click selects the next answer, None for a miss."""
        a=GearAssembly.__new__(GearAssembly)
        a.inst=dict(left='左<1>',right='右<1>')
        a.job=dict(instances=dict(left='l'),parts=dict(l=dict(recipe=dict(bore_mm=24,gear=dict(teeth=24,module_mm=3,pressure_deg=20,helix_deg=15,width_mm=24)))),places=dict(right=[74.73,0,12]))
        a.s,box,log,odd=dict(canvas=[[3]+['']*7+[[0,0,1543,568]]]),[],[],[]
        answers=iter(answers)
        def send(*ops):
            for o in ops:
                if o['do']=='pick':
                    v=next(answers)
                    if v:box.append(v)
                    if v==TOOTH:odd.append(1)
                if o['do']=='click':
                    box.pop()
                    odd.clear()
        def until(read,what,seconds,every=.2):
            v=read()
            if not v:raise TimeoutError(what)
            return v
        a.send,a.until,a.selected=send,until,lambda:list(box)
        def rows(group,word):
            if word=='×':return [[9,'I','','','','×','','',[]]]
            return [[8,'DIV','','forbidden-list-item'+(' forbidden-item' if odd else ''),'','齿轮','','',[]]]
        a.rows=rows
        a.mark=lambda stage,**k:log.append((stage,k))
        a.bore('left',0)
        return box,log
    def test_wrong_picks_are_removed(self):
        box,log=self.pick([None,'布尔运算1的面[7]@右<1>','布尔运算2的面[0]@左<1>',TOOTH,'布尔运算2的边线[0]@左<1>'])
        self.assertEqual(box,['布尔运算2的边线[0]@左<1>'])
        self.assertEqual(len(log[0][1]['misses']),4)
    def test_places_measured_live(self):
        # Middle of the bores on the screen in run 6501: (-32.1,19.1) and (211,158.4)
        for side,x,y in (('left',-32.1,19.1),('right',211,158.4)):
            p=gear_assembly.bore_points(side,.001,81.677,76.85,20)[0]
            self.assertLess(math.hypot(p[0]-x,p[1]-y),2)
    def test_dialog_is_closed_before_focusing(self):
        # The mates before leave their dialog open. 聚焦 is missing from the menu until it is closed.
        a=GearAssembly.__new__(GearAssembly)
        log=[]
        a.inst,a.s=dict(left='左<1>'),dict(canvas=[[3]+['']*7+[[0,0,1543,568]]])
        a.mates=lambda:{}
        a.tab=a.send=lambda *o:None
        a.close=lambda:log.append('close')
        a.menu=lambda name,entry:log.append(entry)
        def opened(page):raise StopIteration
        a.open_mates=opened
        with patch.object(gear_assembly.time,'sleep',lambda v:None),self.assertRaises(StopIteration):
            a.add(dict(kind='齿轮',name='齿轮1',picks=[],value=[24,24]))
        self.assertEqual(log,['close','聚焦'])
    def test_never_accepts_another_reference(self):
        with self.assertRaisesRegex(Stop,'未点中左'):self.pick(['布尔运算2的边线[0]@右<1>']*25)

if __name__=='__main__':unittest.main()
