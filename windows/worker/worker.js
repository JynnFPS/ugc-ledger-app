// Reads pictures and sound from videos, in a page nobody sees. A port of Check.swift: nothing is sent anywhere.
const RATE = 8000, prints = new Map(), wait = (el, ev, ms) => new Promise((ok, no) => { const t = setTimeout(() => no(new Error("too slow")), ms), end = (f) => () => { clearTimeout(t); el.removeEventListener(ev, a); el.removeEventListener("error", b); f(); }, a = end(ok), b = end(() => no(new Error("can't be read"))); el.addEventListener(ev, a); el.addEventListener("error", b); });
const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
async function open(url) { const v = document.createElement("video"); v.muted = true; v.preload = "auto"; const p = wait(v, "loadeddata", 20000); v.src = url; await p; if (!v.videoWidth) throw new Error("no picture"); return v; }
const shut = (v) => { v.removeAttribute("src"); v.load(); };
async function seek(v, t) { t = Math.max(0, Math.min(t, v.duration - .03)); if (Math.abs(v.currentTime - t) < .001) return; const p = wait(v, "seeked", 10000); v.currentTime = t; await p; }
const drawn = (v, w, h) => { const c = canvas(w, h), x = c.getContext("2d", { willReadFrequently: true }); x.imageSmoothingQuality = "high"; x.drawImage(v, 0, 0, w, h); return c; };
function greys(v, w, h) {
  const mid = drawn(v, Math.max(w * 4, 68), Math.max(h * 4, 64)), c = canvas(w, h), x = c.getContext("2d", { willReadFrequently: true }); x.imageSmoothingQuality = "high"; x.drawImage(mid, 0, 0, w, h);
  const d = x.getImageData(0, 0, w, h).data, g = new Uint8Array(w * h); for (let i = 0; i < g.length; i++) g[i] = Math.round(.299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2]); return g;
}
// 256 bits: whether each spot is brighter than the one beside it.
function bits(g, flip) { const o = new Uint32Array(8); for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) if ((flip ? g[y * 17 + 15 - x] : g[y * 17 + x + 1]) > (flip ? g[y * 17 + 16 - x] : g[y * 17 + x])) o[(y * 16 + x) >> 5] |= 1 << (x + y * 16 & 31); return o; }
const ones = (n) => { n -= n >>> 1 & 0x55555555; n = (n & 0x33333333) + (n >>> 2 & 0x33333333); return ((n + (n >>> 4) & 0xf0f0f0f) * 0x1010101) >>> 24; }, apart = (a, b) => { let n = 0; for (let i = 0; i < 8; i++) n += ones(a[i] ^ b[i]); return n; };
async function heard(url) {
  try { const a = await new OfflineAudioContext(1, RATE * 40, RATE).decodeAudioData(await (await fetch(url)).arrayBuffer()), n = Math.min(a.length, RATE * 40), o = new Float32Array(n); for (let c = 0; c < a.numberOfChannels; c++) { const d = a.getChannelData(c); for (let i = 0; i < n; i++) o[i] += d[i] / a.numberOfChannels; } let s = 0; for (const x of o) s += x * x; s = Math.sqrt(s / n); if (!(s > .0005)) return new Float32Array(0); for (let i = 0; i < n; i++) o[i] /= s; return o; }
  catch { return new Float32Array(0); }   // no sound in it
}
function fft(re, im, back) {
  const n = re.length; for (let i = 1, j = 0; i < n; i++) { let b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
  for (let len = 2; len <= n; len <<= 1) { const h = len >> 1, a = (back ? 2 : -2) * Math.PI / len, cs = new Float64Array(h), sn = new Float64Array(h); for (let k = 0; k < h; k++) { cs[k] = Math.cos(a * k); sn[k] = Math.sin(a * k); }
    for (let i = 0; i < n; i += len) for (let k = 0; k < h; k++) { const p = i + k, q = p + h, x = re[q] * cs[k] - im[q] * sn[k], y = re[q] * sn[k] + im[q] * cs[k]; re[q] = re[p] - x; im[q] = im[p] - y; re[p] += x; im[p] += y; } }
}
// How much of the shorter sound is in the other one, wherever it starts: 1 is the same recording.
function soundMatch(a, b) {
  const short = Math.min(a.length, b.length); if (short <= RATE) return 0; let n = 1; while (n < a.length + b.length) n <<= 1;
  const ar = new Float64Array(n), ai = new Float64Array(n), br = new Float64Array(n), bi = new Float64Array(n); ar.set(a); br.set(b); fft(ar, ai); fft(br, bi);
  for (let i = 0; i < n; i++) { const x = ar[i] * br[i] + ai[i] * bi[i], y = ar[i] * bi[i] - ai[i] * br[i]; ar[i] = x; ai[i] = y; } fft(ar, ai, true); let top = 0; for (const x of ar) top = Math.max(top, Math.abs(x)); return Math.min(1, top / n / short);
}
const share = (x, y) => x.filter((f) => y.some((g) => apart(f, g) <= 30)).length / x.length, sameShots = (a, b) => !a.shots.length || !b.shots.length ? 0 : Math.max(share(a.shots, b.shots), share(a.flipped, b.shots));
const later = (v) => v.texts.filter((t) => +t.start > 15).map((t) => String(t.text || "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "")).filter((t) => t.length > 2);
const sameWords = (a, b) => { const x = later(a), y = new Set(later(b)); return x.length < 2 || !y.size ? 0 : x.filter((t) => y.has(t)).length / x.length; };
const sameCuts = (a, b) => a.cuts.length < 2 || b.cuts.length < 2 ? 0 : a.cuts.filter((c) => b.cuts.some((d) => Math.abs(c - d) <= 4)).length / Math.max(a.cuts.length, b.cuts.length);

const DO = {
  async frames({ url, times, size, q }) {
    const v = await open(url), secs = v.duration, shots = []; try {
      if (times === "grade") times = [.05, .8, 1.6, 2.5, ...Array.from({ length: 10 }, (_, i) => 2.5 + (secs - 2.7) * (i + 1) / 10)].filter((t) => t < secs && t >= 0); else times = times.map((t) => t > 0 && t < secs ? t : t < 0 ? Math.min(.6, secs / 2) : 0);
      const k = Math.min(1, size / v.videoWidth, size * 2 / v.videoHeight); for (const t of times) { await seek(v, t); shots.push([t, drawn(v, Math.max(1, Math.round(v.videoWidth * k)), Math.max(1, Math.round(v.videoHeight * k))).toDataURL("image/jpeg", q)]); }
    } finally { shut(v); } return { secs, shots };
  },
  async print({ key, url, pieces }) {
    const v = await open(url), p = { secs: v.duration, shots: [], flipped: [], pieces: !!pieces, texts: (pieces && pieces.texts) || [], cuts: [] };
    try { if (!(p.secs > .5)) throw new Error("too short"); for (let t = .05, step = Math.max(.25, p.secs / 160); t < p.secs; t += step) { await seek(v, t); const g = greys(v, 17, 16); if (Math.max(...g) - Math.min(...g) > 40) { p.shots.push(bits(g)); p.flipped.push(bits(g, true)); } } } finally { shut(v); }
    p.sound = await heard(url); let at = 0; for (const s of (pieces && pieces.shots) || []) p.cuts.push(at += Math.trunc(+s.frames || 0)); p.cuts.pop(); prints.set(key, p);
  },
  async compare({ me, url, past }) {
    const p = prints.get(me), v = await open(url), faint = []; let moves = 3; try {
      await seek(v, 0); const a = greys(v, 27, 48); for (let i = 1; i <= 15; i++) { const t = i / 5; if (t >= p.secs) break; await seek(v, t); const b = greys(v, 27, 48); let d = 0; for (let k = 0; k < a.length; k++) d += Math.abs(a[k] - b[k]); if (d / a.length > 5) { moves = t; break; } }
      // White words on a background nearly as bright. The background is the middle brightness of the box each line sits in.
      for (const x of p.texts.slice(0, 40)) {
        const s = +x.start / 30, z = Math.min(p.secs, +x.end / 30), size = +x.size, lines = String(x.text || "").split("\n"), bad = {}; if (x.outline === true || !(z > s) || !(size > 0)) continue;
        for (const k of [.2, .5, .8]) { await seek(v, s + (z - s) * k); const w = 270, h = 480, px = greys(v, w, h), f = w / 1080;
          lines.forEach((line, i) => { if (!/\p{L}/u.test(line)) return; const cy = (+x.y + (i - (lines.length - 1) / 2) * size * 1.12) * f, half = line.length * size * .27 * f, cx = +x.x * f, x0 = Math.max(0, Math.trunc(cx - half)), x1 = Math.min(w - 1, Math.trunc(cx + half)), y0 = Math.max(0, Math.trunc(cy - size * .55 * f)), y1 = Math.min(h - 1, Math.trunc(cy + size * .55 * f)); if (x1 <= x0 || y1 <= y0) return;
            const b = []; for (let y = y0; y <= y1; y++) for (let q = x0; q <= x1; q++) b.push(px[y * w + q]); b.sort((m, n) => m - n); const mid = b[Math.trunc(b.length * 2 / 5)] / 255, lum = mid <= .04045 ? mid / 12.92 : ((mid + .055) / 1.055) ** 2.4; if (1.05 / (lum + .05) < 2) bad[i] = (bad[i] || 0) + 1; }); }
        const weak = Object.keys(bad).filter((i) => bad[i] * 2 > 3).map(Number).sort((m, n) => m - n); if (weak.length) faint.push({ text: weak.map((i) => lines[i]).join(" "), at: Math.round(s * 10) / 10 });
      }
    } finally { shut(v); }
    const first = p.texts.length ? Math.min(...p.texts.map((t) => +t.start / 30)) : null;
    return { secs: p.secs, pieces: p.pieces, moves, faint, silent: !p.sound.length, ...(first != null ? { firstText: first } : {}), past: past.filter(([, k]) => prints.has(k)).map(([k, id]) => { const o = prints.get(id); return { k, footage: sameShots(p, o), sound: soundMatch(p.sound, o.sound), words: sameWords(p, o), cuts: sameCuts(p, o), secs: o.secs }; }) };
  },
  async shrink({ data, size }) { const b = await createImageBitmap(await (await fetch(`data:image/jpeg;base64,${data}`)).blob()), k = Math.min(1, size / b.width), c = canvas(Math.max(1, Math.round(b.width * k)), Math.max(1, Math.round(b.height * k))), x = c.getContext("2d"); x.imageSmoothingQuality = "high"; x.drawImage(b, 0, 0, c.width, c.height); return c.toDataURL("image/jpeg", .8); },
  async pdf({ data }) {
    const lib = await import("/pdf.mjs"); lib.GlobalWorkerOptions.workerSrc = "/pdf.worker.mjs"; const d = await lib.getDocument({ data: Uint8Array.from(atob(data), (c) => c.charCodeAt(0)), isEvalSupported: false }).promise, out = [];
    for (let i = 1; i <= Math.min(d.numPages, 100); i++) { const t = await (await d.getPage(i)).getTextContent(); out.push(t.items.map((x) => x.str + (x.hasEOL ? "\n" : "")).join("")); } return out.join("\n");
  },
};
window.go = (what, args) => DO[what](args);
