// Native feature commands for the Bell test document. All event targets stay in this frame.
const cadNative = (() => {
  const ids=new WeakMap(), nodes=new Map()
  let next=1
  const id=e=>{if(!ids.has(e)){ids.set(e,next);nodes.set(next++,new WeakRef(e))}return ids.get(e)}
  const vis=e=>e&&e.isConnected&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'&&getComputedStyle(e).display!=='none'
  const all=(q,root=document)=>[...root.querySelectorAll(q)].filter(vis)
  const text=e=>e.textContent.trim().replace(/\s+/g,' ')
  const own=e=>[...e.childNodes].filter(c=>c.nodeType===3).map(c=>c.nodeValue.trim()).join('').slice(0,80)
  const cls=e=>String(e.className?.baseVal||e.className||'').trim().slice(0,105)
  const tip=e=>['title','aria-label','alt','placeholder','data-original-title'].map(k=>e.getAttribute(k)).filter(Boolean).join(' ').slice(0,95)
  const rect=e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.width,r.height].map(x=>Math.round(x*10)/10)}
  const fail=m=>{throw Error(m)}
  const pause=t=>cbWait(t)
  const safe=e=>!e.closest('a,iframe,script,style,link,input[type=file],input[type=password],.coeditor-panel,.comment-panel')&&(!e.matches('input')||['number','text','checkbox','radio','range'].includes(e.type))
  const brief=e=>[id(e),e.tagName,e.id||'',cls(e),tip(e),own(e),e instanceof HTMLInputElement?(e.type==='checkbox'||e.type==='radio'?e.checked:e.value.slice(0,55)):e instanceof HTMLTextAreaElement?e.value.slice(0,120):'',e.disabled?'disabled':e.readOnly?'readonly':'',rect(e)]
  function find(j){
    let list=[]
    if(j.ref)list=[nodes.get(j.ref)?.deref()].filter(vis)
    else if(j.cmd)list=all('[id]').filter(e=>e.id===j.cmd&&/^(tool-item-(Cmd|Drawing|ZoomToFitFor)|button|variableInputNumber|dialogCheckbox|dialogQueryList|richText$)/.test(e.id))
    else if(j.label){
      list=all('#app *,body .el-popper *,body .el-message-box *,body .el-dialog *').filter(e=>own(e)===j.label)
      if(!list.length)list=all('[title],[alt],[aria-label]').filter(e=>tip(e)===j.label)
    }
    if(j.nth==null&&list.length!==1)fail((j.cmd||j.label||j.ref)+' 匹配数量 '+list.length)
    let e=list[j.nth||0]
    if(!vis(e))fail('控件已失效')
    for(const k of j.route||[]){
      e=k===-1?e.parentElement:e.children[k]
      if(!e||!vis(e)||e===document.body||e===document.documentElement||e.id==='app')fail('超出控件')
    }
    if(!safe(e))fail('非建模控件')
    return e
  }
  const panels=()=>all('.command-panel,.modal-content,.el-message-box,.el-dialog,.el-popper,.el-notification,.el-message,.context-menu,.contextmenu')
  function state(){
    const root=document.querySelector('#app')
    const page=document.body.innerText
    return {
      bodies:Number(page.match(/实体\s*[:：]\s*(\d+)/)?.[1]??-1),
      tree:all('.feature-title',root).map(e=>text(e)).slice(-45),
      dialogs:panels().map(e=>[id(e),e.id,cls(e).slice(0,38),e.innerText.slice(0,600)]).filter(a=>a[3]).slice(-12),
      fields:all('input').filter(safe).filter(e=>e.id||e.value||document.activeElement===e).slice(0,40).map(brief),
      buttons:all('.command-panel button,.modal-footer button,.el-message-box button').map(e=>[id(e),text(e),!!e.disabled]),
      active:document.activeElement&&safe(document.activeElement)?id(document.activeElement):null,
      tail:page.split('原点').pop().slice(-670),
      canvas:all('canvas').map(brief).slice(0,10)
    }
  }
  let last=[0,0]
  function event(e,t,x,y,j){
    let r=e.getBoundingClientRect()
    const opts={view:window,bubbles:!/(enter|leave)$/.test(t),cancelable:true,composed:true,clientX:r.x+x,clientY:r.y+y,screenX:window.screenX+r.x+x,screenY:window.screenY+r.y+y,button:j.button||0,buttons:t.endsWith('down')?1:0,ctrlKey:!!j.ctrl,shiftKey:!!j.shift,detail:t==='dblclick'?2:1,pointerType:'mouse',pointerId:1,isPrimary:true}
    // A drawing ignores a pointer that did not move, so give the distance as a real mouse does.
    const at=[opts.clientX,opts.clientY]
    if(/move$/.test(t)){
      opts.movementX=at[0]-last[0]||1;opts.movementY=at[1]-last[1]||1
      if(t==='pointermove')opts.button=-1
    }
    if(!t.startsWith('pointer'))last=at
    if(t.startsWith('pointer'))opts.coalescedEvents=[new PointerEvent(t,opts)]
    e.dispatchEvent(t.startsWith('pointer')?new PointerEvent(t,opts):t==='wheel'?new WheelEvent(t,{...opts,deltaY:j.dy}):new MouseEvent(t,opts))
  }
  const key=(e,k,ctrl=false)=>{
    const code={Enter:13,Escape:27,Tab:9,f:70,F:70,Delete:46,Backspace:8,ArrowDown:40,'1':49,'7':55}[k]
    if(!code)fail('键未开放')
    const opts={key:k,code:code===70?'KeyF':code<58&&code>=49?'Digit'+k:k,keyCode:code,which:code,ctrlKey:ctrl,bubbles:true,cancelable:true,composed:true}
    for(const type of ['keydown','keyup'])e.dispatchEvent(new KeyboardEvent(type,opts))
  }
  async function one(j,snapshot=true){
    cbValidate()
    if(!document.querySelector('#app')||!document.body.innerText.includes('MMGS'))fail('等待模型就绪')
    if(j.do==='state')return state()
    if(j.do==='cadMenu'){
      const names=/插入零|插入组件|插入装配|替换零|打开文档|选择模型|装配体|显示文档|文档列表|引用文档|编辑零部件|配合|Insert(Component|Part|Instance|Model)|Assembly|OpenDoc|CmdMate|ReplacePart|CmdCreatePart/i
      const menu=[...document.querySelectorAll('#app [id],#app [title],#app [aria-label],#app .tool-name, #app .menu-item, #app [role=menuitem],#app [data-original-title]')]
      return {menu:menu.filter(safe).filter(e=>names.test([tip(e),own(e),e.id].join(' '))).slice(0,70).map(e=>[e.tagName,e.id,tip(e),own(e),!!vis(e),!!e.disabled||e.classList.contains('disabled')])}
    }
    if(j.do==='assemblyInfo'){
      const instances=all('.assembly-design-tree .instance-item .item-name')
      const count=document.body.innerText.match(/实例[（(](\d+)[)）]/)
      const menus=all('[id^=tool-item-]').filter(v=>/Mate|Insert|Component|SaveEntity|StandardParts|Replace|Assembly/.test(v.id))
      return {assembly:count?Number(count[1]):null,instances:instances.map(brief),commands:menus.map(brief),
        activeTabs:all('.el-tabs__item.is-bottom.is-active').map(brief),
        mates:all('.assembly-design-tree [class*=mate]').map(brief).slice(0,48)}
    }
    if(j.do==='treeRows'||j.do==='treeScroll'){
      // The assembly tree only: names, expanders and positions, so that a row can be tied to its instance.
      const root=all('.assembly-design-tree')
      if(root.length!==1)fail('装配树数量 '+root.length)
      const scrolls=e=>e.scrollHeight>e.clientHeight+2&&/auto|scroll/.test(getComputedStyle(e).overflowY)
      let box=[root[0],...all('*',root[0])].find(scrolls)
      for(let a=root[0].parentElement;!box&&a&&a.id!=='app';a=a.parentElement)if(scrolls(a))box=a
      if(j.do==='treeScroll'){
        if(!Number.isFinite(j.top)||j.top<0||j.top>50000)fail('滚动位置无效')
        if(box){box.scrollTop=j.top;box.dispatchEvent(new Event('scroll'));await pause(160)}
      }
      const rows=all('*',root[0]).filter(safe).filter(e=>own(e)||e.getAttribute('title')||/arrow|expand|plus|minus|caret|toggle|collapse|switch/i.test(cls(e))).map(brief)
      return {count:rows.length,rows:rows.slice(j.offset||0,(j.offset||0)+140),scroll:box?[box.scrollTop,box.clientHeight,box.scrollHeight].map(Math.round):null}
    }
    if(j.do==='noteText'){
      const box=all('#richText')
      if(box.length!==1)fail('文字编辑框数量 '+box.length)
      return {text:box[0].value}
    }
    if(j.do==='documents'){
      if(panels().some(e=>e.classList.contains('command-panel'))||document.body.innerText.includes('正在草图'))fail('有未完成的建模命令')
      const target=all('canvas').sort((a,b)=>b.clientWidth-a.clientWidth)[0]
      if(!target)fail('无活动模型')
      for(const type of ['keydown','keyup'])target.dispatchEvent(new KeyboardEvent(type,{key:'n',code:'KeyN',keyCode:78,which:78,altKey:true,bubbles:true,cancelable:true}))
      await pause(850)
      return state()
    }
    if(j.do==='page')return {page:document.body.innerText.slice(0,5400),panels:panels().map(brief).slice(-15)}
    if(j.do==='list'){
      const pools={tools:'[id^=tool-item-],.tab-item,.tool-item-menu,.menu-arrow,.tool-menu-item,.tool-menu-item > *,[title]',tree:'.feature-title,.feature-item,.feature-content,.feature-list .arrow-button,.header-left,.entity-title,.list-collapsible [title]',fields:'input,textarea,.el-checkbox,.el-radio,.el-select,.el-select-dropdown__item',panels:'.command-panel *,.modal-content *,.el-message-box *,.el-popper *',view:'canvas,.work-area *,[id^=workArea] *',editors:'[contenteditable],textarea,[class*=editor],[class*=ql-]',labels:'#app *,body .el-popper *,body .el-message-box *',actions:'button,[role=button],.menu-item,.tool-item,.sub-menu-li,[title]'}
      if(!Object.hasOwn(pools,j.group))fail('范围无效')
      let list=all(pools[j.group]).filter(safe)
      if(j.words?.length)list=list.filter(e=>j.words.some(w=>(own(e)+' '+tip(e)+' '+cls(e)+' '+e.id).includes(w)))
      if(j.group==='labels'&&!j.words?.length)list=list.filter(e=>own(e))
      return {count:list.length,rows:list.slice(j.offset||0,(j.offset||0)+95).map(brief)}
    }
    if(j.do==='keys'&&!j.ref&&!j.label&&!j.cmd){
      if(!['Escape','f','1','7'].includes(j.key))fail('仅限视图快捷键和退出')
      key(document.body,j.key,!!j.ctrl)
    }else{
      const e=find(j)
      if(j.do==='inspect'){
        let chain=[]
        for(let a=e; a&&a!==document.body&&chain.length<10;a=a.parentElement)chain.push(brief(a))
        return {chain,children:all('*',e).filter(safe).slice(j.offset||0,(j.offset||0)+64).map(brief)}
      }
      if(/分享|发布|导出|退出登录|删除项目|删除文档|清空回收|永久删除|覆盖文件|新建项目/.test([tip(e),own(e),e.id].join(' ')))fail('仅开放本零件建模')
      if(j.guard&&!(text(e)+' '+tip(e)+' '+cls(e)+' '+e.id).includes(j.guard))fail('目标已变化')
      if(e.disabled)fail('当前不可用 '+text(e))
      if(j.do==='cadName'){
        if(!e.matches('input.form-control, input.input-text, input[id^=dialogInputText]')||e.readOnly||typeof j.value!=='string'||
           !/^[- A-Za-z0-9_.()\u4e00-\u9fff]{1,48}$/.test(j.value)||
           !/新建文档|保存实体|使之独立|保存文档|新建装配|零部件名称/.test(e.closest('.command-panel,.modal-content')?.innerText||''))fail('Expected model document name')
        // Background tabs can change activeElement without emitting blur. The
        // Save Bodies table commits an edited name on blur, not on input.
        let blurred=false
        const observeBlur=()=>{blurred=true}
        e.addEventListener('blur',observeBlur)
        e.focus({preventScroll:true})
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,j.value)
        e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:j.value}))
        e.dispatchEvent(new Event('change',{bubbles:true}))
        if(j.end==='enter')key(e,'Enter')
        e.blur()
        e.removeEventListener('blur',observeBlur)
        if(!blurred && e.isConnected &&
           e.matches('input.input-text') && e.closest('#CmdSaveEntity')){
          e.dispatchEvent(new FocusEvent('blur',{composed:true}))
          if(e.isConnected)e.dispatchEvent(new FocusEvent('focusout',{bubbles:true,composed:true}))
        }
      }else if(j.do==='documentSearch'){
        if(!e.matches('input[id^=dialogInputSearch]')||!e.closest('.command-panel')||
          !/当前项目/.test(e.closest('.command-panel').innerText)||e.readOnly||
          !/^[- A-Za-z0-9_().^\u4e00-\u9fff]{0,60}$/.test(j.value)||typeof j.value!=='string') fail('Only a project document search field is allowed')
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,j.value)
        e.dispatchEvent(new InputEvent('input',{bubbles:true,data:j.value,inputType:'insertText'}))
        e.dispatchEvent(new Event('change',{bubbles:true}))
      }else if(j.do==='documentScroll'){
        if(!e.matches('.base-virtual-scroller')||!e.closest('.command-panel')||!Number.isFinite(j.top)||j.top<0||j.top>50000)fail('Invalid picker scroll')
        e.scrollTop=j.top
        e.dispatchEvent(new Event('scroll'))
      }else if(j.do==='sheetText'){
        // The text of a drawing note, or the few symbols allowed around a measured dimension.
        const ok=e.id==='richText'?/^[- A-Za-z0-9_.,:;()=+*\/°×±αβγ\u3001\u3002\uff08\uff09\uff0c\uff1a\uff1b\u4e00-\u9fff\n]{1,400}$/:/^dialogTextInput\d+$/.test(e.id)?/^(\d{1,3}×)?(<FDIA>)?<DIM>$/:null
        if(!ok||!(e instanceof HTMLTextAreaElement)||e.readOnly||typeof j.value!=='string'||!ok.test(j.value))fail('只可写入注释或尺寸符号')
        e.focus({preventScroll:true})
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,j.value)
        e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:j.value}))
        e.dispatchEvent(new Event('change',{bubbles:true}))
        if(e.id!=='richText')e.blur()
      }else if(j.do==='number'){
        if(!e.matches('input[type=text],input[type=number],input:not([type])')||e.readOnly||typeof j.value!=='number'||!Number.isFinite(j.value)||Math.abs(j.value)>10000)fail('只可写入尺寸值')
        e.focus({preventScroll:true})
        if(e.select)e.select()
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,String(j.value))
        e.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:String(j.value)}))
        if(j.end!=='input'){
          if(j.end!=='enterOnly')e.dispatchEvent(new Event('change',{bubbles:true}))
          if(j.end==='enter'||j.end==='enterOnly')key(e,'Enter')
          else e.blur()
        }
      }else if(j.do==='focus')e.focus({preventScroll:true})
      else if(j.do==='keys')key(e,j.key,!!j.ctrl)
      else if(j.do==='click'&&!j.ctrl&&!j.shift&&e.click)e.click()
      else if(j.do==='blur')e.blur()
      else if(['pick','move','context','double','hover','press','release','click','wheel','leave'].includes(j.do)){
        const r=e.getBoundingClientRect(),x=j.x??r.width/2,y=j.y??r.height/2
        if(!(x>=0&&x<=r.width&&y>=0&&y<=r.height))fail('超出目标控件')
        if(j.do==='context')j.button=2
        if(j.do==='wheel'&&(!Number.isFinite(j.dy)||Math.abs(j.dy)>800))fail('缩放量无效')
        const move=['mousemove'],click=['mousedown','mouseup','click']
        const types={pick:move.concat(click),click,context:['contextmenu'],move,hover:['mouseover','mouseenter','mousemove'],double:click.concat(click,'dblclick'),press:['mousedown'],release:['mouseup'],wheel:['wheel'],leave:['mouseout','mouseleave']}[j.do]
        for(const t of types){
          if(j.events!=='mouse'&&t.startsWith('mouse'))event(e,t.replace('mouse','pointer'),x,y,j)
          if(j.events!=='pointer'||!t.startsWith('mouse'))event(e,t,x,y,j)
          if(t==='mousemove'&&types.length>1)await pause(j.dwell||140)
          if(t==='mousedown')await pause(35)
        }
      }else fail('未知操作')
    }
    await pause(Math.min(j.wait??380,3500))
    return snapshot?state():null
  }
  return async job=>{
    let result
    if(job.steps){
      if(job.steps.length>12)fail('批次过长')
      for(const [i,op] of job.steps.entries())result=await one(op,i===job.steps.length-1)
    }else result=await one(job)
    return {version:'0.7.9',commitBodyName:true,...result}
  }
})()
