"""Summarize progress.jsonl offline: outcome, slowest steps and what to check in Bell.
Read-only. Never connects to the Bridge."""
import argparse,json
from pathlib import Path

# Milestone, then what may already exist in the cloud when the next one is missing.
STEPS=[
 ('bound','测试分支可能已创建'),
 ('complete','分支内可能有未完成的法兰特征'),
 ('saved','法兰已建成，保存未确认'),
 ('cylinder','法兰已保存，圆柱可能已创建'),
 ('pair_saved','圆柱已建成，双实体保存未确认'),
 ('names','双实体源零件已保存，“保存实体”尚未提交'),
 ('parts','“保存实体”可能已提交，零件和装配文档可能已生成'),
 ('catalog_ready','零件和装配文档已生成'),
 ('drawing','零件和装配文档已生成，工程图可能已创建'),
 ('views','工程图已创建，三视图可能未完成'),
 ('opened','三视图已引用装配，尚未确认打开'),
 ('fixed','装配已打开，法兰可能已固定'),
 ('mate:距离','法兰已固定，距离配合可能已提交'),
 ('mate:同轴心','距离配合已建立，同轴心可能已提交'),
 ('positioned','两条配合已建立，距离方向可能未反转'),
 ('save_requested','配合已完成，装配保存可能未提交'),
 ('persistence','装配保存已请求，重开尚未确认'),
 ('verified','装配已保存并重开，后续检查未完成'),
]

# One file per part and one assembly file (split_run.py).
SPLIT=[
 ('part.saved:flange','法兰文件可能已创建，特征可能未完成'),
 ('part.saved:cylinder','法兰文件已保存，圆柱文件可能已创建'),
 ('inserted','两个零件文件已保存，装配文件可能已创建，零件可能已调入'),
 ('fixed','零件已调入，法兰固定状态未确认'),
 ('mate:重合','法兰已固定，轴线重合可能已提交'),
 ('mate:距离','轴线重合已建立，距离配合可能已提交'),
 ('positioned','配合已建立，方向或质量属性未确认'),
 ('save_requested','装配位置正确，保存可能未提交'),
 ('persistence','装配已保存，重开尚未确认'),
 ('verified','装配已保存并重开，后续检查未完成'),
]

def read(path):
    rows=[]
    lines=Path(path).read_text(encoding='utf-8-sig').splitlines()
    for i,line in enumerate(lines):
        if not line.strip():continue
        try:rows.append(json.loads(line))
        except ValueError:
            # A killed process can leave only the last line cut short.
            if i!=len(lines)-1:raise ValueError(f'{path} 第 {i+1} 行损坏')
    return rows

def key(row):
    more={'mate':'kind','part.saved':'part'}.get(row['stage'])
    return row['stage']+':'+row[more] if more in row else row['stage']

def analyse(rows):
    done={key(r) for r in rows}
    split=any(r['stage']=='split.start' for r in rows)
    if split:
        # A resumed run continues in the same file. Only its last attempt can still be stopped.
        begin=max(i for i,r in enumerate(rows) if r['stage']=='split.start')
        done|={key(r) for r in rows}
        rows=rows[begin:]
    end=next((r for r in reversed(rows) if r['stage']=='stopped'),None)
    # With --catalog-first the drawing comes before the catalogue is confirmed.
    skip={'catalog_ready'} if 'catalog.deferred' in done else set()
    missing=next(((n,note) for n,note in (SPLIT if split else STEPS) if n not in done|skip),None)
    timed=[r for r in rows if r.get('elapsed') is not None]
    gaps=sorted(((round(b['elapsed']-a['elapsed'],3),key(a),key(b)) for a,b in zip(timed,timed[1:])),reverse=True)
    if 'verified' in done and not end:outcome='verified'
    else:outcome='stopped' if end else 'unfinished'
    return dict(outcome=outcome,elapsed=timed[-1]['elapsed'] if timed else None,
        error=end and (end.get('error') or end.get('reason')),
        next_step=missing and missing[0],check=missing and missing[1],
        last=next((key(r) for r in reversed(rows) if r['stage']!='stopped'),None),slowest=gaps[:3])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,nargs='+',help='结果目录，可传多个')
    logs=sorted({f for d in p.parse_args().folder for f in d.rglob('progress.jsonl')})
    if not logs:raise SystemExit('没有找到 progress.jsonl')
    results=[]
    for log in logs:
        r=analyse(read(log))
        results.append(r)
        print(f"\n{log.parent}  {r['outcome']}  {r['elapsed']} 秒")
        for seconds,a,b in r['slowest']:print(f'  {seconds:>8.2f} 秒  {a} -> {b}')
        if r['outcome']!='verified':
            print('  最后记录：',r['last'],' 未确认：',r['next_step'])
            if r['error']:print('  原因：',r['error'])
            if r['check']:print('  先在贝尔核对：',r['check'])
    good=[r['elapsed'] for r in results if r['outcome']=='verified']
    print(f'\n通过 {len(good)}/{len(results)}'+(f'，最快 {min(good)} 秒' if good else ''))

if __name__=='__main__':main()
