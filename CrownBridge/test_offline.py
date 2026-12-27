"""Offline checks for setup, loopback transport and logs. No Bell connection."""
import json,shutil,subprocess,sys,tempfile,threading,unittest,urllib.request,urllib.error,uuid
from pathlib import Path
from unittest.mock import patch
import assembly_series,configure,fastlink,run_report

HERE=Path(__file__).resolve().parent
IDS=['123456','a'*24,'b'*24]

class Fresh(unittest.TestCase):
    """Work on a copy without the ignored files, as in a new clone."""
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.app=self.root/'CrownBridge'
        shutil.copytree(HERE,self.app,ignore=shutil.ignore_patterns('extension','__pycache__'))
        shutil.copytree(HERE.parent/'Flange',self.root/'Flange',ignore=shutil.ignore_patterns('benchmark'))
        shutil.copytree(HERE.parent/'Gear',self.root/'Gear',ignore=shutil.ignore_patterns('work'))
    def configure(self,ids=IDS):
        with patch.object(configure,'__file__',str(self.app/'configure.py')),patch('builtins.input',side_effect=ids),patch('builtins.print'):
            configure.main(['--old-flow'] if ids else [])
        return self.app/'extension'
    def test_every_module_imports_in_a_new_clone(self):
        for f in sorted(self.app.glob('*.py')):
            p=subprocess.run([sys.executable,'-X','utf8','-B','-c','import '+f.stem],cwd=self.app,capture_output=True,encoding='utf8')
            self.assertEqual(p.returncode,0,f.name+'\n'+p.stderr)
    def test_configure(self):
        ext=self.configure()
        for f in ext.iterdir():
            self.assertNotRegex(f.read_text(encoding='utf8'),'__(MODEL|PROJECT|PART|ASSEMBLY|DRAWING)__',f.name)
        manifest=json.loads((ext/'manifest.json').read_text(encoding='utf8'))
        for script in manifest['content_scripts']:
            self.assertEqual(len(script['matches']),1)
            for js in script['js']:self.assertTrue((ext/js).is_file(),js)
        self.assertEqual(json.loads((ext/'target.json').read_text())['document'],IDS[2])
        key=(ext/'key.js').read_bytes()
        self.configure([IDS[0],IDS[1],'c'*24])   # other IDs, same key
        self.assertEqual((json.loads((ext/'target.json').read_text())['document'],(ext/'key.js').read_bytes()),('c'*24,key))
    def test_configure_without_ids(self):
        ext=self.configure(())
        self.assertFalse((ext/'target.json').exists())
        key=(ext/'key.js').read_bytes()
        self.assertRegex(key,rb'^const KEY="[0-9a-f]{64}"$')
        for f in ext.iterdir():self.assertNotRegex(f.read_text(encoding='utf8'),'__(MODEL|PROJECT|PART|ASSEMBLY|DRAWING)__',f.name)
        with self.assertRaises(SystemExit):self.configure(())
        (ext/'pages.js').unlink()
        with patch('builtins.print'):configure.update(self.app)
        self.assertEqual(((ext/'key.js').read_bytes(),(ext/'pages.js').is_file(),(ext/'target.json').exists()),(key,True,False))
    def test_configure_rejects_links(self):
        with self.assertRaises(SystemExit):self.configure(['https://x/1',*IDS[1:]])
        self.assertFalse((self.app/'extension').exists())
    def test_update_keeps_the_key_and_reads_an_old_folder(self):
        ext=self.configure()
        key=(ext/'key.js').read_bytes()
        # As written before 0.6: the page ID exists only in the manifest.
        (ext/'target.json').write_text(json.dumps(dict(document=IDS[2])))
        (ext/'manifest.json').write_text('{"matches":["https://v2.bell-lab.com/solidworks/model?id=%s"]}'%IDS[0])
        (ext/'pages.js').unlink()
        with patch('builtins.print'):configure.update(self.app)
        self.assertEqual((ext/'key.js').read_bytes(),key)
        self.assertEqual(json.loads((ext/'target.json').read_text()),dict(document=IDS[2],model=IDS[0]))
        self.assertTrue((ext/'pages.js').is_file())
        self.assertEqual(json.loads((ext/'manifest.json').read_text(encoding='utf8'))['version'],'0.6.1')
    def test_powershell_5_reads_utf8(self):
        self.assertTrue((HERE/'Invoke-BellAssembly.ps1').read_bytes().startswith(b'\xef\xbb\xbf'))
    def test_transport(self):
        ext=self.configure()
        key=(ext/'key.js').read_text(encoding='utf8').split('"')[1]
        def post(route,data=None,token=key):
            q=urllib.request.Request('http://127.0.0.1:18763/'+route,json.dumps(data).encode(),{'Authorization':'Bearer '+token})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q,timeout=5) as r:return json.load(r)
        seen=[]
        # Since 0.6 a poll says which page it comes from.
        here=dict(instance=str(uuid.uuid4()),surface='cad',page=dict(kind='part',id=IDS[0]),document=IDS[2])
        def page():
            while not seen:
                job=post('next',here)
                if job:
                    seen.append(job)
                    post('done/'+job['id'],dict(ok=True,version='0.5.3'))
        with patch.object(fastlink,'__file__',str(self.app/'fastlink.py')),fastlink.Session() as a:
            with self.assertRaises(urllib.error.HTTPError) as denied:post('next',token='bad')
            self.assertEqual(denied.exception.code,403)
            with self.assertRaisesRegex(RuntimeError,'18763'):fastlink.Session().__enter__()
            t=threading.Thread(target=page,daemon=True)
            t.start()
            self.assertTrue(a.send()['ok'])
            t.join(5)
            self.assertEqual(seen[0]['do'],'state')
    def test_manual_stop_is_logged(self):
        doc=assembly_series.load(assembly_series.source)
        class Offline(assembly_series.Link):
            def __enter__(self):self.jobs=0;return self
            def __exit__(self,*x):pass
        out=self.root/'run'
        with patch.object(assembly_series,'TEST',IDS[2]),patch.object(assembly_series,'Link',Offline),\
             patch.object(assembly_series.Trial,'execute',side_effect=KeyboardInterrupt),patch('builtins.print'):
            with self.assertRaises(KeyboardInterrupt):assembly_series.run_batch(doc,out,[6101])
        r=run_report.analyse(run_report.read(out/'6101/progress.jsonl'))
        self.assertEqual((r['outcome'],r['error']),('stopped','KeyboardInterrupt'))

class Report(unittest.TestCase):
    def rows(self,upto):
        out=[]
        for i,(name,_) in enumerate(run_report.STEPS[:upto]):
            row=dict(stage=name.split(':')[0],elapsed=None if i==0 else i*10.)
            if ':' in name:row['kind']=name.split(':')[1]
            out.append(row)
        return out
    def test_verified(self):
        r=run_report.analyse(self.rows(len(run_report.STEPS)))
        self.assertEqual((r['outcome'],r['next_step']),('verified',None))
    def test_stopped_during_second_mate(self):
        n=[s for s,_ in run_report.STEPS].index('mate:同轴心')
        r=run_report.analyse(self.rows(n)+[dict(stage='preview',elapsed=200.),dict(stage='stopped',elapsed=230.,error='Pick')])
        self.assertEqual((r['outcome'],r['next_step'],r['last']),('stopped','mate:同轴心','preview'))
        self.assertIn('距离配合已建立',r['check'])
        self.assertEqual(r['slowest'][0][1:],('mate:距离','preview'))
    def test_steps_match_the_pipeline(self):
        code=''.join((HERE/f).read_text(encoding='utf8') for f in ('assembly_series.py','bench_native.py','bridge_series.py'))
        for name,_ in run_report.STEPS:
            self.assertIn("'"+name.split(':')[0]+"'",code)
    def test_truncated_last_line(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'progress.jsonl'
            f.write_text('{"stage":"bound"}\n{"stage":"com',encoding='utf8')
            self.assertEqual(len(run_report.read(f)),1)
            f.write_text('{"sta\n{"stage":"bound"}\n',encoding='utf8')
            with self.assertRaises(ValueError):run_report.read(f)

if __name__=='__main__':unittest.main()
