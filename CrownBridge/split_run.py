"""One command: build every part in its own Bell file, then assemble, mate, save, reopen and check.

py -3.10 -X utf8 -B split_run.py ..\\Flange\\assembly-job.json <new result folder>
Run the same command with --resume to continue a stopped run in the same folder."""
import argparse,hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from crown import require
from bridge_series import now
from bell_pages import PageLink,Pages,State,Stop
from part_series import build
from split_job import load_job

class Log:
    """progress.jsonl in the format of the existing runs. Part and assembly drivers append to it too."""
    def __init__(self,folder,link):self.file,self.link=folder/'progress.jsonl',link
    def __call__(self,stage,**kw):
        row={'stage':stage,'utc':datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
            'elapsed':round(now()-self.link.t0,3),'requests':self.link.jobs,**kw}
        with self.file.open('a',encoding='utf8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        print(row,flush=True)

def digest(path):
    """Changes when the job or one of its recordings changes."""
    path=Path(path)
    h=hashlib.sha256(path.read_bytes())
    for p in json.loads(path.read_text(encoding='utf-8-sig'))['parts']:h.update((path.parent/p['calls']).read_bytes())
    return h.hexdigest()

def run(path,folder,resume=False,parts=None,assemble=True,use=None,pace=.32,back=False,drawing=False):
    job=load_job(path)
    require(not drawing or assemble and not parts,'--drawing 在装配通过之后画图，不能与只做零件同时用')
    if drawing:
        from drawing_plan import plans
        sheets=plans(job)   # a part too large for any sheet stops here, before the first write
    folder=Path(folder)
    require(.25<=pace<=1,'pace 应在 0.25 至 1 之间')
    require(set(parts or ())<=set(job['parts']),'未知零件 id')
    names={p['name'] for p in job['parts'].values()}|{job['name']}
    use=use or {}
    require(set(use)<=names and all(re.fullmatch('[0-9]{1,24}',v) for v in use.values()),'--use 应为 任务中的文件名=贝尔文件 ID')
    if resume:require((folder/'state.json').is_file(),'没有可继续的运行')
    else:folder.mkdir(parents=True,exist_ok=False)
    state=State(folder/'state.json',digest(path))
    for name,ref in use.items():
        require(state.file(name).get('id') in (None,ref),'文件 ID 与记录不同 '+name)
        state.note(name,id=ref)
    with PageLink(folder,pace) as link:
        log=Log(folder,link)
        pages=Pages(link,state,log)
        try:
            log('split.start',resume=resume,files={k:v.get('id') for k,v in state.data['files'].items()})
            pages.attach()
            for key,part in job['parts'].items():
                if parts is not None and key not in parts:continue
                if state.file(part['name']).get('saved'):continue
                ref=pages.file('part',part['name'])
                pages.cad('part',ref,part['name'])
                def reopen():
                    old=link.live('cad','part',ref)
                    pages.reload('part',ref)
                    pages.cad('part',ref,part['name'],after_reload=old)
                got=build(link,folder,part,state.file(part['name'])['title'],job['tol'],log,reopen)
                state.note(part['name'],saved=True,properties=got)
            todo=[p['name'] for p in job['parts'].values() if not state.file(p['name']).get('saved')]
            if not assemble or todo:
                log('parts.done',remaining=todo)
                return state.data
            if job.get('gears'):from gear_assembly import GearAssembly as Assembly
            else:from assembly_split import SplitAssembly as Assembly
            ref=pages.file('assembly',job['name'])
            pages.cad('assembly',ref,job['name'])
            Assembly(link,folder,pages,job,state).execute()
            print('PASS',job['name'],round(now()-link.t0,1),'秒',flush=True)
            if drawing:
                from drawing_run import draw
                own=folder/'drawing'
                own.mkdir(exist_ok=True)
                draw(link,Pages(link,State(own/'state.json',digest(path)),log).starting(pages.at),own,sheets,log)
                print('PASS',len(sheets),'张工程图',round(now()-link.t0,1),'秒',flush=True)
            if back:pages.go('partList')   # everything is saved and verified by now
        except (Exception,KeyboardInterrupt) as err:
            log('stopped',error=(str(err) or type(err).__name__)[:500])
            raise
    return state.data

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('job',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--resume',action='store_true',help='继续同一结果目录中停下的运行')
    p.add_argument('--part',action='append',help='只做指定 id 的零件，不装配。可重复')
    p.add_argument('--parts-only',action='store_true',help='只做零件')
    p.add_argument('--use',action='append',default=[],metavar='文件名=ID',help='使用已有的贝尔文件，不新建。空零件会建模，完成的零件会核对')
    p.add_argument('--drawing',action='store_true',help='装配通过后，再给每个零件画一张带尺寸的工程图')
    p.add_argument('--back',action='store_true',help='通过后回到三维设计列表，便于接着运行下一个任务')
    p.add_argument('--pace',type=float,default=.32)
    o=p.parse_args()
    try:run(o.job,o.folder,o.resume,o.part,not (o.part or o.parts_only),dict(v.rsplit('=',1) for v in o.use),o.pace,o.back,o.drawing)
    except (ValueError,Stop) as err:raise SystemExit('已停止，未重复任何提交：'+str(err))
