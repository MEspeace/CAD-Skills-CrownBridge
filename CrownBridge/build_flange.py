"""Build the native CAD-Skills five/ flange with opt-in Bell recording."""
import argparse, shutil, subprocess, os, sys, json
from pathlib import Path

here=Path(__file__).resolve().parent

def integrate(five):
    src=five/'src'
    def replace(fn,key,code):
        path=src/fn
        text=path.read_text(encoding='utf-8-sig')
        if text.count(key)!=1: raise ValueError('Incompatible CAD-Skills source '+fn)
        path.write_text(text.replace(key,code),encoding='utf-8')
    shutil.copyfile(here/'BellRecorder.cs',src/'BellRecorder.cs')
    replace('Ops.cs','return End(name,depth,h,depth==null,depth==null&&cond==0?1:cond);','''var feature=End(name,depth,h,depth==null,depth==null&&cond==0?1:cond);
    if(bell!=null)bell.Round(name,diam,d,depth,h,cond,offset,offname,multi);
    return feature;''')
    replace('Ops.cs','pat.Name=name;m.ClearSelection2(true);','''pat.Name=name;m.ClearSelection2(true);
    if(bell!=null)bell.Pattern(seed.Name,bore,count,name);''')
    replace('Pilot.cs','static void Run(){','''static BellRecorder bell;
 static void Run(){''')
    replace('Pilot.cs','if(!audit){\n       Directory.CreateDirectory(dir);','''if(!audit && kind=="Flange" && System.Environment.GetEnvironmentVariable("CAD_SKILLS_BELL_FLANGE")=="1"){
       Directory.CreateDirectory(dir);
       bell=new BellRecorder();bell.Start();
       try {
          m=New("gb_part.prtdot");
          try{Build();Settings(m);Check(m.ForceRebuild3(false),"rebuild");Save(m,part);}
          finally{Close(m);}
          m=Open(part,1);
          try{Verify(m,false); Save(m,Path.ChangeExtension(part,".step"));}
          finally{Close(m);}
          Check(app.GetDocumentCount()==0,"close part");
          bell.Save(Path.ChangeExtension(part,".calls.json"));
          Log("PASS "+id+" native reopen and recording");
       } finally { bell=null; }
       return;
    }
    if(!audit){
       Directory.CreateDirectory(dir);''')

def build(repo,stage,dest):
    src=repo/'sw/solidworks-automation/scripts/five'
    if stage.exists() or dest.exists():raise FileExistsError('Use new staging and destination directories')
    shutil.copytree(src,stage,ignore=shutil.ignore_patterns('run','.git'))
    if not (stage/'src/BellRecorder.cs').exists():integrate(stage)
    run=stage/'run'
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',str(stage/'build.ps1')],check=True,cwd=stage)
    env=dict(os.environ,CAD_SKILLS_BELL_FLANGE='1')
    p=subprocess.run([str(run/'Native.exe'),'Bell','CN-M','Flange'],env=env,cwd=run,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    (stage/'native.log').write_bytes(p.stdout)
    print(p.stdout.decode('utf8','replace'))
    p.check_returncode()
    f=run/'Bell/CN-M'
    calls=f/'Flange-CN-M.calls.json'
    from cad_skills import CADSkills
    from replay import load
    target=CADSkills().receive(load(calls))
    shutil.copytree(f,dest)
    target.save(dest/'replay.json')
    shutil.copyfile(stage/'native.log',dest/'native.log')
    return dest/'replay.json'

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('repo',type=Path)
    a.add_argument('stage',type=Path)
    a.add_argument('dest',type=Path)
    a.add_argument('--sync',action='store_true',help='Send the verified build to the connected test document')
    o=a.parse_args()
    repo=o.repo
    if str(repo)=='installed':
        home=Path.home()/'.cad-skills'
        version=json.loads((home/'active.json').read_text(encoding='utf-8-sig'))['hosts']['codex']
        repo=home/'versions'/version/'suite'
    path=build(repo.resolve(),o.stage.resolve(),o.dest.resolve())
    if o.sync:
        from sync_flange import send
        from replay import load,plan
        from bell_result import read_model,save_test
        send(plan(load(path)))
        data=read_model()
        data['save']=save_test()
        with (path.parent/'bell.json').open('x',encoding='utf8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2)

