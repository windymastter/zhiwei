<script setup>
// Each strand is sampled from the same moving crest with a phase offset.
const lines=Array.from({length:43},(_,j)=>{
  const z=j/42
  const coords=Array.from({length:161},(_,i)=>{
    const x=i*5, t=x/800
    const y=77+Math.sin(t*9.6+z*3.8-0.35)*Math.pow(Math.sin(Math.PI*t),0.6)*31
        +Math.sin(t*15+z*1.9+1)*13 + (z-.5)*39-11*t
    return [x,y]
  })
  return 'M'+coords.map(([x,y])=>x+','+y.toFixed(2)).join(' L')
})
</script>
<template><svg class="wave" aria-hidden="true" viewBox="0 0 800 142" preserveAspectRatio="none">
<defs><linearGradient id="wavePaint"><stop stop-color="#9380ff" stop-opacity="0"/><stop offset=".26" stop-color="#837aff" stop-opacity=".54"/><stop offset=".61" stop-color="#5b69ff" stop-opacity=".89"/><stop offset=".82" stop-color="#57b8ff" stop-opacity=".7"/><stop offset="1" stop-color="#6ca7fa" stop-opacity="0"/></linearGradient></defs>
<path v-for="(d,j) in lines" :key="j" :d="d" fill="none" stroke="url(#wavePaint)" :stroke-width="j%3==0?1.65:1.15" stroke-dasharray=".12 5.5" stroke-linecap="round"/>
</svg></template>
