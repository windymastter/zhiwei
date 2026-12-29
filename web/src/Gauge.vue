<script setup>
import { Cpu,ShieldAlert } from 'lucide-vue-next'
import {computed} from 'vue'
const p=defineProps({task:String,info:Object})
const ai=computed(()=>p.task==='ai')
const arc='M 28.29 128.71 A 59 59 0 1 1 111.71 128.71'
const point=(v,r=59)=>{const a=(135+270*v)*Math.PI/180;return [70+r*Math.cos(a),87+r*Math.sin(a)]}
const value=computed(()=>point(p.info.score))
const verdict=computed(()=>ai.value?(p.info.positive?'AI 特征明显':'偏向人工撰写'):(p.info.positive?'建议核查':'风险较低'))
</script>
<template>
<div :class="['gauge',task]">
  <div class="g-title"><component :is="ai?Cpu:ShieldAlert" :size="18"/>{{ai?'AI 生成倾向':'谣言风险'}}</div>
  <div class="meter">
    <svg viewBox="0 17 140 125" aria-hidden="true">
      <defs><linearGradient :id="'paint'+task">
        <stop :stop-color="ai?'#8782ff':'#ffbf65'"/><stop offset="1" :stop-color="ai?'#5440f3':'#ff7c32'"/>
      </linearGradient></defs>
      <path :d="arc" fill="none" stroke="#eef0f6" stroke-width="10" stroke-linecap="round"/>
      <path :d="arc" fill="none" :stroke="'url(#paint'+task+')'" stroke-width="10" stroke-linecap="round" pathLength="100" :stroke-dasharray="(info.score*100)+' 101'"/>
      <line v-for="n in 41" :key="n" :x1="point((n-1)/40,48)[0]" :y1="point((n-1)/40,48)[1]" :x2="point((n-1)/40,n%5===1?43:45)[0]" :y2="point((n-1)/40,n%5===1?43:45)[1]" :stroke="(n-1)/40<=info.score?'currentColor':'#bcc4d4'" opacity=".56" stroke-width=".9"/>
      <circle v-if="info.score>.03" :cx="value[0]" :cy="value[1]" r="3" fill="white"/>
    </svg>
    <div class="reading">{{(info.score*100).toFixed(1).replace(/^100\.0$/,'100')}}<small>%</small></div>
    <span class="verdict">{{verdict}}</span>
  </div>
  <div class="threshold">判定阈值 {{(info.cutoff*100).toFixed(1)}}%</div>
</div>
</template>
