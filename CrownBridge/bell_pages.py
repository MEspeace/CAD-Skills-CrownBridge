"""Bell file pages around the CAD frame: open, create, reload. One job at a time, one named page each."""
import json,os,re,time
from pathlib import Path
from crown import require
from bench_native import PRE,canvas
from bell_fit import page as page_text
from bridge_series import now
from assembly_series import Link
from fastlink import NotDelivered,Session

LIST={'part':'partList','assembly':'assemblyList'}
LOADING=r'正在加载|正在构建场景|打开模型|正在连接'
# Pages took 10 to 52 s. Run 6304 stayed at 9% for good. On a slow server a reload only starts
# the waiting again, so every try gets more time.
LOAD_LIMITS=(60,90,120)

class Stop(RuntimeError):
    """The state in Bell needs a look by a person. Nothing was repeated."""

class State:
    """What this run has done in Bell, written before and after every step that cannot be undone."""
    def __init__(self,path,digest=None):
        self.path=Path(path)
        if self.path.is_file():
            self.data=json.loads(self.path.read_text(encoding='utf8'))
            require(digest in (None,self.data['job']),'任务文件已改变，请使用新的结果目录')
        else:
            self.data=dict(job=digest,files={},insert_sent=False)
            self.save()
    def file(self,name):return self.data['files'].setdefault(name,{})
    def note(self,name,**kw):
        self.file(name).update(kw)
        self.save()
    def set(self,**kw):
        self.data.update(kw)
        self.save()
    def save(self):
        tmp=self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.data,ensure_ascii=False,indent=2),encoding='utf8')
        os.replace(tmp,self.path)

class PageLink(Link):
    """A link whose target page is chosen by the driver. Nothing is allowed at the start."""
    def __enter__(self):
        super().__enter__()
        self.page=None
        self.allowed=set()
        self.t0=now()
        return self
    def shell(self,do,kind,ref=None,**kw):
        """One fixed operation of the Bell page itself."""
        return Session.call(self,action='shell',do=do,page=dict(surface='shell',kind=kind,id=ref),**kw)
    def aim(self,kind,ref):
        self.allow(kind,ref)
        self.page=dict(surface='cad',kind=kind,id=ref)
        self.instance=self.scope=None
        self.phase='prepare'

class Pages:
    def __init__(self,link,state,mark):
        self.link,self.state,self.mark=link,state,mark
    def until(self,read,label,seconds,every=.25):
        """Poll a reading. A page that is still loading takes no job, which is not an error here."""
        end=now()+seconds
        while True:
            try:value=read()
            except NotDelivered:value=None
            if value:return value
            if now()>end:raise TimeoutError(label)
            time.sleep(every)
    def attach(self):
        """Start from the user's one open Bell page, and leave a design page alone unless it is ours."""
        def seen():
            live=self.link.live('shell')
            return live if live else None
        self.until(seen,'没有连接到贝尔页面。请打开三维设计列表，并确认扩展为 0.6.0 或更高',30)
        time.sleep(1.2)   # let a second tab report as well
        live=list(self.link.live('shell').values())
        ours={f.get('id') for f in self.state.data['files'].values()}-{None}
        good=[r for r in live if r['kind'] in LIST.values() or r['id'] in ours]
        if len(live)!=1 or not good:
            raise Stop('请只保留一个贝尔页面，并停在三维设计或三维装配的列表页。当前 '+str([r['kind'] for r in live]))
        self.link.allow(good[0]['kind'],good[0]['id'])
        self.at=(good[0]['kind'],good[0]['id'])
    def shell_ready(self,kind,ref,old=()):
        def there():
            live=set(self.link.live('shell',kind,ref))-set(old)
            return live or None
        self.until(there,'贝尔页面未打开 '+str((kind,ref)),45)
        self.at=(kind,ref)
    def go(self,kind,ref=None):
        self.link.allow(kind,ref)
        if self.at==(kind,ref) and self.link.live('shell',kind,ref):return
        old=set(self.link.live('shell'))
        self.link.shell('goto',*self.at,to=dict(kind=kind,id=ref))
        self.shell_ready(kind,ref,old)
    def reload(self,kind,ref):
        """Reload an open design page and wait until the old page can no longer take a job."""
        old=set(self.link.live('shell'))
        self.link.shell('reload',kind,ref)
        self.link.instance=self.link.scope=None
        self.shell_ready(kind,ref,old)
    # Lists
    def listing(self,kind,name):
        """Counts on the list page now shown. An empty table is also what a loading page reports."""
        def read():
            r=self.link.shell('files',LIST[kind],names=[name])
            s=self.link.shell('status',LIST[kind])
            return None if s['spinning'] else (r['counts'][name],r['rows'],r['more'])
        last,since=None,now()
        def stable():
            nonlocal last,since
            got=read()
            if got is None or got!=last:last,since=got,now()
            # Any rows: the same twice, a second apart. No rows: unchanged for five seconds.
            return got if got and now()-since>=(1 if got[1] else 5) else None
        return self.until(stable,'文件列表未稳定',45,.5)
    def count(self,kind,name):
        """Files with exactly this name, over all pages of the list."""
        total=0
        for _ in range(80):
            n,_,more=self.listing(kind,name)
            total+=n
            if n or not more:return total
            view=lambda:[r[2] for r in self.link.shell('outline',LIST[kind])['rows']]
            before=view()
            self.link.shell('nextPage',LIST[kind])
            self.until(lambda:view()!=before,'翻页未完成',20,.4)
        raise Stop('文件列表页数过多，无法确认是否重名')
    # Files
    def file(self,kind,name):
        """Open the file of this run, creating it once. Never creates a second one."""
        slot=self.state.file(name)
        if slot.get('id'):
            self.go(kind,slot['id'])
            return slot['id']
        self.go(LIST[kind])
        found=self.count(kind,name)
        seen=lambda:{(i,r['kind'],r['id']) for i,r in self.link.live('shell',kind).items()}
        old=seen()
        if slot.get('sent'):
            if found!=1:raise Stop(f'“{name}”的创建已提交过一次，列表中现有 {found} 个。请核对后使用新的文件名和结果目录')
            self.link.shell('open',LIST[kind],name=name,by='edit')
        else:
            if found:raise Stop(f'“{name}”已存在，且不是本次创建的。请换一个文件名')
            self.link.shell('createPrepare',LIST[kind],name=name)
            self.state.note(name,kind=kind,sent=True)
            self.mark('file.create',name=name)
            self.link.shell('createConfirm',LIST[kind],name=name)
        # The page leaves by itself. The same script instance may stay when the site only swaps the view.
        def opened():
            ids={ref for _,_,ref in seen()-old}
            require(len(ids)<2,'同时打开了多个文件页面')
            return ids.pop() if ids else None
        ref=self.until(opened,'文件页面未打开，创建结果不明。请核对列表',90)
        self.link.allow(kind,ref)
        self.at=(kind,ref)
        self.state.note(name,kind=kind,id=ref)
        self.mark('file.opened',name=name,page=ref)
        return ref
    # CAD frame
    def cad_ready(self,kind):
        s=self.link.send()
        ok=s['canvas'] and not re.search(LOADING,s['tail'])
        if kind=='part':ok=ok and s['tree'][:4]==PRE and s['bodies']>=0 and canvas(s)[-1][2]>=900
        else:ok=ok and '前视基准面' in page_text(self.link)
        return s if ok else None
    def cad(self,kind,ref,name,after_reload=()):
        """Wait for the model. Reloads a stuck page, which holds nothing unsaved: it has not opened."""
        link=self.link
        start=now()
        reloads=0
        link.aim(kind,ref)
        old=set(after_reload)
        while True:
            hits=0
            def ready():
                nonlocal hits
                if not set(link.live('cad',kind,ref))-old:return None
                try:s=self.cad_ready(kind)
                except RuntimeError as e:
                    if '等待模型就绪' not in str(e) and 'reloaded' not in str(e):raise
                    if 'reloaded' in str(e):link.instance=None
                    s=None
                hits=hits+1 if s else 0
                return s if hits>=2 else None
            try:
                s=self.until(ready,f'CAD 模型未在 {LOAD_LIMITS[reloads]} 秒内加载，已刷新 {reloads} 次',LOAD_LIMITS[reloads],.35)
                break
            except TimeoutError:
                if reloads==len(LOAD_LIMITS)-1:raise
                reloads+=1
                old=set(link.live('cad',kind,ref))
                self.mark('page.reload',name=name,seconds=round(now()-start,1))
                self.reload(kind,ref)
        title=self.title(name)
        slot=self.state.file(name)
        known=slot.get('document')
        require(known in (None,s['doc']),'页面中的 CAD 文档与记录不同')
        link.page=dict(link.page,document=s['doc'])
        project=next((r.get('project') for r in link.live('cad',kind,ref).values()),None)
        self.state.note(name,document=s['doc'],title=title,project=project)
        self.mark('cad.ready',name=name,document=s['doc'],project=project,title=title,seconds=round(now()-start,1),reloads=reloads)
        return s
    def title(self,name):
        """The CAD document name as shown. New files use the file name, older ones add V2."""
        def read():
            found=set(re.findall(r'(?m)^\s*('+re.escape(name)+r'(?:V\d+\.)?)\s*$',page_text(self.link)))
            require(len(found)<2,'文档名不唯一 '+str(found))
            return found.pop() if found else None
        return self.until(read,'CAD 文档名与文件名不符 '+name,10)
