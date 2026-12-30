<script setup>
import {ref,computed,onUnmounted} from 'vue'
import {Highlighter,ChartNoAxesCombined,Columns3,Info,ChevronRight,ChevronLeft,Layers,ArrowRight,Play,LoaderCircle,ScanText} from 'lucide-vue-next'
import {titles,pct,delta,verdict,api} from './state'
import reference from './references.json'
import NewsCheck from './NewsCheck.vue'
import {Globe} from 'lucide-vue-next'
const props=defineProps({entry:Object,models:Array})
const d=computed(()=>props.entry.data)
const tabs=[['关键片段',Highlighter],['多维分析',ChartNoAxesCombined],['模型对比',Columns3],['新闻核查',Globe]]
const tab=ref(0)
const keys=computed(()=>Object.keys(d.value.summary))
const group=ref(keys.value[0])
const labels={ai:['人工','AI / 混写'],rumor:['非谣言','谣言']}
const baseline=computed(()=>reference[group.value])
const filter=ref('')
const kind=p=>filter.value||keys.value.reduce((a,b)=>Math.abs(p.delta[a])>=Math.abs(p.delta[b])?a:b)
const relevance=p=>Math.abs(p.delta[kind(p)])
const order=computed(()=>d.value.pieces.map((p,i)=>i).filter(i=>relevance(d.value.pieces[i])>=.00005).sort((a,b)=>relevance(d.value.pieces[b])-relevance(d.value.pieces[a])))
const selected=ref(null)
const current=computed(()=>order.value.includes(selected.value)?selected.value:order.value[0])
const piece=computed(()=>d.value.pieces[current.value])
function next(n){
  const l=order.value.length
  selected.value=order.value[(order.value.indexOf(current.value)+n+l)%l]
}
function toggle(k){
  selected.value=null
  filter.value=filter.value===k?'':k
}
const features=[
 ['characters','正文字符数','字','不计空白字符'],['sentences','句子数','句','按句末标点或换行切分'],['mean','平均句长','字','正文字符数除以句数'],
 ['diversity','字符丰富度','%','不同字符数占正文字符数的比例'],['repeat','片段重复率','%','重复出现的三字符组合占比'],['punct','标点密度','%','非文字、数字、空白等字符的占比']
]
const comparing=ref('')
const err=ref('')
let stale=false
onUnmounted(()=>{stale=true})
async function compare(m){
  if(comparing.value)return
  comparing.value=m.id
  err.value=''
  const entry=props.entry
  try {
    const data=await api('compare',{model:m.id,text:entry.text})
    if(!stale)entry.models.push({...m,...data})
  }catch(e){err.value=e.message}
  finally{comparing.value=''}
}
const comparison=computed(()=>props.models.filter(m=>keys.value.includes(m.task)&&m.available!==false).map(m=>{
 const result=m.default?d.value.summary[m.task]:props.entry.models.find(r=>r.id===m.id)
 return {...m,...result}
}))
function explanation(p,k) {
  const pre=d.value.blocks[p.block].scores[k]
  const after=pre-p.delta[k]
  const cut=d.value.summary[k].cutoff
  if(Math.abs(p.delta[k])<.00005)return '移除后几乎不变'
  return (pre>cut)!==(after>cut)?'移除后该段判定改变':(p.delta[k]>0?'该片段提高得分':'该片段降低得分')
}
</script>
<template>
<section class="panel analysis">
  <div class="analysis-tabs">
    <div class="tabs check-tabs">
      <button v-for="([name,icon],i) in tabs" :key="i" :class="{active:tab===i}" @click="tab=i"><component :is="icon" :size="18"/>{{name}}</button>
    </div>
    <div class="legends" v-if="tab===0">
      <button v-for="k in keys" :key="k" :class="[k,{muted:filter&&filter!==k}]" :aria-pressed="filter===k" @click="toggle(k)"><i/>{{k==='ai'?'AI 生成特征':'谣言风险特征'}}</button>
    </div>
  </div>
  <NewsCheck v-if="tab===3" :entry="entry"/>
  <div v-if="tab===0" class="detail-grid">
    <div class="marked">
      <div class="annotated"><template v-for="(token,i) in d.tokens" :key="i"><button v-if="token.index!=null && order.includes(token.index)" :class="['fragment',kind(d.pieces[token.index]),{chosen:current===token.index}]" :aria-pressed="current===token.index" @click="selected=token.index">{{token.text}}</button><span v-else>{{token.text}}</span></template></div>
      <p class="small-note"><Info :size="14"/>{{piece?'点击高亮片段查看影响。颜色表示受影响更大的维度。':'此文本过短或分数变化很小，暂无可解释片段。'}}</p>
    </div>
    <div class="explain" v-if="piece">
      <div class="explain-head"><b>片段影响分析</b><div><button aria-label="上一片段" @click="next(-1)"><ChevronLeft :size="16"/></button>{{order.indexOf(current)+1}} / {{order.length}}<button aria-label="下一片段" @click="next(1)"><ChevronRight :size="16"/></button></div></div>
      <div class="quote" :class="kind(piece)">{{piece.text}}</div>
      <div v-for="k in keys" :class="['impact',k]" :key="k">
        <div><b>{{titles[k]}}</b><span>{{delta(piece.delta[k])}} 个百分点</span></div>
        <small>移除{{d.blocks.length>1?'第 '+(piece.block+1)+' 段中':''}}此片段后 {{pct(d.blocks[piece.block].scores[k])}} <ArrowRight :size="12"/> {{pct(d.blocks[piece.block].scores[k]-piece.delta[k])}}</small>
        <small>{{explanation(piece,k)}}</small>
      </div>
      <p class="micro">{{d.explanation==='limited'?'快速解释优先分析各段较长的短语。':''}}高亮反映模型对措辞的敏感度，不能作为事实证据。</p>
    </div>
    <div v-else class="empty-side"><ScanText/>暂无显著影响</div>
  </div>
  <div v-if="tab===1" class="deep">
    <div class="panel-head reference-head">
      <h3>文本特征对比</h3>
      <div v-if="keys.length>1" class="switch">
        <button v-for="key in keys" :key="key" :class="{active:group===key}" :aria-pressed="group===key" @click="group=key">{{key==='ai'?'AI 来源样本':'微博样本'}}</button>
      </div>
    </div>
    <div class="features"><div v-for="[id,label,u,note] in features" :key="id" :title="note">
      <span>{{label}}</span><b>{{d.features[id]}}<small>{{u}}</small></b>
      <div class="reference" v-for="(r,i) in baseline" :key="i"><span>{{labels[group][i]}}</span><span>{{r[id]}}{{u}}</span></div>
    </div></div>
    <p class="small-note"><Info :size="14"/>大字为当前文本。下方为{{group==='ai'?'混合训练集':'微博训练集'}}中{{labels[group][0]}}（{{baseline[0].n.toLocaleString()}} 条）与{{labels[group][1]}}（{{baseline[1].n.toLocaleString()}} 条）的中位数。文本长度会影响丰富度和重复率。</p>
    <h3><Layers :size="17"/> 分段对比 <small>共 {{d.blocks.length}} 段</small></h3>
    <article v-for="b in d.blocks" :key="b.number" class="block">
      <b>{{String(b.number).padStart(2,'0')}}</b>
      <div><p>{{b.text}}</p><div class="bars"><div v-for="k in keys" :class="['bar',k]" :key="k"><span>{{titles[k]}}</span><i><em :style="{width:pct(b.scores[k])}"></em><s :style="{left:pct(d.summary[k].cutoff)}"/></i><b>{{pct(b.scores[k])}}</b></div></div></div>
    </article>
    <p class="small-note"><Info :size="14"/>竖线为对应模型的阈值。长文本按段分析，再按清洗后的字符数加权。各项文本统计仅作描述。</p>
  </div>
  <div v-if="tab===2" class="deep">
    <p class="small-note"><Info :size="14"/>选取模型对当前文本实测。耗时不含权重加载，分数只适合与各自阈值比较。大模型首次加载可能需要更长时间。</p>
    <p class="error" v-if="err">{{err}}</p>
    <div class="table-scroll" v-for="k in keys" :key="k">
      <h3 :class="k">{{titles[k]}}</h3>
      <table>
        <thead><tr><th>模型</th><th>模型分数</th><th>判定阈值</th><th>判定结果</th><th>推理耗时</th><th>操作</th></tr></thead>
        <tbody><tr v-for="m in comparison.filter(r=>r.task===k)" :key="m.id">
          <td>{{m.name}}</td>
          <td>{{m.score!=null?pct(m.score):'—'}}</td>
          <td>{{m.score!=null?pct(m.cutoff):'—'}}</td>
          <td>{{m.score!=null?verdict(k,m.positive):'—'}}</td>
          <td>{{m.ms!=null?m.ms+' ms':'—'}}</td>
          <td><span v-if="m.available===false">仅本地版</span><button class="link" v-else-if="m.score==null" :disabled="!!comparing" @click="compare(m)"><LoaderCircle class="spin" v-if="comparing===m.id" :size="14"/><Play v-else :size="13"/>{{comparing===m.id?'推理中':'运行'}}</button><span v-else>{{m.default?'默认模型':'已完成'}}</span></td>
        </tr></tbody>
      </table>
    </div>
  </div>
</section>
</template>
<style scoped>
@media(max-width:730px){
  .analysis-tabs .check-tabs{width:100%;justify-content:space-evenly;gap:3px}
  .analysis-tabs .check-tabs button{font-size:13px;white-space:nowrap;gap:2px}
  .analysis-tabs .check-tabs button :deep(svg){display:none}
}
</style>
