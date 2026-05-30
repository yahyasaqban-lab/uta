// Uta Chrome Extension — Background Service Worker
chrome.sidePanel
  .setPanelBehavior({ openPanelOnActionClick: true })
  .catch((error) => console.error(error))

// Listen for tab changes — inject Uta into coding sites
chrome.tabs.onActivated.addListener(async (activeInfo) => {
  const tab = await chrome.tabs.get(activeInfo.tabId)
  if (tab.url && isCodeSite(tab.url)) {
    chrome.sidePanel.open({ tabId: activeInfo.tabId })
  }
})

function isCodeSite(url) {
  const sites = [
    'github.com', 'stackoverflow.com', 'codepen.io',
    'replit.com', 'codesandbox.io', 'gitlab.com',
    'bitbucket.org', 'leetcode.com', 'hackerrank.com',
  ]
  return sites.some(s => url.includes(s))
}

// Keepalive
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.type === 'PING') {
    sendResponse({ status: 'alive', version: '7.0.0' })
  }
})
