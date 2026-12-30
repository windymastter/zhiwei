export const factStates={unknown:'证据不足',support:'有资料支持该说法',refute:'有资料反驳该说法',conflict:'来源结论有分歧'}
export const samples=[
  {name:'社交平台消息',text:'重磅消息！星河市将从下月起正式实行每周四天工作制，所有企事业单位都要执行。据悉，该政策已通过内部审批，所有企业都将统一调整作息时间，员工的薪资待遇保持不变。\n据相关专家预测，该措施有望将整体工作效率提升 30%，并显著降低企业运营成本。\n看到的朋友赶紧转发给身边的同事，别错过这个好消息！'},
  {name:'日常生活随笔',text:'昨天下班经过桥头那家旧书店，发现门口又多了两箱书。我蹲下来挑了半天，最后花八块钱买了本散文集。老板找零钱的时候问我，前阵子订的那本地图册还要不要。\n回去的路上下了点雨。我把书裹在外套里，到家才发现，书页里还夹着一张去年的电影票。'},
  {name:'科技资讯短文',text:'随着数字技术的快速发展，人工智能正逐步融入日常生活。从智能家居到在线教育，越来越多的应用开始根据用户的实际需求提供个性化服务。\n与此同时，如何在提高效率的同时保护数据隐私，也成为行业需要共同面对的问题。未来，技术创新与规范治理将共同推动这一领域的发展。'}
]
export const titles={ai:'AI 生成倾向',rumor:'谣言风险'}
export const pct=n=>(n*100).toFixed(1)+'%'
export function delta(v){
  const n=Math.abs(v*100)
  return (v>0?'+':v<0?'−':'')+(n>0&&n<.01?'<0.01':n.toFixed(n<1?2:1))
}
export const tasks={both:'双维度检测',ai:'AI 生成文本识别',rumor:'谣言风险识别'}
export const verdict=(t,positive)=>t==='ai'?(positive?'有 AI 生成或混写特征':'更接近人工撰写'):(positive?'建议核查信息来源':'微博谣言风险较低')
export async function api(name, body){
  let response
  try{
    response=await fetch('/api/'+name,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'})
  }catch{throw Error('无法连接服务，请检查网络后重试。')}
  if(response.status===401&&!name.startsWith('v1/auth/'))window.dispatchEvent(new Event('session-expired'))
  if(response.status===429)throw Error('操作过于频繁，请稍后再试。')
  const result=await response.json().catch(()=>({}))
  if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'请求未完成，请稍后重试。')
  return result
}
export function report(entry){
  const d=entry.data
  const lines=['知微 · 智能文本检测报告',entry.time+'  /  '+tasks[entry.mode]+(entry.example?'  /  虚构示例':''),'','【检测结果】']
  for(const [k,s] of Object.entries(d.summary)){
    lines.push(titles[k]+'  '+pct(s.score)+'  阈值 '+pct(s.cutoff)+'  '+verdict(k,s.positive)+'  '+s.model)
  }
  lines.push('总耗时 '+d.elapsed+' ms（不含模型加载）','', '【原文】',entry.text,'','【关键片段】')
  for(const p of d.pieces){
    lines.push('第 '+(p.block+1)+' 段「'+p.text+'」')
    for(const [k,v] of Object.entries(p.delta)){
      const before=d.blocks[p.block].scores[k]
      lines.push(titles[k]+'  原段 '+pct(before)+'  移除后 '+pct(before-v)+'  影响 '+delta(v)+' 个百分点')
    }
  }
  if(!d.pieces.length)lines.push('暂无可稳定解释的片段。')
  lines.push('','【文本统计】','字符数 '+d.features.characters+'  句数 '+d.features.sentences+'  平均句长 '+d.features.mean+'  字符丰富度 '+d.features.diversity+'%  重复率 '+d.features.repeat+'%  标点密度 '+d.features.punct+'%','', '【分段结果】')
  for(const b of d.blocks)lines.push('第 '+b.number+' 段  '+Object.entries(b.scores).map(([k,v])=>titles[k]+' '+pct(v)).join('  '),b.text)
  if(entry.models?.length){
    lines.push('','【模型对比】')
    for(const m of entry.models)lines.push(titles[m.task]+'  '+m.name+'  '+pct(m.score)+'  阈值 '+pct(m.cutoff)+'  '+verdict(m.task,m.positive)+'  '+m.ms+' ms')
  }
  lines.push('','长文本按段计算，再按清洗后字符数加权。分数仅为模型倾向，无法证明作者身份、AI 撰写比例或事实真伪。谣言模型面向微博，新闻需独立核查。')
  if(entry.check){
    const c=entry.check
    lines.push('','【新闻核查】',c.claim, factStates[c.status], '证据仅适用于所列说法和时间，相关线索不能直接判定真伪。')
    if(c.risk)lines.push('原文初筛 '+pct(c.risk.score)+'，阈值 '+pct(c.risk.cut)+'，'+(c.risk.kind==='article'?'新冠专题长文':'短声明')+'模型')
    for(const item of c.items)lines.push('',item.title,item.source+' '+item.date+' '+(item.exact?'相同说法':'相关线索'),item.url)
    lines.push('历史声明摘编自 Zhang 等（2026），TrendFact，CC BY 4.0，https://huggingface.co/datasets/zxc123cc/TrendFact')
  }
  const file=new Blob(['\uFEFF'+lines.join('\r\n')],{type:'text/plain;charset=utf-8'})
  const a=document.createElement('a')
  a.href=URL.createObjectURL(file)
  a.download='知微检测报告-'+Date.now()+'.txt'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
