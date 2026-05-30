const { app, BrowserWindow } = require('electron')
const { spawn } = require('child_process')
const path = require('path')

let mainWindow
let serverProcess

const SERVER_PORT = 8765
const WEB_PORT = 3000

function startServer() {
  const serverPath = path.join(__dirname, '..', 'server', 'api.py')
  serverProcess = spawn('python3', [serverPath], {
    env: { ...process.env, UTA_PORT: String(SERVER_PORT) },
    stdio: 'pipe',
  })
  serverProcess.stdout.on('data', (d) => console.log(`[server] ${d}`))
  serverProcess.stderr.on('data', (d) => console.error(`[server] ${d}`))
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 900,
    minHeight: 600,
    titleBarStyle: 'hiddenInset',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
    },
  })

  // Try web GUI first, fallback to TUI
  mainWindow.loadURL(`http://localhost:${WEB_PORT}`)
    .catch(() => {
      mainWindow.loadFile(path.join(__dirname, '..', 'web', 'dist', 'index.html'))
    })

  mainWindow.on('closed', () => {
    mainWindow = null
    if (serverProcess) serverProcess.kill()
  })
}

app.whenReady().then(() => {
  startServer()
  createWindow()
})

app.on('window-all-closed', () => {
  if (serverProcess) serverProcess.kill()
  if (process.platform !== 'darwin') app.quit()
})

app.on('activate', () => {
  if (mainWindow === null) createWindow()
})
