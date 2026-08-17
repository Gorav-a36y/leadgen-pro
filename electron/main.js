const { app, BrowserWindow, shell, ipcMain } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");
const http = require("http");

let mainWindow = null;
let splashWindow = null;
let botProc = null;

// ── File-based store (replaces localStorage) ───────────────────────────────
const storePath = path.join(app.getPath("userData"), "leadgen-store.json");

function readStore() {
  try {
    if (fs.existsSync(storePath)) {
      return JSON.parse(fs.readFileSync(storePath, "utf8"));
    }
  } catch (e) {}
  return {};
}

function writeStore(data) {
  try {
    fs.writeFileSync(storePath, JSON.stringify(data, null, 2), "utf8");
  } catch (e) {
    console.error("Store write error:", e);
  }
}

// IPC handlers for store
ipcMain.handle("store-get", (event, key) => {
  const store = readStore();
  return store[key] || null;
});

ipcMain.handle("store-set", (event, key, value) => {
  const store = readStore();
  store[key] = value;
  writeStore(store);
  return true;
});

// ── Get bot.exe path ───────────────────────────────────────────────────────
function getBotExePath() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "bot.exe");
  }
  return path.join(__dirname, "..", "dist", "bot.exe");
}

// ── Kill any existing bot.exe before starting ─────────────────────────────
function killExistingBot() {
  try {
    const { execSync } = require("child_process");
    execSync("taskkill /f /im bot.exe", { stdio: "ignore" });
    console.log("[Electron] Killed existing bot.exe");
  } catch (e) {
    // No existing bot running, that's fine
  }
}

// ── Launch bot.exe ─────────────────────────────────────────────────────────
function startBackend() {
  killExistingBot();
  const botExe = getBotExePath();
  console.log("[Electron] Bot exe:", botExe);

  if (!fs.existsSync(botExe)) {
    console.error("[Electron] ERROR: bot.exe not found:", botExe);
    return;
  }

  botProc = spawn(botExe, [], {
    stdio: ["ignore", "pipe", "pipe"],
    detached: false,
  });

  botProc.stdout.on("data", (d) => console.log("[Bot]", d.toString().trim()));
  botProc.stderr.on("data", (d) =>
    console.error("[Bot ERR]", d.toString().trim()),
  );
  botProc.on("close", (code) => {
    console.log(`[Bot] Exited: ${code}`);
    botProc = null;
  });
  botProc.on("error", (err) =>
    console.error("[Electron] Spawn error:", err.message),
  );
}

// ── Wait for backend ───────────────────────────────────────────────────────
function waitForBackend(maxAttempts = 40, interval = 500) {
  return new Promise((resolve, reject) => {
    let attempts = 0;
    const check = () => {
      attempts++;
      const req = http.get("http://127.0.0.1:8765/health", (res) => {
        if (res.statusCode === 200) resolve();
        else if (attempts < maxAttempts) setTimeout(check, interval);
        else reject(new Error("Backend not ready"));
      });
      req.on("error", () => {
        if (attempts < maxAttempts) setTimeout(check, interval);
        else reject(new Error("Backend not reachable"));
      });
      req.setTimeout(400, () => req.destroy());
    };
    check();
  });
}

// ── Splash screen ──────────────────────────────────────────────────────────
function createSplash() {
  splashWindow = new BrowserWindow({
    width: 480,
    height: 320,
    frame: false,
    center: true,
    alwaysOnTop: true,
    resizable: false,
    backgroundColor: "#0a0a0f",
    webPreferences: { nodeIntegration: false, contextIsolation: true },
  });
  splashWindow.loadFile(path.join(__dirname, "..", "frontend", "splash.html"));
  splashWindow.on("closed", () => {
    splashWindow = null;
  });
}

// ── Main window ────────────────────────────────────────────────────────────
async function createMainWindow() {
  mainWindow = new BrowserWindow({
    width: 1300,
    height: 820,
    minWidth: 960,
    minHeight: 640,
    frame: false,
    center: true,
    backgroundColor: "#0a0a0f",
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, "preload.js"),
    },
    show: false,
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("http")) shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.loadFile(path.join(__dirname, "..", "frontend", "index.html"));

  mainWindow.once("ready-to-show", () => {
    if (splashWindow && !splashWindow.isDestroyed()) splashWindow.close();
    mainWindow.show();
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// ── IPC window controls ────────────────────────────────────────────────────
ipcMain.on("window-minimize", () => mainWindow && mainWindow.minimize());
ipcMain.on("window-maximize", () => {
  if (!mainWindow) return;
  mainWindow.isMaximized() ? mainWindow.unmaximize() : mainWindow.maximize();
});
ipcMain.on("window-close", () => mainWindow && mainWindow.close());

// ── App lifecycle ──────────────────────────────────────────────────────────
app.whenReady().then(async () => {
  createSplash();
  startBackend();

  try {
    await waitForBackend();
    console.log("[Electron] Backend ready!");
  } catch (e) {
    console.warn("[Electron] Backend timeout:", e.message);
  }

  await createMainWindow();
});

app.on("window-all-closed", () => {
  if (botProc) {
    botProc.kill();
    botProc = null;
  }
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (botProc) {
    botProc.kill();
    botProc = null;
  }
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createMainWindow();
});
