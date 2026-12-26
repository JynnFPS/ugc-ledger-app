// Linked accounts: signs in to TikTok, Instagram and YouTube with your own developer apps, then fetches your recent
// videos with their views, likes, comments and shares. A port of Social.swift, with the same messages to the page.
//
// App keys and sign-ins are kept by core.js's Secret, never in data.json and never in the page. Sign-in:
//   YouTube, TikTok: your browser, coming back to http://127.0.0.1:53682/callback/ (or 53683, 53684)
//   Instagram:       a small window in the app; its redirect is caught there and never loaded
const http = require("node:http"), crypto = require("node:crypto");
const { Secret, parse, isObj, str, day } = require("./core");

const PLATFORMS = ["tiktok", "instagram", "youtube"], NAMES = { tiktok: "TikTok", instagram: "Instagram", youtube: "YouTube" };
const PORTS = [53682, 53683, 53684], back = (p) => `http://127.0.0.1:${p}/callback/`, IG_REDIRECT = "https://localhost/ugcledger/instagram/";
class SocialError extends Error {
  constructor(m, relink = false) { super(m); this.relink = relink; }
  get limited() { return /limit reached|too many calls/i.test(this.message); }   // asking again would only make it worse
}
const int = (v) => typeof v === "number" ? Math.trunc(v) : typeof v === "string" && /^-?\d+$/.test(v) ? Number(v) : null;
const encode = (o) => Object.keys(o).sort().map((k) => `${enc(k)}=${enc(o[k])}`).join("&");
const enc = (s) => encodeURIComponent(String(s)).replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
const randomState = () => crypto.randomBytes(24).toString("hex");
function pkce() {
  const c = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~", verifier = Array.from({ length: 64 }, () => c[crypto.randomInt(c.length)]).join(""), h = crypto.createHash("sha256").update(verifier).digest();
  return { verifier, challenge: h.toString("base64url"), hex: h.toString("hex") };   // TikTok's desktop sign-in wants it as hex
}
// The message in Google's, TikTok's or Meta's error shapes, or "" when there's no error.
function apiError(b) {
  if (isObj(b.error)) return b.error.code === "ok" ? "" : str(b.error.message) || String(b.error.code || "Unknown error");
  if (typeof b.error === "string") return [b.error, str(b.error_description)].filter(Boolean).join(": ");
  return str(b.error_message);
}
async function call(url, { method = "GET", query, form, json, bearer } = {}) {
  let u = url; if (query && Object.keys(query).length) u += (url.includes("?") ? "&" : "?") + encode(query);
  const headers = {}; let body;
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  if (form) { headers["Content-Type"] = "application/x-www-form-urlencoded"; body = encode(form); } else if (json) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  let r; try { r = await fetch(u, { method, headers, body, signal: AbortSignal.timeout(30000) }); }
  catch (e) { throw new SocialError(e.name === "TimeoutError" ? "It took too long to answer." : "Couldn't connect. Check your internet connection."); }
  const o = parse(await r.text()), b = isObj(o) ? o : {}, bad = apiError(b);
  if (!r.ok || bad) { const m = bad || `HTTP ${r.status}`; throw new SocialError(m, r.status === 401 || /invalid_grant|access_token_invalid|expired/i.test(m)); }
  return b;
}

const date = (s) => { if (!s) return null; const d = new Date(String(s).replace(/([+-]\d\d)(\d\d)$/, "$1:$2")); return isNaN(d) ? null : d; };
const isoDay = (s) => { const d = date(s); return d ? day(d) : str(s, 10); }, isoSecs = (s) => { const d = date(s); return d ? Math.floor(d / 1000) : null; };
const clean = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v != null));
const Parse = {
  youtube: (L) => L.filter((v) => typeof v.id === "string").map((v) => { const s = v.snippet || {}, t = v.statistics || {}; return clean({ id: v.id, url: `https://www.youtube.com/watch?v=${v.id}`, title: str(s.title), postedOn: isoDay(s.publishedAt), views: int(t.viewCount), likes: int(t.likeCount), comments: int(t.commentCount), at: isoSecs(s.publishedAt), thumb: `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg` }); }),
  tiktok: (L) => L.filter((v) => v.id != null).map((v) => { const at = int(v.create_time); return clean({ id: String(v.id), url: str(v.share_url) || `https://www.tiktok.com/video/${v.id}`, title: str(v.title) || str(v.video_description), postedOn: at ? day(new Date(at * 1000)) : "", views: int(v.view_count), likes: int(v.like_count), comments: int(v.comment_count), shares: int(v.share_count), at, thumb: str(v.cover_image_url) || null }); }),
  instagram: (m) => m.id == null ? null : clean({ id: String(m.id), url: str(m.permalink), title: str(m.caption, 120), postedOn: isoDay(m.timestamp), likes: int(m.like_count), comments: int(m.comments_count), at: isoSecs(m.timestamp), thumb: str(m.thumbnail_url) || null }),
  insights(ins, v) {
    for (const r of (ins && ins.data) || []) {
      const x = r.values && r.values[0] ? r.values[0].value : r.total_value && r.total_value.value, n = Number(x) || 0;
      // 0 means Instagram hasn't worked it out yet. A share comes as 38.2 or 0.382, a time in milliseconds.
      if (r.name === "reels_skip_rate" && n > 0) v.skip = Math.min(100, n <= 1 ? n * 100 : n);
      if (r.name === "ig_reels_avg_watch_time" && n > 0) v.watch = n >= 200 ? n / 1000 : n;
      if (r.name === "views" && x != null) v.views = Math.trunc(n);
      if (r.name === "shares" && x != null) v.shares = Math.trunc(n);
    }
  },
};

const DONE = (ok) => `<!doctype html><meta charset="utf-8"><title>UGC Ledger</title><body style="font:16px 'Segoe UI',sans-serif;background:#F6F5F3;color:#1C1B1A;display:grid;place-items:center;height:90vh;margin:0"><div style="text-align:center"><h2 style="margin:0 0 8px">${ok ? "You're signed in" : "Sign-in didn't finish"}</h2><p style="color:#6F6E6B;margin:0">You can close this tab and go back to UGC Ledger.</p></div>`;
// Listens on this computer only, for the one browser request that carries the sign-in code.
async function receiver() {
  let give, fail, timer; const answer = new Promise((a, b) => { give = a; fail = b; }); answer.catch(() => {});
  const s = http.createServer((q, r) => {
    const u = new URL(q.url, "http://127.0.0.1"); if (!/^\/callback\/?$/.test(u.pathname)) { r.writeHead(404).end("Not found"); return; }
    const x = Object.fromEntries(u.searchParams); r.writeHead(200, { "Content-Type": "text/html; charset=utf-8", Connection: "close" }).end(DONE("code" in x)); give(x); close();
  });
  const close = () => { clearTimeout(timer); s.close(); }; let port = 0, why = "";
  for (const p of PORTS) if (await new Promise((ok) => { s.once("error", (e) => { why = e.code; ok(false); }); s.listen(p, "127.0.0.1", () => ok(true)); })) { port = p; break; }
  if (!port) throw new SocialError(`Couldn't listen for the sign-in on ports ${PORTS.join(", ")} (${why}). Try again in a minute.`);
  s.removeAllListeners("error"); s.on("error", () => {});
  const no = (m) => { fail(new SocialError(m)); close(); }; timer = setTimeout(() => no("Sign-in timed out. Try again."), 300e3);
  return { redirect: back(port), answer, cancel: () => no("Sign-in cancelled.") };
}

class Social {
  // send(event) gives the page an answer; open(url) opens your browser; signIn(url, redirect) is the Instagram window
  constructor({ send, open, signIn }) { Object.assign(this, { emit: send, open, signIn, busy: new Set(), syncing: false, host: "", hosted: new Set(), rec: null, stopHosted: false }); }
  keys(p) { return Secret.read(`${p}.keys`); }
  accounts(p) { const l = Secret.read(`${p}.accounts`); return Array.isArray(l) ? l : []; }
  put(p, l) { return Secret.write(`${p}.accounts`, l.length ? l : null); }
  static id(t) { return String(t.userId || t.name || "account").replace(/[^A-Za-z0-9_.-]/g, "_").slice(0, 80); }
  token(id) { const t = this.accounts("instagram").find((x) => Social.id(x) === id); return t ? t.access : ""; }
  fail(p, e) { this.emit({ type: "error", platform: p || "", message: e.message, relink: !!e.relink }); }

  handle(m) {
    const p = PLATFORMS.includes(m.platform) ? m.platform : null;
    if (m.op === "status") this.status();
    else if (m.op === "hosted") this.setHost(m.url);
    else if (m.op === "configure") {
      const clientId = str(m.clientId).trim(), clientSecret = str(m.clientSecret).trim(); if (!p || !clientId || !clientSecret) { this.fail(p, new SocialError("Fill in both the app ID and the secret.")); return; }
      if (!Secret.write(`${p}.keys`, { clientId, clientSecret, redirect: str(m.redirect).trim() || null })) this.fail(p, new SocialError("Windows wouldn't save it. Try again."));
      this.status();
    } else if (m.op === "forget" && p) { Secret.write(`${p}.keys`, null); this.put(p, []); this.status(); }
    else if (m.op === "unlink" && p) { this.put(p, m.account ? this.accounts(p).filter((t) => Social.id(t) !== m.account) : []); this.status(); }
    else if (m.op === "link" && p) this.link(p);
    else if (m.op === "cancel") { if (this.rec) this.rec.cancel(); this.stopHosted = true; }
    else if (m.op === "sync") this.sync(p);
    else if (m.op === "unlock") { Secret.again(); this.status(); }
  }
  async setHost(raw) {
    let u; try { u = new URL(str(raw).trim()); } catch {} this.host = ""; this.hosted = new Set();
    if (u && u.protocol === "https:" && u.hostname) { this.host = u.origin; try { const r = await call(`${u.origin}/connect/platforms`); this.hosted = new Set(PLATFORMS.filter((p) => r[p] === true)); } catch {} }
    this.status();
  }
  status() {
    const out = {};
    for (const p of PLATFORMS) {
      const k = this.keys(p), l = this.accounts(p);
      out[p] = clean({ configured: !!k, hosted: !k && this.hosted.has(p), linked: !!l.length, busy: this.busy.has(p), redirect: p === "instagram" ? (k && k.redirect) || IG_REDIRECT : back(PORTS[0]), redirects: p === "instagram" ? [] : PORTS.map(back), list: l.map((t) => ({ id: Social.id(t), name: t.name || "" })), clientId: k ? k.clientId : null, name: l[0] ? l[0].name : null });
    }
    this.emit({ type: "status", accounts: out, syncing: this.syncing });
  }

  async link(p) {
    const k = this.keys(p); if (!k && !(this.hosted.has(p) && this.host)) { this.fail(p, new SocialError(`Set up ${NAMES[p]} first.`)); return; }
    if (this.busy.has(p)) return; this.busy.add(p); this.status();
    try {
      const t = k ? await this[p](k) : await this.linkHosted(p, this.host); this.busy.delete(p); this.adopt(p, t);
    } catch (e) { this.fail(p, e); } finally { this.busy.delete(p); this.status(); }
  }
  // Signing in to an account that's already connected refreshes it; a new one is added.
  adopt(p, t) {
    if (!this.put(p, [...this.accounts(p).filter((x) => Social.id(x) !== Social.id(t)), t])) { this.fail(p, new SocialError("Windows wouldn't save the sign-in. Try again.")); return; }
    this.status(); this.emit({ type: "linked", platform: p, name: t.name || "", account: `${p}:${Social.id(t)}` }); this.sync(p);
  }
  make(access, expiresIn, more) { return { access, expires: Date.now() + expiresIn * 1000, issued: Date.now(), ...more }; }
  // Through your Connect server: it shows the platform's permission screen, and the finished sign-in is picked up
  // with the random state only this app knows. Up to 10 minutes.
  async linkHosted(p, host) {
    const state = randomState(), until = Date.now() + 600e3; this.stopHosted = false; this.open(`${host}/connect/${p}?state=${state}`);
    while (Date.now() < until) {
      await new Promise((r) => setTimeout(r, 2000)); if (this.stopHosted) throw new SocialError("Cancelled.");
      const r = await call(`${host}/connect/result`, { query: { state } }); if (r.access) return this.make(r.access, int(r.expires_in) || 86400, { refresh: r.refresh || null, userId: r.user_id ? String(r.user_id) : null, name: r.name || null, via: host });
    }
    throw new SocialError("Sign-in timed out. Press Connect again.");
  }
  async browserCode(state, url) {
    const r = await receiver(); this.rec = r; try { this.open(url(r.redirect)); return { code: this.check(await r.answer, state), redirect: r.redirect }; } finally { this.rec = null; }
  }
  check(q, state) {
    if (q.error) throw new SocialError(`Sign-in was declined: ${[q.error, q.error_description].filter(Boolean).join(" – ")}`);
    if (q.state !== state) throw new SocialError("Sign-in came back from the wrong request. Try again.");
    if (!q.code) throw new SocialError("Sign-in didn't return a code. Try again."); return q.code;
  }
  async youtube(k) {
    const x = pkce(), state = randomState(), { code, redirect } = await this.browserCode(state, (r) => "https://accounts.google.com/o/oauth2/v2/auth?" + encode({ client_id: k.clientId, redirect_uri: r, response_type: "code", scope: "https://www.googleapis.com/auth/youtube.readonly", code_challenge: x.challenge, code_challenge_method: "S256", state, access_type: "offline", prompt: "consent select_account" }));
    const r = await call("https://oauth2.googleapis.com/token", { method: "POST", form: { client_id: k.clientId, client_secret: k.clientSecret, code, code_verifier: x.verifier, grant_type: "authorization_code", redirect_uri: redirect } });
    if (!r.access_token) throw new SocialError("YouTube didn't return a token.");
    const c = await call("https://www.googleapis.com/youtube/v3/channels", { query: { part: "snippet", mine: "true" }, bearer: r.access_token }), i = (c.items || [])[0]; if (!i) throw new SocialError("That Google account has no YouTube channel.");
    return this.make(r.access_token, int(r.expires_in) || 3600, { refresh: r.refresh_token || null, userId: i.id, name: str(i.snippet && i.snippet.title) });
  }
  async tiktok(k) {
    const x = pkce(), state = randomState(), { code, redirect } = await this.browserCode(state, (r) => "https://www.tiktok.com/v2/auth/authorize/?" + encode({ client_key: k.clientId, response_type: "code", scope: "user.info.basic,video.list", redirect_uri: r, state, code_challenge: x.hex, code_challenge_method: "S256", disable_auto_auth: "1" }));
    const t = this.tt(await call("https://open.tiktokapis.com/v2/oauth/token/", { method: "POST", form: { client_key: k.clientId, client_secret: k.clientSecret, code, grant_type: "authorization_code", redirect_uri: redirect, code_verifier: x.verifier } }));
    const u = await call("https://open.tiktokapis.com/v2/user/info/", { query: { fields: "open_id,display_name" }, bearer: t.access }); t.name = str(u.data && u.data.user && u.data.user.display_name) || null; return t;
  }
  tt(r) { if (!r.access_token) throw new SocialError("TikTok didn't return a token."); return this.make(r.access_token, int(r.expires_in) || 7200, { refresh: r.refresh_token || null, userId: r.open_id || null }); }
  async instagram(k) {
    const redirect = k.redirect || IG_REDIRECT, state = randomState(), q = await this.signIn("https://www.instagram.com/oauth/authorize?" + encode({ client_id: k.clientId, redirect_uri: redirect, response_type: "code", scope: "instagram_business_basic,instagram_business_manage_insights", state }), redirect);
    if (!q) throw new SocialError("Sign-in cancelled."); const code = this.check({ ...q, code: str(q.code).replace(/#_$/, "") }, state);
    let r = await call("https://api.instagram.com/oauth/access_token", { method: "POST", form: { client_id: k.clientId, client_secret: k.clientSecret, grant_type: "authorization_code", redirect_uri: redirect, code } }); if (Array.isArray(r.data) && r.data[0]) r = r.data[0];
    if (!r.access_token) throw new SocialError("Instagram didn't return a token.");
    const l = await call("https://graph.instagram.com/access_token", { query: { grant_type: "ig_exchange_token", client_secret: k.clientSecret, access_token: r.access_token } }); if (!l.access_token) throw new SocialError("Instagram didn't return a long-lived token.");
    const me = await call("https://graph.instagram.com/me", { query: { fields: "user_id,username", access_token: l.access_token } }), id = me.user_id ?? me.id ?? r.user_id;
    return this.make(l.access_token, int(l.expires_in) || 5184000, { refresh: null, userId: id == null ? null : String(id), name: str(me.username) || null });
  }

  // A sign-in that's good for the next few minutes, renewed if it needs it.
  async fresh(p, t) {
    t = { ...t }; const left = (t.expires - Date.now()) / 1000, set = (a, secs, refresh) => { t.access = a; t.expires = Date.now() + secs * 1000; if (refresh) t.refresh = refresh; };
    if (p === "instagram") {   // these last 60 days, and can be renewed once they're a day old
      if (left <= 0) throw new SocialError("Instagram sign-in expired. Connect again.", true);
      if ((!t.access.startsWith("IG") && t.via) || left > 30 * 86400 || Date.now() - t.issued < 86400e3) return t;
      const r = await call("https://graph.instagram.com/refresh_access_token", { query: { grant_type: "ig_refresh_token", access_token: t.access } }); if (!r.access_token) return t; set(r.access_token, int(r.expires_in) || 5184000); t.issued = Date.now();
    } else {
      if (left > 300) return t; if (!t.refresh) throw new SocialError("Sign-in expired. Connect again.", true);
      const k = this.keys(p);
      if (p === "tiktok" && t.via) { const r = await call(`${t.via}/connect/tiktok/refresh`, { method: "POST", form: { refresh_token: t.refresh } }); if (!r.access) throw new SocialError("TikTok sign-in expired. Connect again.", true); set(r.access, int(r.expires_in) || 86400, r.refresh); }
      else if (!k) throw new SocialError("Set up this platform again.", true);
      else if (p === "youtube") { const r = await call("https://oauth2.googleapis.com/token", { method: "POST", form: { client_id: k.clientId, client_secret: k.clientSecret, refresh_token: t.refresh, grant_type: "refresh_token" } }); if (!r.access_token) throw new SocialError("YouTube sign-in expired. Connect again.", true); set(r.access_token, int(r.expires_in) || 3600, r.refresh_token); }
      else { const n = this.tt(await call("https://open.tiktokapis.com/v2/oauth/token/", { method: "POST", form: { client_key: k.clientId, client_secret: k.clientSecret, grant_type: "refresh_token", refresh_token: t.refresh } })); t.access = n.access; t.expires = n.expires; t.refresh = n.refresh || t.refresh; }
    }
    this.put(p, this.accounts(p).map((x) => Social.id(x) === Social.id(t) ? t : x)); return t;
  }

  async sync(only) {
    const on = PLATFORMS.filter((p) => (!only || p === only) && this.accounts(p).length); if (!on.length) { this.emit({ type: "syncDone" }); return; } if (this.syncing) return;
    this.syncing = true; this.status();
    for (const p of on) {
      const all = []; let failed = false;
      for (const a of this.accounts(p)) {
        const account = `${p}:${Social.id(a)}`, accountName = a.name || "";
        try { const t = await this.fresh(p, a); for (const v of await this[p + "Videos"](t)) all.push({ ...v, account, accountName }); }
        catch (e) { failed = true; this.emit({ type: "error", platform: p, account, message: (accountName ? `${accountName}: ` : "") + e.message, relink: !!e.relink }); }
      }
      if (all.length || !failed) this.emit({ type: "videos", platform: p, videos: all });   // every account at once, so the page sees the whole list
    }
    this.syncing = false; this.emit({ type: "syncDone" }); this.status();
  }
  async youtubeVideos(t) {
    const yt = (what, query) => call(`https://www.googleapis.com/youtube/v3/${what}`, { query, bearer: t.access }), c = await yt("channels", { part: "contentDetails", mine: "true" }), up = c.items && c.items[0] && c.items[0].contentDetails && (c.items[0].contentDetails.relatedPlaylists || {}).uploads; if (!up) return [];
    const ids = []; let page = ""; for (let n = 0; n < 2; n++) { const r = await yt("playlistItems", { part: "contentDetails", playlistId: up, maxResults: "50", ...(page ? { pageToken: page } : {}) }); for (const i of r.items || []) if (i.contentDetails && i.contentDetails.videoId) ids.push(i.contentDetails.videoId); page = r.nextPageToken; if (!page) break; }
    const out = []; for (let i = 0; i < ids.length; i += 50) out.push(...Parse.youtube((await yt("videos", { part: "snippet,statistics", id: ids.slice(i, i + 50).join(",") })).items || [])); return out;
  }
  async tiktokVideos(t) {
    const out = []; let cursor = null;
    for (let n = 0; n < 5; n++) {
      const r = await call("https://open.tiktokapis.com/v2/video/list/", { method: "POST", query: { fields: "id,create_time,title,video_description,share_url,view_count,like_count,comment_count,share_count,cover_image_url" }, json: { max_count: 20, ...(cursor != null ? { cursor } : {}) }, bearer: t.access }), d = r.data || {};
      out.push(...Parse.tiktok(d.videos || [])); if (d.has_more !== true || int(d.cursor) == null) break; cursor = int(d.cursor);
    }
    return out;
  }
  // See Social.swift for why it asks this way: numbers come along inside each page, and are only asked for one by one
  // when Instagram refuses that, since every call counts toward the same hourly limit as your auto-DMs.
  async instagramVideos(t) {
    const who = t.userId || "me", g = t.access.startsWith("IG") || !t.via ? "https://graph.instagram.com" : "https://graph.facebook.com/v21.0", REELS = "ig_reels_avg_watch_time,reels_skip_rate";
    const base = "id,permalink,timestamp,media_type,thumbnail_url,like_count,comments_count", inside = ",insights.metric(views,shares)", richer = `,insights.metric(views,shares,${REELS})`;
    let rich = true, askEach = 12, caption = ",caption", after = "", place = 0; const out = [], seen = new Set();
    const page = (fields) => call(`${g}/${who}/media`, { query: { fields, limit: "50", access_token: t.access, ...(after ? { after } : {}) } }), ask = (id, metric) => call(`${g}/${id}/insights`, { query: { metric, access_token: t.access } });
    const or = async (a, b) => { try { return await a(); } catch (e) { if (e.relink || e.limited) throw e; return b(e); } };
    for (let n = 0; n < 20; n++) {
      let r; const usual = () => or(() => page(base + caption + inside), () => or(() => page(base + caption), (e) => { if (!caption) throw e; caption = ""; return page(base); }));
      try { r = rich ? await or(() => page(base + caption + richer), () => { rich = false; return usual(); }) : await usual(); } catch (e) { if (!n) throw e; break; }
      for (const m of r.data || []) {
        const v = Parse.instagram(m); if (!v || seen.has(v.id)) continue; seen.add(v.id);
        if (isObj(m.insights)) Parse.insights(m.insights, v); else if (place < 30 && m.media_type !== "CAROUSEL_ALBUM") try { Parse.insights(await ask(v.id, "views,shares"), v); } catch {}
        if (!rich && askEach > 0 && v.skip == null && m.media_type === "VIDEO") { askEach--; try { Parse.insights(await ask(v.id, REELS), v); } catch (e) { if (e.relink || e.limited) askEach = 0; } }
        place++; out.push(v);
      }
      const c = r.paging && r.paging.cursors && r.paging.cursors.after; if (!r.paging || !r.paging.next || !c || c === after || out.length >= 500) break; after = c;
    }
    return out;
  }
}
module.exports = { Social, Parse, call, pkce, encode, receiver };
