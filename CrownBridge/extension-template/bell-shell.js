// Fixed operations on the Bell pages around the CAD frame. Every target is found by its exact
// visible label, must be unique, and 删除 / 复制 / 导出 are refused before any click.
const cbShell=(()=>{
 const fail=m=>{throw Error(m)}
 const pause=ms=>chrome.runtime.sendMessage({route:'wait',ms})
 const vis=e=>e.isConnected&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'
 const cls=e=>String(e.className?.baseVal??e.className??'')
 const own=e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.nodeValue).join('').trim().replace(/\s+/g,' ')
 // Bell writes two-character buttons as "确 定".
 const squash=s=>s.replace(/\s+/g,'')
 const every=(root=document.body)=>[...root.querySelectorAll('*')].filter(e=>!/^(script|style|iframe|noscript)$/i.test(e.tagName)&&vis(e))
 const unique=a=>[...new Set(a)]
 const outer=a=>a.filter(e=>!a.some(o=>o!==e&&o.contains(e)))
 const named=(name,root)=>every(root).filter(e=>own(e)===name)
 const buttons=(label,root)=>outer(unique(every(root).filter(e=>squash(own(e))===label).map(e=>e.closest('button,[role=button],a')||e)))
 const inputs=root=>every(root).filter(e=>/^input$/i.test(e.tagName)&&['text','search'].includes(e.type)&&!e.readOnly&&!e.disabled)
 const around=(e,test)=>{for(let a=e;a&&a!==document.body.parentElement;a=a.parentElement)if(test(a))return a;return null}
 const one=(a,label)=>a.length===1?a[0]:fail(label+' 匹配数量 '+a.length)
 const off=e=>!!e.disabled||e.getAttribute('aria-disabled')==='true'||/(^|[\s-])(is-)?disabled(\s|$)/.test(cls(e))
 function press(e,label){
  for(let a=e,i=0;a&&i<4;a=a.parentElement,i++)
   if(/^(删除|批量删除|复制|导出|移除|分享|发布)$/.test(squash(a.textContent||'')))fail('禁止的操作 '+squash(a.textContent))
  if(!vis(e)||off(e))fail('当前不可用 '+label)
  e.click()
 }
 const cleanName=v=>typeof v==='string'&&v===v.trim()&&/^[- A-Za-z0-9_.()\u4e00-\u9fff]{1,48}$/.test(v)&&!/^(删除|复制|导出|编辑|创建)$/.test(v)?v:fail('名称无效')
 const cleanNames=a=>Array.isArray(a)&&a.length>0&&a.length<=8&&new Set(a).size===a.length?a.map(cleanName):fail('名称列表无效')
 function write(e,v){
  e.focus({preventScroll:true})
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,v)
  e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:v}))
  e.dispatchEvent(new Event('change',{bubbles:true}))
 }
 async function until(f,ms,label){
  const end=Date.now()+ms
  for(;;){
   const v=f()
   if(v)return v
   if(Date.now()>end)fail(label)
   await pause(80)
  }
 }
 // A dialog is the smallest block that holds its title and both of its buttons.
 function dialog(title,yes){
  const found=unique(named(title).map(t=>around(t,a=>a!==document.body&&buttons(yes,a).length>0&&buttons('取消',a).length>0)).filter(Boolean))
  if(found.length>1)fail(title+' 对话框数量 '+found.length)
  return found[0]||null
 }
 const createDialog=()=>dialog('创建文件','确定')
 const libraryDialog=()=>dialog('添加自定义零件','确认')
 const busy=()=>!!createDialog()||!!libraryDialog()

 // 使用模型创建: a page of its own. One part is ticked, one sheet size chosen, then one 创建.
 const SHEETS=['A0','A1','A2','A3','A4']
 const sourceRow=name=>one(named(name).map(e=>e.closest('tr')).filter(Boolean),name)
 const radios=()=>every().filter(e=>/^input$/i.test(e.tagName)&&e.type==='radio')
 // The page size below the table is the same kind of box.
 const sheetBox=()=>one(every().filter(e=>/(^|\s)ant-select-selection(\s|$)/.test(cls(e))&&/^A\d/.test(squash(e.innerText))),'图幅列表')
 const sheetNow=()=>squash(sheetBox().innerText)
 const chosenSource=()=>{const on=radios().filter(r=>r.checked);return on.length===1?on[0].closest('tr'):null}
 let source=null
 async function sourcePrepare(j){
  const name=cleanName(j.name)
  if(!SHEETS.includes(j.sheet))fail('图幅无效')
  source=null
  const tab=one(every().filter(e=>e.getAttribute('role')==='tab'&&squash(e.textContent)==='三维设计模型'),'三维设计模型')
  if(tab.getAttribute('aria-selected')!=='true')fail('未停在三维设计模型')
  write(one(inputs().filter(e=>/文件名称/.test(e.placeholder||'')),'文件名输入框'),name)
  await pause(150)
  press(one(buttons('查询'),'查询'),'查询')
  await until(()=>{const r=radios();return r.length>0&&r.every(e=>e.closest('tr')?.innerText.includes(name))},12000,'没有找到零件 '+name)
  await pause(400)
  const row=sourceRow(name),dot=one([...row.querySelectorAll('input[type=radio]')],name+' 单选')
  if(!dot.checked)dot.click()
  await until(()=>chosenSource()===sourceRow(name),4000,'零件未选中')
  if(sheetNow()!==j.sheet){
   sheetBox().click()
   const item=await until(()=>{const a=every().filter(e=>/ant-select-dropdown-menu-item(\s|$)/.test(cls(e))&&squash(e.textContent)===j.sheet);return a.length===1&&a[0]},4000,'图幅列表未打开')
   item.click()
   await until(()=>sheetNow()===j.sheet,4000,'图幅未选中')
  }
  source={name,sheet:j.sheet}
  return {name,sheet:sheetNow()}
 }
 function sourceConfirm(j){
  const s=source
  if(!s||s.name!==j.name)fail('没有待确认的工程图')
  if(chosenSource()!==sourceRow(s.name)||sheetNow()!==s.sheet)fail('选择已变化')
  const ok=one(buttons('创建'),'创建')
  source=null
  press(ok,'创建')
  return {clicked:true}
 }

 // Index pages
 const next=()=>outer(every().filter(e=>/(^|[\s-])(btn|pagination)-next(\s|$)/.test(cls(e)))).filter(e=>!off(e)&&![...e.children].some(c=>c.disabled))
 function files(j){
  const names=cleanNames(j.names),counts={}
  for(const n of names)counts[n]=named(n).length
  const rows=buttons('编辑').length
  return {counts,rows,empty:rows===0&&/暂无数据|暂无内容|暂无文件/.test(document.body.innerText),more:next().length===1}
 }
 // Each table row has its own 创建 link for a drawing. Only the page's real button is meant here.
 const inTable=e=>!!around(e,a=>/^(tr|table)$/i.test(a.tagName)||/table-row/.test(cls(a)))
 const creators=()=>buttons('创建').filter(e=>/^button$/i.test(e.tagName)&&!inTable(e))
 // One confirm per prepared dialog. A reloaded page has nothing prepared.
 let prepared=null
 async function createPrepare(j){
  const name=cleanName(j.name)
  if(busy())fail('已有打开的对话框')
  if(named(name).length)fail('列表中已有同名文件 '+name)
  prepared=null
  press(one(creators(),'创建'),'创建')
  const box=await until(createDialog,5000,'创建对话框未打开')
  const f=one(inputs(box),'文件名称输入框')
  write(f,name)
  await pause(120)
  if(f.value!==name||createDialog()!==box)fail('名称回读不一致')
  prepared={box,f,name}
  return {name:f.value}
 }
 function createConfirm(j){
  const p=prepared
  if(!p||p.name!==j.name)fail('没有待确认的创建')
  if(createDialog()!==p.box||!vis(p.f)||p.f.value!==p.name)fail('创建对话框已变化')
  const ok=one(buttons('确定',p.box),'确定')
  prepared=null
  press(ok,'确定')
  return {clicked:true}
 }
 function open(j){
  const name=cleanName(j.name)
  if(busy())fail('已有打开的对话框')
  const e=one(named(name),name)
  if(j.by==='name')press(e,name)
  else if(j.by==='edit'){
   const row=around(e,a=>a!==document.body&&buttons('编辑',a).length>0)
   if(!row)fail('未找到该文件的编辑按钮')
   press(one(buttons('编辑',row),name+' 编辑'),'编辑')
  }else fail('打开方式无效')
  return {opened:name}
 }

 // Custom library
 const sign=(root,mark,word)=>outer(unique(every(root).filter(e=>mark.test(squash(own(e)))||word.test(cls(e))).map(e=>e.closest('button,[role=button]')||e)))
 const plus=r=>sign(r,/^[+＋]$/,/(increase|plus)(\s|$)/i)
 const minus=r=>sign(r,/^[-−－–]$/,/(decrease|minus|reduce)(\s|$)/i)
 function cards(box){
  return plus(box).map(up=>{
   const step=around(up,a=>minus(a).length>0)
   if(!step||!box.contains(step)||plus(step).length!==1||minus(step).length!==1)fail('无法识别数量控件')
   const f=every(step).filter(e=>/^input$/i.test(e.tagName))
   const n=f.length?f.map(e=>e.value):every(step).map(own).filter(t=>/^\d+$/.test(t))
   if(n.length!==1||!/^\d+$/.test(n[0]))fail('无法读取数量')
   let el=step
   while(el!==box&&el.parentElement!==box&&plus(el.parentElement).length===1)el=el.parentElement
   return {el,up,step,quantity:Number(n[0]),texts:unique(every(el).filter(e=>!step.contains(e)).map(own).filter(Boolean)).slice(0,4)}
  })
 }
 const box=()=>libraryDialog()||fail('自定义零件库未打开')
 function pick(list,name){return one(list.filter(c=>named(name,c.el).some(e=>!c.step.contains(e))),name)}
 let submitted=false
 async function libraryOpen(){
  if(createDialog())fail('已有打开的对话框')
  if(!libraryDialog()){
   press(one(buttons('自定义零件库'),'自定义零件库'),'自定义零件库')
   await until(libraryDialog,8000,'自定义零件库未打开')
   submitted=false
  }
  return library()
 }
 const library=()=>({open:!!libraryDialog(),cards:libraryDialog()?cards(box()).map(c=>({texts:c.texts,quantity:c.quantity})).slice(0,120):[]})
 async function librarySearch(j){
  const f=one(inputs(box()).filter(e=>/搜索/.test(e.placeholder||'')),'搜索框')
  write(f,j.name===''?'':cleanName(j.name))
  await pause(150)
  return library()
 }
 function chosen(names){
  const list=cards(box()),mine=names.map(n=>pick(list,n))
  if(new Set(mine).size!==names.length)fail('两个名称指向同一张卡片')
  if(list.some(c=>!mine.includes(c)&&c.quantity!==0))fail('其他零件的数量不为 0')
  return mine
 }
 async function librarySet(j){
  const names=cleanNames(j.names)
  for(const c of chosen(names))if(c.quantity>1)fail('已有数量大于 1')
  for(const n of names){
   const c=pick(cards(box()),n)
   if(c.quantity===1)continue
   press(c.up,n+' 数量')
   await until(()=>pick(cards(box()),n).quantity>0,3000,n+' 数量未变化')
  }
  if(chosen(names).some(c=>c.quantity!==1))fail('数量回读不是 1')
  return library()
 }
 function libraryConfirm(j){
  const names=cleanNames(j.names)
  if(submitted)fail('本次对话框已确认过，不重复提交')
  if(chosen(names).some(c=>c.quantity!==1))fail('数量不是 1')
  const ok=one(buttons('确认',box()),'确认')
  submitted=true
  press(ok,'确认')
  return {clicked:true}
 }
 async function cancel(){
  const b=createDialog()||libraryDialog()
  prepared=null
  if(b){
   press(one(buttons('取消',b),'取消'),'取消')
   await until(()=>!busy(),5000,'对话框未关闭')
  }
  return {open:false}
 }
 const notice=()=>({
  notices:unique(every().filter(e=>/(^|[\s-])(message|notification|toast|notice)(\s|$|-content|__content)/i.test(cls(e))).map(e=>e.textContent.trim().replace(/\s+/g,' ').slice(0,120)).filter(Boolean)).slice(0,5),
  spinning:every().some(e=>/(^|\s)(ant-spin-spinning|el-loading-mask)(\s|$)/i.test(cls(e)))
 })
 // Read-only structure for diagnosis. No addresses and no typed values.
 function outline(j){
  const root=createDialog()||libraryDialog()||document.body
  const rows=every(root).filter(e=>own(e)||/^(input|button|i|svg)$/i.test(e.tagName))
  return {open:busy(),count:rows.length,rows:rows.slice(j.offset||0,(j.offset||0)+120).map(e=>{
   const r=e.getBoundingClientRect()
   return [e.tagName,cls(e).slice(0,70),own(e).slice(0,50),off(e),[r.left,r.top,r.width,r.height].map(Math.round)]
  })}
 }
 const lists=['partList','assemblyList'],shown=[...lists,'drawingList'],models=['part','assembly','drawing'],all=[...shown,...models,'drawingSourceList']
 const ops={
  files:[shown,files],
  nextPage:[shown,()=>{if(busy())fail('已有打开的对话框');press(one(next(),'下一页'),'下一页');return {}}],
  createPrepare:[lists,createPrepare],createConfirm:[lists,createConfirm],open:[shown,open],
  sourcePrepare:[['drawingSourceList'],sourcePrepare],sourceConfirm:[['drawingSourceList'],sourceConfirm],
  libraryOpen:[['assembly'],libraryOpen],library:[['assembly'],library],librarySearch:[['assembly'],librarySearch],
  librarySet:[['assembly'],librarySet],libraryConfirm:[['assembly'],libraryConfirm],
  cancel:[all,cancel],
  status:[all,()=>({open:busy(),...notice()})],
  outline:[all,outline],
  // After 确认 the library dialog holds nothing more to lose. In a hidden tab it can stay open for good.
  reload:[models,()=>{if(busy()&&!(submitted&&!createDialog()))fail('已有打开的对话框');return {go:'reload'}}],
  goto:[all,j=>{if(busy())fail('已有打开的对话框');const to={kind:j.to?.kind,id:j.to?.id??null};cbUrl(to);return {go:to}}]
 }
 return async(j,page)=>{
  if(j.action!=='shell'||typeof j.do!=='string'||!Object.hasOwn(ops,j.do))fail('未开放的操作')
  const [kinds,run]=ops[j.do]
  if(!kinds.includes(page.kind))fail('此页面不支持该操作')
  return {...await run(j),page}
 }
})()
