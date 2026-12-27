// Main world, only for the one CAD document. No extension APIs, no dynamic code or network.
(() => {
  'use strict'
  if (location.origin !== 'https://cad-aps2.crowncad.com' ||
      !["/cad/workspace/p/__PROJECT__/d/__PART__", "/cad/workspace/p/__PROJECT__/d/__ASSEMBLY__", "/cad/workspace/p/__PROJECT__/d/__DRAWING__"].includes(location.pathname) ||
      location.ancestorOrigins[0] !== 'https://v2.bell-lab.com') return
  const prefixes = ['CrownCAD','CrownCADScript','CrownCADSDK','CrownCADAPI','CrownCAD_API','crownCAD','crowncad','crownCADSDK','crowncadSDK','crownCADApi']
  const present = obj => obj !== null && ['object','function'].includes(typeof obj)
  const get = (obj, key) => { try {return obj?.[key]} catch {return undefined} }
  const fn = (obj,key) => typeof get(obj,key) === 'function'
  const responses = new Set()
  document.addEventListener('cb-doc-check-v1', async e => {
    const nonce=e.detail
    if(typeof nonce!=='string'||!/^cb-[0-9a-f-]{36}$/.test(nonce)||responses.size>=24||responses.has(nonce))return
    responses.add(nonce)
    const data={main:true,scopes:[],query:'not_exposed'}
    try {
      const direct={
        Query:typeof Query==='undefined'?undefined:Query,
        Sketch:typeof Sketch==='undefined'?undefined:Sketch,
        Solid:typeof Solid==='undefined'?undefined:Solid
      }
      for (const id of ['global',...prefixes]){
        const obj=id==='global'?direct:get(globalThis,id)
        if(!present(obj))continue
        const query=get(obj,'Query'), sketch=get(obj,'Sketch'),solid=get(obj,'Solid')
        const methods=[]
        for(const [label,scope,keys] of [['Query',query,['getEntityIdByFeatureName','getFeatureIdByFeatureName']],
             ['Sketch',sketch,['createSketch','createCircle','exitSketch']],
             ['Solid',solid,['extrude','extrudeCut','circularPattern']]]){
          for (const k of keys) if(fn(scope,k))methods.push(label+'.'+k)
        }
        // Name matches are hints only. Never invoke a runner or pass source code.
        const runners=['runScript','executeScript','runProgram','executeProgram'].filter(k=>fn(obj,k))
        data.scopes.push({id,methods,runners})
        if(data.query==='not_exposed' && fn(query,'getEntityIdByFeatureName') &&
           fn(query,'getFeatureIdByFeatureName') && document.querySelector('#app') &&
           document.body.innerText.includes('前视基准面')){
          try {
            const n=await Promise.race([query.getEntityIdByFeatureName('前视基准面'),new Promise(r=>setTimeout(()=>r(null),1400))])
            data.query=Number.isInteger(n)&&n>0?'plane_id_returned':'unconfirmed'
          }catch{data.query='failed'}
        }
      }
    } catch { data.main=false }
    document.dispatchEvent(new CustomEvent(nonce,{detail:JSON.stringify(data)}))
  })
})()
