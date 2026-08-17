const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
  // Window controls
  minimize: () => ipcRenderer.send("window-minimize"),
  maximize: () => ipcRenderer.send("window-maximize"),
  close: () => ipcRenderer.send("window-close"),

  // Privacy & marketing stored in file (not localStorage)
  getStore: (key) => ipcRenderer.invoke("store-get", key),
  setStore: (key, value) => ipcRenderer.invoke("store-set", key, value),
});
