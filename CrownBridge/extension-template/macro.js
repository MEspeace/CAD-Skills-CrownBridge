// Isolated content script. No operating-system input or screen coordinates.
async function crownMacro({op,r,h,mode}){
 const fail=m=>{throw Error(m)}
 const visible=e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden'
 const all=(q,root=document)=>[...root.querySelectorAll(q)].filter(visible)
 const txt=e=>e.textContent.trim()
 const exact=t=>all('body *').filter(e=>txt(e)===t&&![...e.children].some(c=>txt(c)===t))
 const one=(a,t)=>a.length===1?a[0]:fail(t+' 匹配数量 '+a.length)
 const wait=async f=>{for(let n=0;n<50;n++){const v=f();if(v)return v;await new Promise(done=>setTimeout(done,100))}fail('等待网页响应超时，请检查当前命令和特征树')}
 const button=()=>all('#buttonConfirm')[0]
 const status=()=>{
 const text=document.body.innerText
 return {bodies:Number(text.match(/实体\s*[:：]\s*(\d+)/)?.[1]??-1),features:[...new Set(text.match(/圆柱体\d+/g)||[])],dialog:!!button(),mm:!!exact('MMGS').length,tool:exact('圆柱体').length,box:exact('长方体').length}
 }
 const before=status()
 if(op==='status')return before
 if(op==='inspect')return {...before,inputs:all('input[id^=variableInputNumber]').map(e=>[e.id,e.value]),labels:['点坐标','半径','高度','编辑特征','确定'].filter(t=>exact(t).length)}
 if(!['create','edit'].includes(op)||!['preview','apply'].includes(mode)||![r,h].every(x=>Number.isFinite(x)&&x>0&&x<=1000))fail('参数无效')
 if(before.bodies===0&&before.features.length)fail('特征与实体数不一致，暂停操作');if(!before.mm||before.dialog||before.bodies!==(op==='edit'?1:0))fail('需要 MMGS、无活动命令，创建需空模型，编辑需单实体')
 if(op==='edit'){
 const feature=one(exact('圆柱体1'),'圆柱体1')
 feature.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,button:2,view:window}))
 const edit=await wait(()=>[...new Set([...all('[title="编辑特征"],[aria-label="编辑特征"],[data-original-title="编辑特征"]'),...exact('编辑特征')])].filter(e=>e.isConnected)[0])
 edit.click()
 }else{
 if(!exact('圆柱体').length){
 let parent=one(exact('长方体'),'长方体')
 let toggle
 for(let i=0;i<4 && parent;i++,parent=parent.parentElement){
 let arrows=all('[class*="down"],[class*="arrow"],[class*="caret"],[aria-haspopup]',parent)
 if(arrows.length===1){toggle=arrows[0];break}
 }
 if(!toggle)fail('未找到唯一的基础实体下拉控件')
 toggle.click()
 await wait(()=>exact('圆柱体').length)
 }
 one(exact('圆柱体'),'圆柱体').click()
 }
 await wait(button)
 if(!exact('X坐标').length)one(exact('点坐标'),'点坐标').click()
 const names=['X坐标','Y坐标','Z坐标','半径','高度']
 const inputs=()=>all('input[id^=variableInputNumber]')
 await wait(()=>inputs().length===5)
 function field(name){
 let row=one(exact(name),name)
 for(let n=0;n<9&&row;n++,row=row.parentElement){
 const a=all('input[id^=variableInputNumber]',row)
 if(a.length===1)return a[0]
 }
 fail('无法唯一识别字段 '+name)
 }
 const values=()=>names.map(k=>{let v=field(k).value.trim();return v?Number(v):NaN})
 const old=values()
 if(new Set(names.map(field)).size!==5||old.some(v=>!Number.isFinite(v))||old.slice(0,3).some(v=>v!==0))fail('仅支持原点圆柱，未提交')
 for(const [name,value] of [['半径',r],['高度',h]]){
 const e=field(name)
 if(e.disabled||e.readOnly)fail('字段只读')
 Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,String(value))
 for(const event of ['input','change','blur'])e.dispatchEvent(new Event(event,{bubbles:true}))
 await new Promise(done=>setTimeout(done,250))
 }
 const expected=[0,0,0,r,h]
 const check=()=>values().every((v,i)=>v===expected[i])
 if(!check()||status().bodies!==before.bodies)fail('参数或实体数与预期不符，未确认')
 if(mode==='preview'){
 const close=one(all('#buttonClose'),'关闭')
 close.click();await wait(()=>!button())
 await wait(()=>status().bodies===before.bodies);return {old,preview:expected,submitted:false}
 }
 const ok=one(all('#buttonConfirm'),'确定')
 if(ok.disabled||!txt(ok).includes('确定'))fail('无法确认命令状态')
 ok.click()
 await wait(()=>!button()&&status().bodies===1&&status().features.includes('圆柱体1'))
 return {old,submitted:expected,after:status()}
}
