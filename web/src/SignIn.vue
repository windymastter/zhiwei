<script setup>
import {nextTick,ref,watch} from 'vue'
import {ArrowRight, UserRound, LockKeyhole, AtSign, Eye, EyeOff, LoaderCircle, CircleAlert} from 'lucide-vue-next'
import logo from './mark.svg'
import {api} from './state'

const props=defineProps({notice:String})
const emit=defineEmits(['success'])
const registering=ref(false), visible=ref(false), pending=ref(false)
const account=ref(''), username=ref(''), password=ref(''), error=ref(props.notice)
const accountInput=ref()
watch(registering,reg=>document.title=(reg?'注册':'登录')+' · 知微智能检测平台',{immediate:true})
async function switchMode(){
  registering.value=!registering.value
  error.value='';password.value='';visible.value=false
  await nextTick()
  accountInput.value?.focus()
}
async function submit(){
  if(pending.value)return
  const body={account:account.value.trim(),password:password.value}
  if(!/^[a-zA-Z0-9_]{3,32}$/.test(body.account)){
    error.value='账号需为 3–32 位英文字母、数字或下划线。'
    return
  }
  if(registering.value){
    body.username=username.value.trim()
    if(!body.username){error.value='请输入用户名。';return}
  }
  if(Array.from(password.value).length<8||!password.value.trim()){
    error.value='密码至少需要 8 位，不能全为空格。'
    return
  }
  pending.value=true;error.value=''
  try{
    const data=await api('v1/auth/'+(registering.value?'register':'login'),body)
    if(!data.user)throw Error('登录服务暂不可用，请稍后重试。')
    password.value=''
    emit('success',data.user)
  }catch(e){error.value=e.message}
  finally{pending.value=false}
}

// Carry the workbench's dotted wave across the full window.
const ribbons=Array.from({length:69},(_,i)=>{
  const t=i/68
  return 'M-60 '+(280+t*250)+' C 175 '+(145+t*490)+' 350 '+(770-t*430)+' 720 '+(452+t*32)+
    ' S 1180 '+(90+t*530)+' 1500 '+(380+t*150)
})
</script>
<template>
  <main class="access-view">
    <svg aria-hidden="true" class="ribbons" viewBox="0 0 1440 840" preserveAspectRatio="none">
      <defs><linearGradient id="ribbon"><stop stop-color="#8374fa"/><stop offset=".35" stop-color="#705cff"/><stop offset=".63" stop-color="#6474ff"/><stop offset="1" stop-color="#3da4fb"/></linearGradient></defs>
      <path v-for="(d,i) in ribbons" :key="i" :d="d" stroke="url(#ribbon)" fill="none" :stroke-width="i%4===0?1.9:1.35" stroke-dasharray=".1 6" stroke-linecap="round" :opacity=".18+.56*Math.sin(Math.PI*i/68)"/>
    </svg>
    <div class="access-layout">
      <div class="identity"><img :src="logo" alt=""/>知微<span>智能检测平台</span></div>
      <section class="access-card" aria-labelledby="access-heading">
        <h1 id="access-heading">{{registering?'创建账号':'欢迎回来'}}</h1>
        <form :key="registering" @submit.prevent="submit" @input="error=''" :aria-busy="pending">
          <div class="entry">
            <label for="account">账号</label>
            <div class="control">
              <AtSign :size="18"/>
              <input id="account" ref="accountInput" v-model="account" name="account" required maxlength="32" autocomplete="username" autocapitalize="none" spellcheck="false" :placeholder="registering?'3–32 位英文字母、数字或下划线':'请输入账号'"/>
            </div>
          </div>
          <div class="entry" v-if="registering">
            <label for="username">用户名</label>
            <div class="control">
              <UserRound :size="18"/>
              <input id="username" v-model="username" name="username" required maxlength="24" autocomplete="nickname" placeholder="显示在工作台的名字"/>
            </div>
          </div>
          <div class="entry">
            <label for="password">密码</label>
            <div class="control">
              <LockKeyhole :size="18"/>
              <input id="password" v-model="password" name="password" required maxlength="128" :type="visible?'text':'password'" :autocomplete="registering?'new-password':'current-password'" :placeholder="registering?'设置至少 8 位密码':'请输入密码'"/>
              <button type="button" class="reveal" :aria-label="visible?'隐藏密码':'显示密码'" @click="visible=!visible"><component :is="visible?EyeOff:Eye" :size="18"/></button>
            </div>
          </div>
          <p v-if="error" class="access-error" role="alert"><CircleAlert :size="16"/>{{error}}</p>
          <button type="submit" class="submit" :disabled="pending">
            <LoaderCircle v-if="pending" class="spin" :size="19"/>
            {{pending?'请稍候…':registering?'注册并进入':'登录'}}<ArrowRight v-if="!pending" :size="18"/>
          </button>
        </form>
        <div class="access-switch">{{registering?'已有账号？':'还没有账号？'}}<button type="button" :disabled="pending" @click="switchMode">{{registering?'返回登录':'立即注册'}}</button></div>
      </section>
    </div>
  </main>
</template>
<style scoped>
.access-view{position:relative;isolation:isolate;overflow:hidden;min-height:100vh;min-height:100svh;display:grid;place-items:center;padding:40px 20px 7vh;background:radial-gradient(ellipse at 8% 46%,#e8e6ff 0,transparent 50%),radial-gradient(ellipse at 91% 53%,#dfedff 0,transparent 47%),linear-gradient(155deg,#fafbff,#f3f5ff 53%,#f8faff)}
.ribbons{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:-1}
.access-layout{width:min(424px,100%);min-width:0}
.identity{display:flex;align-items:center;justify-content:center;gap:9px;font-size:25px;font-weight:750;letter-spacing:1px;margin-bottom:28px}
.identity img{width:40px}
.identity span{font-size:16px;letter-spacing:1px;font-weight:500;color:#505b79;padding-left:16px;margin-left:7px;border-left:1px solid #cdd3e5;line-height:19px}
.access-card{padding:36px 40px 30px;background:#fff;border:1px solid #fff;border-radius:24px;box-shadow:0 24px 65px -18px #3945aa29,0 2px 8px #3e488007}
.access-card h1{text-align:center;font-size:26px;letter-spacing:1px;margin-bottom:28px}
.entry+.entry{margin-top:19px}
.entry label{display:block;font-size:14px;font-weight:550;margin-bottom:8px;color:#363f59}
.control{display:flex;align-items:center;gap:11px;background:#fcfcff;border:1px solid #dfe3ef;padding-left:14px;border-radius:11px;color:#8a94ae;transition:.16s}
.control:focus-within{box-shadow:0 0 0 3px #584cf218;border-color:#8177ff;background:#fff;color:var(--accent)}
.control input{color:var(--ink);border:none;outline:none;background:none;font:inherit;font-size:14px;padding:0;height:46px;flex:1;min-width:0;margin-right:10px}
.control input::placeholder{color:#949eb5}
.reveal{width:44px;height:44px}
.access-error{display:flex;align-items:center;gap:6px;color:#b53547;font-size:13px;margin-top:14px}
.submit{margin-top:26px;width:100%;height:48px;border-radius:11px;background:linear-gradient(110deg,#6558fb,#5244eb);font-size:16px;gap:10px;font-weight:600;color:white;box-shadow:0 6px 14px -5px #584cf263}
.submit:hover{color:white;background:#4c40dd;box-shadow:0 6px 18px -5px #584cf282}
.access-switch{display:flex;justify-content:center;align-items:center;margin-top:21px;color:var(--sub);font-size:14px}
.access-switch button{color:var(--accent);font-weight:600;margin-left:3px;padding:4px}
.access-switch button:hover{text-decoration:underline;text-underline-offset:4px}
@media(max-width:540px){
 .access-view{padding:30px 16px 6vh}
 .access-card{padding:30px 23px 25px;border-radius:20px}
 .identity{margin-bottom:23px}
 .control input{font-size:16px}
 .ribbons{height:67%;top:-7%;width:180%;left:-40%}
}
</style>
