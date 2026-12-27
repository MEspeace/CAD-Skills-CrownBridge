"""Turn two gear records of CAD-Skills into one Bell job. Offline.

py -3.10 -X utf8 -B make_gear_job.py <left.calls.json> <right.calls.json> <number> [--out folder]
Then run split_run.py with the written job."""
import argparse,json,math,shutil
from pathlib import Path
import helical
from crown import require
from split_job import load_job

def least_backlash(centre,module):
    """Smallest normal backlash in mm that is usual for industrial gears of this size."""
    return 2/3*(.06+.0005*centre+.03*module)

def centre_for(g):
    """Centre distance with that backlash, two decimals. Only for two gears with equal tooth counts."""
    a=helical.pair(g['teeth'],g['module_mm'],g['pressure_deg'],g['helix_deg'])['centre_mm']
    lack=least_backlash(a,g['module_mm'])
    return math.ceil((a+lack/2/math.sin(math.radians(g['pressure_deg'])))*100-1e-6)/100

def make(left,right,number,out,centre=None):
    """Write the job and copies of both records into one folder. Nothing is overwritten."""
    require(number.isalnum() and number.isascii(),'编号只能用字母和数字')
    out=Path(out)
    records={}
    for side,f in (('left',left),('right',right)):
        r=json.loads(Path(f).read_text(encoding='utf-8-sig'))
        gears=[c['args'][0] for c in r['calls'] if c['op']=='Gear']
        require(len(gears)==1 and gears[0].get('hand')==side,f'{Path(f).name} 不是{"左旋" if side=="left" else "右旋"}齿轮的记录')
        records[side]=gears[0]
    g=records['left']
    a=helical.pair(g['teeth'],g['module_mm'],g['pressure_deg'],g['helix_deg'])
    centre=centre or centre_for(g)
    # The gap Bell reports is the smaller side of a centred tooth, cut to two decimals.
    side=(centre-a['centre_mm'])*math.sin(math.radians(g['pressure_deg']))
    turn=max(1,round(a['pitch_deg']/3))
    job={'schema':'cad-skills-assembly/1','units':'mm',
        'parts':[{'id':'gear-'+s,'name':f'斜齿轮-{h}-{number}','calls':f'gear-{number}-{s}.calls.json'} for s,h in(('left','左旋'),('right','右旋'))],
        'assembly':{'name':'斜齿轮装配-'+number,'gear_pair':{'left':'gear-left','right':'gear-right','centre_mm':centre}},
        'checks':{'interference':'none','clearance':{'threshold_mm':round(max(.2,3*side),2),'range_mm':[round(side-.02,3),round(side+.01,3)]},'turn_test_deg':turn,'reopen':True}}
    path=out/f'job-{number}.json'
    copies=[(left,out/job['parts'][0]['calls']),(right,out/job['parts'][1]['calls'])]
    require(not any(p.exists() for p in [path]+[c[1] for c in copies]),'编号已用过，请换一个 '+number)
    out.mkdir(parents=True,exist_ok=True)
    try:
        for a_,b_ in copies:shutil.copyfile(a_,b_)
        path.write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf8')
        load_job(path)   # the same checks as the run itself
    except Exception:
        for p in [path]+[c[1] for c in copies]:p.unlink(missing_ok=True)
        raise
    return path

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('left',type=Path)
    p.add_argument('right',type=Path)
    p.add_argument('number')
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parent.parent/'Gear')
    o=p.parse_args()
    f=make(o.left,o.right,o.number,o.out)
    j=load_job(f)
    print('已写入',f)
    print('中心距 %.2f mm，法向侧隙 %.3f mm，相位角 %.2f°'%(j['mates'][5]['value'],j['backlash_mm'],j['mates'][6]['value']))
