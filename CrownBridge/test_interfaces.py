"""Offline only. Does not connect to Bell or launch SOLIDWORKS."""
import unittest, math
from pathlib import Path
from bridge_api import Bridge
from cad_skills import CADSkills
from replay import load

HERE=Path(__file__).resolve().parent

class TestAdapters(unittest.TestCase):
    def test_shaft(self):
        a=Bridge().cylinder('Journal',14,156).cylinder('Shoulder',21,110).cylinder('Collar',28,28).hole('BoreCut',14,156)
        b=CADSkills().receive(load(HERE/'shaft.calls.json'))
        c=CADSkills.from_model(load(HERE/'shaft.model.json'))
        self.assertEqual(a.commands(),b.commands())
        self.assertEqual(b.commands(),c.commands())

    def test_flange(self):
        r=CADSkills()
        r.Start()
        r.Round("Disc","OuterDia",144,"Thickness",16)
        r.Round("Hub","HubDia",76,"Reach",34)
        r.Round("Passage","Bore",42)
        seed=r.Round("Bolt","BoltDia",12,None,10,1,56,"BoltRadius")
        r.Pattern(seed,42,6,"BoltCircle")
        a=Bridge().cylinder("Disc",72,16).cylinder("Hub",38,34).hole("Passage",42,34)
        for i in range(6):
            a.hole('BoltCircle' if i else 'Bolt',12,34,x=round(-56*math.sin(math.pi*i/3),10),y=round(56*math.cos(math.pi*i/3),10))
        self.assertEqual(a.commands(),r.target.commands())

    def test_plate(self):
        r=CADSkills()
        r.Begin()
        r.Rect(90,55,'Length','Width')
        r.End('BasePlate','Thickness',12)
        r.Begin()
        r.Circle(35,17.5,6)
        r.End('ThroughHoles',None,10,True,1)
        self.assertEqual(load(HERE/'plate.json'),r.target.commands())

    def test_real_flange(self):
        from sync_flange import cutter,fields
        from replay import dialog_matches
        folder=HERE.parent/'Flange'
        if not (folder/'Flange-CN-M.calls.json').is_file():self.skipTest('No build present')
        native=CADSkills().receive(load(folder/'Flange-CN-M.calls.json')).commands()
        self.assertEqual(native,load(folder/'replay.json'))
        self.assertEqual(len(native['steps']),9)
        v=cutter(native['steps'][4])['values']
        self.assertEqual((v['Z坐标'],v['高度']),(-1,36))
        self.assertTrue(dialog_matches(v,dict(v,X坐标=-48.5)))
        self.assertFalse(dialog_matches(v,dict(v,X坐标=-48.4)))
        self.assertFalse(dialog_matches(v,dict(v,半径=6.001)))
        s={'dialogText':'布尔运算\n合并\n减去\n相交\n工具\n圆柱体8\n×\n目标\n布尔运算5\n×\n保留工具\n应用\n确定'}
        self.assertEqual(fields(s),['工具','圆柱体8','×','目标','布尔运算5','×','保留工具'])

    def test_unknown(self):
        with self.assertRaises(ValueError):
            CADSkills().receive({'schema':'cad-skills-ops/1','units':'mm','calls':[{'op':'Loft'}]})

if __name__=='__main__':
    unittest.main()
