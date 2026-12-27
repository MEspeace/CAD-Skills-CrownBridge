// Compile alongside your producer with System.Web.Extensions.dll.
// No SolidWorks dependency. Flush only after your local build succeeds.
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Web.Script.Serialization;

public sealed class BellRecorder {
    readonly List<object> calls = new List<object>();
    void Add(string op, params object[] args) { calls.Add(new { op, args }); }
    public void Start(){Add("Start");}
    public void Begin(int plane=0){Add("Begin",plane);}
    public void Circle(double x,double y,double dia){Add("Circle",x,y,dia);}
    public void Rect(double x,double y,string width,string height,double holes=0,string boreName="MountDia"){
        Add("Rect",x,y,width,height,holes,boreName);
    }
    public string End(string feature,string depthName,double h,bool cut=false,int cond=0){
        Add("End",feature,depthName,h,cut,cond);return feature;
    }
    public string Round(string name,string diam,double d,string depth=null,double h=10,int cond=0,double offset=0,string offname=null,string multi=null){
        Add("Round",name,diam,d,depth,h,cond,offset,offname,multi);return name;
    }
    public void Pattern(string seed,double bore,int count,string name){Add("Pattern",seed,bore,count,name);}
    public void Save(string path){
        var data=new JavaScriptSerializer().Serialize(new {schema="cad-skills-ops/1",units="mm",calls});
        using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write))
        using(var w=new StreamWriter(f,new UTF8Encoding(false)))w.Write(data);
    }
}
