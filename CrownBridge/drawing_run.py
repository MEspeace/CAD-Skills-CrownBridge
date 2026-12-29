"""One command: a dimensioned drawing for every part of a job whose parts are already in Bell.

py -3.10 -X utf8 -B -u drawing_run.py ..\\Gear\\job-7001.json <new result folder>
Run it with --resume to continue a stopped run in the same folder. gear_run.py and split_run.py do
the same after the assembly when they get --drawing."""
import argparse
from pathlib import Path
from crown import require
from bridge_series import now
from bell_pages import PageLink,Pages,State,Stop
from drawing_plan import plans
from drawing_sheet import Sheet
from split_job import load_job

def draw(link,pages,folder,todo,log):
    """Draw every planned sheet, then open each file again and look at what was kept."""
    state=pages.state
    for p in todo.values():
        name=p['name']
        if state.file(name).get('drawn'):continue
        ref=pages.drawing(name,p['layout']['sheet'])
        pages.cad('drawing',ref,name)
        sheet=Sheet(link,folder,pages,p,state)
        sheet.execute()
        old=link.live('cad','drawing',ref)
        pages.reload('drawing',ref)
        pages.cad('drawing',ref,name,after_reload=old)
        sheet.until(lambda:sheet.shown('工程图视图1'),'重开后没有视图',30,.5)
        log('drawing.verified',name=name,sheet=p['layout']['sheet'],views=sheet.views(),dimensions=[d['name'] for d in p['dims']])
        state.note(name,drawn=True)

def run(path,folder,resume=False,parts=None,sheet=None,back=False,pace=.32):
    from split_run import Log,digest
    job=load_job(path)
    require(set(parts or ())<=set(job['parts']),'未知零件 id')
    todo=plans(job,parts,sheet)
    folder=Path(folder)
    if resume:require((folder/'state.json').is_file(),'没有可继续的运行')
    else:folder.mkdir(parents=True,exist_ok=False)
    state=State(folder/'state.json',digest(path))
    with PageLink(folder,pace) as link:
        log=Log(folder,link)
        pages=Pages(link,state,log)
        try:
            log('drawing.start',resume=resume,sheets={p['name']:p['layout']['sheet'] for p in todo.values()})
            pages.attach()
            draw(link,pages,folder,todo,log)
            print('PASS',len(todo),'张工程图',round(now()-link.t0,1),'秒',flush=True)
            if back:pages.go('partList')
        except (Exception,KeyboardInterrupt) as err:
            log('stopped',error=(str(err) or type(err).__name__)[:500])
            raise
    return state.data

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('job',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--resume',action='store_true',help='继续同一结果目录中停下的运行')
    p.add_argument('--part',action='append',help='只画指定 id 的零件。可重复')
    p.add_argument('--sheet',choices=('A3','A2','A1','A0'),help='指定图幅。默认选放得下的最小一种')
    p.add_argument('--back',action='store_true',help='通过后回到三维设计列表')
    o=p.parse_args()
    try:run(o.job,o.folder,o.resume,o.part,o.sheet,o.back)
    except (ValueError,Stop) as err:raise SystemExit('已停止：'+str(err))
