"""Adapter for the call conventions of CAD-Skills five/src/Ops.cs."""
import math
from crown import require,number
from bridge_api import Bridge
from replay import model_steps,plan

class CADSkills:
    def __init__(self):
        self.target=Bridge()
        self.pending=None
        self.height=0
        self.seeds={}

    def Start(self):
        require(not self.target.steps and self.pending is None,'一个接收器仅接收一件零件')

    def Begin(self,plane=0):
        require(plane==0 and self.pending is None,'只支持默认前视平面，不允许嵌套草图')
        self.pending=[]

    def Rect(self,x,y,width,height,holes=0,boreName='MountDia'):
        require(self.pending==[],'Rect 需要 Begin 且草图须为空')
        number(x,True);number(y,True)
        if holes:
            for i,j in [(1,1),(1,-1),(-1,1),(-1,-1)]:
                self.Circle(i*x/2,j*y/2,holes)
        else:
            self.pending.append(('box',x,y))

    def Circle(self,x,y,dia):
        require(self.pending is not None,'Circle 需要 Begin')
        self.pending.append(('circle',x,y,number(dia,True)))

    def End(self,feature,depthName,h,cut=False,cond=0):
        require(self.pending and feature not in self.seeds,'空草图或重名特征')
        require(cond==0 or (cut and cond in (1,9)),'未支持该终止条件')
        require(not cut or self.height>0,'切除缺少基体')
        depth=self.height if cut and cond in (1,9) else number(h,True)
        for shape in self.pending:
            mode='cut' if cut else None
            if shape[0]=='box':
                self.target.box(feature,*shape[1:],depth,mode=mode)
            else:
                _,x,y,d=shape
                self.target.cylinder(feature,d/2,depth,x=x,y=y,mode=mode)
        if not cut:self.height=max(self.height,depth)
        self.seeds[feature]=(self.pending,depth,cut)
        self.pending=None
        return feature

    def Round(self,name,diam,d,depth=None,h=10,cond=0,offset=0,offname=None,multi=None):
        self.Begin()
        self.Circle(0,offset,d)
        return self.End(name,depth,h,depth is None,1 if depth is None and cond==0 else cond)

    def Pattern(self,seed,bore,count,name):
        shapes,depth,cut=self.seeds[seed]
        require(len(shapes)==1 and shapes[0][0]=='circle' and cut,'仅支持单圆孔环阵列')
        require(type(count)==int and 2<=count<=512,'阵列数量无效')
        _,x,y,d=shapes[0]
        for n in range(1,count):
            a=2*math.pi*n/count
            self.target.hole(name,d,depth,x=round(x*math.cos(a)-y*math.sin(a),10),y=round(x*math.sin(a)+y*math.cos(a),10))

    def receive(self,doc):
        require(doc.get('schema')=='cad-skills-ops/1' and doc.get('units')=='mm','命令协议不匹配')
        allowed={'Start','Begin','Rect','Circle','End','Round','Pattern'}
        for call in doc['calls']:
            op=call['op']
            require(op in allowed,'未支持 '+op)
            getattr(self,op)(*call.get('args',[]),**call.get('kwargs',{}))
        require(self.pending is None,'缺少 End')
        self.target.commands()
        return self.target

    @staticmethod
    def native_assembly(record,folder,branches,pace=.32,catalog_first=False):
        """Replay a local five/Flange record through Bridge on new Bell test branches."""
        from assembly_series import run_batch
        return run_batch(record,folder,branches,pace,catalog_first)

    @staticmethod
    def from_model(model,count=None):
        b=Bridge()
        b.steps=plan(model,count)
        return b

if __name__=='__main__':
    import argparse,json
    from replay import load
    a=argparse.ArgumentParser()
    a.add_argument('mode',choices=['plan','preview','apply'])
    a.add_argument('path')
    o=a.parse_args()
    b=CADSkills().receive(load(o.path))
    result=b.commands() if o.mode=='plan' else getattr(b,o.mode)()
    print(json.dumps(result,ensure_ascii=False,indent=2))

