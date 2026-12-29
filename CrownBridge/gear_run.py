"""One command for a pair of helical gears in Bell, by one of two ways.

Direct:            py -3.10 -X utf8 -B -u gear_run.py 7001 --teeth 24 --module 3 --helix 15 --width 24 --bore 24
SolidWorks first:  the same with --via solidworks

The direct way needs neither CAD-Skills nor SolidWorks. SolidWorks first builds the pair locally, mates it, turns it and looks for interference. Only when all
of that passes do the same gears and the same centre distance go to Bell. Bell checks its own result
again either way, because its gear command makes a slightly different tooth root and helix.
Continue a stopped Bell part with --resume."""
import argparse,json,re,shutil,subprocess
from pathlib import Path
from crown import require
from make_gear_job import centre_for,make

HERE=Path(__file__).resolve().parent
HOMES=(HERE.parent.parent/'CAD-Skills'/'sw'/'solidworks-automation',Path.home()/'.claude'/'skills'/'solidworks-automation',Path.home()/'.codex'/'skills'/'solidworks-automation')

def gear_folder(given=None):
    """The gear program of CAD-Skills, with helical gears."""
    tried=[Path(given)] if given else [h/'scripts'/'gear' for h in HOMES]
    for f in tried:
        if (f/'src'/'Helical.cs').is_file():return f
    raise ValueError('没有找到带斜齿轮的 CAD-Skills，请用 --cad-skills 指定 scripts\\gear 文件夹。找过 '+'、'.join(map(str,tried)))

def program(folder,solidworks=None):
    exe=folder/'run'/'Native.exe'
    if not exe.is_file() or exe.stat().st_mtime<max(p.stat().st_mtime for p in (folder/'src').glob('*.cs')):
        cmd=['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(folder/'build.ps1')]
        r=subprocess.run(cmd+(['-Install',solidworks] if solidworks else []),capture_output=True)
        require(r.returncode==0 and exe.is_file(),'CAD-Skills 齿轮程序编译失败，SolidWorks 装在别处时用 --solidworks 指定。'+text(r.stderr)[-400:])
    return exe

def text(raw):
    try:return raw.decode('utf8')
    except UnicodeDecodeError:return raw.decode('gbk','replace')

def native(exe,work,name,mode,fields,seconds):
    """Run one CAD-Skills command in a fresh folder and keep its log. It refuses bad input itself."""
    r=subprocess.run([str(exe),name,mode]+[f'{k}={v:g}' if isinstance(v,(int,float)) else f'{k}={v}' for k,v in fields.items()],cwd=work,capture_output=True,timeout=seconds)
    log=text(r.stdout)+text(r.stderr)
    (work/(name+'.log')).write_text(log,encoding='utf8')
    require(r.returncode==0,'CAD-Skills 停止：'+' | '.join(log.strip().splitlines()[-3:])[:600])
    return log

def proof(log):
    """Read the pair test back from the log. Nothing goes to Bell on a missing or odd line."""
    turns=re.findall(r'^TURN\|.*\|interferences (\d+)\s*$',log,re.M)
    saved=re.findall(r'^PAIR\|.*\|interferences (\d+)\s*$',log,re.M)
    clash=re.findall(r'^CLASH\|meshing\|.*\|count (\d+)\|',log,re.M)
    control=re.findall(r'^CLASH\|control[^|]*\|.*\|count (\d+)\|',log,re.M)
    good=len(turns)>=2 and len(saved)==1 and len(clash)>=5 and set(turns+saved+clash)=={'0'} and len(control)==1 and int(control[0])>0 and re.search(r'^DONE\s*$',log,re.M)
    require(good,'SolidWorks 配合检验没有全部通过，未转给贝尔')
    return dict(turned=len(turns),positions=len(clash),control=int(control[0]))

def session_free():
    r=subprocess.run(['tasklist','/FI','IMAGENAME eq SLDWORKS.exe','/NH'],capture_output=True)
    require(b'SLDWORKS.exe' not in r.stdout,'SolidWorks 正在运行。请先保存并关闭它，检验要用自己的后台会话')

def prepare(number,gear,bore,via,out,folder=None,solidworks=None,say=print):
    """Records, and with SolidWorks the tested pair. Returns the Bell job."""
    centre=centre_for(gear)
    work=out/'work'/number
    require(not work.exists() and not (out/f'job-{number}.json').exists(),'编号已用过，请换一个 '+number)
    exe=None
    if via=='solidworks':
        exe=program(gear_folder(folder),solidworks)
        session_free()
    work.mkdir(parents=True)
    fields=dict(gear,bore_mm=bore)
    if via=='solidworks':
        say('SolidWorks：建两个齿轮并配合检验，约需几分钟',flush=True)
        done=proof(native(exe,work,'pair','helical-pair',dict(fields,hand='left',centre_mm=centre),1500))
        say(f"SolidWorks 通过：驱动转动 {done['turned']} 次、{done['positions']} 个啮合位置都无干涉，对照检查能查出干涉",flush=True)
        found=work/'pair'
    else:
        for hand in ('left','right'):(work/f'direct-{hand}.calls.json').write_text(record(gear,bore,hand),encoding='utf8')
        found=work
    records=[one_file(found,f'*-{hand}.calls.json') for hand in('left','right')]
    try:job=make(*records,number,out,centre)
    except ValueError:
        if via=='bell':shutil.rmtree(work)   # refused sizes do not use up the number
        raise
    say(f'贝尔任务 {job.name}：中心距 {centre:.2f} mm',flush=True)
    return job

def record(gear,bore,hand):
    """The same operations that CAD-Skills writes for this gear."""
    calls=[dict(op='Start',args=[]),dict(op='Gear',args=[dict(teeth=gear['teeth'],module_mm=gear['module_mm'],pressure_deg=gear['pressure_deg'],helix_deg=gear['helix_deg'],hand=hand,width_mm=gear['width_mm'])]),
        dict(op='Round',args=['Passage','Bore',bore,None,10,0,0,None,None])]
    return json.dumps(dict(schema='cad-skills-ops/1',units='mm',calls=calls),ensure_ascii=False)

def one_file(folder,pattern):
    f=list(folder.rglob(pattern))
    require(len(f)==1,f'应有一份 {pattern}，找到 {len(f)} 份')
    return f[0]

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('number',help='本次编号，用于所有文件名')
    p.add_argument('--via',choices=('bell','solidworks'),default='bell',help='bell 直接到贝尔；solidworks 先在本地配合检验，通过后再到贝尔')
    p.add_argument('--teeth',type=int,default=24)
    p.add_argument('--module',type=float,default=3)
    p.add_argument('--pressure',type=float,default=20)
    p.add_argument('--helix',type=float,default=15)
    p.add_argument('--width',type=float,default=24)
    p.add_argument('--bore',type=float,default=24)
    p.add_argument('--resume',action='store_true',help='继续停下的贝尔部分，尺寸以已有任务为准')
    p.add_argument('--prepare-only',action='store_true',help='只做到生成贝尔任务')
    p.add_argument('--drawing',action='store_true',help='通过后再给两个齿轮各画一张带尺寸的工程图')
    p.add_argument('--back',action='store_true',help='通过后回到三维设计列表')
    p.add_argument('--cad-skills',help='CAD-Skills 的 scripts\\gear 文件夹')
    p.add_argument('--solidworks',help='SolidWorks 安装文件夹')
    o=p.parse_args(argv)
    out=HERE.parent/'Gear'
    result=HERE.parent/'Flange'/'benchmark'/('gear-'+o.number)
    if o.resume:job=out/f'job-{o.number}.json'
    else:
        plain=lambda v:int(v) if v==int(v) else v
        gear=dict(teeth=o.teeth,module_mm=plain(o.module),pressure_deg=plain(o.pressure),helix_deg=plain(o.helix),width_mm=plain(o.width))
        job=prepare(o.number,gear,plain(o.bore),o.via,out,o.cad_skills,o.solidworks)
    if o.prepare_only:return
    from split_run import run
    # A run that stopped before its result folder existed starts, any other one continues.
    run(job,result,resume=o.resume and (result/'state.json').is_file(),back=o.back,drawing=o.drawing)

if __name__=='__main__':
    from bell_pages import Stop
    try:main()
    except (ValueError,Stop,subprocess.TimeoutExpired) as err:raise SystemExit('已停止：'+str(err))
