// Reads the text out of a brief: PDF (in the hidden page), Word, web page, rich text or plain text.
const fs = require("node:fs"), path = require("node:path"), zlib = require("node:zlib");
const unescape = (t) => t.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&nbsp;/g, " ").replace(/&#(\d+);/g, (_, n) => { try { return String.fromCodePoint(n); } catch { return ""; } }).replace(/&amp;/g, "&");
// One file out of a zip (a .docx is one). Reads the list at the end of the file, so odd zips simply give nothing.
function unzip(buf, name) {
  let e = buf.length - 22; while (e >= 0 && buf.readUInt32LE(e) !== 0x06054b50) e--; if (e < 0) return null;
  for (let n = buf.readUInt16LE(e + 10), p = buf.readUInt32LE(e + 16); n > 0 && buf.readUInt32LE(p) === 0x02014b50; n--) {
    const how = buf.readUInt16LE(p + 10), size = buf.readUInt32LE(p + 20), nl = buf.readUInt16LE(p + 28), at = buf.readUInt32LE(p + 42);
    if (buf.toString("utf8", p + 46, p + 46 + nl) === name) { const s = at + 30 + buf.readUInt16LE(at + 26) + buf.readUInt16LE(at + 28), d = buf.subarray(s, s + size); return how === 8 ? zlib.inflateRawSync(d, { maxOutputLength: 64e6 }) : how === 0 ? d : null; }
    p += 46 + nl + buf.readUInt16LE(p + 30) + buf.readUInt16LE(p + 32);
  }
  return null;
}
const docx = (buf) => { const x = unzip(buf, "word/document.xml"); return x ? unescape(x.toString("utf8").replace(/<w:(tab|br)\b[^>]*\/>/g, (_, t) => t === "tab" ? "\t" : "\n").replace(/<\/w:p>/g, "\n").replace(/<w:instrText[\s\S]*?<\/w:instrText>/g, "").replace(/<[^>]+>/g, "")) : ""; };
const html = (t) => unescape(t.replace(/<(script|style|head)\b[\s\S]*?<\/\1>/gi, "").replace(/<(br|\/p|\/div|\/li|\/h\d|\/tr)\b[^>]*>/gi, "\n").replace(/<[^>]+>/g, " ")).replace(/[ \t]+/g, " ").replace(/ ?\n ?/g, "\n");
function rtf(t) {
  let out = "", skip = 0; const stack = [];
  for (const m of t.matchAll(/\\([a-z]+)(-?\d+)? ?|\\'([0-9a-f]{2})|\\([^a-z])|([{}])|([^\\{}\r\n]+)/gi)) {
    const [, word, n, hex, sym, brace, text] = m;
    if (brace === "{") stack.push(skip); else if (brace === "}") skip = stack.pop() || 0;
    else if (sym === "*" || /^(fonttbl|colortbl|stylesheet|info|pict|header|footer|listtable|listoverridetable)$/.test(word || "")) skip = 1; else if (skip) continue;
    else if (word === "par" || word === "line") out += "\n"; else if (word === "tab") out += "\t"; else if (word === "u") { out += String.fromCharCode(Number(n) & 65535); } else if (hex) out += Buffer.from(hex, "hex").toString("latin1"); else if (sym && "\\{}".includes(sym)) out += sym; else if (text) out += text;
  }
  return out;
}
async function readText(f, pdf) {
  const e = path.extname(f).toLowerCase(); if (e === ".pdf") return pdf(f);
  const b = fs.readFileSync(f); if (e === ".docx") return docx(b); const t = b[0] === 0xff && b[1] === 0xfe ? b.toString("utf16le", 2) : b.toString("utf8").replace(/^\uFEFF/, "");
  return e === ".rtf" ? rtf(t) : /^\.html?$/.test(e) ? html(t) : t;
}
module.exports = { readText, unzip, docx, html, rtf };
