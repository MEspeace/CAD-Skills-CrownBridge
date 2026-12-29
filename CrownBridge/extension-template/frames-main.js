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
  let tell=()=>{}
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
  // A hidden page gets no resize notices either, and Bell's lists draw their rows only after one.
  // Tell each observer the sizes it has not been told, in the form the browser uses.
  const watchers=new Set()
  const Native=window.ResizeObserver
  const px=v=>parseFloat(v)||0
  function boxes(el){
    const c=getComputedStyle(el),shown=el.isConnected&&c.display!=='none'&&el.getClientRects().length>0
    if(!shown)return {w:0,h:0,W:0,H:0,x:0,y:0}
    const left=px(c.paddingLeft),top=px(c.paddingTop)
    return {W:el.offsetWidth,H:el.offsetHeight,x:left,y:top,
      w:Math.max(0,el.clientWidth-left-px(c.paddingRight)),h:Math.max(0,el.clientHeight-top-px(c.paddingBottom))}
  }
  if(typeof Native==='function'){
    window.ResizeObserver=class ResizeObserver extends Native{
      #seen=new Map()
      #call
      constructor(callback){
        if(typeof callback!=='function')super(callback)
        else super((entries,me)=>{
          for(const e of entries)if(this.#seen.has(e.target)&&e.target instanceof HTMLElement)this.#seen.set(e.target,boxes(e.target))
          callback.call(this,entries,this)
        })
        this.#call=callback
        watchers.add(new WeakRef(this))
      }
      observe(el,options){super.observe(el,options);if(!this.#seen.has(el))this.#seen.set(el,null)}
      unobserve(el){super.unobserve(el);this.#seen.delete(el)}
      disconnect(){super.disconnect();this.#seen.clear()}
      static #tell(me){
        const entries=[]
        for(const [el,old] of me.#seen){
          if(!(el instanceof HTMLElement))continue
          const b=boxes(el)
          if(old?old.w===b.w&&old.h===b.h&&old.W===b.W&&old.H===b.H:!b.w&&!b.h&&!b.W&&!b.H)continue
          me.#seen.set(el,b)
          const content=[{inlineSize:b.w,blockSize:b.h}]
          entries.push({target:el,contentRect:new DOMRectReadOnly(b.x,b.y,b.w,b.h),contentBoxSize:content,
            borderBoxSize:[{inlineSize:b.W,blockSize:b.H}],devicePixelContentBoxSize:content.map(v=>({inlineSize:Math.round(v.inlineSize*devicePixelRatio),blockSize:Math.round(v.blockSize*devicePixelRatio)}))})
        }
        if(entries.length)me.#call.call(me,entries,me)
      }
      static{tell=me=>ResizeObserver.#tell(me)}
    }
  }
  function sizes(){
    for(const ref of Array.from(watchers)){
      const me=ref.deref()
      if(!me)watchers.delete(ref)
      else try{tell(me)}catch(e){console.error(e)}
    }
  }
  let last=-Infinity,sized=-Infinity
  document.addEventListener('crownbridge-v052-frame',()=>{
    if(!document.hidden)return
    const t=performance.now()
    if(t-last<40)return
    last=t
    for(const [id,fn] of Array.from(pending)){
      if(!pending.delete(id))continue
      cancel(id)
      try{fn.call(window,t)}catch(e){console.error(e)}
    }
    if(t-sized>=120){sized=t;sizes()}
  })
})()
