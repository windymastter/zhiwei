const items=[
  ['text','检测所选文本',['selection']],
  ['mail','筛查所选邮件内容',['selection']],
  ['article','预览网页正文',['page']],
  ['gmail','预览当前 Gmail 邮件',['page','selection']]
]
chrome.runtime.onInstalled.addListener(()=>{
  chrome.contextMenus.removeAll(()=>{
    for(const [id,title,contexts] of items){
      const opts={id,title,contexts}
      if(id==='gmail')opts.documentUrlPatterns=['https://mail.google.com/*']
      if(id==='article')opts.documentUrlPatterns=['https://*/*','http://*/*']
      chrome.contextMenus.create(opts)
    }
  })
})
chrome.action.onClicked.addListener(tab=>chrome.sidePanel.open({windowId:tab.windowId}))
chrome.contextMenus.onClicked.addListener((info,tab)=>{
  chrome.sidePanel.open({windowId:tab.windowId})
  const key='selection'+tab.windowId
  const text=info.selectionText||''
  chrome.storage.session.set({[key]:{mode:info.menuItemId,text:text.slice(0,40001),at:Date.now(),tabId:tab.id}})
})
