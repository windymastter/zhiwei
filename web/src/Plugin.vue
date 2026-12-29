<script setup>
import {ref} from 'vue'
import {api} from './state'
import {Download,KeyRound,MousePointerClick} from 'lucide-vue-next'
const code=ref(''),message=ref('')
async function pair(){
  try{code.value=(await api('v1/pair/code',{})).code;message.value='2 分钟内有效，仅可使用一次。重新配对会替换原连接。'}
  catch(e){message.value=e.message}
}
async function revoke(){
  try{
    const r=await fetch('/api/v1/pair',{method:'DELETE'})
    if(!r.ok)throw Error()
    code.value='';message.value='已撤销配对和待使用的配对码。'
  }catch{message.value='未能撤销连接，请确认本机服务在线。'}
}
</script>
<template>
<section class="panel guide extra">
  <article><span class="heading-icon"><Download :size="18"/></span><h2>01　安装扩展</h2><p>下载并解压。打开 Chrome 或 Edge 的扩展管理页，启用开发者模式，选择“加载已解压的扩展程序”，选择含 manifest.json 的文件夹。</p><a class="primary" href="/api/v1/extension.zip" download>下载插件 ZIP</a></article>
  <article><span class="heading-icon"><KeyRound :size="18"/></span><h2>02　连接本机</h2><p>点击扩展图标，在侧栏输入配对码。只将配对码提供给你安装的知微扩展。</p>
    <b class="pair-code" v-if="code">{{code}}</b><small aria-live="polite">{{message}}</small>
    <div class="actions"><button class="primary" @click="pair">生成配对码</button><button class="tool" @click="revoke">撤销授权</button></div></article>
  <article><span class="heading-icon"><MousePointerClick :size="18"/></span><h2>03　选中即查</h2><p>选中文字后右键检测，或按 Alt + Shift + Z 打开侧栏。在 Gmail 仅展开一封邮件，右键预览并核对内容后再筛查。</p><p>其他邮箱可选中正文右键筛查。扩展只连接本机，不会自动将邮件传到服务器。</p></article>
</section>
</template>
