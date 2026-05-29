const { contextBridge } = require('electron')
contextBridge.exposeInMainWorld('uta', {
  platform: process.platform,
  version: '7.0.0',
})
