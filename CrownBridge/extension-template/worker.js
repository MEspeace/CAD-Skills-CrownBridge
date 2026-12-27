// The long poll and delays run in the extension worker, independent of page timers.
importScripts('key.js')
const model='https://v2.bell-lab.com/solidworks/model?id=__MODEL__'
const documents=new Set(["https://cad-aps2.crowncad.com/cad/workspace/p/__PROJECT__/d/__PART__", "https://cad-aps2.crowncad.com/cad/workspace/p/__PROJECT__/d/__ASSEMBLY__", "https://cad-aps2.crowncad.com/cad/workspace/p/__PROJECT__/d/__DRAWING__"])
const delay=ms=>new Promise(r=>setTimeout(r,ms))
async function local(route,result){
 const res=await fetch('http://127.0.0.1:18763/'+route,{method:'POST',headers:{Authorization:'Bearer '+KEY},redirect:'error',cache:'no-store',body:JSON.stringify(result),signal:AbortSignal.timeout(9000)})
 if(!res.ok)throw Error('transport '+res.status)
 return res.json()
}
async function getNext(){
 const deadline=Date.now()+18500
 do{
  try{const job=await local('next');if(job)return job;await delay(70)}
  catch{await delay(650)}
 }while(Date.now()<deadline)
 return null
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(!s.tab || s.tab.url?.split('#')[0]!==model)return
 if(m.route==='shell' && s.frameId===0 && s.url?.split('#')[0]===model){
   // Never expose commands for the CAD worker on the Bell shell route.
   local('shell',m.state).catch(()=>null).then(async v=>{
      await delay(v?.action==='refresh'?40:1850);reply(v?.action==='refresh'?v:null)
   })
   return true
 }
 if(!documents.has(s.url?.split(/[?#]/)[0]))return
 if(m.route==='wait'&&Number.isInteger(m.ms)&&m.ms>=0&&m.ms<=3500){
   delay(m.ms).then(()=>reply(true))
 }else if(m.route==='next'){
   getNext().then(reply).catch(()=>reply(null))
 }else if(/^done\/[a-f0-9-]{36}$/.test(m.route)){
   local(m.route,m.result).then(reply).catch(()=>reply(null))
 }else return
 return true
})
