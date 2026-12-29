"""Read back the active Bell part via the CAD mass-properties panel."""
from replay import require, ready, select, settle, step
import re, json, sys
from pathlib import Path

def feature_tab():
    s=ready()
    if '布尔运算' not in s['tools']:
        tag=step('describe',name='特征',match=0)['chain'][0][0]
        require(tag[1]=='tab-item','需要特征选项卡')
        s=step('field',name='特征',match=0)
        require('布尔运算' in s['tools'],'未能切回特征')
    return s

def native_features(s):
    if s['version']!='0.5.0' or s['features']: return s['features']
    t=step('native',do='state')['tree']
    require(t[:4]==['前视基准面','右视基准面','上视基准面','原点'],'基准特征不匹配')
    return t[4:]

def read_model():
    initial=ready()
    require(initial['version'] in ('0.4.0','0.4.1','0.5.0','0.5.1','0.5.2','0.5.3','0.6.0','0.6.1','0.7.9') and initial['bodies']==1,'缺少单实体或扩展版本不匹配')
    features=native_features(initial)
    if '质量属性' not in initial['tools']:
        select('评估')
    s=settle(select('质量属性'),lambda q:q['dialog'])
    require(s['dialog'] and '质量属性' in s['dialogText'],'质量属性面板未打开')
    try:
        path=[-1]*4+[1,0,0,1,2]
        tag=step('describe',name='质量属性',match=1,path=path)['chain'][0][0]
        require(tag[2]=='massAttributeScope','未找到当前文档范围')
        step('field',name='质量属性',match=1,path=path,signature=tag[1])
        for i in range(6):
            panel=step('panel')['panel']
            if '体积 =' in panel:break
        require('体积 =' in panel and '绝对坐标系' in panel,'没有完整的文档读数')
        def val(k):
            return float(re.search(r'(?m)^'+k+r'\s*=\s*([0-9.+\-]+)',panel).group(1))
        data=dict(document='testV2.',bodies=initial['bodies'],features=features,
                  volume_mm3=val('体积'),area_mm2=val('表面积'),centroid_mm=[val(k+'轴') for k in 'XYZ'])
        return data
    finally:
        settle(step('cancel'),lambda q:not q['dialog'])
        final=feature_tab()
        require(features==native_features(final) and final['bodies']==1,'当前文档特征变动')

def save_test():
    feature_tab()
    path=[-1]*6+[1,2,0,0,0]
    icon=step('describe',name='评估',path=path)['chain'][0][0]
    require(icon[0]=='I' and icon[1].endswith('fa-save'),'没有识别到保存按钮')
    result=step('field',name='评估',path=path,signature=icon[1])
    for i in range(3):
        if '保存成功' in result.get('info',[]):return '保存成功'
        result=step()
    raise RuntimeError('未读到保存成功提示，请核实，勿重复提交')

if __name__=='__main__':
    s=json.dumps(read_model(),ensure_ascii=False,indent=2)
    print(s)
    if len(sys.argv)==2:
        with Path(sys.argv[1]).open('x',encoding='utf8') as f:f.write(s+'\n')

