<script setup>
import {ref,computed,onMounted,watch} from 'vue'
import {ScanText,ChartColumn,History,CircleHelp,ChevronDown,Trash2,FileUp,FilePenLine,ListChecks,FileText,Activity,Clock3,Download,Layers3,ScanLine,LoaderCircle,LockKeyhole,Sparkles,Check,ChevronRight,ShieldCheck,X,FileSearch,Inbox,Fingerprint,ShieldAlert,ClipboardList,Info} from 'lucide-vue-next'
import logo from './mark.svg'
import Wave from './Wave.vue'
import Gauge from './Gauge.vue'
import Analysis from './Analysis.vue'
import Media from './Media.vue'
import Mail from './Mail.vue'
import Plugin from './Plugin.vue'
import {Image,Video,MailOpen,Puzzle,LogOut} from 'lucide-vue-next'
defineProps({user:Object})
const emit=defineEmits(['logout'])
const signingOut=ref(false),logoutError=ref('')
async function signOut(){
 if(signingOut.value)return
 signingOut.value=true
 try{await api('v1/auth/logout',{});emit('logout')}
 catch(e){logoutError.value=e.message}
 finally{signingOut.value=false}
}
const locationHost=location.host
import {api,samples,titles,pct,tasks,report} from './state'

const nav=[['检测工作台',ScanText],['模型表现',ChartColumn],['检测记录',History]]
const channel=ref('text')
const fullExplanation=ref(false)
const remote=ref(!['localhost','127.0.0.1'].includes(location.hostname))
const caps=ref({})
const channels=[['text','文本',FileText],['image','图片',Image],['video','视频',Video],['mail','邮件',MailOpen]]
const headings={
 text:['智能内容检测','识别 AI 生成特征和谣言风险，在「新闻核查」中查找证据。'],
 image:['图片文字检测','提取截图中的文字，校对后检测内容风险。'],
 video:['视频内容检测','分析字幕、语音和画面文字，按时间定位。'],
 mail:['邮件风险筛查','检查营销和钓鱼线索，核对可见发件信息。'],
 plugin:['浏览器插件','在 Chrome 和 Edge 中选中文字，右键快速检测。']
}
const heads=computed(()=>[
 headings[channel.value],
 ['模型表现','查看各模型在主测试集和扩展测试集上的实际表现。'],
 ['检测记录','仅保留本次页面会话中最近 20 条检测，刷新或关闭页面后自动清空。']
])
const page=ref(0),mode=ref('both'),draft=ref(samples[0].text),models=ref([]),dialog=ref(),editor=ref(),upload=ref()
const current=ref(),busy=ref(false),error=ref(''),menu=ref(''),records=ref([]),online=ref(false)
const activeModel=ref('ai')
const showExample=computed(()=>samples.some(s=>s.text===draft.value))
const data=computed(()=>current.value?.text===draft.value && current.value?.mode===mode.value?current.value.data:null)
const count=computed(()=>Array.from(draft.value).length)
const summary=computed(()=>{
 const s=data.value?.summary
 if(!s)return ''
 const ai=s.ai?.positive,rumor=s.rumor?.positive
 if(mode.value==='ai')return ai?'文本含有较明显的 AI 生成或混写特征，建议结合写作过程判断来源。':'文本更接近人工撰写样本，仅凭文本无法确认实际作者。'
 if(mode.value==='rumor')return rumor?'文本与微博谣言样本存在相似特征，建议查阅原始出处和可信报道后再传播。':'文本的谣言风险得分低于判定阈值，具体事实仍需独立核实。'
 if(rumor)return (ai?'文本呈现明显的 AI 生成特征，':'文本更接近人工撰写，')+'同时存在谣言风险。建议核实信息来源及关键陈述后再传播。'
 return (ai?'文本呈现 AI 生成或混写特征，':'文本更接近人工撰写，')+'谣言风险较低。请结合原始出处核实具体事实。'
})
const modeIcons={both:Layers3,ai:Fingerprint,rumor:ShieldAlert}
let serial=0
function close(){menu.value=''}
function toggle(k){menu.value=menu.value===k?'':k}
function go(i){page.value=i;close();window.scrollTo({top:0})}
function clear(){draft.value='';current.value=null;error.value='';editor.value?.focus()}
function loadSample(s){draft.value=s.text;close();detect()}
function restore(r){channel.value='text';draft.value=r.text;mode.value=r.mode;current.value=r;error.value='';go(0)}
function remove(r){records.value=records.value.filter(x=>x.id!==r.id)}
watch([draft,mode],()=>{error.value='';serial++;busy.value=false},{flush:'sync'})
async function detect(auto=false){
 if(busy.value)return
 close()
 if(count.value>3000||draft.value.replace(/[^\p{L}\p{N}]/gu,'').length<4){
   error.value=count.value>3000?'文本超过 3,000 字，请精简后再检测。':'请至少输入 4 个汉字、字母或数字。'
   editor.value?.focus()
   return
 }
 busy.value=true;error.value=''
 const id=++serial
 try{
   const result=await api('analyze',{text:draft.value,mode:mode.value,explanation:fullExplanation.value?'full':'auto'})
   if(id!==serial)return
   online.value=true
   const r={id,text:draft.value,mode:mode.value,data:result,time:new Date().toLocaleString('zh-CN',{hour12:false}),example:showExample.value,models:[]}
   current.value=r
   if(!auto)records.value=[current.value,...records.value].slice(0,20)
 }catch(e){
   if(id===serial){error.value=e.message;current.value=null;if(e.message.includes('连接'))online.value=false}
 }finally{
   if(id===serial)busy.value=false
 }
}
async function importFile(e){
 const file=e.target.files[0]
 e.target.value=''
 if(!file)return
 if(file.size>20000||!/\.(md|txt)$/i.test(file.name)){error.value='请选择 3,000 字以内的 TXT 或 Markdown 文本。';return}
 try{
  const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()).replace(/\r\n?/g,'\n')
  if(Array.from(text).length>3000)throw Error('文件超过 3,000 字，请分段导入。')
  draft.value=text;current.value=null;error.value='';editor.value.focus()
 }catch(e){error.value=e.message.startsWith('文件')?e.message:'读取失败，请使用 UTF-8 编码的纯文本文件。'}
}
onMounted(()=>{
 api('v1/capabilities').then(s=>{caps.value=s;remote.value=s.location==='server'}).catch(()=>{})
 api('status').then(s=>{models.value=s.models;online.value=true}).catch(()=>online.value=false)
 detect(true)
})
</script>

<template>
<div class="app" @click="close" @keydown.esc="close">
  <header class="site-head">
    <div class="wrap head-inner">
      <button class="brand" @click="channel='text';go(0)"><img :src="logo" alt=""/>知微<span>智能检测平台</span></button>
      <nav><button v-for="([name,icon],i) in nav" :key="i" :class="{active:page===i}" @click="go(i)"><component :is="icon" :size="17"/>{{name}}</button></nav>
      <div class="head-status">
        <span :class="{online}" v-if="!user"><i/>{{online?(remote?'服务器在线':'本地服务在线'):'未连接'}}</span>
        <button class="icon" aria-label="使用说明" title="使用说明" @click="dialog.showModal()"><CircleHelp :size="20"/></button>
        <div class="popup member" v-if="user" @click.stop>
          <button class="account-toggle" :aria-expanded="menu==='account'" aria-label="账户菜单" @click="toggle('account')">
            <b>{{Array.from(user.username)[0]}}</b><strong>{{user.username}}</strong><ChevronDown :size="15"/>
          </button>
          <div v-if="menu==='account'" class="dropdown account-menu">
            <div>{{user.username}}<small>@{{user.account}}</small></div>
            <button :disabled="signingOut" @click="signOut"><LogOut :size="16"/>退出登录</button>
            <p role="alert" v-if="logoutError">{{logoutError}}</p>
          </div>
        </div>
      </div>
    </div>
  </header>
  <main class="wrap">
    <div class="intro"><Wave/><h1>{{heads[page][0]}}</h1><p>{{heads[page][1]}}</p></div>
    <template v-if="page===0">
      <div class="channels">
        <button v-for="([k,name,icon]) in channels.filter(([key])=>caps[key]!==false)" :key="k" :class="{active:channel===k}" :aria-pressed="channel===k" @click="channel=k"><component :is="icon" :size="17"/>{{name}}</button>
        <button v-if="caps.extension" class="plugin-button" :class="{active:channel==='plugin'}" aria-label="浏览器插件" @click="channel='plugin'"><Puzzle :size="17"/><span>浏览器插件</span></button>
      </div>
      <p class="remote-notice" v-if="remote">服务器模式 · 提交的文字和文件将发送至 {{locationHost}}，请先移除敏感信息。</p>
      <p class="small-note" v-else-if="caps.portable"><Info :size="15"/>本地轻量版 · AI 使用混合语料 SVM，谣言风险使用微博 SVM。{{!caps.image?'图片与视频需另装媒体组件。':''}}</p>
      <Mail v-if="channel==='mail'"/>
      <Plugin v-else-if="channel==='plugin'"/>
      <Media v-else-if="channel!=='text'" :kind="channel" :key="channel" :remote="remote" :speech="!!caps.speech"/>
      <template v-else>
      <div class="workspace">
        <section class="panel editor">
          <div class="panel-head">
            <h2><span class="heading-icon"><FilePenLine :size="19"/></span>文本输入</h2>
            <div class="tools">
              <div class="popup" @click.stop>
                <button class="tool" :aria-expanded="menu==='sample'" @click="toggle('sample')"><FileText :size="16"/>示例文本<ChevronDown :size="14"/></button>
                <div class="dropdown examples" v-if="menu==='sample'">
                  <button v-for="s in samples" :key="s.name" @click="loadSample(s)">{{s.name}}<Check v-if="draft===s.text" :size="15"/></button>
                </div>
              </div>
              <i/>
              <button class="tool" @click="upload.click()"><FileUp :size="16"/>导入文本</button>
              <input ref="upload" type="file" hidden accept=".txt,.md,text/plain" @change="importFile"/>
            </div>
          </div>
          <div class="editor-box">
            <textarea ref="editor" v-model="draft" aria-label="待检测文本" placeholder="在此输入或粘贴中文文本，也可以导入 TXT 或 Markdown 文件…" spellcheck="false" @keydown.ctrl.enter.prevent="detect()" @keydown.meta.enter.prevent="detect()"></textarea>
            <div class="editor-bottom"><span v-if="showExample" class="sample-badge">虚构示例</span><span v-else class="private"><LockKeyhole :size="13"/>{{remote?'服务器处理':'仅本机处理'}}</span>
              <div><span :class="{error:count>3000}">{{count.toLocaleString()}} / 3,000</span><i/><button :disabled="!draft" @click="clear" class="tool clear"><Trash2 :size="15"/>清空</button></div>
            </div>
          </div>
          <div class="actions">
            <div class="popup" @click.stop>
              <button class="mode" @click="toggle('mode')" :aria-expanded="menu==='mode'"><component :is="modeIcons[mode]" :size="18"/>{{tasks[mode]}}<ChevronDown :size="16"/></button>
              <div class="dropdown modes" v-if="menu==='mode'"><button v-for="(name,k) in tasks" @click="mode=k;close()" :key="k" :class="{active:k===mode}"><component :is="modeIcons[k]" :size="17"/>{{name}}<Check v-if="k===mode" :size="16"/></button></div>
            </div>
            <button class="primary" :disabled="busy||!draft.trim()" @click="detect()" title="Ctrl + Enter"><LoaderCircle v-if="busy" class="spin" :size="20"/><ScanLine v-else :size="20"/>{{busy?'正在检测…':'开始检测'}}</button>
          </div>
          <label v-if="remote" class="small-note">
            <input type="checkbox" v-model="fullExplanation" :disabled="busy" />
            完整分析所有候选片段（耗时较长，不影响正文评分）
          </label>
          <div v-if="error" role="alert" class="error error-message">{{error}}</div>
        </section>
        <section class="panel overview" aria-live="polite">
          <div class="panel-head">
            <h2><span class="heading-icon"><Activity :size="20"/></span>检测结果</h2>
            <button class="tool export" :disabled="!data||busy" @click="report(current)"><Download :size="16"/>导出报告</button>
          </div>
          <template v-if="data&&!busy">
            <div class="meters">
              <Gauge v-for="(s,k) in data.summary" :key="k" :task="k" :info="s"/>
            </div>
            <div class="insight">
              <div><b><Sparkles :size="17"/>综合研判</b><span title="推理和片段分析耗时，不含模型加载">{{data.blocks.length>1?data.blocks.length+' 段加权 · ':''}}<Clock3 :size="13"/>{{data.elapsed}} ms</span></div>
              <p>{{summary}}</p>
            </div>
          </template>
          <div v-else class="blank">
            <div class="blank-icon"><LoaderCircle v-if="busy" :size="30" class="spin"/><FileSearch v-else :size="32"/></div>
            <h3>{{busy?'正在分析文本':error?'检测未完成':'等待检测'}}</h3>
            <p>{{busy?'首次载入本地模型需要一些时间，请稍候。':error?'请根据输入区提示调整后重试。':'输入文本并点击「开始检测」，在此查看结果。'}}</p>
          </div>
        </section>
      </div>
      <Analysis v-if="data&&!busy" :key="current.id" :entry="current" :models="models"/>
      </template>
    </template>
    <section v-else-if="page===1" class="panel model-page">
      <div class="panel-head"><h2><span class="heading-icon"><ListChecks :size="19"/></span>离线评测</h2>
        <div class="switch"><button v-for="(t,k) in titles" :class="{active:k===activeModel}" :key="k" @click="activeModel=k">{{t}}</button></div>
      </div>
      <p class="small-note"><Info :size="15"/>{{activeModel==='ai'?'主测试集为 5,738 条 HC3 问答，扩展集为 2,857 条多来源文本。混合模型额外使用了扩展库的训练样本。':'主测试集为 485 条 CED 微博，扩展集为 178 条 CrossFake 中文新闻。跨领域表现较弱，请勿用作一般新闻事实核查。'}}</p>
      <div class="table-scroll"><table>
        <thead><tr><th>模型名称</th><th>主测试集 Macro-F1</th><th>扩展集 Macro-F1</th><th>正类精确率</th><th>正类召回率</th></tr></thead>
        <tbody><tr v-for="m in models.filter(x=>x.task===activeModel)" :key="m.id"><td>{{m.name}} <em v-if="m.default">默认</em></td><td v-for="k in ['main','external']" :key="k"><div class="perf"><i><span :style="{width:pct(m[k])}"/></i>{{(100*m[k]).toFixed(2)}}%</div></td><td>{{pct(m.precision)}}</td><td>{{pct(m.recall)}}</td></tr></tbody>
      </table></div>
      <p class="small-note">精确率与召回率来自主测试集，阈值由验证集选定。实际表现随文本来源变化。{{remote?'':'门控与集成模型仅用于本地研究，微博新版另用 CHECKED 训练。'}}</p>
    </section>
    <section v-else class="panel history-page">
      <div class="panel-head"><h2><span class="heading-icon"><ClipboardList :size="19"/></span>本次会话 <small>{{records.length}}</small></h2><button class="tool" :disabled="!records.length" @click="records=[]"><Trash2 :size="15"/>清空记录</button></div>
      <div v-if="!records.length" class="blank"><div class="blank-icon"><Inbox :size="34"/></div><h3>暂无检测记录</h3><button class="link" @click="go(0)">去检测文本 <ChevronRight :size="16"/></button></div>
      <div v-for="r in records" class="history-row" :key="r.id">
        <button class="restore" @click="restore(r)"><b>{{r.text}}</b><small>{{r.time}} · {{tasks[r.mode]}}{{r.example?' · 示例':''}}</small></button>
        <span v-for="(s,k) in r.data.summary" :key="k" :class="k">{{titles[k]}} {{pct(s.score)}}</span>
        <button class="icon" title="导出报告" aria-label="导出报告" @click="report(r)"><Download :size="17"/></button>
        <button class="icon" title="移除记录" aria-label="移除记录" @click="remove(r)"><X :size="17"/></button>
      </div>
    </section>
    <footer><ShieldCheck :size="15"/>{{remote?'当前服务器处理':'仅在本机处理'}} · 检测结果仅供参考，不能作为作者身份或事实真伪的证明。</footer>
  </main>
  <dialog ref="dialog" @click="e=>e.target===dialog && dialog.close()">
    <article><div class="panel-head"><h2>使用说明</h2><button class="icon" aria-label="关闭" @click="dialog.close()"><X :size="20"/></button></div>
      <h3>检测一段文字</h3><p>输入 4 至 3,000 个字符的中文文本，选择检测模式，点击开始检测或按 Ctrl + Enter。可导入 UTF-8 编码的 TXT、MD 文件。首屏使用虚构示例。</p>
      <h3>理解两个维度</h3><p>AI 得分反映文本与生成或混写样本的相似倾向。谣言风险来自微博数据，不能据此认定新闻真假。显示分数是模型输出的转换值，并不代表 AI 写作占比或真实概率。两个判定阈值分别来自各自的验证集。</p>
      <h3>查看解释与对比</h3><p>每段最多 252 字。逐个移除短语，比较原段与移除后得分，展示影响较大的片段。多维分析可查看各段表现。模型对比按需运行已训练的其他模型，耗时不含权重加载。</p>
      <h3>图片、视频与邮件</h3><p>图片可直接粘贴。视频抽样可能漏掉短暂画面，语音转写以普通话为主。邮件只检查可见线索。切换页面会清空这些内容并取消当前媒体任务。</p>
      <h3>隐私与记录</h3><p>{{remote?'内容将发送至当前服务器。':'内容仅在本机处理。'}}文本记录保存在当前页面内存中，刷新后清空。需要保留时请导出报告。</p>
    </article>
  </dialog>
</div>
</template>
