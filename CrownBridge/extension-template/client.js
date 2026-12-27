// CrownCAD frames embedded by Bell poll this loopback bridge. Jobs name the page and document they are for.
const cbWait=ms=>chrome.runtime.sendMessage({route:'wait',ms:Math.round(ms)})
let cbScope=null
function cbValidate(){
 if(!cbScope)return
 if(cbScope.hidden&&(document.visibilityState!=='hidden'||document.hasFocus()))throw Error('Bridge: foreground change')
 if(cbScope.view){
   const el=document.getElementById(cbScope.view)
   if(!el||!el.classList.contains('canvas')||!el.getClientRects().length)throw Error('Bridge: view changed')
 }
 if(document.querySelector('.modal-content')?.innerText.includes('服务器连接丢失'))throw Error('CAD disconnected')
}
async function poll(){
 if(!cbDocument(location.href)||location.ancestorOrigins[0]!=='https://v2.bell-lab.com')return
 let frozen=false,lease=0,clock=false,ticks=0,ack=0,running=false
 const instance=crypto.randomUUID()
 chrome.runtime.onMessage.addListener((m,s,reply)=>{if(m?.ping===instance)reply(instance)})
 // Count actual additions, not old toast nodes that stay in the DOM when hidden.
 const saved=e=>e?.nodeType===1&&e.textContent.trim()==='保存成功'||e?.nodeType===3&&e.nodeValue.trim()==='保存成功'
 new MutationObserver(records=>{
   if(records.some(r=>r.type==='characterData'?saved(r.target):Array.from(r.addedNodes).some(saved)))ack++
 }).observe(document.body,{childList:true,characterData:true,subtree:true})
 document.addEventListener('freeze',()=>{frozen=true})
 document.addEventListener('resume',()=>{frozen=false})
 async function pulse(){
   if(clock)return
   clock=true
   try{
     while(!frozen && chrome.runtime?.id && (running || performance.now()<lease)){
       if(document.hidden){
         document.dispatchEvent(new CustomEvent('crownbridge-v052-frame'))
         ticks++
       }
       await cbWait(document.hidden?65:300)
     }
   }catch{}finally{clock=false}
 }
 while(chrome.runtime?.id){
  try{
   if(!document.querySelector('#app')||frozen){await cbWait(400);continue}
   const here=cbDocument(location.href)
   if(!here){await cbWait(400);continue}
   const job=await chrome.runtime.sendMessage({route:'next',instance,...here})
   if(!job)continue
   let result,refresh=false,nextDocument=null,returnToTest=false
   try{
    if(frozen || (job.expires && Date.now()>job.expires))throw Error('任务已过期，请先检查状态')
    if(job.page?.surface!=='cad'||job.page.document&&job.page.document!==cbDocument(location.href)?.document)throw Error('文档已变化，未执行')
    cbScope=job.scope||null
    if(job.action==='recover'){
      if(!document.hidden || job.instance!==instance ||
         !document.body.innerText.includes('抱歉，当前服务器连接丢失。'))throw Error('No confirmed disconnect on this hidden document')
      refresh=true
      result={ok:true,version:'0.6.1',reloading:true}
    }else if(job.action==='openKnown'){
      const ids={test:'__PART__',assembly58:'__ASSEMBLY__',drawing59:'__DRAWING__'}
      returnToTest=job.target==='test' && job.allowVisible===true && cbScope?.hidden===false
      if(!Object.hasOwn(ids,job.target)||!cbHex.test(ids[job.target])||job.instance!==instance||(!returnToTest && (!document.hidden||document.hasFocus()))||
         [...document.querySelectorAll('.command-panel,.modal-content,.el-message-box')].some(el=>el.getClientRects().length)||
         document.body.innerText.includes('正在草图'))throw Error('Check current document and pending commands')
      cbValidate()
      const url=new URL(location.href)
      url.pathname=url.pathname.replace(/[^/]+$/,ids[job.target])
      nextDocument=url
      result={ok:true,version:'0.6.1',opening:job.target}
    }else{
      cbValidate()
      running=true
      lease=performance.now()+15000
      pulse()
      result={ok:true,...await (job.op==="step"?cadStep(job):crownMacro(job)),visibility:document.visibilityState,hasFocus:document.hasFocus()}
    }
    Object.assign(result,{instance,saveEpoch:ack,frameTicks:ticks,doc:location.pathname.split('/').pop(),visibility:document.visibilityState,hasFocus:document.hasFocus()})
   }catch(e){result={ok:false,error:e.message}}
   finally{cbScope=null;running=false}
   await chrome.runtime.sendMessage({route:'done/'+job.id,result})
   if(refresh){location.reload();return}
   if(nextDocument && (returnToTest || (document.hidden && !document.hasFocus()))){location.replace(nextDocument.href);return}
  }catch{
   if(!chrome.runtime?.id)break
   await new Promise(r=>setTimeout(r,1000))
  }
 }
}
poll()
