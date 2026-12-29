"""Offline tests of job routing: a job reaches only the page it names. Uses a free port, not 18763."""
import json,socket,struct,tempfile,threading,time,unittest,urllib.error,urllib.request,uuid
from pathlib import Path
from unittest.mock import patch
import fastlink

DOC='d'*24
def poll(kind,ref=None,surface='cad',instance=None,document=DOC):
    return dict(instance=instance or str(uuid.uuid4()),surface=surface,page=dict(kind=kind,id=ref),document=document,project='e'*24)

class Routing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name)/'extension').mkdir()
        (Path(tmp.name)/'extension/key.js').write_text('const KEY="k"')
        p=patch.object(fastlink,'__file__',str(Path(tmp.name)/'fastlink.py'))
        p.start()
        self.addCleanup(p.stop)
        with socket.socket() as free:
            free.bind(('127.0.0.1',0))
            port=patch.object(fastlink,'PORT',free.getsockname()[1])
        port.start()
        self.addCleanup(port.stop)
        self.s=fastlink.Session()
        self.s.__enter__()
        self.addCleanup(self.s.__exit__)
        self.stop=False
        self.got={}
        self.addCleanup(setattr,self,'stop',True)
    def post(self,route,data):
        q=urllib.request.Request('http://127.0.0.1:%d/'%fastlink.PORT+route,json.dumps(data).encode(),{'Authorization':'Bearer k'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q,timeout=5) as r:return json.load(r)
    def tab(self,name,have,reply=None):
        """A page that polls like the extension and answers every job it gets."""
        self.got[name]=[]
        def run():
            while not self.stop:
                try:job=self.post('next',have)
                except OSError:return
                if job:
                    self.got[name].append(job)
                    self.post('done/'+job['id'],reply or dict(ok=True,version='0.6.0',who=name))
        threading.Thread(target=run,daemon=True).start()
    def test_only_the_named_page_gets_the_job(self):
        self.tab('part1',poll('part','1'))
        self.tab('part2',poll('part','2'))
        self.tab('asm1',poll('assembly','1'))
        self.tab('shell1',poll('part','1','shell'))
        self.s.allow('part','1')
        self.s.allow('assembly','1')
        for want,who in [(dict(surface='cad',kind='part',id='1'),'part1'),(dict(surface='shell',kind='part',id='1'),'shell1'),(dict(surface='cad',kind='assembly',id='1',document=DOC),'asm1')]:
            self.assertEqual(self.s.call(page=want)['who'],who)
        self.assertEqual({k:len(v) for k,v in self.got.items()},dict(part1=1,part2=0,asm1=1,shell1=1))
    def test_job_for_a_broken_connection_goes_to_the_next_poll(self):
        have=poll('part','1')
        body=json.dumps(have).encode()
        dead=socket.create_connection(('127.0.0.1',fastlink.PORT))
        dead.sendall(b'POST /next HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nAuthorization: Bearer k\r\nContent-Length: %d\r\n\r\n'%(fastlink.PORT,len(body))+body)
        time.sleep(.15)
        # Closed with a reset, as when Chrome stops the extension worker.
        dead.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('hh',1,0))
        dead.close()
        self.s.allow('part','1')
        threading.Timer(.4,self.tab,('part1',have)).start()
        start=time.monotonic()
        self.assertEqual(self.s.call(page=dict(surface='cad',kind='part',id='1'))['who'],'part1')
        self.assertLess(time.monotonic()-start,5)
        self.assertEqual(len(self.got['part1']),1)
    def test_no_target_or_no_permission_sends_nothing(self):
        self.tab('part1',poll('part','1'))
        with self.assertRaisesRegex(RuntimeError,'未指定目标'):self.s.call()
        with self.assertRaisesRegex(RuntimeError,'许可'):self.s.call(page=dict(surface='cad',kind='part',id='1'))
        for bad in (dict(surface='cad',kind='part'),dict(surface='cad',kind='user',id='1'),dict(surface='cad',kind='part',id='1?x=2')):
            with self.assertRaises(ValueError):self.s.call(page=bad)
        self.assertEqual((self.s.jobs,self.got['part1']),(0,[]))
    def quick(self,want):
        """Expire an undelivered job after about a second instead of 23."""
        real=time.time
        with patch.object(fastlink.time,'time',side_effect=lambda:real()+self.ahead):
            self.ahead=0
            threading.Timer(1.2,lambda:setattr(self,'ahead',30)).start()
            return self.s.call(page=want)
    def test_wrong_page_or_document_is_withdrawn(self):
        self.tab('other',poll('part','2'))
        self.tab('doc',poll('part','1',document='f'*24))
        self.s.allow('part','1')
        with self.assertRaises(fastlink.NotDelivered):self.quick(dict(surface='cad',kind='part',id='1',document=DOC))
        self.assertEqual((self.got,self.s.failed),(dict(other=[],doc=[]),False))
        self.assertIsNone(self.s.pending)
    def test_same_page_twice_is_never_chosen(self):
        self.tab('a',poll('part','1'))
        self.tab('b',poll('part','1'))
        self.s.allow('part','1')
        time.sleep(.3)
        with patch.object(fastlink,'CROWDED',1),self.assertRaisesRegex(fastlink.NotDelivered,'多份'):
            self.s.call(page=dict(surface='cad',kind='part',id='1'))
        self.assertEqual(self.got,dict(a=[],b=[]))
    def test_returned_job_is_offered_again(self):
        self.s.allow('part','1')
        have=poll('part','1')
        out=[]
        t=threading.Thread(target=lambda:out.append(self.s.call(page=dict(surface='cad',kind='part',id='1'))))
        t.start()
        job=None
        while not job:job=self.post('next',have)
        self.post('return/'+job['id'],{})
        with self.assertRaises(urllib.error.HTTPError):self.post('done/'+job['id'],dict(ok=True,version='0.6.0'))
        self.assertEqual(self.post('next',have)['id'],job['id'])
        self.post('done/'+job['id'],dict(ok=True,version='0.6.0'))
        t.join(5)
        self.assertTrue(out[0]['ok'])
    def test_old_extension_is_named(self):
        self.assertIsNone(self.post('next',None))
        self.s.allow('part','1')
        with self.assertRaisesRegex(fastlink.NotDelivered,'重新加载'):self.quick(dict(surface='cad',kind='part',id='1'))
    def test_extension_reload(self):
        def worker():
            me,version=str(uuid.uuid4()),'0.6.0'
            while not self.stop:
                try:job=self.post('worker',dict(version=version,worker=me))
                except OSError:return
                if job:
                    self.got.setdefault('worker',[]).append(job)
                    self.post('done/'+job['id'],dict(ok=True,version=version,reloading=True))
                    me,version=str(uuid.uuid4()),'0.6.1'
                time.sleep(.05)
        # Pages poll at the same time and must never see the reload job.
        self.tab('part1',poll('part','1'))
        threading.Thread(target=worker,daemon=True).start()
        self.assertEqual(self.s.reload_extension(5),('0.6.0','0.6.1'))
        self.assertEqual((len(self.got['worker']),self.got['part1']),(1,[]))
    def test_reload_only_in_a_fresh_session(self):
        self.post('worker',dict(version='0.6.0',worker=str(uuid.uuid4())))
        self.s.jobs=1
        with self.assertRaisesRegex(RuntimeError,'新会话'):self.s.reload_extension(1)
        for bad in (dict(version='x',worker=str(uuid.uuid4())),dict(version='0.6.0',worker='x'),[]):
            with self.assertRaises(urllib.error.HTTPError):self.post('worker',bad)
    def test_bad_reports_are_refused(self):
        for bad in (dict(poll('part','1'),instance='x'),dict(poll('part','1'),page=dict(kind='part',id='a')),dict(poll('part','1'),surface='x'),dict(instance=str(uuid.uuid4()),surface='cad')):
            with self.assertRaises(urllib.error.HTTPError) as e:self.post('next',bad)
            self.assertEqual(e.exception.code,400)

if __name__=='__main__':unittest.main()
