<script setup>
import {ref, watch, reactive} from 'vue'
import {MailOpen,ShieldCheck,ShieldAlert,ScanLine,Trash2,LoaderCircle} from 'lucide-vue-next'
import {api} from './state'
const props=defineProps({initial:{type:String,default:''}})
const fields=reactive({sender:'',subject:'',text:props.initial,label:'',href:''})
const result=ref(null),busy=ref(false),error=ref('')
let serial=0
watch(fields,()=>{serial++;result.value=null;busy.value=false;error.value=''},{flush:'sync'})
function empty(){for(const k in fields)fields[k]=''}
function example(){
  Object.assign(fields,{sender:'通知中心 <alert@notice.example>',subject:'账户状态待确认',text:'您的账户即将停用，请在两小时内重新验证账户，点击下方链接并输入验证码完成验证。',label:'account.example',href:'https://other.example/verify'})
}
async function run(){
  const id=++serial
  busy.value=true;error.value=''
  try{
    const {sender,subject,text,label,href}=fields
    const links=[]
    if(href.trim()){
      const url=new URL(href.trim())
      if(!['https:','http:'].includes(url.protocol))throw Error('请填写 HTTP 或 HTTPS 地址。')
      links.push({label,href:url.origin})
    }
    const data=await api('v1/mail/analyze',{sender,subject,text,links})
    if(id===serial)result.value=data
  }catch(e){error.value=e instanceof TypeError?'请检查链接地址。':e.message}
  finally{if(id===serial)busy.value=false}
}
</script>
<template>
<div class="workspace extra mail">
  <section class="panel editor">
    <div class="panel-head"><h2><span class="heading-icon"><MailOpen :size="19"/></span>邮件内容</h2><button class="tool" @click="example">填入虚构示例</button></div>
    <input v-model="fields.sender" aria-label="发件人" placeholder="发件人或邮箱地址（选填）" maxlength="500">
    <input v-model="fields.subject" aria-label="邮件主题" placeholder="邮件主题（选填）" maxlength="300">
    <textarea v-model="fields.text" aria-label="邮件正文" placeholder="粘贴邮件正文，建议先移除签名、验证码和私人信息…" spellcheck="false"></textarea>
    <details :open="!!fields.href"><summary>核对链接域名（选填）</summary>
      <input v-model="fields.label" aria-label="显示的链接文字" placeholder="按钮文字或显示域名" maxlength="500">
      <input v-model="fields.href" aria-label="链接目标地址" placeholder="复制链接地址，粘贴至此，无需打开" maxlength="2048">
      <p class="small-note">仅提取目标域名，不访问链接。</p></details>
    <div class="actions"><button class="tool" @click="empty"><Trash2 :size="15"/>清空</button>
      <button class="primary" :disabled="busy||!(fields.text.trim()||fields.subject.trim())||Array.from(fields.text).length>20000" @click="run"><LoaderCircle v-if="busy" class="spin"/><ScanLine v-else :size="18"/>筛查邮件</button></div>
    <p class="error" role="alert" v-if="error||Array.from(fields.text).length>20000">{{error||'正文超过 20,000 字符，请分段筛查。'}}</p>
  </section>
  <section class="panel overview" aria-live="polite">
    <div class="panel-head"><h2><span class="heading-icon"><ShieldCheck :size="20"/></span>筛查结果</h2><small>规则筛查</small></div>
    <div v-if="!result" class="blank"><div class="blank-icon"><ShieldCheck :size="30"/></div><h3>等待邮件内容</h3><p>分别查看营销和钓鱼线索。<br>不会打开链接、下载附件或移动邮件。</p></div>
    <template v-else>
      <div class="mail-level"><div>垃圾营销<b>{{result.marketing}}</b></div><div :class="{attention:['high','review'].includes(result.level)}">钓鱼风险<b>{{result.phishing}}</b></div></div>
      <h3>判断依据</h3>
      <p v-if="!result.evidence.length" class="small-note">没有命中当前规则，仍需核实发件人。</p>
      <div v-for="(e,i) in result.evidence" :key="i" class="evidence"><b>{{e.label}}</b><p>{{e.field}} · <mark>{{e.excerpt}}</mark></p></div>
      <p class="advice"><ShieldAlert :size="17"/>{{result.advice}}</p>
      <small v-if="result.sender">发件域名 · {{result.sender}}</small>
      <small v-if="result.domains.length">提取的域名 · {{result.domains.join('、')}}</small>
      <small>未检查 · {{result.unchecked.join('、')}}</small>
    </template>
  </section>
</div>
</template>
