// A background frame clock for CAD documents embedded by Bell. Ordinary frames
// keep their native IDs. No focus, visibility override, or input simulation.
(() => {
  'use strict'
  if(location.origin!=='https://cad-aps2.crowncad.com' ||
     !/^\/cad\/workspace\/p\/[0-9a-f]{24}\/d\/[0-9a-f]{24}$/.test(location.pathname) ||
     location.ancestorOrigins[0]!=='https://v2.bell-lab.com')return
  const request=window.requestAnimationFrame.bind(window)
  const cancel=window.cancelAnimationFrame.bind(window)
  const pending=new Map()
  window.requestAnimationFrame=function(callback){
    if(typeof callback!=='function')return request(callback)
    const id=request(t=>{
      if(!pending.delete(id))return
      callback.call(window,t)
    })
    pending.set(id,callback)
    return id
  }
  window.cancelAnimationFrame=function(id){
    pending.delete(Number(id))
    return cancel(id)
  }
  let last=-Infinity
  document.addEventListener('crownbridge-v052-frame',()=>{
    if(!document.hidden||!pending.size)return
    const t=performance.now()
    if(t-last<40)return
    last=t
    for(const [id,fn] of Array.from(pending)){
      if(!pending.delete(id))continue
      cancel(id)
      try{fn.call(window,t)}catch(e){console.error(e)}
    }
  })
})()
