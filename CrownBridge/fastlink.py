"""Single-session transport for Bell pages (loopback only). Every job names its target page."""
import hmac,json,os,queue,re,uuid,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

VERSIONS=('0.5.0','0.5.1','0.5.2','0.5.3','0.6.0','0.6.1','0.7.9')
KINDS={'part':True,'assembly':True,'partList':False,'assemblyList':False,
       'drawing':True,'drawingList':False,'drawingSourceList':False}
PORT=18763     # fixed in the extension; only tests use another one
LIVE=3.0       # a page polls about once a second
CROWDED=10.0   # how long two copies of one page may overlap, e.g. around a reload

class NotDelivered(TimeoutError):
    """No page took the job, so nothing was executed and it may be sent again."""

def check_page(page):
    """Validate a target page or the page named in a poll. IDs only, never addresses."""
    if not isinstance(page,dict) or page.get('kind') not in KINDS:raise ValueError('页面类型无效')
    ref=page.get('id')
    if (not isinstance(ref,str) or not re.fullmatch('[0-9]{1,24}',ref)) if KINDS[page['kind']] else ref is not None:
        raise ValueError('页面 ID 无效')
    return page['kind'],ref

def configured_page():
    """The one part page of the single-document flow, written by configure.py."""
    f=Path(__file__).parent/'extension'/'target.json'
    model=json.loads(f.read_text(encoding='utf8')).get('model') if f.is_file() else None
    return dict(surface='cad',kind='part',id=model) if model else None

class Session:
    # The default target. A driver for several pages sets it itself.
    page=None
    def __enter__(self):
        self.cond=self.lock=threading.Condition()
        self.pending=None
        self.replies=queue.Queue()
        self.outstanding=None
        self.jobs=0
        self.failed=False
        self.outdated=False
        self.pages={}
        self.page=self.page or configured_page()
        self.allowed={check_page(self.page)} if self.page else set()
        self.shell_seen=threading.Event()
        self.shell_state=None
        self.shell_refresh=None
        self.worker=None
        self.control=None
        token=(Path(__file__).parent/'extension/key.js').read_text(encoding='utf-8-sig').split('"')[1]
        link=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def reply(self,data):
                b=json.dumps(data).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            def small(self):
                size=int(self.headers.get('Content-Length','0'))
                if size<1 or size>512:return self.send_error(413)
                try:
                    data=json.loads(self.rfile.read(size))
                    uuid.UUID(data['instance'])
                    if 'page' in data:check_page(data['page'])
                    return data
                except (ValueError,KeyError,TypeError,AttributeError):return self.send_error(400)
            def do_POST(self):
                if self.headers.get('Host')!='127.0.0.1:%d'%PORT or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token):
                    return self.send_error(403)
                if self.path=='/shell':
                    state=self.small()
                    if state is None:return
                    if 'page' in state:link.see(dict(state,surface='shell'))
                    with link.lock:
                        link.shell_state=state
                        link.shell_seen.set()
                        request=link.shell_refresh
                        if request and state['instance']==request['instance'] and state.get('visibility')=='hidden' and state.get('focus') is False and not link.outstanding and not link.pending:
                            link.shell_refresh=None
                            return self.reply(request)
                    return self.reply(None)
                if self.path=='/worker':
                    size=int(self.headers.get('Content-Length','0'))
                    if size<1 or size>512:return self.send_error(413)
                    try:
                        state=json.loads(self.rfile.read(size))
                        uuid.UUID(state['worker'])
                        if not re.fullmatch(r'[0-9]+(\.[0-9]+){1,3}',state['version']):raise ValueError
                    except (ValueError,KeyError,TypeError,AttributeError):return self.send_error(400)
                    with link.lock:
                        link.worker=dict(id=state['worker'],version=state['version'])
                        job=link.control
                        if job and not link.outstanding and not link.pending and not link.failed and time.time()*1000<job['expires']:
                            link.control=None
                            link.outstanding=job
                            return self.reply(job)
                    return self.reply(None)
                if self.path=='/next':
                    size=int(self.headers.get('Content-Length','0'))
                    if size<=4:
                        # Extensions before 0.6 do not say which page they are, so they never get a job.
                        self.rfile.read(size)
                        link.outdated=True
                        time.sleep(.85)
                        return self.reply(None)
                    have=self.small()
                    if have is None:return
                    if 'page' not in have or have.get('surface') not in ('cad','shell'):return self.send_error(400)
                    link.see(have)
                    job=link.offer(have)
                    try:self.reply(job)
                    except ConnectionError:
                        # Chrome restarts the extension worker now and then. The body never left,
                        # so nothing was executed and the next poll may have the job (run 6701).
                        if job:link.take_back(job)
                    return
                with link.lock:
                    held=link.outstanding
                    if held and self.path=='/return/'+held['id']:
                        # The worker found that the page had changed before delivery.
                        link.outstanding=None
                        link.pending=held
                        link.cond.notify_all()
                        return self.reply(True)
                    if not held or self.path!='/done/'+held['id']:return self.send_error(404)
                    size=int(self.headers.get('Content-Length','0'))
                    if size<1 or size>100000:return self.send_error(413)
                    data=json.loads(self.rfile.read(size))
                    link.outstanding=None
                    link.replies.put(data)
                    try:self.reply(True)
                    except ConnectionError:pass
        class Server(ThreadingHTTPServer):
            # SO_REUSEADDR on Windows lets a second script share the port and
            # steal jobs. Elsewhere it only skips TIME_WAIT.
            allow_reuse_address=os.name!='nt'
            def get_request(self):
                c,a=super().get_request()
                c.settimeout(3)
                return c,a
        try:self.server=Server(('127.0.0.1',PORT),Handler)
        except OSError as err:raise RuntimeError('端口 %d 无法监听，请先结束其他 Bridge 命令'%PORT) from err
        self.thread=threading.Thread(target=self.server.serve_forever,args=(.05,),daemon=True)
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.failed=True
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)
    def see(self,have):
        """Remember which pages are open, to match jobs and to find newly opened pages."""
        kind,ref=check_page(have['page'])
        with self.lock:
            row=self.pages.setdefault((have['instance'],have['surface']),{})
            row.update(kind=kind,id=ref,seen=time.monotonic(),
                **{k:have[k] for k in ('document','project','loading','framePresent') if k in have})
    def live(self,surface,kind=None,ref=None):
        """Open pages as {instance: row}."""
        with self.lock:
            return {i:dict(r) for (i,s),r in self.pages.items() if s==surface and time.monotonic()-r['seen']<LIVE
                    and kind in (None,r['kind']) and ref in (None,r['id'])}
    def allow(self,kind,ref=None):
        """The running script must name each page it may use."""
        self.allowed.add(check_page(dict(kind=kind,id=ref)))
    def offer(self,have):
        """Hold a poll briefly. Only the page that a job names can receive it."""
        end=time.monotonic()+.85
        page=check_page(have['page'])
        with self.cond:
            while not self.failed:
                job=self.pending
                want=job and job['page']
                if (job and want['surface']==have['surface'] and (want['kind'],want.get('id'))==page
                        and want.get('document') in (None,have.get('document')) and job['expires']-time.time()*1000>2000
                        # With the same page open twice, never choose between the two.
                        and set(self.live(have['surface'],*page))<={have['instance']}):
                    self.pending=None
                    self.outstanding=job
                    return job
                left=end-time.monotonic()
                if left<=0:break
                self.cond.wait(min(left,.3))
        return None
    def take_back(self,job):
        with self.cond:
            if self.outstanding is job and not self.failed:
                self.outstanding=None
                self.pending=job
                self.cond.notify_all()
    def wait_worker(self,other_than=None,timeout=30):
        """The extension's own worker, as {id, version}. Optionally a newly started one."""
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            with self.lock:w=self.worker
            if w and w['id']!=other_than:return w
            time.sleep(.1)
        raise TimeoutError('没有收到新的扩展连接' if other_than else '扩展未连接。请保持一个贝尔设计页面打开')
    def reload_extension(self,timeout=30):
        """Reload the unpacked extension from its folder, once. Returns the versions before and after."""
        old=self.wait_worker(timeout=timeout)
        job=dict(action='reloadExtension',id=str(uuid.uuid4()),expires=int(time.time()*1000)+15000)
        with self.lock:
            if self.failed or self.jobs or self.outstanding or self.pending:raise RuntimeError('只能在没有其他操作的新会话中重载扩展')
            self.control=job
        try:done=self.replies.get(timeout=20)
        except queue.Empty:
            with self.lock:taken,self.control=self.control is None,None
            self.failed=True
            raise TimeoutError('重载回执未收到，请先查看扩展版本' if taken else '扩展未领取重载任务，没有执行')
        if not done.get('reloading'):raise RuntimeError('扩展拒绝重载')
        return old['version'],self.wait_worker(old['id'],timeout)['version']
    def bell_status(self,timeout=7):
        if not self.shell_seen.wait(timeout):return None
        return self.shell_state.copy()
    def refresh_disconnected_shell(self,instance):
        """Explicit recovery only, from a fresh session without any pending write."""
        with self.lock:
            st=self.shell_state
            if not st or st['instance']!=instance or st.get('visibility')!='hidden' or st.get('focus') is not False or self.outstanding or self.jobs or self.pending:
                raise ValueError('Expected the inactive Bell test page and no queued operations')
            self.shell_refresh=dict(action='refresh',instance=instance,expires=int(time.time()*1000)+7000)
    def call(self,action='native',page=None,**kw):
        if self.failed:raise RuntimeError('Session stopped')
        want=page or self.page
        if not want:raise RuntimeError('未指定目标页面，未发送任何操作。单文档流程请先运行 configure.py --update')
        key=check_page(want)
        if want.get('surface') not in ('cad','shell') or key not in self.allowed:
            raise RuntimeError('页面未获本次脚本许可 '+str(key))
        job=dict(kw,expires=int(time.time()*1000)+25000,op='step',id=str(uuid.uuid4()),action=action,page=dict(want))
        self.jobs+=1
        started=time.monotonic()
        with self.cond:
            self.pending=job
            self.cond.notify_all()
        taken=None
        while True:
            try:
                result=self.replies.get(timeout=.25)
                break
            except queue.Empty:pass
            with self.cond:
                if self.pending is job:
                    taken=None
                    crowded=len(self.live(want['surface'],*key))>1 and time.monotonic()-started>CROWDED
                    if crowded or job['expires']-time.time()*1000<=2000:
                        # Withdrawn under the lock, so no page can still receive it.
                        self.pending=None
                        raise NotDelivered(('同一贝尔页面打开了多份，请只保留一份' if crowded else
                            '扩展版本过旧，请重新加载 CrownBridge 并刷新贝尔页面' if self.outdated and not self.pages else
                            '目标页面未连接 '+str(key))+'。任务未投递')
                elif taken is None:taken=time.monotonic()
                elif time.monotonic()-taken>50:
                    self.failed=True
                    raise TimeoutError('Bridge 未返回结果，不自动重复本次请求')
        if not result.get('ok'):raise RuntimeError(result.get('error','Bridge failed'))
        if result.get('version') not in VERSIONS:raise ValueError('Expected CrownBridge 0.5.x or 0.6.x')
        return result
    def send(self,*ops):
        if not ops:return self.call(do='state')
        return self.call(steps=ops) if len(ops)>1 else self.call(**ops[0])

