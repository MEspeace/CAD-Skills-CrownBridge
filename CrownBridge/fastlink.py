"""Single-session transport for the installed Bell test content script (loopback only)."""
import hmac,json,os,queue,uuid,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path

class Session:
    def __enter__(self):
        self.todo=queue.Queue()
        self.replies=queue.Queue()
        self.outstanding=None
        self.jobs=0
        self.lock=threading.Lock()
        self.failed=False
        self.shell_seen=threading.Event()
        self.shell_state=None
        self.shell_refresh=None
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
            def do_POST(self):
                if self.headers.get('Host')!='127.0.0.1:18763' or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token):
                    return self.send_error(403)
                if self.path=='/shell':
                    size=int(self.headers.get('Content-Length','0'))
                    if size<1 or size>512:return self.send_error(413)
                    try:
                        state=json.loads(self.rfile.read(size))
                        if not isinstance(state,dict) or not isinstance(state.get('instance'),str):raise ValueError
                        uuid.UUID(state['instance'])
                    except (ValueError,KeyError,TypeError):return self.send_error(400)
                    with link.lock:
                        link.shell_state=state
                        link.shell_seen.set()
                        request=link.shell_refresh
                        if request and state['instance']==request['instance'] and state.get('visibility')=='hidden' and state.get('focus') is False and not link.outstanding and link.todo.empty():
                            link.shell_refresh=None
                            return self.reply(request)
                    return self.reply(None)
                if self.path=='/next':
                    try: job=link.todo.get(timeout=.85)
                    except queue.Empty:return self.reply(None)
                    with link.lock:
                        if link.failed:return self.reply(None)
                        link.outstanding=job['id']
                    return self.reply(job)
                with link.lock:
                    if not link.outstanding or self.path!='/done/'+link.outstanding:return self.send_error(404)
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
        try:self.server=Server(('127.0.0.1',18763),Handler)
        except OSError as err:raise RuntimeError('端口 18763 无法监听，请先结束其他 Bridge 命令') from err
        self.thread=threading.Thread(target=self.server.serve_forever,args=(.05,),daemon=True)
        self.thread.start()
        return self

    def __exit__(self,*args):
        self.failed=True
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)
    def bell_status(self,timeout=7):
        if not self.shell_seen.wait(timeout):return None
        return self.shell_state.copy()
    def refresh_disconnected_shell(self,instance):
        """Explicit recovery only, from a fresh session without any pending write."""
        with self.lock:
            st=self.shell_state
            if not st or st['instance']!=instance or st.get('visibility')!='hidden' or st.get('focus') is not False or self.outstanding or self.jobs or not self.todo.empty():
                raise ValueError('Expected the inactive Bell test page and no queued operations')
            self.shell_refresh=dict(action='refresh',instance=instance,expires=int(time.time()*1000)+7000)
    def call(self,action='native',**kw):
        if self.failed:raise RuntimeError('Session stopped')
        job=dict(kw,expires=int(time.time()*1000)+25000,op='step',id=str(uuid.uuid4()),action=action)
        self.jobs+=1
        self.todo.put(job)
        try: result=self.replies.get(timeout=50)
        except queue.Empty:
            self.failed=True
            raise TimeoutError('Bridge 未返回结果，不自动重复本次请求')
        if not result.get('ok'):raise RuntimeError(result.get('error','Bridge failed'))
        if result.get('version') not in ('0.5.0','0.5.1','0.5.2','0.5.3'):raise ValueError('Expected CrownBridge 0.5.x')
        return result
    def send(self,*ops):
        if not ops:return self.call(do='state')
        return self.call(steps=ops) if len(ops)>1 else self.call(**ops[0])

