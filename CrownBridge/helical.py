"""Numbers of a helical gear made by Bell's 圆柱齿轮 command, and of a meshing pair. Offline only.

Measured on 2026-12-27 (z 20, m 2, 15 degrees, width 20, left hand), by corner coordinates:
- tip radius and tip thickness are those of a standard gear with normal module and pressure angle;
- at z=0 the flank of one tooth starts on the X axis at the base circle;
- the twist over the width puts the ends of a tip line b*tan(beta) apart. The given angle is thus
  held on the tip circle. The angle on the pitch circle is smaller and depends on the tooth count,
  so only a pair with equal tooth counts and opposite hands has matching angles."""
import math

def inv(a):return math.tan(a)-a

def gear(teeth,module_mm,pressure_deg,helix_deg,width_mm,bore_mm=0,steps=2000):
    b,an=math.radians(helix_deg),math.radians(pressure_deg)
    mt=module_mm/math.cos(b)
    at=math.atan(math.tan(an)/math.cos(b))
    r=mt*teeth/2
    base,tip,root=r*math.cos(at),r+module_mm,r-1.25*module_mm
    half=lambda R:math.pi/(2*teeth)+inv(at)-inv(math.acos(min(1,base/R)))
    # Involute from the base (or root) circle to the tip, radial below it. Bell's fillet differs a little.
    low=max(base,root)
    h=(tip-low)/steps
    f=lambda R:2*half(R)*R
    tooth=h/3*(f(low)+f(tip)+4*sum(f(low+h*(2*i+1)) for i in range(steps//2))+2*sum(f(low+2*h*i) for i in range(1,steps//2)))
    tooth+=half(low)*(low*low-root*root)
    area=math.pi*root*root+teeth*tooth-math.pi*bore_mm**2/4
    twist=2*math.asin(width_mm*math.tan(b)/(2*tip))
    return dict(pitch_diameter_mm=2*r,tip_diameter_mm=2*tip,root_diameter_mm=2*root,transverse_pressure_deg=math.degrees(at),
        first_tooth_deg=-math.degrees(math.pi/(2*teeth)+inv(at)),twist_deg=math.degrees(twist),volume_mm3=area*width_mm)

def undercut(teeth,module_mm,pressure_deg,helix_deg):
    """True when a usual cutter (tip 1.25 m, rounded by 0.3 m) would cut into the working flank."""
    g=gear(teeth,module_mm,pressure_deg,helix_deg,1)
    an,at=math.radians(pressure_deg),math.radians(g['transverse_pressure_deg'])
    base=g['pitch_diameter_mm']/2*math.cos(at)
    return math.tan(at)<=module_mm*(.95+.3*math.sin(an))/(base*math.sin(at))

def bell_volume(teeth,module_mm,pressure_deg,helix_deg,width_mm,bore_mm=0):
    """Volume of the part that Bell makes, which is less than that of a true helical gear.

    Its tree shows a tooth lofted between the two end faces. Taking every line between them as
    straight, a section between the ends is the end profile turned and slightly shrunk towards the
    axis. What then remained of five measured parts (z 20 to 36, 12 to 20 degrees) was 0.043 to
    0.055 m^2 per tooth space, the size of two small root fillets. The largest error left is 0.03 %.
    The shrinking itself was inferred from the volumes, not measured on the flanks."""
    g=gear(teeth,module_mm,pressure_deg,helix_deg,width_mm,bore_mm)
    r,tip,root=(g[k]/2 for k in('pitch_diameter_mm','tip_diameter_mm','root_diameter_mm'))
    at,turn=math.radians(g['transverse_pressure_deg']),math.radians(g['twist_deg'])
    base=r*math.cos(at)
    half=lambda R:math.pi/(2*teeth)+inv(at)-inv(math.acos(min(1,base/R)))
    def simpson(f,a,b,n):
        h=(b-a)/n
        return h/3*(f(a)+f(b)+4*sum(f(a+h*(2*i+1)) for i in range(n//2))+2*sum(f(a+2*h*i) for i in range(1,n//2)))
    def tooth(t):
        """Area of one tooth outside the root circle, at the part t of the width."""
        size=math.hypot(1-t+t*math.cos(turn),t*math.sin(turn))
        return size*size*simpson(lambda R:2*half(max(R,base))*R,root/size,tip,200)
    return width_mm*(math.pi*(root*root-bore_mm**2/4)+teeth*(simpson(tooth,0,1,20)+.0492*module_mm**2))

def pair(teeth,module_mm,pressure_deg,helix_deg):
    """Centre distance, and the turn of one gear against the other that puts teeth into gaps at z=0.

    Both gears stand in the same direction, centres on the X axis. Only equal even tooth counts."""
    if teeth%2:raise ValueError('齿数须为偶数')
    g=gear(teeth,module_mm,pressure_deg,helix_deg,1)
    pitch=360/teeth
    # A tooth of one gear at angle d needs a gap of the other at 180-d.
    turn=(-2*g['first_tooth_deg']-pitch/2)%pitch
    return dict(centre_mm=g['pitch_diameter_mm'],turn_deg=turn,pitch_deg=pitch)
