// The page talks to the app through the same small door as on the Mac: webkit.messageHandlers.ledger.postMessage.
const { contextBridge, ipcRenderer, webUtils } = require("electron");
contextBridge.exposeInMainWorld("webkit", { messageHandlers: { ledger: { postMessage: (m) => ipcRenderer.send("ledger", m) } } });

// Files dragged in from Explorer. The page gets a token for each, never a path it could ask for by itself.
let last = 0; const files = (e) => !!e.dataTransfer && [...e.dataTransfer.types].includes("Files");
const hover = (on, e) => { const now = Date.now(); if (on && now - last < 60) return; last = on ? now : 0; ipcRenderer.send("hover", on, Math.round(e.clientX), Math.round(e.clientY)); };
addEventListener("dragover", (e) => { if (!files(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; hover(true, e); }, true);
addEventListener("dragleave", (e) => { if (files(e) && !e.relatedTarget) hover(false, e); }, true);
addEventListener("drop", (e) => { if (!files(e)) return; e.preventDefault(); e.stopPropagation(); hover(false, e); ipcRenderer.send("drop", [...e.dataTransfer.files].map((f) => webUtils.getPathForFile(f)).filter(Boolean), Math.round(e.clientX), Math.round(e.clientY)); }, true);
