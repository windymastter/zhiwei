<script setup>
import {computed, onMounted, ref} from 'vue'
import {BookOpenCheck,ExternalLink,Globe,LoaderCircle,Search,AlertCircle} from 'lucide-vue-next'
import {api, pct, factStates} from './state'
const props=defineProps({entry:Object})
const previous=props.entry.check
const query=ref(previous?.claim||'')
const check=ref(previous||null)
const busy=ref(false),error=ref('')
const changed=computed(()=>check.value&&check.value.claim!==query.value.trim())
const risk=computed(()=>check.value?.risk)
const time=computed(()=>check.value?.lastSync?new Date(1000*check.value.lastSync).toLocaleString('zh-CN',{hour12:false}):'未获取')
async function lookup(initial=false){
 if(busy.value)return
 busy.value=true
 error.value=''
 try{
  const result=await api('v1/news/check',{text:props.entry.text,claim:initial?'':query.value.trim()})
  check.value=result
  props.entry.check=result
  query.value=result.claim
 }catch(e){error.value=e.message}
 finally{busy.value=false}
}
onMounted(()=>{if(!previous)lookup(true)})
</script>
<template>
<div class="news-check">
  <aside>
    <h3><BookOpenCheck :size="18"/>原文风险初筛</h3>
    <template v-if="risk">
      <div class="lead-score" :class="{elevated:risk.score>risk.cut}">{{pct(risk.score)}}<span>{{risk.score>risk.cut?'建议优先核查':'未超过阈值'}}</span></div>
      <div class="sub">{{risk.kind==='article'?'新冠专题长文模型':'短声明模型'}} · 阈值 {{pct(risk.cut)}}</div>
      <p>{{risk.kind==='article'?'仅对原文前 1,500 字进行专题筛查，训练样本较少。':'仅分析下方提取的首条说法，不能代表整篇新闻。'}}</p>
      <blockquote>{{risk.lead}}</blockquote>
      <p>分数反映文本特征，不能证明真伪。修改检索框只更新证据。</p>
    </template>
    <p v-else>{{busy?'正在检索…':'未安装新闻专题模型，仍可修改下方说法并检索已同步的公开资料。'}}</p>
    <hr/>
    <h3><Globe :size="17"/>核查范围</h3>
    <p>同步中国互联网联合辟谣平台与新华网{{check?.archive?'，结合 TrendFact 历史资料检索':''}}。不会向外部站点发送待查文本。</p>
    <div v-if="check" class="sub">最近同步 {{time}}<br/>可检索 {{check.entries.toLocaleString()}} 条记录</div>
    <p v-if="check&&!check.fresh" class="warning">{{check.entries?'部分来源未更新，可能仅有历史资料。':'尚未获取资料，请检查网络后稍后重试。'}}</p>
  </aside>
  <section aria-live="polite">
    <h3>核对一条具体说法</h3>
    <form @submit.prevent="lookup(false)">
      <textarea v-model="query" aria-label="待核查说法" maxlength="160" rows="2" :disabled="busy" placeholder="填写事件、地点和时间，或从原文摘选一句"></textarea>
      <div class="search-foot"><span>{{query.length}} / 160</span>
        <button class="primary" :disabled="busy||query.trim().length<4"><LoaderCircle v-if="busy" class="spin" :size="16"/><Search v-else :size="16"/>{{busy?'检索中…':'检索证据'}}</button>
      </div>
    </form>
    <p v-if="error" class="error">{{error}}</p>
    <p v-else-if="changed">待查说法已修改，请重新检索。</p>
    <template v-else-if="check&&!busy">
      <div class="finding" :class="check.status"><AlertCircle :size="17"/><b>{{factStates[check.status]}}</b><span>{{check.items.length}} 条记录</span></div>
      <p>{{check.status==='unknown'?'相似报道只能提供线索，未检索到直接证据也不能说明消息属实。':'结论仅对应匹配到的原说法，请核对日期、地点和适用条件。'}}</p>
      <article v-for="item in check.items" :key="item.url">
        <div class="byline">{{item.exact?'相同说法':'相关线索'}} · {{item.source}} <span v-if="item.date">{{item.kind==='archive'?'话题':'发布'}}于 {{item.date}}</span></div>
        <a :href="item.url" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer">{{item.title}} <ExternalLink :size="14"/></a>
        <p v-if="item.snippet">{{item.kind==='archive'?'标注说明节选':'原文节选'}}　{{item.snippet}}{{item.snippet.length>=140?'…':''}}</p>
      </article>
      <div class="examples" v-if="!check.items.length&&check.examples?.length">
        <b>近期辟谣示例</b>
        <button v-for="ex in check.examples" :key="ex" @click="query=ex;lookup(false)">{{ex}}</button>
      </div>
      <div v-if="check.archive" class="credits">历史资料摘编自 Zhang 等（2026）<a href="https://huggingface.co/datasets/zxc123cc/TrendFact" target="_blank" rel="noopener noreferrer">TrendFact</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></div>
    </template>
  </section>
</div>
</template>
<style scoped>
.news-check{display:grid;grid-template-columns:minmax(240px,.75fr) 1.65fr;font-size:14px;line-height:1.7;overflow-wrap:anywhere}
aside,section{padding:25px 28px}
aside{background:#f8faff;border-right:1px solid var(--line)}
h3,.search-foot,.finding,.lead-score{display:flex;align-items:center;gap:8px}
h3{font-size:16px}
p,.sub,.byline,.credits,.search-foot span{font-size:13px;color:#65728c;margin:8px 0}
.lead-score{font-size:29px;font-weight:650;color:#3750ca;margin-top:13px}
.lead-score span{font-size:13px}
.elevated,.warning{color:#af5417}
blockquote{margin:12px 0;padding:7px 12px;border-left:3px solid #97a4ee;background:white;max-height:10rem;overflow:auto}
hr{border:none;border-top:1px solid var(--line);margin:22px 0}
form{border:1px solid #ced6ec;border-radius:13px;padding:12px 14px;margin:12px 0 18px}
form:focus-within{border-color:var(--accent)}
textarea{padding:0;border:0;width:100%;background:none;font:inherit;color:inherit;outline:none;resize:vertical;min-height:48px}
.search-foot,.byline{justify-content:space-between}
.search-foot button{font-size:14px;padding:0 15px;height:36px;width:auto;flex:none;border-radius:9px}
.finding{background:#eff3ff;color:#354caa;padding:11px 13px;border-radius:9px}
.finding span{margin-left:auto;font-size:12px}
.finding.refute,.finding.conflict{background:#fff1ed;color:#af4727}
.finding.support{background:#e7f8f3;color:#11735e}
article{padding:12px 0;border-bottom:1px solid var(--line)}
.byline{display:flex;flex-wrap:wrap;margin:4px 0;gap:4px;font-size:12px}
a,.examples button{color:#3c50ba;text-decoration:none}
a:hover,.examples button:hover{text-decoration:underline}
article a{font-weight:600;font-size:15px}
.credits{font-size:12px;margin-top:20px}
.examples{display:grid;gap:7px;justify-items:start;margin-top:18px}
.examples button{text-align:left;font-size:13px}
@media(max-width:760px){.news-check{grid-template-columns:1fr}aside,section{padding:18px}aside{border:0;border-bottom:1px solid var(--line);grid-row:2}}
</style>
