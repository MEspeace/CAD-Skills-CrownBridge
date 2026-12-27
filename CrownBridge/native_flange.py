"""Preserve the actual five/Flange sketch, extrusion, and circular pattern command order."""
import json, math
from pathlib import Path
from crown import number,require
from replay import load

source=Path(__file__).resolve().parent.parent/'Flange'/'Flange-CN-M.calls.json'

def native_plan(record):
    require(record['schema']=='cad-skills-ops/1' and record['units']=='mm','Expected CAD-Skills commands in mm')
    calls=record['calls']
    require([c['op'] for c in calls]==['Start','Round','Round','Round','Round','Pattern'],'Only the native flange sequence is supported')
    result=[]
    for i,call in enumerate(calls[1:5]):
        feature,label,d,depth,length,condition,offset,offset_name,_=call['args']
        require(feature==['Disc','Hub','Passage','Bolt'][i],'Unexpected feature')
        require((depth is None)==(i>=2) and condition in (0,1),'Unexpected end condition')
        result.append({'name':feature+'Sketch','command':'sketch','plane':'前视基准面',
                       'center_mm':[0,number(offset)],'diameter_mm':number(d,True),
                       'driver':label,'offset_driver':offset_name})
        if depth:
            result.append({'name':feature,'command':'extrude','depth_mm':number(length,True),
                           'driver':depth,'merge':i>0,'sketch':feature+'Sketch'})
        else:
            result.append({'name':feature,'command':'extrudeCut','end':'throughAll','sketch':feature+'Sketch'})
    seed,bore,count,name=calls[5]['args']
    require(seed==result[-1]['name'] and bore==result[4]['diameter_mm'] and type(count)==int and count>1,'Array seed or axis mismatch')
    result.append({'name':name,'command':'circularPattern','seed':seed,'axis':'Passage','instances':count,'degrees':360,'equal':True})
    return result

def verify_plan(rows):
    require(len(rows)==9,'Expect four sketches and five features')
    plate,hub,hole,bolt=[r['diameter_mm'] for r in rows if r['command']=='sketch']
    h=rows[1]['depth_mm']
    reach=rows[3]['depth_mm']
    pcd=2*rows[6]['center_mm'][1]
    qty=rows[8]['instances']
    return dict(disc=plate,thickness=h,hub=hub,reach=reach,bore=hole,pcd=pcd,bolt=bolt,qty=qty)

if __name__=='__main__':
    rows=native_plan(load(source))
    print(json.dumps(rows,ensure_ascii=False,indent=2))

