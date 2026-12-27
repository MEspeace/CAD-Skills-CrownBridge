"""Scoped two-body test on the separately created 同轴试配-4190 branch.
Never modifies the flange-only branch or creates an assembly mate."""
from bench_native import *
from fastlink import Session
BRANCH='同轴试配-4190'
def recorded_nodes():
    # Local-only record of the original trial. Not in Git, so never read it on import.
    ref=load(BASE.parent/'Flange/benchmark/run1.json')
    return next(row['tree'] for row in ref['stages'] if row['stage']=='complete')
def tools(a,group,*words):
    return a.send(dict(do='list',group=group,words=words))['rows']
def page(a):return a.send(dict(do='page'))['page']
def one(seq):
    require(len(seq)==1,'需要唯一控件 '+str(len(seq)))
    return seq[0]
def fork(a):return one(tools(a,'labels','fa-code-fork'))[0]
def inspect(a,ref,path):return a.send(dict(do='inspect',ref=ref,route=path))
def check_branch(a):
    text=page(a)
    f=fork(a)
    if '版本和历史：' not in text:
        a.send(c(f,750,guard='fa-code-fork'))
    for _ in range(10):
        text=page(a)
        if BRANCH in text:break
    require(BRANCH+' \n' in text and '144 \n' not in text,'请先激活单独的试配分支')
    active=one(tools(a,'labels','version-node active-node'))
    require('15:10:38' in active[4],'不是本次创建的试验分支')
    require('testV2.\n实体:' in text,'错误零件')
    a.send(c(f,350,guard='fa-code-fork'))
    return a.send()
def insert(a):
    return insert_on_branch(a,check_branch(a),recorded_nodes())

def insert_on_branch(a,s,nodes):
    require(s['tree'][4:]==nodes and s['bodies']==1 and not s['buttons'],'只允许已验证的单体基准')
    if '圆柱体' not in page(a).split('testV2.')[0]:
        box=one([r for r in tools(a,'labels','长方体') if r[5]=='长方体'])
        arrow=one([x for x in inspect(a,box[0],[-1,-1])['children'] if 'menu-arrow' in x[3]])
        a.send(c(arrow[0],230,guard='menu-arrow'))
    s=a.send(c('圆柱体',580))
    if 'X坐标' not in dialog(s,'CmdCylinder'):s=a.send(c('点坐标',420))
    f=fields(s,'variableInputNumber')
    require(len(f)==5 and '半径' in dialog(s,'CmdCylinder'),'需要底面中心圆柱')
    dims=[0,0,-13,20.95,60]
    ops=[number(e,v,380) for e,v in zip(f,dims) if float(e[6])!=v]
    s=a.send(*ops)
    for _ in range(140):
        if confirmable(s):break
        time.sleep(.125)
        s=a.send()
    require([float(i[6]) for i in fields(s,'variableInputNumber')]==dims and confirmable(s),'Cylinder dimensions or preview not ready')
    print('readback',dims,flush=True)
    s=a.send(c('#buttonConfirm',1200))
    for k in range(120):
        if s['bodies']==2 and not s['buttons']:break
        time.sleep(.125)
        s=a.send()
    require(s['bodies']==2 and s['tree'][4:-1]==nodes and s['tree'][-1].startswith('圆柱体'),'检查生成结果，勿重放')
    print(s['tree'],s['visibility'],s['hasFocus'],flush=True)

    return s

def fit_test(a,x,editing=False,*,nodes,cylinder='圆柱体13',nominal=False):
    def read_until(s,cond,label):
        for _ in range(150):
            if cond(s):return s
            time.sleep(.125)
            s=a.send()
        raise RuntimeError(label+' '+fail_info(s))
    def exact(s):return s['tree'][4:]==nodes+[cylinder]
    def full(s):return exact(s) and not s['buttons'] and s['bodies']==2
    require(x in [0,.04,.06,.1],'Only test offsets')
    s=a.send()
    require(exact(s),'Wrong model')
    if nominal:
        require(full(s) and x==0,'Expected initial aligned cylinder')
    else:
        if not editing:
            require(full(s),'Expected two bodies')
            s=a.send(action('context',cylinder,500))
            edit=one([e for e in tools(a,'actions','编辑特征') if e[4]=='编辑特征'])
            s=a.send(c(edit[0],1150,guard='编辑特征'))
        s=read_until(s,lambda s:dialog(s,'CmdCylinder') and len(fields(s,'variableInputNumber'))==5,'Edit cylinder')
        f=fields(s,'variableInputNumber')
        old=[float(e[6]) for e in f]
        require(old[1:]==[0,-13,20.95,60] and old[0] in (0,.04,.06,.1),'Other cylinder, stop')
        s=a.send(number(f[0],x,580))
        require([float(e[6]) for e in fields(s,'variableInputNumber')]==[x,0,-13,20.95,60],'Coordinate readback')
        read_until(s,confirmable,'Commit offset')
        s=read_until(a.send(c('#buttonConfirm',1250)),full,'Rebuild')
        print('Rebuilt',x,s['visibility'],s['hasFocus'],flush=True)
    s=a.send(c('评估',500),c('干涉检查',660))
    read_until(s,lambda q:dialog(q,'CmdCheckInterference'),'Check interference')
    s=a.send(c(nodes[-1],390),c(cylinder,450))
    s=read_until(s,lambda t:all(n in dialog(t,'CmdCheckInterference') for n in [nodes[-1],cylinder]) and any(b[1]=='计算' and not b[2] for b in t['buttons']),'Invalid body selection')
    compute=one([b for b in s['buttons'] if b[1]=='计算' and not b[2]])
    s=a.send(c(compute[0],1150,guard='计算'))
    s=read_until(s,lambda q:'计算结果' in dialog(q,'CmdCheckInterference') and re.search(r'计算结果\s*(无干涉|干涉检查\d+)',dialog(q,'CmdCheckInterference')),'Result')
    result=dict(offset_x_mm=x,diameter_mm=41.9,length_mm=60,z0_mm=-13,bodies=s['bodies'],visibility=s['visibility'],focus=s['hasFocus'],response=dialog(s,'CmdCheckInterference'))
    print(json.dumps(result,ensure_ascii=False),flush=True)
    s=a.send(c('#buttonClose',460),c('特征',420,nth=0,guard='tab-item'))
    read_until(s,full,'Close')
    return result




if __name__=='__main__':
    if sys.argv[1:]==['--insert-once']:
        with Session() as a:insert(a)
    else:
        with Session() as a:
            s=a.send()
            print(s['tree'],s['bodies'],s['visibility'],s['hasFocus'])


