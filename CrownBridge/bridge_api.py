"""Direct Bridge API. Coordinates specify the bottom centre, in millimetres."""
import json
from pathlib import Path
from replay import plan, replay, ready

class Bridge:
    def __init__(self):
        self.steps=[]

    def _add(self,name,tool,mode,x,y,z,h,**dims):
        self.steps.append(dict(source=name,tool=tool,mode=mode or ('add' if self.steps else 'base'),
                               values={'X坐标':x,'Y坐标':y,'Z坐标':z,'高度':h,**dims}))
        return self

    def box(self,name,length,width,height,*,x=0,y=0,z=0,mode=None):
        return self._add(name,'长方体',mode,x,y,z,height,长度=length,宽度=width)

    def cylinder(self,name,radius,height,*,x=0,y=0,z=0,mode=None):
        return self._add(name,'圆柱体',mode,x,y,z,height,半径=radius)

    def hole(self,name,diameter,depth,*,x=0,y=0,z=0):
        return self.cylinder(name,diameter/2,depth,x=x,y=y,z=z,mode='cut')

    def commands(self):
        doc={'schema':'bell-replay/1','steps':self.steps}
        plan(doc)
        return doc

    def save(self,path):
        with Path(path).open('x',encoding='utf8') as out:
            json.dump(self.commands(),out,ensure_ascii=False,indent=2)

    def preview(self):
        return list(replay(self.commands()['steps']))

    def apply(self):
        return list(replay(self.commands()['steps'],True))

    @staticmethod
    def status():
        return ready()

