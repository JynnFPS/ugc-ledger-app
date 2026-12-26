// Makes page/ from the Mac app's own page: the same index.html, with the few words that only make sense on a Mac
// changed. It stops if a line it expects is gone or any Mac wording is left, so the two can't drift apart quietly.
const fs = require("node:fs"), path = require("node:path");
const WORDS = [
  ["<kbd>⌘K</kbd>", "<kbd>Ctrl K</kbd>"], ["press ⌘C.", "press Ctrl+C."],
  ["Your keys and sign-in are kept in the macOS Keychain, never in your data file or backups.", "Your keys and sign-in are encrypted by Windows for your account, never in your data file or backups."],
  ["Your Mac is letting the app read them", "Windows is letting the app read them"],
  ["Your Mac kept them locked. Ask again, type your Mac's password and press Always Allow.", "Windows couldn't unlock them. Ask again, or connect your accounts again in Settings."],
  ["Finish the sign-in in Terminal,", "Finish the sign-in in the window that opened,"],
  ["Claude isn't signed in on this Mac, so it can't edit yet.", "Claude isn't signed in on this computer yet."],
  [`"Menu bar", sw("menuBar", "Show UGC Ledger in the menu bar")`, `"Near the clock", sw("menuBar", "Show UGC Ledger next to the clock")`],
  ["Show clips I AirDrop to this Mac in Studio", "Show clips I send to this computer in Studio"], [" Your Mac asks you to allow that once.", ""],
  ["AirDrop clips to this Mac and they show up here.", "Save clips to your Downloads folder and they show up here."], ["On. If your Mac asks about Downloads, press Allow.", "On. New clips in Downloads show up here."],
  ["Show in Finder", "Show in folder"], ["~/Library/Application Support/UGC Ledger/data.json", "%APPDATA%\\\\UGC Ledger\\\\data.json"], ["Run setup.sh in your editor folder.", "It isn't made for Windows yet."],
  ["⇧⌘", "Ctrl+Shift+"], ["⌘", "Ctrl+"], ["Command-", "Ctrl+"],
  ["the Mac app", "the app"], ["this Mac", "this computer"], ["This Mac", "This computer"], ["a new Mac", "a new computer"],
];
const FONT = /-apple-system(?=,)/g;   // Windows' own font in its place, everywhere the page names the Mac's
const LEFT = /\bMacs?\b|macOS|Keychain|Finder\b|\bTerminal\b|AirDrop|System Settings|menu bar|[⌘⇧⌥]/;
// The window's own buttons sit at the top right, so that strip is what you drag it by, and full-screen views start below it.
const CSS = `<style>
  body::after { content: ""; position: fixed; top: 0; left: 0; right: 0; height: 32px; z-index: 2147483000; -webkit-app-region: drag; }
  ::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--ink) 22%, transparent); border: 3px solid transparent; background-clip: content-box; border-radius: 9px; }
  ::-webkit-scrollbar-thumb:hover { background-color: color-mix(in srgb, var(--ink) 40%, transparent); } ::-webkit-scrollbar-corner { background: transparent; }
</style>`;
// Notes in the code aren't shown to anyone, so they may say Mac.
const shown = (html) => html.split("\n").filter((l) => !/^\s*(\/\/|\/\*)/.test(l)).map((l) => l.replace(/\/\*.*?\*\//g, "").replace(/(^|\s)\/\/ .*$/, "")).join("\n").replace(/<!--[\s\S]*?-->/g, "");
function convert(html) {
  for (const [a, b] of WORDS) { if (!html.includes(a) && !["Command-", "a new Mac", "This Mac"].includes(a)) throw new Error(`The page no longer says: ${a}`); html = html.split(a).join(b); }
  if (!FONT.test(html)) throw new Error("The page no longer names its font."); html = html.replace(FONT, "'Segoe UI Variable Text', 'Segoe UI'");
  const bad = shown(html).split("\n").filter((l) => LEFT.test(l)).map((l) => l.slice(Math.max(0, l.search(LEFT) - 50), l.search(LEFT) + 60).trim()); if (bad.length) throw new Error("Still says Mac:\n  " + bad.join("\n  "));
  if (!html.includes("</head>")) throw new Error("No </head> to put the window's styles in."); return html.replace("</head>", () => CSS + "\n<!--LEDGER-->\n</head>");
}
if (require.main === module) {
  const src = [path.join(__dirname, ".."), path.join(__dirname, "..", "app")].find((d) => fs.existsSync(path.join(d, "index.html"))), to = path.join(__dirname, "page");
  fs.mkdirSync(to, { recursive: true }); fs.writeFileSync(path.join(to, "index.html"), convert(fs.readFileSync(path.join(src, "index.html"), "utf8"))); for (const f of ["plusjakarta.woff2", "icon.png"]) fs.copyFileSync(path.join(src, f), path.join(to, f));
  console.log("page/ is ready");
}
module.exports = { convert, WORDS, LEFT, shown };
