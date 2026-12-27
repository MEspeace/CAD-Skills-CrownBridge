"""Assemble a meshing pair of helical gears: mates, phase, gear mate, turning test, save, reopen.

The left gear sits on the assembly's own planes and can turn. The right one stands beside it,
turned so that its teeth meet gaps. The gear mate couples both; 角度1 then drives the pair."""
import math,re,time
import helical
from crown import require
from bench_native import c,action,number,dialog,fields,canvas,confirmable
from bell_fit import one
from bridge_series import now
from bell_pages import Stop
from assembly_split import SplitAssembly,label

def bore_points(side,bore,tip,centre,width):
    """Places on the front edge of a bore, from the middle of a canvas 568 high, best first.

    For the standard view after 聚焦 on the left gear, which fits that gear alone. Fitting the whole
    assembly is no help: its planes keep the size of the first, scattered positions. Measured in run
    6501 (z 30, m 2.5): within 1 px. Directions along the assembly planes would pick those instead."""
    k=.924*568/math.sqrt(2*tip*tip+width*width)
    across=lambda x,y,z:(k*.7071*(x-z),k*(.408*(x+z)-.8165*y))
    middle=centre if side=='right' else 0
    out=[]
    for size in (1,.97,1.03,.94,1.06):
        for turn in (45,135,315,200,20):
            r,a=size*bore/2,math.radians(turn)
            x,y=across(middle+r*math.cos(a),r*math.sin(a),width/2)
            out.append((round(x,1),round(y,1)))
    return out

class GearAssembly(SplitAssembly):
    def fix(self):
        """Neither gear is fixed: the mates hold both, and both must turn."""
        for name in self.refs:
            if self.status()[name]=='固定':
                self.menu(name,'活动')
                self.until(lambda:self.status()[name] not in ('','固定'),'未能解除固定 '+name,20)
        self.mark('fixed',status=self.status())
    def add(self,mate):
        if mate['kind']!='齿轮':return super().add(mate)
        have=self.mates()
        if mate['name'] in have:return require(self.joins(mate,have[mate['name']]),'齿轮配合连接了其他实例')
        self.tab('装配')
        # A steady view for the two picks. The page gives no signal at the end of its turn.
        self.close()   # with the mate dialog open the menu of an instance has no 聚焦 (run 6502)
        self.send(action('keys',canvas(self.s)[0],900,key='7',ctrl=True))
        self.menu(self.inst['left'],'聚焦')
        time.sleep(1)
        self.open_mates('机械')
        for n,(side,_) in enumerate(mate['picks']):self.bore(side,n)
        option=lambda:one([v for v in self.rows('panels','齿轮') if v[5]=='齿轮' and 'forbidden-' in v[3]])
        if 'forbidden-item-selected' not in option()[3]:self.send(c(option()[0],300,guard='齿轮'))
        self.until(lambda:'forbidden-item-selected' in option()[3],'未能选择齿轮配合',10)
        self.send()
        ratio=lambda s:[f for f in fields(s,'variableInputNumber') if f[7]!='readonly']
        self.wait(lambda s:len(ratio(s))==2,'传动比未显示',10)
        want=[float(v) for v in mate['value']]
        for _ in range(4):
            for i,v in enumerate(want):
                if float(ratio(self.s)[i][6] or 'nan')!=v:self.send(number(ratio(self.s)[i],v,300))
            time.sleep(.4)
            self.send()
            if [float(f[6] or 'nan') for f in ratio(self.s)]==want:break
        else:raise Stop('传动比回读不符，未确认')
        # Unticked means opposite turning, as for two outside gears. The turning test proves it.
        flip=lambda s:one(fields(s,'dialogCheckbox'))[6]
        if flip(self.s):self.send(c(one([r for r in self.rows('panels','反转') if r[1]=='LABEL'])[0],400,guard='反转'))
        self.wait(lambda s:not flip(s) and confirmable(s),'齿轮配合预览未就绪',30)
        self.mark('preview',mate=mate['name'],refs=self.selected())
        self.confirm(mate['name'])
        self.mark('mate',kind='齿轮',name=mate['name'])
    def bore(self,side,n):
        """The bore edge of one gear, clicked in the canvas and accepted by name and shape.

        The number in a name only counts the picks, so a tooth edge looks the same (run 6501). The
        page itself tells them apart: 齿轮 stays available for a round edge only."""
        good=re.compile(r'布尔运算\d+的边线\[\d+\]@'+re.escape(self.inst[side]))
        tries=[]
        part=self.job['parts'][self.job['instances'][side]]['recipe']
        g=part['gear']
        centre=self.job['places']['right'][0]
        for x,y in bore_points(side,part['bore_mm'],helical.gear(g['teeth'],g['module_mm'],g['pressure_deg'],g['helix_deg'],1)['tip_diameter_mm'],centre,g['width_mm']):
            cv=canvas(self.s)
            w,h=cv[-1][2:]
            require(w>=900 and h>=360,'画布过小')
            at=dict(x=round(w/2+x*h/568),y=round(h/2+y*h/568))
            self.send(action('move',cv[0],200,**at),action('pick',cv[0],300,**at))
            try:self.until(lambda:len(self.selected())>n,'',1.2)
            except TimeoutError:
                tries.append((x,y,None))
                continue
            got=self.selected()[n:]
            if len(got)==1 and good.fullmatch(got[0]) and self.round_edge():
                self.mark('bore',side=side,ref=got[0],misses=tries)
                return
            tries.append((x,y,got))
            for _ in got:
                self.send(c([r for r in self.rows('panels','×') if r[5]=='×'][-1][0],250,guard='×'))
            self.until(lambda:len(self.selected())==n,'选错的参照无法清除',6)
        raise Stop('未点中'+('左' if side=='left' else '右')+'齿轮的孔 '+str(tries))
    def round_edge(self):
        row=one([v for v in self.rows('panels','齿轮') if v[5]=='齿轮' and 'forbidden-list-item' in v[3]])
        return 'forbidden-item' not in row[3].split()
    def edit(self,name,value):
        """Give an existing distance or angle another value."""
        self.tab('装配')
        row=next((r for rows in self.windows() for r in rows if re.match(re.escape(name)+r'(\D|$)',label(r))),None)
        require(row,'装配树中没有 '+name)
        self.send(action('context',row[0],120,guard=name))
        e=self.appear('actions','编辑',lambda v:'编辑' in (v[4],v[5]),'配合菜单没有编辑')
        self.send(c(e[0],150,guard='编辑'))
        self.wait(lambda s:'反转尺寸' in dialog(s,'CmdMate') and len(fields(s,'variableInputNumber'))==1,'编辑配合未打开',30)
        # The dialog opens before its values and its button are ready.
        self.wait(confirmable,'编辑配合未就绪',30)
        if self.shown_value()!=value:
            self.settled(value)
            self.confirm(name,True)
        self.close()
    def structure(self):
        state=self.status()
        require(set(state)==set(self.refs) and set(state.values())=={'完全定义'},'实例状态不符 '+str(state))
        have=self.mates()
        want={m['name']:m for m in self.job['mates']}
        require(set(have)==set(want) and all(self.joins(want[k],v) for k,v in have.items()),'配合列表不符 '+str(have))
        return dict(status=state,mates=sorted(have))
    def measure(self):
        """Each gear alone: the right parts, at their places in the assembly."""
        got=self.masses()
        for side,at in self.job['places'].items():
            real=got[side]['centroid_mm']
            require(all(abs(a-b)<=.01 for a,b in zip(real,at)),f'{self.inst[side]} 位置不符 {real}，应为 {at}')
        self.mark('properties',**got)
        return got
    def inspect_pair(self,gap):
        """'无干涉', or the smallest gap in mm."""
        cmd,name=('CmdAssemblyCheckGap','间隙检查') if gap else ('CmdCheckInterference','干涉检查')
        self.tab('评估')
        with self.paced():
            self.send(c(name,400))
            self.wait(lambda s:dialog(s,cmd),'未打开 '+name)
            for n in self.refs:
                if not self.listed(n,cmd):self.send(c(self.header(n)[0],335,guard=n))
            if gap:self.send(number(one(fields(self.s,'variableInputNumber')),self.job['clearance']['threshold_mm'],445))
            self.wait(lambda s:all(self.listed(n,cmd) for n in self.refs),'未选中两个齿轮',8)
            self.button('计算',700)
            result=lambda s:(re.search(r'计算结果\n(无干涉|干涉检查\d+|无间隙[^\n]*|间隙\d+-[\d.]+mm)',dialog(s,cmd)) or [None]*2)[1]
            self.wait(result,name+' 没有结果',60)
            text=result(self.s)
            self.button('关闭',300)
            self.wait(lambda s:not dialog(s,cmd),'关闭 '+name,10)
        return text
    def mesh(self,when):
        text=self.inspect_pair(False)
        require(text=='无干涉',when+'两齿轮干涉')
        self.mark('interference',when=when,result=text)
    def gap(self):
        text=self.inspect_pair(True)
        m=re.fullmatch(r'间隙\d+-([\d.]+)mm',text)
        low,high=self.job['clearance']['range_mm']
        require(m and low<=float(m[1])<=high,f'齿面间隙不符 {text}，应在 {low} 至 {high} mm')
        self.mark('clearance',result=text)
    def execute(self):
        self.insert()
        self.fix()
        for mate in self.job['mates']:self.add(mate)
        self.close()
        # A run stopped inside the turning test leaves the angle turned. Set it in any case.
        drive=next(m for m in self.job['mates'] if m['kind']=='角度')
        self.edit(drive['name'],drive['value'])
        self.measure()
        self.mesh('初始位置')
        self.edit(drive['name'],round(drive['value']+self.job['turn_test_deg'],2))
        self.mesh(f'转动 {self.job["turn_test_deg"]:g}° 后')
        self.edit(drive['name'],drive['value'])
        self.tab('装配')
        self.mark('positioned',**self.structure())
        self.mark('save_requested',ack=self.r.persist(strict=False,seconds=60))
        self.reload()
        self.settle()
        self.mark('persistence',**self.structure())
        self.measure()
        self.mesh('重开后')
        self.gap()
        self.tab('装配')
        self.mark('verified',**self.structure())
        self.state.set(verified=True)
