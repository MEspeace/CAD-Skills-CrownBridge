// Bell page script: reports which page this is and runs the fixed operations in bell-shell.js.
// It never returns page addresses and never accepts script text.
(async()=>{
  if(window!==top)return
  const id=crypto.randomUUID()
  const sleep=ms=>new Promise(r=>setTimeout(r,ms))
  chrome.runtime.onMessage.addListener((m,s,reply)=>{if(m?.ping===id)reply(id)})
  while(chrome.runtime?.id){
    if(!cbPage(location.href)){await sleep(1000);continue}
    try{
      const req=await chrome.runtime.sendMessage({route:'shell',state:{
        visibility:document.visibilityState,focus:document.hasFocus(),instance:id,
        loading:/正在加载预览链接|正在连接 ?CAD ?服务/.test(document.body.innerText),
        framePresent:[...document.querySelectorAll('iframe')].some(el=>{
          try{return new URL(el.src).origin==='https://cad-aps2.crowncad.com'}catch{return false}
        })
      }})
      if(!req){await sleep(40);continue}
      if(req.action==='refresh'){
        if(req.instance===id&&Date.now()<req.expires&&document.hidden&&!document.hasFocus()&&cbPage(location.href)){location.reload();return}
        continue
      }
      let result
      try{
        const page=cbPage(location.href)
        if(!cbFits(req.page,{surface:'shell',page}))throw Error('页面已变化，未执行')
        if(req.expires&&Date.now()>req.expires)throw Error('任务已过期，请先检查状态')
        result={ok:true,...await cbShell(req,page)}
      }catch(e){result={ok:false,error:e.message}}
      const go=result.go
      delete result.go
      Object.assign(result,{version:'0.6.1',instance:id,visibility:document.visibilityState})
      await chrome.runtime.sendMessage({route:'done/'+req.id,result})
      if(go==='reload')location.reload()
      else if(go)location.assign(cbUrl(go))
      if(go)await sleep(1500)
    }catch{await sleep(1000)}
  }
})()
