// The long poll and delays run in the extension worker, independent of page timers.
importScripts('key.js','pages.js')
const delay=ms=>new Promise(r=>setTimeout(r,ms))
async function local(route,result){
 const res=await fetch('http://127.0.0.1:18763/'+route,{method:'POST',headers:{Authorization:'Bearer '+KEY},redirect:'error',cache:'no-store',body:JSON.stringify(result),signal:AbortSignal.timeout(9000)})
 if(!res.ok)throw Error('transport '+res.status)
 return res.json()
}
// Always ask for the tab's present address: a long poll can outlive a navigation.
const pageNow=async s=>{try{return cbPage((await chrome.tabs.get(s.tab.id)).url)}catch{return null}}
// A reloaded or closed document no longer answers, so its old poll cannot swallow a job.
const alive=(s,instance)=>Promise.race([
 chrome.tabs.sendMessage(s.tab.id,{ping:instance},s.documentId?{documentId:s.documentId}:{frameId:s.frameId}),
 delay(1500)
]).then(v=>v===instance,()=>false)
async function getNext(s,surface,m,ms){
 const deadline=Date.now()+ms
 let first=true
 do{
  const page=await pageNow(s)
  if(!page||!first&&!await alive(s,m.instance))return null
  first=false
  const have={page,surface,instance:m.instance}
  if(surface==='cad'){have.document=m.document;have.project=m.project}
  let job
  try{job=await local('next',have)}catch{await delay(650);continue}
  if(!job){await delay(70);continue}
  if(cbFits(job.page,{...have,page:await pageNow(s)})&&await alive(s,m.instance))return job
  // Never delivered, so the server may offer it again.
  await local('return/'+job.id,{}).catch(()=>null)
  return null
 }while(Date.now()<deadline)
 return null
}
const uuid=/^[a-f0-9-]{36}$/
// Control poll of the worker itself. It reports the loaded version and can receive one job:
// reload this extension. Page messages have no route to it and cannot supply or see the job.
const me=crypto.randomUUID()
let checked=0
async function control(){
 if(Date.now()-checked<2000)return
 checked=Date.now()
 let job
 try{job=await local('worker',{version:chrome.runtime.getManifest().version,worker:me})}catch{return}
 if(job?.action!=='reloadExtension'||!uuid.test(job.id)||!(Date.now()<job.expires))return
 // Without this receipt the script cannot tell what happened, so do not reload.
 try{await local('done/'+job.id,{ok:true,version:chrome.runtime.getManifest().version,reloading:true})}catch{return}
 await delay(200)
 chrome.runtime.reload()
}
// After an install or a reload no page is connected yet, so announce the new version for a while.
chrome.runtime.onInstalled.addListener(async()=>{for(let i=0;i<12;i++){await control();await delay(2100)}})
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(!s.tab||s.id!==chrome.runtime.id)return
 const shell=s.frameId===0&&!!s.url?.startsWith('https://v2.bell-lab.com/')
 const cad=s.frameId>0&&!!cbDocument(s.url)
 if(!shell&&!cad)return
 if(m.route==='wait'&&Number.isInteger(m.ms)&&m.ms>=0&&m.ms<=3500){
   delay(m.ms).then(()=>reply(true))
 }else if(m.route==='shell'&&shell&&uuid.test(m.state?.instance)){
   pageNow(s).then(async page=>{
     if(!page)return null
     control()
     const v=await local('shell',{...m.state,page}).catch(()=>null)
     // The Bell page itself only ever receives a refresh or a fixed page operation.
     return v?.action==='refresh'?v:getNext(s,'shell',{instance:m.state.instance},2500)
   }).then(reply,()=>reply(null))
 }else if(m.route==='next'&&cad&&uuid.test(m.instance)&&cbHex.test(m.document)&&cbHex.test(m.project)){
   getNext(s,'cad',m,18500).then(reply,()=>reply(null))
 }else if(/^done\/[a-f0-9-]{36}$/.test(m.route)){
   local(m.route,m.result).then(reply).catch(()=>reply(null))
 }else return
 return true
})
