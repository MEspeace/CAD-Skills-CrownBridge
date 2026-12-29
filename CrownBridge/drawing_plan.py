"""Lay out the drawing of one part: sheet, views, dimensions and notes. Offline, no Bridge calls.

Everything is in millimetres on a 1:1 sheet, from its middle, X to the right and Y up. Each dimension
carries the value that the part must have. The page measures the real one, and only equal values are
placed, so a wrong pick cannot get onto the sheet."""
import math
from crown import require
import helical
from native_flange import verify_plan

# Paper size and the free edge: 25 mm for binding on the left, the rest as in GB/T 14689.
SHEETS={'A3':(420,297,5),'A2':(594,420,10),'A1':(841,594,10),'A0':(1189,841,10)}
TITLE=(180,56)      # title block, lower right
SIDE,ABOVE,BELOW=30,24,32   # room for dimensions around a view
BETWEEN=42          # between the outlines of the two views
LINE=5.6            # one line of a note
NOTE=72             # width kept for the gear data

def on(radius,degrees):return radius*math.cos(math.radians(degrees)),radius*math.sin(math.radians(degrees))

def dim(name,value,view,tries,at,text='<DIM>',diameter=False,within=.0051):
    """`tries` holds the picks of one attempt each; `at` is where the text goes. Both from the view's middle."""
    return dict(name=name,value=round(value,2),view=view,tries=tries,at=at,text=text,diameter=diameter,within=within)

def circle(name,d,at,centre=(0,0),angles=(25,155,205,335,65),text='<FDIA><DIM>'):
    return dim(name,d,'front',[[(centre[0]+x,centre[1]+y)] for x,y in (on(d/2,a) for a in angles)],at,text)

def across(name,value,a,b,ys,at):
    """Between two upright edges of the side view, at one of several heights."""
    return dim(name,value,'side',[[(a,y),(b,y)] for y in ys],at)

def crosses(*rings):
    """Centre marks: one place on each circle, away from the section line and the dimension lines."""
    return [[(cx+x,cy+y) for x,y in [on(d/2,200)]][0] for d,cx,cy in rings]

def gear(part,centre=None,mate=None):
    g=part['gear']
    real=helical.gear(g['teeth'],g['module_mm'],g['pressure_deg'],g['helix_deg'],g['width_mm'],part['bore_mm'])
    tip,root,b,bore=real['tip_diameter_mm'],real['root_diameter_mm'],g['width_mm'],part['bore_mm']
    # Tip arcs are short, and a pick near an end takes the corner instead. Try places all around.
    step=360/g['teeth']
    arcs=[[on(tip/2,35+i*step*1.382)] for i in range(30)]
    middle=[(bore+(root-bore)*k)/2 for k in (.5,.35,.65,.8)]
    dims=[circle('中心孔',bore,on(tip/2+16,-42)),
        # The page projects the tooth tips and was .006 off on a radius of 38.28 (run 6702).
        dim('齿顶圆',tip,'front',arcs,on(tip/2+16,48),'<FDIA><DIM>',True,.0151),
        across('齿宽',b,-b/2,b/2,middle+[-y for y in middle],(0,-tip/2-14))]
    plain=lambda v:'%g'%round(v,2)
    note=['法向模数 mn = '+plain(g['module_mm']),'齿数 z = %d'%g['teeth'],'齿形角 αn = '+plain(g['pressure_deg'])+'°',
        '螺旋角 β = '+plain(g['helix_deg'])+'°','螺旋方向 '+{'left':'左旋','right':'右旋'}[g['hand']],
        '齿顶高系数 ha* = 1','法向变位系数 xn = 0','分度圆直径 d = '+plain(real['pitch_diameter_mm'])]
    if centre:note+=['配对齿轮齿数 = %d'%mate,'中心距 a = %.2f'%centre]
    return dict(diameter=tip,length=b,side='section',dims=dims,note=note,marks=crosses((bore,0,0)),
        axes=[dict(name='轴线',picks=[(0,bore/2),(0,-bore/2)])])

def flange(part):
    f=verify_plan(part['rows'])
    require(f['qty']%2==0,'螺栓孔数须为偶数，才能直接标出分布圆直径')
    R,H,h=f['disc']/2,f['reach'],f['thickness']
    ph,b=f['pcd']/2,f['bolt']/2
    dims=[circle('外圆',f['disc'],on(R+16,48),angles=(30,150,210,330)),
        circle('中心孔',f['bore'],on(R+16,-42)),
        circle('螺栓孔',f['bolt'],on(R+16,132),(0,ph),text='%d×<FDIA><DIM>'%f['qty']),
        dim('分布圆',f['pcd'],'front',[[(sx*b,ph),(sx*b,-ph)] for sx in (-1,1)],(-R-14,0),'<FDIA><DIM>')]
    # Which end of the part is on the left is not fixed, so both ways are tried.
    inner=[(f['bore']/2+f['hub']/2)/2]
    dims.append(across('总高',H,-H/2,H/2,inner+[-y for y in inner],(0,-R-14)))
    if H>h:
        web=[f['hub']/2+(ph-b-f['hub']/2)*k for k in (.5,.3,.7)]
        both=[]
        for s in (1,-1):both+=[[(-s*H/2,y),(-s*(H/2-h),y)] for y in [-w for w in web]]
        dims.append(dim('盘厚',h,'side',both,(0,-R-24)))
        middle=[s*h/2 for s in (1,-1)]
        dims.append(dim('凸台',f['hub'],'side',[[(x,f['hub']/2),(x,-f['hub']/2)] for x in middle],(H/2+16,0),'<FDIA><DIM>'))
    holes=[on(ph,90+360*i/f['qty']) for i in range(f['qty'])]
    axes=[dict(name='轴线',picks=[(0,f['bore']/2),(0,-f['bore']/2)])]
    # The disc is where its thickness was measured: the first or the second half of those tries.
    at=lambda s,t:[(-s*(H-h)/2,t*ph+b),(-s*(H-h)/2,t*ph-b)]
    if H>h:axes+=[dict(name=n,by='盘厚',either=[at(1,t),at(-1,t)]) for n,t in(('上孔轴线',1),('下孔轴线',-1))]
    return dict(diameter=f['disc'],length=H,side='section',dims=dims,note=[],marks=crosses((f['bore'],0,0),*[(f['bolt'],x,y) for x,y in holes]),axes=axes)

def cylinder(part):
    r,h=part['fields'][3:]
    ys=[r*k for k in (.5,-.5,.3,-.3)]
    # A solid shaft is not cut along its axis, so its second view is a plain projection.
    dims=[circle('直径',2*r,on(r+16,48)),across('长度',h,-h/2,h/2,ys,(0,-r-14))]
    return dict(diameter=2*r,length=h,side='projection',dims=dims,note=[],marks=crosses((2*r,0,0)),axes=[dict(name='轴线',picks=[(0,r),(0,-r)])])

def layout(d,length,lines,only=None):
    """The smallest sheet that holds both views at full size, and where everything goes."""
    for sheet,(w,h,edge) in SHEETS.items():
        if only and sheet!=only:continue
        left,right,top,bottom=-w/2+25,w/2-edge,h/2-edge,-h/2+edge
        free=right-(NOTE if lines else 0)
        need=SIDE+d+BETWEEN+length+SIDE
        if need>free-left:continue
        x=left+(free-left-need)/2+SIDE+d/2
        side=x+d/2+BETWEEN+length/2
        if side+length/2+SIDE>right-TITLE[0] or x+d/2+SIDE>right-TITLE[0]:bottom+=TITLE[1]
        if ABOVE+d+BELOW>top-bottom:continue
        y=bottom+(top-bottom-ABOVE-d-BELOW)/2+BELOW+d/2
        if lines*LINE+10>top-(-h/2+edge+TITLE[1]):continue
        return dict(sheet=sheet,size=(w,h),front=(x,y),side=(side,y),note=(right-NOTE+6,top-6-lines*LINE/2),
            blank=(x,bottom+6))
    raise ValueError('零件太大，'+(only+' 图纸' if only else 'A0 图纸')+'按 1:1 放不下')

def plan(name,part,centre=None,mate=None,sheet=None):
    """The whole drawing of a part from a job."""
    kind=part['kind']
    p=gear(part,centre,mate) if kind=='gear' else dict(flange=flange,cylinder=cylinder)[kind](part)
    return dict(p,name=name,layout=layout(p['diameter'],p['length'],len(p['note']),sheet))

def plans(job,only=None,sheet=None):
    """Drawings for the parts of a loaded job, in its order."""
    out={}
    for key,part in job['parts'].items():
        if only and key not in only:continue
        r=part['recipe']
        pair=dict(centre=job['places']['right'][0],mate=r['gear']['teeth']) if job.get('gears') else {}
        out[key]=plan(part['name'],r,sheet=sheet,**pair)
    return out
