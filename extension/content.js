// Uta Content Script — Extract code context from coding sites
(function() {
  'use strict'

  function getPageContext() {
    const host = window.location.hostname
    if (host.includes('github.com')) return extractGitHub()
    if (host.includes('stackoverflow.com')) return extractStackOverflow()
    return { type: 'unknown', content: document.title }
  }

  function extractGitHub() {
    // Get file content from code view
    const codeLines = document.querySelectorAll('.blob-code-inner')
    if (codeLines.length) {
      const content = Array.from(codeLines).map(el => el.textContent).join('\n')
      const filename = document.querySelector('.file-info a')?.textContent || 'unknown'
      return { type: 'github', file: filename, content }
    }
    return { type: 'github', content: document.title }
  }

  function extractStackOverflow() {
    const question = document.querySelector('.question-hyperlink')?.textContent || ''
    const codeBlocks = document.querySelectorAll('pre code')
    const code = Array.from(codeBlocks).map(el => el.textContent).join('\n---\n')
    return { type: 'stackoverflow', question, code }
  }

  // Send context to background script
  chrome.runtime.sendMessage({
    type: 'PAGE_CONTEXT',
    context: getPageContext(),
    url: window.location.href,
  })
})()
