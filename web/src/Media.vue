<script setup>
import {computed,ref,onMounted,onUnmounted,watch} from 'vue'
import {FileUp,ScanLine,ImagePlus,Video,Trash2,ChevronRight,LoaderCircle,ScanText,Clock3} from 'lucide-vue-next'
import {api,titles,pct} from './state'
import Mail from './Mail.vue'
import sampleImage from './examples/notice.png'
import sampleVideo from './examples/notice.mp4'
const props=defineProps({kind:String,speech:Boolean,remote:Boolean})
const video=props.kind==='video'
const upload=ref(),player=ref(),url=ref(''),file=ref(),busy=ref(false),phase=ref(''),progress=ref(0),error=ref('')
const data=ref(null),selected=ref(-1),analysis=ref(null),analyzing=ref(false),mail=ref(false),speech=ref(props.speech)
const rows=computed(()=>data.value?.rows||[])
const full=computed(()=>rows.value.map(r=>r.text).join('\n'))
const picked=computed(()=>rows.value[selected.value])
const target=computed(()=>selected.value<0?full.value:picked.value?.context||picked.value?.text||'')
const length=computed(()=>Array.from(target.value).length)
const clock=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')
let job,serial=0,seq=0,controller
watch([selected,full],()=>{analysis.value=null;seq++;analyzing.value=false;error.value='';mail.value=false},{flush:'sync'})
watch(()=>props.speech,v=>speech.value=v)
async function request(path,options){
  const res=await fetch('/api/v1/jobs'+path,options)
  if(res.status===401)window.dispatchEvent(new Event('session-expired'))
  const value=await res.json()
  if(!res.ok)throw Error(typeof value.detail==='string'?value.detail:'任务请求失败。')
  return value
}
function discard(j){
  if(j)fetch('/api/v1/jobs/'+j.id,{method:'DELETE',headers:{'X-Job-Token':j.token},keepalive:true}).catch(()=>{})
}
function clear(){
  serial++;seq++;controller?.abort();discard(job);job=null
  if(url.value)URL.revokeObjectURL(url.value)
  url.value='';file.value=null;error.value='';data.value=null;busy.value=false;analyzing.value=false
  analysis.value=null;mail.value=false;selected.value=-1
}
function choose(f){
  if(!f)return
  clear()
  if(f.size>(video?100:10)*1024**2||!f.size){error.value='文件为空或超过大小限制。';return}
  if(!(video?/^video\/(mp4|webm)$/:/^image\/(jpeg|png|webp)$/).test(f.type)){error.value='请选择支持的文件格式。';return}
  file.value=f;url.value=URL.createObjectURL(f)
}
async function example(){
  const id=serial
  try{
    const res=await fetch(video?sampleVideo:sampleImage)
    if(!res.ok)throw Error()
    const blob=await res.blob()
    if(id===serial)choose(new File([blob],video?'集合通知 · 合成语音示例.mp4':'集合通知 · 示例.png',{type:video?'video/mp4':'image/png'}))
  }catch{error.value='示例文件加载失败。'}
}
function paste(e){
  if(video)return
  const f=[...e.clipboardData.files].find(f=>f.type.startsWith('image/'))
  if(f){e.preventDefault();choose(f)}
}
onMounted(()=>window.addEventListener('paste',paste))
onUnmounted(()=>{window.removeEventListener('paste',paste);clear()})
async function process(){
  const id=++serial
  let local
  selected.value=-1;analysis.value=null;mail.value=false;data.value=null;busy.value=true;error.value='';phase.value='正在提交文件';progress.value=1
  controller=new AbortController()
  const signal=controller.signal
  try{
    local=await request('',{method:'POST',body:file.value,signal,headers:{'X-Media-Kind':props.kind,'X-Speech':speech.value?'1':'0'}})
    if(id!==serial)return
    job=local
    while(id===serial){
      const r=await request('/'+local.id,{signal,headers:{'X-Job-Token':local.token}})
      if(id!==serial)return
      if(r.status==='done'){
        data.value=r.result
        if(!video&&Array.from(full.value).length>3000)selected.value=0
        return
      }
      if(r.status==='error')throw Error(r.message)
      phase.value=r.phase;progress.value=r.progress
      await new Promise(resolve=>setTimeout(resolve,550))
    }
  }catch(e){if(id===serial)error.value=e instanceof TypeError?'服务连接中断，请重试。':e.message}
  finally{
    discard(local)
    if(id===serial){job=null;busy.value=false}
  }
}
function focus(i){
  selected.value=i
  if(video&&i>=0&&player.value)player.value.currentTime=rows.value[i].start
}
async function analyze(){
  const id=++seq
  error.value='';analyzing.value=true;analysis.value=null
  try{
    const result=await api('analyze',{text:target.value,mode:video?'rumor':'both'})
    if(id===seq)analysis.value=result
  }catch(e){if(id===seq)error.value=e.message}
  finally{if(id===seq)analyzing.value=false}
}
function locate(piece){
  if(selected.value>=0){focus(selected.value);return}
  let offset=0
  const i=rows.value.findIndex(r=>{
    offset+=Array.from(r.text).length+1
    return piece.start<offset
  })
  if(i>=0)focus(i)
}
</script>

<template>
<div class="workspace extra media">
  <section class="panel editor" @dragover.prevent @drop.prevent="choose($event.dataTransfer.files[0])">
    <div class="panel-head">
      <h2><span class="heading-icon"><component :is="video?Video:ImagePlus" :size="18"/></span>{{video?'视频内容':'图片内容'}}</h2>
      <div class="tools"><button class="tool" @click="example">载入示例</button><i/><button class="tool" @click="upload.click()"><FileUp :size="16"/>{{file?'更换文件':'选择文件'}}</button></div>
      <input type="file" hidden ref="upload" :accept="video?'video/mp4,video/webm':'image/png,image/jpeg,image/webp'" @change="choose($event.target.files[0]);$event.target.value=''">
    </div>
    <button v-if="!file" class="drop" @click="upload.click()">
      <span class="blank-icon"><component :is="video?Video:ImagePlus" :size="30"/></span>
      <b>{{video?'点击或拖入短视频':'点击、拖入或粘贴截图'}}</b>
      <small>{{video?'MP4 / WebM · 100 MB 内 · 3 分钟内 · 1080p':'PNG / JPG / WebP · 10 MB 内 · 2,000 万像素以内'}}</small>
    </button>
    <template v-else>
      <video v-if="video" ref="player" :src="url" controls playsinline preload="metadata"></video>
      <div v-else class="preview">
        <img :src="url" alt="待检测图片">
        <svg v-if="data" viewBox="0 0 1000 1000" preserveAspectRatio="none">
          <polygon v-for="(row,i) in rows" :key="i" :class="{chosen:i===selected,weak:row.confidence<.85}" :points="row.box.map(([x,y])=>[x*1000,y*1000].join(',')).join(' ')" @click="focus(i)"/>
        </svg>
      </div>
      <div class="file-info"><small>{{file.name}}</small><button class="tool" @click="clear"><Trash2 :size="15"/>{{busy?'取消任务':'移除'}}</button></div>
    </template>
    <label class="speak" v-if="video"><input type="checkbox" v-model="speech" :disabled="!props.speech||busy">中文语音转写{{props.speech?' · Whisper Base':'（模型未安装）'}}</label>
    <small>仅检查{{video?'字幕、语音和抽样画面中的文字':'图片中的文字'}}，不鉴别画面真伪。{{remote?'文件将提交至当前服务器。':''}}</small>
    <div class="actions"><button class="primary" :disabled="!file||busy||analyzing" @click="process"><LoaderCircle v-if="busy" class="spin" :size="18"/><ScanLine v-else :size="18"/>{{busy?phase:video?'分析视频':'识别图片文字'}}</button></div>
    <progress v-if="busy" :value="progress" max="100"></progress>
    <p class="error" v-if="error" role="alert">{{error}}</p>
  </section>
  <section class="panel overview">
    <div class="panel-head"><h2><span class="heading-icon"><component :is="video?Clock3:ScanText" :size="18"/></span>{{video?'内容时间轴':'识别与校对'}}</h2>
      <button v-if="selected>=0&&!video" class="link" @click="focus(-1)">使用全文</button></div>
    <small v-if="video&&data">{{clock(data.duration)}} · 抽样 {{data.samples}} 次 · {{rows.length}} 条内容。{{data.notes.join(' · ')}}</small>
    <div v-if="!rows.length" class="blank">
      <div class="blank-icon"><LoaderCircle v-if="busy" class="spin" :size="28"/><ScanText v-else :size="30"/></div>
      <h3>{{busy?phase:data?'未识别到可分析文字':'等待提取内容'}}</h3>
      <p>{{video?'点击时间轴可定位原视频，查看对应文本的微博谣言倾向。':'识别后可点击原图或文字行进行校对，再开始检测。'}}</p>
    </div>
    <template v-else>
      <small v-if="!video">{{rows.length}} 行 · 点击原图框选单行，直接编辑可校正。橙色标记表示建议核对。</small>
      <div class="rows">
        <div v-for="(r,i) in rows" :key="i" :class="['line',{active:selected===i}]">
          <button v-if="video" class="moment" @click="focus(i)">
            <b>{{clock(r.start)}} – {{clock(r.end)}}　{{r.source}}</b><span>{{r.text}}</span>
            <small :class="{warning:r.risk?.positive}">{{r.risk?(r.context?'含上下文 · ':'')+'微博风险倾向 '+pct(r.risk.score)+' · '+(r.risk.positive?'建议复核':'低于阈值'):'信息不足或未评分'}}</small>
          </button>
          <template v-else><button @click="focus(i)" :class="{warning:r.confidence<.85}" :title="'原始 OCR 置信度 '+pct(r.confidence)">{{i+1}}<small>{{pct(r.confidence)}}</small></button>
          <textarea v-model="r.text" :aria-label="'校对第 '+(i+1)+' 行'" rows="1"></textarea></template>
        </div>
      </div>
      <div v-if="!video||selected>=0">
        <div class="file-info"><small>{{selected<0?'全文':video?(picked?.context?'片段与相邻内容':'选中片段'):'第 '+(selected+1)+' 行'}} · {{length}} 字符</small><button v-if="!video" class="link" @click="mail=!mail">{{mail?'收起邮件筛查':'按邮件截图筛查'}}<ChevronRight :size="15"/></button></div>
        <p v-if="picked?.context" class="advice">{{picked.context}}</p>
        <small v-if="video&&!picked?.risk">当前片段未评分。请结合原视频上下文复核。</small>
        <small v-if="length>3000">全文超过 3,000 字符，请选择单行检测。</small>
        <div class="actions"><button class="primary" :disabled="analyzing||length>3000||!target.trim()||(video&&!picked?.risk)" @click="analyze">{{analyzing?'分析中…':video?'解释该片段风险':'检测所选文字'}}</button></div>
      </div>
    </template>
  </section>
</div>
<Mail v-if="mail" :initial="target" class="follow"/>
<section class="panel media-result extra" v-if="analysis">
  <h2>文字检测结果</h2>
  <div class="mail-level"><div v-for="(s,k) in analysis.summary" :key="k" :class="k">{{titles[k]}}<b>{{pct(s.score)}}</b>{{s.positive?'超过':'未超过'}}阈值 {{pct(s.cutoff)}}</div></div>
  <p class="annotated"><template v-for="(t,i) in analysis.tokens" :key="i"><span v-if="t.index==null">{{t.text}}</span><button class="fragment ai" v-else @click="locate(analysis.pieces[t.index])">{{t.text}}</button></template></p>
  <small>点击高亮可定位原文。下方为移除对应片段后，所在段的分数变化。</small>
  <div v-for="p in analysis.pieces" :key="p.start" class="evidence"><b>{{p.text}}</b><p v-for="(v,k) in p.delta" :key="k">{{titles[k]}}　{{pct(analysis.blocks[p.block].scores[k])}} → {{pct(analysis.blocks[p.block].scores[k]-v)}}</p></div>
</section>
</template>
