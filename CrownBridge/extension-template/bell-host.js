// Independent liveness check, scoped to the existing Bell test tab.
// Do not enumerate page content, pull modelling jobs or return iframe URLs.
(async()=>{
  const target='https://v2.bell-lab.com/solidworks/model?id=__MODEL__'
  if(window!==top || location.href.split('#')[0]!==target)return
  const id=crypto.randomUUID()
  while(chrome.runtime?.id && location.href.split('#')[0]===target){
    try{
      const req=await chrome.runtime.sendMessage({route:'shell',state:{
        visibility:document.visibilityState,focus:document.hasFocus(),instance:id,
        framePresent:[...document.querySelectorAll('iframe')].some(el=>{
          try{return new URL(el.src).origin==='https://cad-aps2.crowncad.com'}catch{return false}
        })
      }})
      if(req?.action==='refresh' && req.instance===id &&
          Date.now()<req.expires && document.hidden && !document.hasFocus() &&
          location.href.split('#')[0]===target){
        location.reload()
        return
      }
    }catch{return}
  }
})()
