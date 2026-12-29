// Offline tests of the extension template. A small stand-in for the DOM copies the labels and
// behaviour seen on the Bell pages; no browser and no network. Run by test_extension.py.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),test=require('node:test'),assert=require('node:assert/strict')
const read=f=>fs.readFileSync(path.join(__dirname,'extension-template',f),'utf8')
const tick=()=>new Promise(r=>setImmediate(r))

class Node{}
class El extends Node{
 constructor(tag,opts={},...kids){
  super()
  this.tagName=tag.toUpperCase();this.className=opts.cls||'';this.nodeType=1;this.childNodes=[];this.parentElement=null
  this.attrs=opts.attrs||{};this.placeholder=opts.placeholder;this.type=opts.type||'';this.disabled=!!opts.disabled;this.on=opts.on;this.shown=true;this.clicks=0
  this.scrollHeight=this.clientHeight=10
  for(const k of kids)this.add(k)
 }
 add(k){if(typeof k==='string')this.childNodes.push({nodeType:3,nodeValue:k});else{k.parentElement=this;this.childNodes.push(k)};return this}
 remove(){const p=this.parentElement;p.childNodes=p.childNodes.filter(c=>c!==this);this.parentElement=null}
 get children(){return this.childNodes.filter(c=>c.nodeType===1)}
 get textContent(){return this.childNodes.map(c=>c.nodeType===3?c.nodeValue:c.textContent).join('')}
 get innerText(){return this.childNodes.map(c=>c.nodeType===3?c.nodeValue:c.innerText).join('\n')}
 get isConnected(){let a=this;while(a.parentElement)a=a.parentElement;return a.root===true}
 contains(o){for(let a=o;a;a=a.parentElement)if(a===this)return true;return false}
 querySelectorAll(q){const out=[];const go=e=>{for(const c of e.children){if(q==='*'||q.toUpperCase()===c.tagName||q==='input[type=radio]'&&c.type==='radio')out.push(c);go(c)}};go(this);return out}
 closest(q){for(let a=this;a;a=a.parentElement)if(q==='tr'?a.tagName==='TR':['BUTTON','A'].includes(a.tagName)||a.attrs.role==='button')return a;return null}
 getAttribute(k){return this.attrs[k]??null}
 getClientRects(){for(let a=this;a;a=a.parentElement)if(!a.shown)return [];return [1]}
 getBoundingClientRect(){return {left:0,top:0,width:1,height:1}}
 focus(){}
 dispatchEvent(){return true}
 click(){for(let a=this;a;a=a.parentElement){a.clicks++;if(a.on){a.on();break}}}
}
class Input extends El{constructor(o={}){super('input',{type:'text',...o});this.v=o.value||''}get value(){return this.v}set value(v){this.v=v}}
const h=(t,o,...k)=>new El(t,o,...k)
const link=(label,on)=>h('a',{on},label)
const btn=(label,on,o={})=>h('button',{on,...o},h('span',{},label))

function shell(body,extra={}){
 const html=h('html',{},body);html.root=true
 const ctx={document:{body},chrome:{runtime:{sendMessage:async()=>{await tick();return true}}},getComputedStyle:()=>({visibility:'visible'}),
  HTMLInputElement:Input,InputEvent:class{},Event:class{},URL,Date,Set,Object,Math,Error,...extra}
 vm.createContext(ctx)
 vm.runInContext(read('pages.js')+read('bell-shell.js')+';this.run=cbShell;this.page=cbPage;this.url=cbUrl;this.fits=cbFits;this.doc=cbDocument',ctx)
 const at=(kind,id=null)=>(op,kw={})=>ctx.run({action:'shell',do:op,...kw},{kind,id})
 return {ctx,at}
}
const plain=v=>JSON.parse(JSON.stringify(v))

// Index page (Ant Design Vue): 8 table rows a page, newest first. Every row has <a> links 编辑 删除 复制 导出
// and its own 创建 link for a drawing, and a pencil beside the name. The page button is "+ 创 建".
function listPage(names,opts={}){
 const log={create:0,confirm:0,forbidden:0,opened:[]}
 const bad=()=>{log.forbidden++}
 const body=h('body')
 for(const n of names)body.add(h('tr',{cls:'ant-table-row'},h('td',{},h('div',{},n,h('span',{cls:'anticon anticon-edit',attrs:{role:'img'}}))),link('编辑',()=>log.opened.push(n)),link('创建',bad),link('导出',bad),link('删除',bad),link('复制',bad)))
 const field=new Input({placeholder:'请输入文件名称'})
 const kids=[h('div',{},'创建文件'),h('div',{},field)]
 if(opts.extraField)kids.push(new Input())
 const dlg=h('div',{cls:'dialog'},...kids,btn('取 消',()=>dlg.remove()),btn('确 定',()=>{log.confirm++}))
 if(!opts.noButton)body.add(h('button',{cls:'ant-btn',on:()=>{log.create++;if(!dlg.parentElement)body.add(dlg)}},h('span',{cls:'anticon anticon-plus'}),h('span',{},'创 建')))
 const pager=h('li',{cls:'ant-pagination-next'+(opts.more?'':' ant-pagination-disabled'),on:()=>{log.next=(log.next||0)+1}},h('button',{disabled:!opts.more}))
 body.add(pager)
 return {body,log,field,dlg}
}
// Assembly page: button 自定义零件库, dialog 添加自定义零件 with a card per file and −/number/+.
function libraryPage(files,opts={}){
 const log={confirm:0,search:0}
 const body=h('body',{},btn('自定义零件库',()=>body.add(dlg)))
 const cards=files.map(([name,q=0])=>{
  const n=h('span',{},String(q))
  return h('div',{cls:'card'},h('div',{cls:'title'},name),h('div',{cls:'stepper'},h('button',{on:()=>{n.childNodes[0].nodeValue=String(Number(n.textContent)-1)}},h('span',{cls:'anticon anticon-minus'},h('svg'))),n,
   h('button',{on:()=>{if(!opts.stuck)n.childNodes[0].nodeValue=String(Number(n.textContent)+1)}},h('span',{cls:'anticon anticon-plus'},h('svg')))))
 })
 const dlg=h('div',{},h('h3',{},'添加自定义零件'),new Input({placeholder:'请输入要搜索的组件或零件名称'}),h('div',{},...cards),btn('取 消',()=>dlg.remove()),btn('确 认',()=>{log.confirm++}))
 return {body,log,cards,dlg}
}

test('pages are named by kind and id only',()=>{
 const {ctx}=shell(h('body')),p=u=>ctx.page(u)&&plain(ctx.page(u))
 assert.deepEqual(p('https://v2.bell-lab.com/solidworks/model?id=12'),{kind:'part',id:'12'})
 assert.deepEqual(p('https://v2.bell-lab.com/assembly/model?id=12#x'),{kind:'assembly',id:'12'})
 assert.deepEqual(p('https://v2.bell-lab.com/assembly/index'),{kind:'assemblyList',id:null})
 assert.deepEqual(p('https://v2.bell-lab.com/drawing/model?id=3'),{kind:'drawing',id:'3'})
 assert.deepEqual(p('https://v2.bell-lab.com/drawing/selectModel'),{kind:'drawingSourceList',id:null})
 for(const u of ['https://v2.bell-lab.com/solidworks/model','https://v2.bell-lab.com/solidworks/model?id=1&id=2','https://v2.bell-lab.com/solidworks/model?id=x','https://v2.bell-lab.com/user','https://v2.bell-lab.com.evil.com/solidworks/model?id=1','http://v2.bell-lab.com/solidworks/model?id=1',''])assert.equal(p(u),null,u)
 assert.equal(ctx.url({kind:'assembly',id:'7'}),'https://v2.bell-lab.com/assembly/model?id=7')
 for(const v of [{kind:'part',id:'1/../x'},{kind:'part'},{kind:'partList',id:'1'},{kind:'x',id:'1'}])assert.throws(()=>ctx.url(v))
 const a='a'.repeat(24),b='b'.repeat(24)
 assert.deepEqual(plain(ctx.doc(`https://cad-aps2.crowncad.com/cad/workspace/p/${a}/d/${b}?token=s`)),{project:a,document:b})
 assert.equal(ctx.doc(`https://other.com/cad/workspace/p/${a}/d/${b}`),null)
})
// 使用模型创建 (Ant Design Vue): one radio per row, a sheet size list, and a page size list of the same kind.
function sourcePage(names,opts={}){
 const log={create:0,search:0},body=h('body'),field=new Input({placeholder:'请输入文件名称'}),table=h('table')
 const value=h('div',{cls:'ant-select-selection-selected-value'},'A0'),menu=h('ul')
 for(const s of ['A0','A1','A2','A3','A4','A4竖版'])menu.add(h('li',{cls:'ant-select-dropdown-menu-item',on:()=>{value.childNodes=[{nodeType:3,nodeValue:opts.stuck?'A0':s}];menu.remove()}},s))
 const dots=[]
 for(const n of names){
  const dot=new Input({type:'radio',on:()=>{for(const d of dots)d.checked=false;dot.checked=true}})
  dots.push(dot);table.add(h('tr',{},h('td',{},dot),h('td',{},n),h('td',{},link('查看'))))
 }
 body.add(h('div',{attrs:{role:'tab','aria-selected':opts.tab||'true'}},'三维设计模型')).add(field)
 body.add(btn('查 询',()=>{log.search++;for(const r of [...table.children])if(!r.textContent.includes(field.value))r.remove()}))
 body.add(h('div',{cls:'ant-select-selection ant-select-selection--single',on:()=>body.add(menu)},value)).add(table)
 body.add(h('div',{cls:'ant-select-selection ant-select-selection--single'},'8 条/页')).add(btn('创 建',()=>log.create++))
 return {body,log,dots}
}
test('a drawing is made from one exact part and sheet, once',async()=>{
 const p=sourcePage(['件-1','件-10','件-2']),run=shell(p.body).at('drawingSourceList')
 assert.deepEqual(plain(await run('sourcePrepare',{name:'件-1',sheet:'A3'})).sheet,'A3')
 assert.deepEqual(p.dots.map(d=>!!d.checked),[true,false,false])
 await run('sourceConfirm',{name:'件-1'})
 await assert.rejects(run('sourceConfirm',{name:'件-1'}),/没有待确认/)
 assert.equal(p.log.create,1)
})
test('a drawing is not made after a doubt',async()=>{
 const fast=()=>{let t=0;return {Date:{now:()=>t+=500}}}
 for(const [names,opts,kw,why] of [[['件'],{},{name:'无',sheet:'A3'},/没有找到/],[['件','件'],{},{name:'件',sheet:'A3'},/匹配数量 2/],[['件'],{stuck:true},{name:'件',sheet:'A3'},/图幅未选中/],[['件'],{},{name:'件',sheet:'B5'},/图幅无效/],[['件'],{tab:'false'},{name:'件',sheet:'A3'},/三维设计模型/]]){
  const p=sourcePage(names,opts),run=shell(p.body,fast()).at('drawingSourceList')
  await assert.rejects(run('sourcePrepare',kw),why)
  await assert.rejects(run('sourceConfirm',{name:kw.name}),/没有待确认/)
  assert.equal(p.log.create,0)
 }
 const p=sourcePage(['件','乙件']),run=shell(p.body).at('drawingSourceList')
 await run('sourcePrepare',{name:'件',sheet:'A0'})
 p.dots[0].checked=false;p.dots[1].checked=true
 await assert.rejects(run('sourceConfirm',{name:'件'}),/选择已变化/)
 assert.equal(p.log.create,0)
 await assert.rejects(shell(p.body).at('partList')('sourcePrepare',{name:'件',sheet:'A3'}),/不支持/)
})
test('a result is offered again until the worker takes it',async()=>{
 for(const [answers,ok,n] of [[[true],true,1],[[null,'throw',true],true,3],[[null,null,null,null,true],false,4]]){
  const seen=[],a=[...answers]
  const ctx={URL,setTimeout:f=>setImmediate(f),chrome:{runtime:{id:'x',sendMessage:async m=>{seen.push(plain(m));const v=a.shift();if(v==='throw')throw Error('gone');return v}}}}
  vm.createContext(ctx);vm.runInContext(read('pages.js')+';this.done=cbDone',ctx)
  assert.equal(await ctx.done('7',{ok:true}),ok)
  assert.equal(seen.length,n)
  assert.ok(seen.every(m=>m.route==='done/7'&&m.result.ok))
 }
})
test('a job fits only its own page',()=>{
 const {ctx}=shell(h('body')),have={surface:'cad',page:{kind:'part',id:'1'},document:'d1'}
 assert.ok(ctx.fits({surface:'cad',kind:'part',id:'1'},have))
 assert.ok(ctx.fits({surface:'cad',kind:'part',id:'1',document:'d1'},have))
 for(const w of [undefined,{},{kind:'part',id:'1'},{surface:'cad',kind:'part',id:'2'},{surface:'cad',kind:'assembly',id:'1'},{surface:'shell',kind:'part',id:'1'},{surface:'cad',kind:'part',id:'1',document:'d2'}])assert.ok(!ctx.fits(w,have))
})
test('create: fills one dialog and confirms once',async()=>{
 const p=listPage(['旧件','旧件-10']),run=shell(p.body).at('partList')
 const f=await run('files',{names:['旧件','新件']})
 assert.deepEqual(plain(f.counts),{'旧件':1,'新件':0});assert.equal(f.rows,2)
 await run('createPrepare',{name:'新件'})
 assert.equal(p.field.value,'新件');assert.equal(p.log.confirm,0)
 await assert.rejects(run('createConfirm',{name:'别的'}))
 await run('createConfirm',{name:'新件'})
 await assert.rejects(run('createConfirm',{name:'新件'}),/没有待确认/)
 await assert.rejects(run('createPrepare',{name:'新件'}),/已有打开/)
 assert.equal(p.log.confirm,1);assert.equal(p.log.create,1);assert.equal(p.log.forbidden,0)
})
test('create: refuses existing names, bad names, changed or unknown dialogs',async()=>{
 const p=listPage(['件']),run=shell(p.body).at('partList')
 await assert.rejects(run('createPrepare',{name:'件'}),/同名/)
 for(const name of ['a/b','a"b','删除','',' x','x'.repeat(49),'a:b'])await assert.rejects(run('createPrepare',{name}),/名称无效/)
 await run('createPrepare',{name:'新'})
 p.field.value='改'
 await assert.rejects(run('createConfirm',{name:'新'}),/已变化/)
 const q=listPage([],{extraField:true})
 await assert.rejects(shell(q.body).at('partList')('createPrepare',{name:'新'}),/匹配数量 2/)
 assert.equal(p.log.confirm+q.log.confirm,0)
})
test('open: exact unique name, never a neighbouring action',async()=>{
 const p=listPage(['件-1','件-10','双','双']),run=shell(p.body).at('partList')
 await run('open',{name:'件-1',by:'edit'})
 assert.deepEqual(p.log.opened,['件-1'])
 await assert.rejects(run('open',{name:'双',by:'edit'}),/匹配数量 2/)
 await assert.rejects(run('open',{name:'无',by:'edit'}),/匹配数量 0/)
 await assert.rejects(run('open',{name:'件-1',by:'删除'}),/打开方式/)
 assert.equal(p.log.forbidden,0)
})
test('library: quantity 1 for exact names, one confirm',async()=>{
 const p=libraryPage([['圆柱-1'],['法兰-1'],['法兰-10'],['1111']]),run=shell(p.body).at('assembly','5'),names=['圆柱-1','法兰-1']
 const first=await run('libraryOpen')
 assert.deepEqual(plain(first.cards.map(c=>c.quantity)),[0,0,0,0])
 await assert.rejects(run('libraryConfirm',{names}),/数量不是 1/)
 await run('librarySet',{names})
 const again=await run('librarySet',{names})
 assert.deepEqual(plain(again.cards.map(c=>c.quantity)),[1,1,0,0])
 await run('libraryConfirm',{names})
 await assert.rejects(run('libraryConfirm',{names}),/不重复提交/)
 assert.equal(p.log.confirm,1)
})
test('library: duplicates, foreign quantities and stuck counters are refused',async()=>{
 const go=async(files,names,opts)=>{const p=libraryPage(files,opts),run=shell(p.body,{Date:{now:(()=>{let t=0;return()=>t+=50})()}}).at('assembly','5');await run('libraryOpen');await assert.rejects(run('librarySet',{names}));assert.equal(p.log.confirm,0)}
 await go([['件'],['件']],['件'])
 await go([['件'],['别',2]],['件'])
 await go([['件',2]],['件'])
 await go([['件']],['缺'])
 await go([['件']],['件'],{stuck:true})
 await go([['件']],['件','件'])
})
test('library: cancel closes without a confirm, and reopening allows a new one',async()=>{
 const p=libraryPage([['件']]),run=shell(p.body).at('assembly','5')
 await run('libraryOpen');await run('cancel')
 assert.equal((await run('library')).open,false)
 await assert.rejects(run('libraryConfirm',{names:['件']}),/未打开/)
 assert.equal(p.log.confirm,0)
})
test('an open library dialog allows a page reload only after its confirm',async()=>{
 const p=libraryPage([['件']]),run=shell(p.body).at('assembly','5')
 await run('libraryOpen');await run('librarySet',{names:['件']})
 await assert.rejects(run('reload'),/已有打开/)
 await run('libraryConfirm',{names:['件']})
 assert.equal((await run('status')).open,true)
 assert.equal((await run('reload')).go,'reload')
})
test('operations are fixed and tied to their page kind',async()=>{
 const p=listPage(['件']),{at}=shell(p.body)
 for(const op of ['eval','constructor','__proto__','delete'])await assert.rejects(at('partList')(op),/未开放/)
 await assert.rejects(at('partList')('libraryOpen'),/不支持/)
 await assert.rejects(at('part','1')('createPrepare',{name:'新'}),/不支持/)
 await assert.rejects(at('partList')('reload'),/不支持/)
 assert.deepEqual(plain((await at('partList')('goto',{to:{kind:'part',id:'3'}})).go),{kind:'part',id:'3'})
 await assert.rejects(at('partList')('goto',{to:{kind:'part',id:'https://x'}}))
})

// Background clock: frames and size notices for a hidden CAD page only
function clockPage(){
 let on,t=0
 const doc={hidden:true,addEventListener:(n,f)=>{on=f}}
 class HTMLElement{constructor(w,h){this.w=w;this.h=h;this.isConnected=true}get offsetWidth(){return this.w}get offsetHeight(){return this.h}get clientWidth(){return this.w}get clientHeight(){return this.h}getClientRects(){return this.w||this.h?[1]:[]}}
 const made=[]
 class ResizeObserver{constructor(f){this.f=f;made.push(this);this.els=new Set()}observe(e){this.els.add(e)}unobserve(e){this.els.delete(e)}disconnect(){this.els.clear()}}
 const frames=[]
 const ctx={document:doc,HTMLElement,ResizeObserver,DOMRectReadOnly:class{constructor(x,y,width,height){Object.assign(this,{x,y,width,height})}},WeakRef,Map,Set,Array,Number,Math,parseFloat,console,
  devicePixelRatio:2,performance:{now:()=>t},getComputedStyle:()=>({display:'block',paddingLeft:'3px',paddingTop:'0px',paddingRight:'3px',paddingBottom:'0px'}),
  requestAnimationFrame:f=>frames.push(f),cancelAnimationFrame:()=>{},location:{origin:'https://cad-aps2.crowncad.com',pathname:`/cad/workspace/p/${'a'.repeat(24)}/d/${'b'.repeat(24)}`,ancestorOrigins:['https://v2.bell-lab.com']}}
 ctx.window=ctx
 vm.createContext(ctx);vm.runInContext(read('frames-main.js'),ctx)
 return {ctx,doc,made,HTMLElement,pulse:(ms=200)=>{t+=ms;on()}}
}
test('a hidden page still learns the sizes of its lists, once per change',()=>{
 const p=clockPage(),got=[],list=new p.HTMLElement(100,40),gone=new p.HTMLElement(5,5)
 const o=new p.ctx.ResizeObserver(function(entries,me){assert.equal(me,o);assert.equal(this,o);got.push(...entries.map(e=>[e.target,e.contentRect.width,e.contentRect.height,e.borderBoxSize[0].inlineSize]))})
 o.observe(list);o.observe(gone);o.unobserve(gone)
 p.pulse();p.pulse()
 assert.deepEqual(got,[[list,94,40,100]])
 list.h=70;p.pulse()
 assert.deepEqual(got[1],[list,94,70,100])
 list.w=list.h=0;p.pulse();p.pulse()
 assert.equal(got.length,3);assert.equal(got[2][1],0)
 o.disconnect();list.w=9;p.pulse()
 assert.equal(got.length,3)
})
test('a visible page is left to the browser',()=>{
 const p=clockPage(),got=[],e=new p.HTMLElement(10,10),o=new p.ctx.ResizeObserver(x=>got.push(...x))
 o.observe(e);p.doc.hidden=false;p.pulse()
 assert.equal(got.length,0)
 // What the browser itself reported is not repeated when the page goes to the background.
 p.made[0].f([{target:e}],p.made[0]);p.doc.hidden=true;p.pulse()
 assert.equal(got.length,1)
 let ran=0;p.ctx.requestAnimationFrame(()=>ran++);p.pulse()
 assert.equal(ran,1)
 // One observer that fails does not stop the others.
 const bad=new p.ctx.ResizeObserver(()=>{throw Error('x')}),e2=new p.HTMLElement(3,3);bad.observe(e2)
 p.ctx.console={error:()=>{}};e.h=11;p.pulse()
 assert.equal(got.length,2)
})

// Worker
function worker({url,answer=()=>true,next,control,lost}){
 let listener,installed,time=0
 const reloads=[]
 const posts=[],state={url}
 const ctx={URL,Object,Promise,Error,JSON,Number,AbortSignal:{timeout:()=>null},Date:{now:()=>time},
  setTimeout:(f,ms)=>{setImmediate(()=>{time+=ms;f()})},importScripts:()=>{},KEY:'k',
  fetch:async(u,o)=>{const route=u.split('18763/')[1],body=JSON.parse(o.body);posts.push([route,body]);time+=100;return {ok:!(lost&&route.startsWith('done/')),json:async()=>route==='next'?next(body,state):route==='worker'?control?.(body):null}},
  crypto:{randomUUID:()=>'33333333-3333-3333-3333-333333333333'},
  chrome:{runtime:{id:'x',getManifest:()=>({version:'9.8.7'}),reload:()=>reloads.push(1),onInstalled:{addListener:f=>{installed=f}},onMessage:{addListener:f=>{listener=f}}},tabs:{get:async()=>({url:state.url}),sendMessage:async(t,m)=>answer(m)?m.ping:undefined}}}
 vm.createContext(ctx)
 vm.runInContext(read('pages.js')+read('worker.js'),ctx)
 const a='a'.repeat(24),b='b'.repeat(24),me='11111111-1111-1111-1111-111111111111'
 const sender={id:'x',tab:{id:1},frameId:3,documentId:'D',url:`https://cad-aps2.crowncad.com/cad/workspace/p/${a}/d/${b}?token=secret`}
 const send=(m,s=sender)=>new Promise(r=>{if(listener(m,s,r)!==true)r('ignored')})
 return {posts,state,send,reloads,install:()=>installed(),sender,poll:{route:'next',instance:me,document:b,project:a}}
}
const part='https://v2.bell-lab.com/solidworks/model?id=12'
const job=page=>({id:'22222222-2222-2222-2222-222222222222',page})
test('worker reports the page and delivers a matching job',async()=>{
 const w=worker({url:part,next:()=>job({surface:'cad',kind:'part',id:'12'})})
 assert.equal((await w.send(w.poll)).id,job().id)
 assert.deepEqual(plain(w.posts[0][1].page),{kind:'part',id:'12'})
 assert.ok(!JSON.stringify(w.posts).includes('secret')&&!JSON.stringify(w.posts).includes('http'))
})
test('worker returns a job whose page is wrong, has changed, or is gone',async()=>{
 const wrong=worker({url:part,next:()=>job({surface:'cad',kind:'part',id:'13'})})
 const none=worker({url:part,next:()=>job(undefined)})
 const moved=worker({url:part,next:(b,s)=>{s.url='https://v2.bell-lab.com/solidworks/index';return job({surface:'cad',kind:'part',id:'12'})}})
 const gone=worker({url:part,answer:()=>false,next:()=>job({surface:'cad',kind:'part',id:'12'})})
 for(const w of [wrong,none,moved,gone]){
  assert.equal(await w.send(w.poll),null)
  assert.equal(w.posts.at(-1)[0],'return/'+job().id)
 }
})
test('worker ignores pages and frames outside Bell',async()=>{
 const w=worker({url:'https://v2.bell-lab.com/user',next:()=>job({surface:'cad',kind:'part',id:'12'})})
 assert.equal(await w.send(w.poll),null)
 assert.equal(await w.send(w.poll,{...w.sender,url:'https://evil.com/'}),'ignored')
 assert.equal(await w.send({...w.poll,document:'x'}),'ignored')
 assert.equal(w.posts.length,0)
})

test('create ignores the drawing link of every row',async()=>{
 const p=listPage(['a','b','c']),run=shell(p.body).at('partList')
 await run('createPrepare',{name:'新'})
 assert.deepEqual([p.log.create,p.log.forbidden],[1,0])
 const q=listPage(['a','b'],{noButton:true})
 await assert.rejects(shell(q.body).at('partList')('createPrepare',{name:'新'}),/匹配数量 0/)
 const one=listPage(['a'],{noButton:true})
 await assert.rejects(shell(one.body).at('partList')('createPrepare',{name:'新'}),/匹配数量 0/)
 assert.equal(q.log.forbidden+one.log.forbidden,0)
})
test('only a turning spinner counts, not the wrapper Ant Design keeps on the page',async()=>{
 const {body}=listPage(['a']),run=shell(body).at('partList')
 body.add(h('div',{cls:'ant-spin-nested-loading'},h('div',{cls:'ant-spin-container'},'x')))
 assert.equal((await run('status')).spinning,false)
 body.add(h('div',{cls:'ant-spin ant-spin-spinning'}))
 assert.equal((await run('status')).spinning,true)
})
test('pagination: next page only while it is enabled',async()=>{
 const p=listPage(['a'],{more:true}),q=listPage(['a'])
 assert.equal((await shell(p.body).at('partList')('files',{names:['b']})).more,true)
 await shell(p.body).at('partList')('nextPage')
 assert.equal(p.log.next,1)
 assert.equal((await shell(q.body).at('partList')('files',{names:['b']})).more,false)
 await assert.rejects(shell(q.body).at('partList')('nextPage'))
})
const reload=(kw={})=>({action:'reloadExtension',id:'44444444-4444-4444-4444-444444444444',expires:1e9,...kw})
test('worker reports its version and reloads once, after the receipt',async()=>{
 let n=0
 const w=worker({url:part,control:()=>n++?null:reload()})
 await w.install()
 assert.deepEqual(plain(w.posts[0]),['worker',{version:'9.8.7',worker:'33333333-3333-3333-3333-333333333333'}])
 assert.equal(w.posts[1][0],'done/'+reload().id)
 assert.equal(w.reloads.length,1)
})
test('worker does not reload on an expired, malformed or unconfirmed job',async()=>{
 for(const o of [{control:()=>reload({expires:-1})},{control:()=>reload({expires:undefined})},{control:()=>reload({id:'x'})},{control:()=>reload({action:'other'})},{control:()=>reload(),lost:true},{control:()=>null}]){
  const w=worker({url:part,...o});await w.install();assert.equal(w.reloads.length,0)
 }
})
test('pages cannot request a reload',async()=>{
 const w=worker({url:part,next:()=>null,control:()=>null})
 const top={...w.sender,frameId:0,url:part}
 for(const s of [w.sender,top])for(const m of [{route:'worker'},{route:'worker',action:'reloadExtension'},{route:'control'},reload(),{route:'reloadExtension'}])assert.equal(await w.send(m,s),'ignored')
 // A reload job on the page route has no page, so it is handed back, not run.
 const v=worker({url:part,next:()=>reload(),control:()=>null})
 assert.equal(await v.send(v.poll),null)
 assert.equal(v.posts.at(-1)[0],'return/'+reload().id)
 assert.equal(w.reloads.length+v.reloads.length,0)
 for(const f of ['client.js','bell-host.js','bell-shell.js','ops.js','native.js','macro.js','pages.js'])assert.ok(!/reloadExtension|runtime\.reload/.test(read(f)),f)
})
