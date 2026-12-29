// Shared by the worker and the page scripts. A Bell page is named by kind and ID only, never by URL.
const cbKinds={'/solidworks/model':'part','/assembly/model':'assembly','/solidworks/index':'partList','/assembly/index':'assemblyList',
 '/drawing/model':'drawing','/drawing/index':'drawingList','/drawing/selectModel':'drawingSourceList'}
const cbHex=/^[0-9a-f]{24}$/
function cbPage(url){
 try{
  const u=new URL(url)
  if(u.origin!=='https://v2.bell-lab.com'||!Object.hasOwn(cbKinds,u.pathname))return null
  const kind=cbKinds[u.pathname]
  if(kind.endsWith('List'))return {kind,id:null}
  const ids=u.searchParams.getAll('id')
  return ids.length===1&&/^\d{1,24}$/.test(ids[0])?{kind,id:ids[0]}:null
 }catch{return null}
}
function cbUrl(page){
 const path=Object.keys(cbKinds).find(k=>cbKinds[k]===page?.kind)
 const list=!!path&&page.kind.endsWith('List')
 if(!path||(list?page.id!=null:!/^\d{1,24}$/.test(page.id||'')))throw Error('页面类型或 ID 无效')
 return 'https://v2.bell-lab.com'+path+(list?'':'?id='+page.id)
}
// Hand in a result. The worker can restart in between, so offer the same one again. The server
// takes each job's result once.
async function cbDone(id,result){
 for(let i=0;i<4;i++){
  try{if(await chrome.runtime.sendMessage({route:'done/'+id,result}))return true}catch{if(!chrome.runtime?.id)return false}
  await new Promise(r=>setTimeout(r,400))
 }
 return false
}
// The CrownCAD document in a frame address, without the query string.
function cbDocument(url){
 try{
  const u=new URL(url),m=u.pathname.match(/^\/cad\/workspace\/p\/([0-9a-f]{24})\/d\/([0-9a-f]{24})$/)
  return u.origin==='https://cad-aps2.crowncad.com'&&m?{project:m[1],document:m[2]}:null
 }catch{return null}
}
// A job without a complete target fits no page.
function cbFits(want,have){
 return !!want&&!!have?.page&&['cad','shell'].includes(want.surface)&&want.surface===have.surface&&
  want.kind===have.page.kind&&(want.id??null)===have.page.id&&(!want.document||want.document===have.document)
}
