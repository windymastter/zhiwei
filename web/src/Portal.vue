<script setup>
import {onMounted, onUnmounted, ref} from 'vue'
import App from './App.vue'
import SignIn from './SignIn.vue'
import {api} from './state'

const state=ref('loading'), user=ref(null), notice=ref('')
const channel=typeof BroadcastChannel==='function' ? new BroadcastChannel('zhiwei-account') : null
let generation=0
function apply(account,enabled=true){
  user.value=account
  state.value=enabled && !account ? 'login' : 'ready'
  document.title='知微 · 智能内容检测'
}
async function refresh(){
  const id=++generation
  try{
    const session=await api('v1/auth/session')
    if(id===generation)apply(session.user,session.enabled)
  }catch{
    if(id===generation && state.value!=='ready')state.value='offline'
  }
}
function enter(account){
  ++generation
  notice.value=''
  apply(account)
  channel?.postMessage('changed')
}
function expire(){
  ++generation
  notice.value='登录已过期，请重新登录。'
  apply(null)
}
function restore(){
  if(user.value||state.value==='offline')refresh()
}
if(channel)channel.onmessage=()=>{
  notice.value=''
  apply(null)
  refresh()
}
onMounted(()=>{
  refresh()
  window.addEventListener('session-expired',expire)
  window.addEventListener('pageshow',restore)
  window.addEventListener('focus',restore)
})
onUnmounted(()=>{
  channel?.close()
  window.removeEventListener('session-expired',expire)
  window.removeEventListener('pageshow',restore)
  window.removeEventListener('focus',restore)
})
</script>

<template>
  <App v-if="state==='ready'" :key="user?.account" :user="user" @logout="enter(null)"/>
  <SignIn v-else-if="state==='login'" :notice="notice" @success="enter"/>
  <div v-else class="access-loading" role="status">
    <template v-if="state==='offline'">暂时无法连接知微 <button @click="refresh">重新连接</button></template>
    <template v-else>正在连接知微…</template>
  </div>
</template>

<style scoped>
.access-loading{min-height:100svh;display:flex;align-items:center;justify-content:center;gap:15px;color:var(--sub);font-size:14px}
.access-loading button{color:var(--accent)}
</style>
