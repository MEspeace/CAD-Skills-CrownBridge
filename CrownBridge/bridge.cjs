const http=require('node:http'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const config=path.join(__dirname,'extension','key.js')
const [op,...args]=process.argv.slice(2)
if(op==='init'){
 if(!fs.existsSync(config))fs.writeFileSync(config,'const KEY="'+crypto.randomBytes(32).toString('hex')+'"')
 console.log('扩展目录',path.dirname(config));process.exit(0)
}
if(!fs.existsSync(config))throw Error('请先运行 node bridge.cjs init')
const key=fs.readFileSync(config,'utf8').split('"')[1]
const [r,h,mode]=args
if(op!=="step"&& !(['status','inspect'].includes(op)&&!args.length || ['create','edit'].includes(op)&&args.length===3&&[r,h].every(v=>Number(v)>0&&Number(v)<=1000)&&['preview','apply'].includes(mode)))throw Error('使用 status | inspect | create/edit 半径 高度 preview/apply')
const job={...(op==='step'?JSON.parse(args[0]):{r:Number(r),h:Number(h),mode}),id:crypto.randomUUID(),op}
let claimed=false
const srv=http.createServer((req,res)=>{
 function send(data){res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store','Connection':'close'});res.end(JSON.stringify(data))}
 if(req.method!=='POST'||req.headers.host!=='127.0.0.1:18763'||req.headers.authorization!=='Bearer '+key){res.writeHead(403);return res.end()}
 if(req.url==='/next'){
  if(claimed)return send(null)
  claimed=true;return send(job)
 }
 if(req.url!=='/done/'+job.id||!claimed){res.writeHead(404);return res.end()}
 let body=''
 req.on('data',s=>{body+=s;if(body.length>32768)req.destroy()})
 req.on('end',()=>{try{
 const result=JSON.parse(body);send(true);console.log(JSON.stringify(result,null,2));finish(result.ok?0:1)
 }catch{res.writeHead(400);res.end()}})
})
function finish(code){clearTimeout(timer);srv.close();process.exitCode=code}
const timer=setTimeout(()=>{console.error(claimed?'结果未知，先查 status，勿重复提交':'未连接。检查扩展及 test 页面是否已重新加载');finish(2)},op==='step'?75000:30000)
srv.listen(18763,'127.0.0.1',()=>console.error('等待 test 文档接收',op))
