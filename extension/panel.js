const $=id=>document.getElementById(id)
const show=s=>$('status').textContent=s
const pct=n=>(n*100).toFixed(1)+'%'
let mode='text', token='', links=[], seq=0, windowId
async function api(path,data){
  const res=await fetch('http://127.0.0.1:8765/api/'+path,{
    method:'POST',redirect:'error',credentials:'omit',
    headers:{'Content-Type':'application/json','x-zhiwei-extension':chrome.runtime.id,'x-zhiwei-token':token},
    body:JSON.stringify(data)
  }).catch(()=>{throw Error('请先在本机启动知微检测平台。')})
  const result=await res.json()
  if(res.status===403)$('pair').open=true
  if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'请检查输入长度或服务版本。')
  return result
}
function reset(){
  seq++;show('');$('results').replaceChildren();$('run').disabled=false
}
function clear(){
  reset()
  for(const k of ['sender','subject','draft'])$(k).value=''
  links=[];$('links').textContent=''
}
function select(k){
  reset()
  mode=k
  for(const name of ['text','mail'])$(name).classList.toggle('active',k===name)
  $('fields').hidden=k!=='mail'
  $('article').hidden=k!=='text'
  $('extract').hidden=k==='mail'?false:true
  $('links').hidden=k!=='mail'
  $('scope').textContent=k==='mail'?'规则筛查 · 最多 20,000 字符。仅检查上方预览中的字段。':'AI 生成与微博谣言倾向 · 4 至 3,000 字符'
}
function card(title,parts){
  const box=document.createElement('section')
  const h=document.createElement('b');h.textContent=title;box.append(h)
  for(const s of parts){
    const p=document.createElement('p');p.textContent=s;box.append(p)
  }
  $('results').append(box)
}
async function run(){
  reset()
  if(!token){$('pair').open=true;show('请先连接本机服务，配对后点击开始检测。');return}
  const text=$('draft').value
  if(!text.trim()||Array.from(text).length>(mode==='mail'?20000:3000)){show('请检查输入长度，分段后再检测。');return}
  const id=seq
  $('run').disabled=true;show('本机正在分析…')
  try{
    const r=mode==='mail'?await api('v1/mail/analyze',{text,links,sender:$('sender').value,subject:$('subject').value}):await api('analyze',{text})
    if(id!==seq)return
    show('')
    if(mode==='mail'){
      card('钓鱼风险 · '+r.phishing,[r.marketing,r.advice])
      card('筛查依据',r.evidence.map(e=>e.label+' · '+e.excerpt).concat('未检查 · '+r.unchecked.join('、')))
    }else{
      for(const [k,s] of Object.entries(r.summary)){
        const title=k==='ai'?'AI 生成倾向':'微博谣言风险'
        const key=r.pieces.slice().sort((a,b)=>Math.abs(b.delta[k])-Math.abs(a.delta[k]))[0]
        card(title+'  '+pct(s.score),[(s.positive?'超过':'未超过')+'判定阈值 '+pct(s.cutoff),
          key&&Math.abs(key.delta[k])>=.00005?'敏感片段「'+key.text+'」\n移除后该段得分变化 '+(-100*key.delta[k]).toFixed(2)+' 个百分点':'暂无明显影响片段'])
      }
      show('模型倾向仅供参考，不能证明写作来源或事实真伪。')
    }
  }catch(e){if(seq===id)show(e.message)}
  finally{if(seq===id)$('run').disabled=false}
}
// This function runs only on explicit request, in the current tab's isolated world.
function gmailPreview(){
  if(location.hostname!=='mail.google.com')return null
  const list=[...document.querySelectorAll('div.a3s')].filter(el=>el.getClientRects().length)
  if(list.length!==1)return null
  const msg=list[0], sender=msg.closest('.adn')?.querySelector('span[email]')?.getAttribute('email')||''
  const copy=msg.cloneNode(true)
  copy.querySelectorAll('.gmail_quote,.gmail_signature,blockquote,script,style,[hidden],[style*="display: none"],[style*="display:none"]').forEach(e=>e.remove())
  const links=[...copy.querySelectorAll('a[href]')].filter(a=>/^https?:\/\//i.test(a.getAttribute('href'))).map(a=>{
    const u=new URL(a.href)
    return {label:a.textContent.trim().slice(0,500),href:u.origin}
  })
  copy.querySelectorAll('br,div,p,li').forEach(e=>e.append('\n'))
  return {text:copy.textContent.trim(),subject:document.querySelector('h2.hP')?.textContent||'',sender,links}
}
function articlePreview(){
  if(!['http:','https:'].includes(location.protocol)||location.hostname==='mail.google.com')return null
  const article=document.querySelector('article')||document.querySelector('main')
  if(!article)return null
  const text=[...article.querySelectorAll('h1,h2,p')].filter(el=>el.getClientRects().length&&
    !el.closest('nav,aside,footer,form,[contenteditable],[aria-hidden=true]')).map(el=>el.innerText.trim()).filter(Boolean).join('\n')
  return {text:text.slice(0,20001)}
}
async function preview(tabId,article=false){
  clear();select(article?'text':'mail')
  const id=seq
  try{
    const [tab]=await chrome.tabs.query({active:true,windowId})
    if(tabId && tabId!==tab.id)return
    const [res]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:article?articlePreview:gmailPreview})
    if(seq!==id)return
    const data=res.result
    if(!data?.text)throw Error()
    if(article){
      $('draft').value=data.text
      show(Array.from(data.text).length>3000?'正文超过检测上限，预览最多约两万字符。请保留所需片段后检测。':'请核对正文后点击开始检测。')
      return
    }
    $('draft').value=data.text;$('subject').value=data.subject;$('sender').value=data.sender
    links=data.links.slice(0,50)
    $('links').textContent=links.length?'前 '+links.length+' 个链接，仅提交标签与目标域名\n'+links.map(l=>l.label+' → '+l.href).join('\n'):'没有提取到可检查的链接'
    show('请核对内容和范围，确认后点击开始检测。')
  }catch{if(seq===id)show(article?'未提取到正文，可使用网页右键菜单或手动选文。':'请在 Gmail 只展开一封邮件，右键预览或重新点击插件图标。也可以直接粘贴内容。')}
}
$('connect').onclick=async()=>{
  try{
    const r=await api('v1/pair',{code:$('code').value.trim()})
    token=r.token;await chrome.storage.local.set({token});$('code').value='';$('pair').open=false
    show('配对成功，请选择内容进行检测。')
  }catch(e){show(e.message)}
}
$('forget').onclick=async()=>{clear();token='';await chrome.storage.local.remove('token');show('已移除此连接。可在工作台撤销授权。')}
$('text').onclick=()=>select('text')
$('mail').onclick=()=>select('mail')
$('extract').onclick=()=>preview()
$('article').onclick=()=>preview(null,true)
$('clear').onclick=clear
$('run').onclick=run
for(const field of ['draft','sender','subject'])$(field).oninput=()=>{
  reset()
  if(field==='draft'&&links.length){links=[];$('links').textContent='正文已修改，已移除原有链接目标。'}
}
async function init(){
  select('text')
  await chrome.storage.local.setAccessLevel({accessLevel:'TRUSTED_CONTEXTS'})
  token=(await chrome.storage.local.get('token')).token||''
  $('pair').open=!token
  windowId=(await chrome.windows.getCurrent()).id
  const key='selection'+windowId
  let handled=0
  async function take(v){
    if(!v||v.at<=handled)return
    handled=v.at
    await chrome.storage.session.remove(key)
    const [tab]=await chrome.tabs.query({active:true,windowId})
    if(tab.id!==v.tabId||Date.now()-v.at>15000)return
    if(v.mode==='gmail')return preview(v.tabId)
    if(v.mode==='article')return preview(v.tabId,true)
    clear();select(v.mode);$('draft').value=v.text
    await run()
  }
  chrome.tabs.onActivated.addListener(t=>{if(t.windowId===windowId)clear()})
  chrome.storage.onChanged.addListener((changes,area)=>{if(area==='session')take(changes[key]?.newValue)})
  await take((await chrome.storage.session.get(key))[key])
}
init()
