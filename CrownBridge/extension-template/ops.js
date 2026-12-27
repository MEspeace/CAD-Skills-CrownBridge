// CrownCAD semantic command transport. Only allow-listed modelling tools.
async function cadStep(job){
 if(job.action==='native')return cadNative(job)
 const {action,name,values,expect,path=[],match=0,levels=1,event="click",signature}=job
 const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden'
 const all=(q,root=document)=>Array.from(root.querySelectorAll(q)).filter(visible)
 const unique=(a,k)=>{if(a.length!==1)throw Error(k+' 匹配数 '+a.length);return a[0]}
 const text=e=>e.textContent.trim()
 const named=k=>all('body *').filter(e=>text(e)===k&&![...e.children].some(c=>text(c)===k))
 const tips=e=>['title','aria-label','data-original-title','data-title','alt'].map(k=>e.getAttribute(k)).filter(Boolean)
 const allow=/^(布尔运算\d+|合并\d+|减去\d+|质量特性|质量属性|质量|评估|特征|测量|保存|缩放到合适大小|视图适应|适合窗口|适应窗口|显示全部|缩放至合适大小|等轴测|实体: ?\d+|实体\d+|关闭|圆柱体|长方体|减去|工具|目标|目标实体|工具实体|实体\d+|编辑特征|点坐标|拾取点|新建|新建实体|合并|合并结果|添加|移除|求和|求差|相加|相减|切除|布尔运算|前视基准面|上视基准面|右视基准面|绘制草图|退出草图|圆|圆心圆|中心矩形|边角矩形|矩形|拉伸凸台\/基体|拉伸切除|草图\d+|圆柱体\d+|长方体\d+|完全贯穿|给定深度|贯穿全部|指定深度|反向|方向)$/
 const pause=ms=>cbWait(ms)
 const inputs=()=>all('input[id^=variableInputNumber]')
 const labels=e=>{let a=e.parentElement;for(let i=0;i<8&&a;i++,a=a.parentElement){
 if(all('input[id^=variableInputNumber]',a).length>1)break
 let s=a.innerText.trim().split('\n').map(x=>x.trim()).filter(x=>/[\u4e00-\u9fff]/.test(x))
 if(s.length)return s[0].slice(0,40)
 }return e.getAttribute('aria-label')||e.placeholder||''}
 const state=async()=>{
 let s=await crownMacro({op:'status'})
 const body=document.body.innerText
 s.features=[...new Set(body.match(/(?:圆柱体|长方体|拉伸切除|拉伸凸台|草图|拉伸|切除-拉伸|圆周阵列|拉伸凸台\/基体|布尔运算|合并|减去)\d+/g)||[])]
 s.version='0.5.3'
 s.fields=inputs().map(e=>({label:labels(e),value:e.value,id:e.id}))
 s.tools=[...new Set(body.split('\n').map(x=>x.trim()).filter(x=>allow.test(x)))]
 s.hints=all('[title],[aria-label],[data-original-title],[data-title],img[alt]').flatMap(tips).filter(x=>/合并|移除|新建|切除|求差|求和|添加|编辑特征|相减|相加|草图|圆柱|长方体|减去|实体|布尔|反向/.test(x)&&x.length<35).slice(0,35)
 s.dialogText=s.dialog?all('#buttonConfirm').map(e=>{let p=e;for(let i=0;i<10&&p.parentElement;i++){p=p.parentElement;if(p.querySelector('input')&&p.innerText.length<650)break}return p.innerText.length<650?p.innerText:''}).join('').slice(0,650):''
 s.bodiesList=all('[title]').map(e=>e.title).filter(t=>/^(?:实体|长方体|圆柱体|布尔运算|合并|减去)\d+$/.test(t))
 if(s.dialog){
 const container=all('#buttonConfirm')[0]
 let a=container
 for(let i=0;i<10&&a.parentElement;i++){a=a.parentElement;if(a.querySelector('input')||a.innerText.includes('工具'))break}
 s.choices=all('img,[role=radio],input[type=radio],[class*=icon]',a).slice(0,26).map(e=>[e.getAttribute('src')?.split('/').pop()?.split('?')[0]?.slice(0,55)||'',e.getAttribute('class')?.slice(0,70),...tips(e)])
 }
 s.info=body.split('\n').filter(line=>/失败|错误|未成功|超时|正在|不相交|无效|^.*保存成功|体积|质量|惯性|重心|表面积|质心|警告|干涉|不允许/.test(line)).map(x=>x.slice(0,100)).slice(-15)
 return s
 }
 if(action==='scriptCheck'){
 const state0=await state()
 if(!state0.mm||state0.dialog||state0.bodies<0)throw Error('等待模型就绪且无活动命令')
 const nonce='cb-'+crypto.randomUUID()
 const cap=await new Promise(done=>{
   const stop=()=>{document.removeEventListener(nonce,receive);done({main:false})}
   const timer=setTimeout(stop,2500)
   function receive(ev){
     clearTimeout(timer)
     try{
       if(typeof ev.detail!=='string'||ev.detail.length>6000)return stop()
       const value=JSON.parse(ev.detail)
       if(value.main!==true||!Array.isArray(value.scopes))return stop()
       done(value)
     }catch{stop()}
   }
   document.addEventListener(nonce,receive,{once:true})
   document.dispatchEvent(new CustomEvent('cb-doc-check-v1',{detail:nonce}))
 })
 const expr=/程序列表|新建程序|二次开发|执行程序|脚本编辑|程序编辑|运行脚本|程序库|插件管理|代码编辑器|执行（追加）|执行（覆盖）|CrownCAD Script|Program List|Run Script|Execute Program/i
 const candidates=new Set()
 for(const e of document.querySelectorAll('#app [title],#app [aria-label],#app button,#app li,#app span,#app [role=menuitem]')){
   for(const str of [...tips(e),e.childElementCount?null:text(e)]){
      const hit=str?.match(expr)
      if(hit)candidates.add(hit[0]+(visible(e)?' (visible)':' (hidden)'))
   }
 }
 return {version:state0.version,bodies:state0.bodies,features:state0.features,cap,candidates:[...candidates]}
 }
 if(action==='read')return state()
 const s=await state()
 if(!s.mm||s.bodies<0)throw Error('模型尚未就绪')
 // Read visible CAD controls, and target selection rows relative to their labels.
 const sig=e=>[e.tagName,String(e.className?.baseVal||e.className||'').slice(0,100),e.id?.slice(0,65)||'',tips(e).join(' ').slice(0,55),e.children.length,e.children.length?'':text(e).slice(0,48)]
 if(action==='panel'){
 const controls=all('#app [title],#app [aria-label],#app [alt],#app [data-original-title]').flatMap(tips).filter(x=>x.length<60&&!x.includes('://'))
 const strip=document.body.innerText.slice(0,4200)
 return {...s,controls:[...new Set(controls)].slice(0,180),panel:strip}
 }
 if(action==='field'||action==='describe'||action==='hover'){
 if(!allow.test(name))throw Error('未知建模控件')
 const labels=named(name)
 const hits=labels.length?labels:all('#app *').filter(e=>tips(e).includes(name))
 const el=hits[match]
 if(!el||!el.closest('#app'))throw Error('未定位 '+name+' '+hits.length)
 let node=el
 if(!Array.isArray(path)||path.length>14)throw Error('路径无效')
 for(const k of path){
 if(!Number.isInteger(k)||k< -1||k>200)throw Error('索引无效')
 node=k===-1?node.parentElement:node.children[k]
 if(!node||!node.closest('#app')||node.id==='app')throw Error('超出控件范围')
 }
 if(action==='describe'){
 const desc=(e,n)=>n<=0?sig(e):[sig(e),Array.from(e.children).slice(0,22).map(c=>desc(c,n-1))]
 const chain=[]
 for(let a=node;a&&a.id!=='app'&&chain.length<7;a=a.parentElement)chain.push([sig(a),Array.from(a.parentElement.children).indexOf(a)])
 const data=desc(node,Math.min(4,levels))
 return {version:s.version,hits:hits.length,chain,data:JSON.stringify(data).length>10000?desc(node,1):data}
 }
 if(!visible(node)||node.matches('a,input[type=file]')||node.closest('a')||/删除|分享|发布|清空|导出|退出登录/.test(text(node)+tips(node).join('')))throw Error('仅限模型控件')
 if(path.length&&(!signature||signature!==sig(node)[1]))throw Error('控件未匹配')
 if(action==='field'&&!(/^(工具|目标|实体: ?\d+|圆柱体\d+|布尔运算\d+|减去|合并|质量属性|质量特性|特征|评估|保存|方向|关闭)$/.test(name)))throw Error('只允许实体、评估或保存控件')
 if(action==='hover'){
 for(const type of ['mouseover','mouseenter'])node.dispatchEvent(new MouseEvent(type,{bubbles:type==='mouseover',view:window}))
 }else if(event==='click')node.click()
 else if(event==='focus')node.focus({preventScroll:true})
 else if(['mousedown','mouseup','dblclick','pointerdown','pointerup'].includes(event))node.dispatchEvent(new MouseEvent(event,{bubbles:true,cancelable:true,view:window,button:0}))
 else throw Error('事件不支持')
 await pause(430)
 return await state()
 }
 if(action==='select'&&['工具','目标'].includes(name)&&s.dialog){
 const item=unique(named(name),name)
 let par=item.parentElement
 for(let i=0;i<5&&par;i++,par=par.parentElement){
 if(par.innerText.includes('保留工具')||par.innerText.includes('应用'))break
 const controls=all('input:not([type=checkbox]),textarea,[class*=select-box],[class*=selection-box],[class*=pick-box],[class*=select-input],[class*=pick-input],[contenteditable=true]',par)
 if(controls.length){
 const c=controls[0];c.focus({preventScroll:true});c.click();await pause(300);return state()
 }
 }
 }
 if(action==='expand'){
 const n=unique(all('body *').filter(e=>/^实体\s*[:：]\s*\d+$/.test(text(e))&&![...e.children].some(c=>/^实体\s*[:：]\s*\d+$/.test(text(c)))),'实体')
 let p=n
 for(let i=0;i<4;i++,p=p.parentElement){
 const arrows=all('*',p).filter(e=>/^[\uf105\uf107\uf0da\uf0d7]$/.test(text(e))||/arrow|angle-right|caret-right/.test(String(e.className)))
 if(arrows.length===1){arrows[0].click();await pause(400);return state()}
 }
 throw Error('未识别实体列表箭头')
 }
 if(action==='boolean'){
 if(name==='减去'&&!/工具\n[^\n]+\n×\n目标\n[^\n]+\n×\n保留工具/.test(s.dialogText))throw Error('需唯一工具和目标')
 if(!s.dialog||!s.dialogText.includes('布尔运算')||!['合并','减去'].includes(name)||s.bodies!==2)throw Error('需要双实体布尔运算')
 const btn=unique(all('#buttonConfirm'),'确定')
 if(btn.disabled||!text(btn).includes('确定'))throw Error('不可确认')
 btn.click();await pause(1600);return state()
 }
 if(action==='cancel'||action==='commit'){
 if(!s.dialog)throw Error('没有活动命令')
 if(action==='commit'){
 if(!expect||!Object.keys(expect).length)throw Error('缺少校验尺寸')
 for(const [key,v] of Object.entries(expect)){
 const f=unique(s.fields.filter(x=>x.label===key),key)
 if(!f.value.trim()||Number(f.value)!==v)throw Error('未通过回读 '+key)
 }
 }
 const btn=unique(all(action==='cancel'?'#buttonClose':'#buttonConfirm'),action)
 if(btn.disabled||!text(btn).includes(action==='cancel'?'关闭':'确定'))throw Error('命令不可用')
 btn.click()
 }else if(action==='write'){
 if(!s.dialog)throw Error('没有活动命令')
 for(const [key,v] of Object.entries(values)){
 if(!Number.isFinite(v)||Math.abs(v)>10000)throw Error('参数越界')
 const f=unique(inputs().filter(e=>labels(e)===key),key)
 if(f.disabled||f.readOnly)throw Error('不可写 '+key)
 f.focus({preventScroll:true})
 Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(f,String(v))
 for(const type of ['input','change'])f.dispatchEvent(new Event(type,{bubbles:true}))
 f.blur();await pause(280)
 }
 }else{
 if(!allow.test(name))throw Error('不支持的命令')
 const matches=named(name)
 const el=unique(matches.length?matches:all('[title],[aria-label],[data-original-title],[data-title],img[alt]').filter(e=>tips(e).includes(name)),name)
 if(action==='menu'){
 let p=el,arrow
 for(let i=0;i<5&&p;i++,p=p.parentElement){
 const toggle=p.querySelector(':scope > .menu-arrow.dropdown-btn');if(toggle){arrow=toggle;break}
 const glyph=all('*',p).filter(x=>!x.children.length&&/^[\uf107\uf0d7\ue6df\ue6e1]$/.test(text(x)))
 if(glyph.length===1){arrow=glyph[0];break}
 const a=all('[class*="down"],[class*="arrow"],[class*="caret"],[aria-haspopup],i,svg',p).filter(x=>!x.contains(el))
 if(a.length===1&&/down|arrow|caret|dropdown/i.test(String(a[0].className))){arrow=a[0];break}
 }
 if(!arrow){
 let a=el,chain=[]
 for(let i=0;i<4&&a;i++,a=a.parentElement)chain.push([...a.children].map(c=>[c.tagName,String(c.className).slice(0,50),text(c).slice(0,15)]).slice(0,5))
 throw Error('下拉控件 '+JSON.stringify(chain))
 }
 arrow.click()
 }else if(action==='context')el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,button:2,view:window}))
 else if(action==='select')el.click()
 else throw Error('不支持的操作')
 }
 await pause(['commit','cancel'].includes(action)?1200:action==='write'?830:420)
 return state()
}

