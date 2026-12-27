"""Read a cad-skills-assembly/1 job and judge its measurements. Offline, no Bridge calls."""
import json,math,re
from pathlib import Path
from crown import require,number
from replay import load
import helical
from native_flange import native_plan,verify_plan,source

DATUMS=('前视基准面','上视基准面','右视基准面','基准线1')
AXIS='基准线1'
GEAR_VOLUME=.001
MODULES=(1,1.25,1.5,1.75,2,2.25,2.5,2.75,3,3.5,4,4.5,5,6,8,10)   # offered by the page
TOLERANCE=dict(volume_mm3=.5,area_mm2=1.5,centroid_mm=.005)

def only(d,required,optional,where):
    require(isinstance(d,dict),where+' 应为对象')
    require(not set(d)-set(required)-set(optional),where+' 含未支持的字段 '+str(sorted(set(d)-set(required)-set(optional))))
    require(not set(required)-set(d),where+' 缺少字段 '+str(sorted(set(required)-set(d))))
    return d

def vector(v,where):
    require(isinstance(v,list) and len(v)==3,where+' 应为三个数')
    return [float(number(x)) for x in v]

def gear_recipe(calls,expect):
    """A helical gear with a bore. A part without an expected value is compared with the volume that
    Bell's way of making it should give, within 0.1 %. A given value must lie in the same range and is
    then held to the normal tolerance."""
    require(len(calls[1]['args'])==1 and len(calls[2]['args'])==9,'Gear 参数数量不符')
    g=only(calls[1]['args'][0],('teeth','module_mm','pressure_deg','helix_deg','hand','width_mm'),(),'Gear')
    require(g['hand'] in ('left','right') and isinstance(g['teeth'],int) and 12<=g['teeth']<=200,'齿轮旋向或齿数不支持')
    require(g['module_mm'] in MODULES and g['pressure_deg']==20 and 0<number(g['helix_deg'],True)<=30 and 0<number(g['width_mm'],True)<=200,'齿轮参数超出已支持的范围')
    require(not helical.undercut(g['teeth'],g['module_mm'],g['pressure_deg'],g['helix_deg']),'齿数太少，齿根会被切到（根切），请增加齿数')
    _,_,bore,_,_,cond,offset,_,_=calls[2]['args']
    require(cond==0 and offset==0,'中心孔须在原点')
    size={k:g[k] for k in('teeth','module_mm','pressure_deg','helix_deg','width_mm')}
    real=helical.gear(**size,bore_mm=number(bore,True))
    volume=helical.bell_volume(**size,bore_mm=bore)
    require(bore<real['root_diameter_mm']-2*g['module_mm'],'中心孔过大')
    theory=dict(volume_mm3=volume,centroid_mm=[0,0,g['width_mm']/2],within=GEAR_VOLUME)
    require(expect is None or expect['bodies']==1 and abs(expect['volume_mm3']/volume-1)<GEAR_VOLUME and
        all(abs(a-b)<=.005 for a,b in zip(expect['centroid_mm'],[0,0,g['width_mm']/2])),'期望值与齿轮参数不符，理论体积 '+str(round(volume,1)))
    return dict(kind='gear',gear=g,bore_mm=bore,theory=theory)

def recipe(record,expect,tol):
    """How the page can build this part. Anything else stops before the first write."""
    require(record.get('schema')=='cad-skills-ops/1' and record.get('units')=='mm','工序记录协议不匹配')
    if [c['op'] for c in record['calls']]==['Start','Gear','Round']:return gear_recipe(record['calls'],expect)
    require(expect is not None,'这个零件需要 expect')
    if [c['op'] for c in record['calls']]==['Start','Round']:
        a=record['calls'][1]['args']
        require(len(a)==9,'Round 参数数量不符')
        _,_,d,depth,length,cond,offset,_,_=a
        require(depth and cond==0 and offset==0,'单圆柱只支持原点处的给定深度拉伸')
        r,h=number(d,True)/2,number(length,True)
        real=dict(volume_mm3=math.pi*r*r*h,area_mm2=2*math.pi*r*(r+h),centroid_mm=[0,0,h/2])
        plan=dict(kind='cylinder',fields=[0,0,0,r,h])
    else:
        rows=native_plan(record)
        require(rows==native_plan(load(source)),'只支持已验证的 CN-M 法兰工序')
        verify_plan(rows)
        real=load(source.parent/'bell-native.json')
        plan=dict(kind='flange',rows=rows)
    require(expect['bodies']==1 and matches(real,expect,tol),'期望值与工序尺寸不符')
    return plan

def fits(got,part,tol):
    """A finished part against its expected values, or against theory when the job gives none."""
    if part['expect']:return matches(got,part['expect'],tol)
    t=part['recipe']['theory']
    return abs(got['volume_mm3']/t['volume_mm3']-1)<t['within'] and all(abs(a-b)<=tol['centroid_mm'] for a,b in zip(got['centroid_mm'],t['centroid_mm']))

def matches(got,want,tol):
    return (abs(got['volume_mm3']-want['volume_mm3'])<=tol['volume_mm3'] and abs(got['area_mm2']-want['area_mm2'])<=tol['area_mm2']
        and all(abs(a-b)<=tol['centroid_mm'] for a,b in zip(got['centroid_mm'],want['centroid_mm'])))

def check_names(parts,name):
    names=[p['name'] for p in parts.values()]+[name]
    require(len(set(names))==len(names) and all(isinstance(n,str) and n==n.strip() and re.fullmatch(r'[- A-Za-z0-9_.()\u4e00-\u9fff]{1,48}',n) for n in names),'文件名重复或含不支持的字符')

def gear_job(job,parts,tol):
    """Two helical gears that mesh. The mates follow from the gears, so the job names only the pair."""
    a=only(job['assembly'],('name','gear_pair'),(),'assembly')
    check_names(parts,a['name'])
    pair=only(a['gear_pair'],('left','right','centre_mm'),(),'gear_pair')
    require({pair['left'],pair['right']}==set(parts) and len(parts)==2 and all(p['recipe']['kind']=='gear' for p in parts.values()),'gear_pair 须为任务中的两个齿轮')
    L,R=(parts[pair[k]]['recipe']['gear'] for k in('left','right'))
    require(L['hand']=='left' and R['hand']=='right','两个外啮合斜齿轮须一左旋、一右旋')
    # Bell holds the helix angle on the tip circle, so different tooth counts would not fit along the width.
    require(all(L[k]==R[k] for k in L if k!='hand'),'两个齿轮除旋向外参数须相同')
    g=helical.pair(L['teeth'],L['module_mm'],L['pressure_deg'],L['helix_deg'])
    centre=number(pair['centre_mm'],True)
    slack=2*(centre-g['centre_mm'])*math.sin(math.radians(L['pressure_deg']))
    require(centre==round(centre,2) and .02<=slack<=.1*L['module_mm'],f"中心距须为两位小数，并比理论值 {g['centre_mm']:.3f} 略大以留侧隙")
    checks=only(job['checks'],('interference','clearance','turn_test_deg'),('tolerance','reopen'),'checks')
    gap=only(checks['clearance'],('threshold_mm','range_mm'),(),'clearance')
    require(checks['interference']=='none' and checks.get('reopen',True) is True and len(gap['range_mm'])==2 and 0<gap['range_mm'][0]<=gap['range_mm'][1]<gap['threshold_mm'],'未支持的检查设置')
    # Whole teeth would hide a gear that does not follow.
    turn=number(checks['turn_test_deg'],True)
    require(g['pitch_deg']/6<=turn%g['pitch_deg']<=g['pitch_deg']*5/6 and turn<45,'转动检查的角度须避开整齿')
    F,X,Y=DATUMS[0],DATUMS[2],DATUMS[1]
    rows=[('重合',('left',F),(None,F),None),('重合',('left',AXIS),(None,X),None),('重合',('left',AXIS),(None,Y),None),
        ('重合',('right',F),(None,F),None),('重合',('right',AXIS),(None,Y),None),
        ('距离',('right',AXIS),(None,X),centre),('角度',('right',X),(None,X),round(g['turn_deg'],2)),
        ('齿轮',('left','孔'),('right','孔'),[L['teeth'],R['teeth']])]
    mates=[]
    for kind,p,q,value in rows:
        m=dict(kind=kind,name=kind+str(1+sum(x['kind']==kind for x in mates)),picks=[p,q])
        if value is not None:m['value']=value
        mates.append(m)
    half=L['width_mm']/2
    return dict(gears=True,parts=parts,name=a['name'],base='left',moving='right',instances={k:pair[k] for k in('left','right')},
        mates=mates,places=dict(left=[0,0,half],right=[centre,0,half]),clearance=gap,turn_test_deg=turn,backlash_mm=slack,tol=tol)

def load_job(path):
    path=Path(path).resolve()
    job=only(load(path),('schema','units','parts','assembly','checks'),(),'任务')
    require(job['schema']=='cad-skills-assembly/1' and job['units']=='mm','任务协议不匹配')
    checks=job['checks']
    tol=dict(TOLERANCE,**only(checks.get('tolerance',{}),(),tuple(TOLERANCE),'tolerance'))
    require(all(number(v,True)<=TOLERANCE[k] for k,v in tol.items()),'容差只能收紧，不能放宽')
    parts={}
    for p in job['parts']:
        only(p,('id','name','calls'),('expect',),'零件')
        e=p.get('expect')
        if e is not None:
            only(e,('bodies','volume_mm3','area_mm2','centroid_mm'),(),'expect')
            e=dict(e,centroid_mm=vector(e['centroid_mm'],'centroid_mm'))
        require(p['id'] not in parts,'零件 id 重复')
        f=(path.parent/p['calls']).resolve()
        require(f.is_file(),'找不到工序文件 '+p['calls'])
        parts[p['id']]=dict(name=p['name'],expect=e,recipe=recipe(load(f),e,tol))
    if 'gear_pair' in job['assembly']:return gear_job(job,parts,tol)
    checks=only(checks,('mass','interference','clearance'),('tolerance','reopen'),'checks')
    a=only(job['assembly'],('name','reference','instances','mates'),(),'assembly')
    check_names(parts,a['name'])
    inst={}
    for i in a['instances']:
        only(i,('id','part','fixed'),('origin_from_reference_mm','free'),'实例')
        require(i['id'] not in inst and i['part'] in parts,'实例 id 重复或零件不存在')
        inst[i['id']]=dict(i)
    require(len(inst)==2 and set(parts)=={i['part'] for i in inst.values()},'目前只支持两个不同零件各一个实例')
    base=a['reference']
    require([k for k,i in inst.items() if i['fixed'] is True]==[base],'必须且只能固定参照零件')
    moving=next(k for k in inst if k!=base)
    origin=vector(inst[moving].get('origin_from_reference_mm'),'origin_from_reference_mm')
    mates=[]
    for m in a['mates']:
        only(m,('id','type','a','b'),('value_mm','radial_gap_mm','direction','normals'),'配合')
        require(m['type'] in ('concentric','coincident','distance'),'未支持的配合 '+str(m['type']))
        side={}
        for k in 'ab':
            v=only(m[k],('instance',),('datum','face','or_edge','bell_ref'),'配合端')
            require(v.get('datum') in DATUMS,m['id']+' 需要用特征树基准 datum 指定，网页端不按画布选面')
            side[v['instance']]=v['datum']
        require(set(side)==set(inst),m['id']+' 须连接两个实例')
        axes=[d==AXIS for d in side.values()]
        require(all(axes) if m['type']=='concentric' else not any(axes) if m['type']=='distance' else len(set(axes))==1,m['id']+' 的基准类型不匹配')
        # Two axes made coincident are the coaxial mate here: the page disables 同轴心 for line + line.
        kind='距离' if m['type']=='distance' else '重合'
        # The moving part is picked first. With 反转尺寸 off it then goes to the -Z side.
        row=dict(id=m['id'],kind=kind,name=kind+str(1+sum(x['kind']==kind for x in mates)),picks=[(moving,side[moving]),(base,side[base])])
        if kind=='距离':
            require(set(side.values())=={'前视基准面'},'距离目前只支持两个前视基准面')
            row['value']=number(m.get('value_mm'),True)
            require(origin==[0,0,-row['value']],'origin_from_reference_mm 须为 [0, 0, -value_mm]')
        mates.append(row)
    require(sum(m['kind']=='距离' for m in mates)==1 and any(m['picks'][0][1]==AXIS for m in mates),'需要一条轴线重合和一条距离配合')
    mass=only(checks['mass'],('volume_mm3','area_mm2','centroid_from_reference_mm'),(),'mass')
    mass=dict(volume_mm3=mass['volume_mm3'],area_mm2=mass['area_mm2'],centroid_mm=vector(mass['centroid_from_reference_mm'],'centroid'))
    require(checks['interference']=='none' and checks.get('reopen',True) is True,'未支持的检查设置')
    gap=only(checks['clearance'],('threshold_mm','expected_min_mm'),(),'clearance')
    require(gap==dict(threshold_mm=.1,expected_min_mm=.05),'间隙检查目前只支持阈值 0.1、期望 0.05')
    out=dict(parts=parts,name=a['name'],base=base,moving=moving,instances={k:i['part'] for k,i in inst.items()},origin=origin,
        mates=mates,mass=mass,tol=tol)
    pb,pm=(parts[out['instances'][k]]['expect'] for k in (base,moving))
    placed=dict(pm,centroid_mm=[o+c for o,c in zip(origin,pm['centroid_mm'])])
    require(matches(combined(pb,placed),mass,tol),'checks.mass 与零件期望值不一致')
    return out

def combined(a,b):
    """Mass properties of two bodies, both given in the same frame."""
    v=a['volume_mm3']+b['volume_mm3']
    return dict(volume_mm3=v,area_mm2=a['area_mm2']+b['area_mm2'],
        centroid_mm=[(a['volume_mm3']*x+b['volume_mm3']*y)/v for x,y in zip(a['centroid_mm'],b['centroid_mm'])])

def offsets(job):
    """Centroid(moving) - centroid(reference): as designed, and with the distance on the wrong side."""
    b,m=(job['parts'][job['instances'][k]]['expect']['centroid_mm'] for k in (job['base'],job['moving']))
    right=[o+p-q for o,p,q in zip(job['origin'],m,b)]
    return right,[right[0],right[1],right[2]-2*job['origin'][2]]

def judge(reference,moving,right,wrong,tol=.005):
    """'ok' or 'reversed'. Anything else is an error that says what is off.

    Independent of where the assembly put the parts. It assumes the reference part was not rotated."""
    d=[m-r for m,r in zip(moving,reference)]
    near=lambda w:all(abs(a-b)<=tol+1e-9 for a,b in zip(d,w))
    if near(right):return 'ok'
    if near(wrong):return 'reversed'
    shown=str([round(v,3) for v in d])
    size=lambda v:math.sqrt(sum(x*x for x in v))
    # A small sideways offset is a missing coaxial mate, a large one at the right length a turned part.
    turned=max(abs(a-b) for a,b in zip(d,right))>.1*size(right)
    if turned and any(abs(size(d)-size(w))<=tol for w in (right,wrong)):raise ValueError('重心间距正确但方向不同，零件可能被旋转 '+shown)
    if any(abs(a-b)>tol for a,b in zip(d[:2],right[:2])):raise ValueError('两零件不同轴 '+shown)
    raise ValueError('轴向距离不符 '+shown)

def read_mass(text):
    """Values of the mass panel, or None while it is not complete."""
    p=text.split('参考坐标系')[-1].split('惯性主轴')[0]
    got=[re.findall(r'(?m)^\s*'+k+r'\s*=\s*([-+0-9.]+)',p) for k in ('体积','表面积','X轴','Y轴','Z轴')]
    if any(len(g)!=1 for g in got):return None
    try:v=[float(g[0]) for g in got]
    except ValueError:return None
    return dict(volume_mm3=v[0],area_mm2=v[1],centroid_mm=v[2:])
