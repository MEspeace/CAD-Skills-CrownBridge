"""Timed two-body interference checks for the newly generated Bell flange."""
from bell_fit import insert_on_branch,fit_test,tools,one
from bench_native import *

def experiment(r):
    a=r.con
    s=r.call()
    require(native_tree(s,9) and s['bodies']==1 and not s['buttons'],'Not a saved flange')
    nodes=s['tree'][4:]
    require(any(t['stage']=='saved' or t['stage']=='flange.checkpoint' and t.get('tree')==nodes for t in r.stages),'Verify and save the single body first')
    require(r.plan[4]['diameter_mm']==42 and r.plan[3]['depth_mm']==34,'Shaft is specific to a 42 mm bore, 34 mm long')
    started=now()
    r.emit('fit.start',branch=a.branch)
    s=insert_on_branch(a,s,nodes)
    cyl=s['tree'][-1]
    require(re.fullmatch(r'圆柱体\d+',cyl),'Wrong feature')
    r.emit('fit.cylinder',seconds=round(now()-started,3),tree=s['tree'][4:],diameter_mm=41.90,length_mm=60,origin_mm=[0,0,-13])
    rows=[]
    for i,x in enumerate([0,.04,.06,0]):
        t=now()
        data=fit_test(a,x,nodes=nodes,cylinder=cyl,nominal=i==0)
        data['seconds']=round(now()-t,3)
        rows.append(data)
        r.emit('fit.check',since_fit=round(now()-started,3),**data)
    require([v['response'].split('计算结果\n')[-1].splitlines()[0] for v in rows]==['无干涉','无干涉','干涉检查1','无干涉'],'Unexpected interference outcome')
    s=r.call()
    require(s['tree']==PRE+nodes+[cyl] and s['bodies']==2 and not s['buttons'],'Count or scope changed')
    if hasattr(r,'persist'):
        r.persist()
        ack=True
    else:
        btn=one(tools(a,'labels','fa-save'))
        previous={b[0] for b in tools(a,'labels','保存成功') if '保存成功' in str(b)}
        r.call(c(btn[0],360,guard='fa-save'))
        ack=False
        until=now()+6
        while now()<until:
            if '保存成功' in r.s['tail'] or any('保存成功' in d[-1] for d in r.s['dialogs']):
                if not previous or any(b[0] not in previous and '保存成功' in str(b) for b in tools(a,'labels','保存成功')):
                    ack=True
                    break
            time.sleep(.22)
            r.call()
    r.emit('fit.saved' if ack else 'fit.save_requested',seconds=round(now()-started,3),bodies=s['bodies'],tree=s['tree'][4:],final_offset_mm=0)
    result=dict(driver='CrownBridge',branch=a.branch,mode='two_body',assembly_mates=0,version=s['version'],plan=r.plan,stages=r.stages)
    (r.path/'fit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')

