// Lets Claude read your ledger (never change it). Claude starts it and talks to it over stdin/stdout, one JSON message
// a line. It reads data.json fresh for every question. A port of MCP.swift.
const fs = require("node:fs"), { DATA, ledger, parse, isObj, day } = require("./lib/core"), { version } = require("./package.json");
const none = { type: "object", properties: {} }, tools = [
  { name: "ledger_campaigns", description: "UGC campaigns: status, pay rules (base pay, per 1,000 views, bonuses by views), content rules, posts per day, posting times, and what's been paid.", inputSchema: none },
  { name: "ledger_videos", description: "Posted videos with views, likes, comments, skipRate (percent who left in the first 3 seconds, lower is better), watchSecs (average seconds watched), campaign, platform, date and link. Newest first unless sorted by views.", inputSchema: { type: "object", properties: { campaign: { type: "string", description: "Only this campaign (part of its name)" }, days: { type: "integer", description: "Only videos posted in the last N days" }, sort: { type: "string", enum: ["newest", "views"] }, limit: { type: "integer", description: "Default 30, at most 200" } } } },
  { name: "ledger_studio", description: "Videos being worked on (to edit, to grade, ready to post, scheduled) and what's planned in the calendar.", inputSchema: none },
];
const pick = (x, keys) => Object.fromEntries(keys.split(" ").filter((k) => x[k] != null && x[k] !== "" && !(Array.isArray(x[k]) && !x[k].length)).map((k) => [k, x[k]]));
function call(name, a) {
  let o = null; try { o = ledger(fs.readFileSync(DATA, "utf8")); } catch {} if (!o) return { error: "The ledger is empty." };
  const list = (k) => Array.isArray(o[k]) ? o[k].filter(isObj) : [], names = new Map(list("campaigns").map((c) => [c.id, c.name || ""])), campaign = (x) => names.get(x.campaignId) || "", n = (v) => Number(v) || 0;
  if (name === "ledger_campaigns") return { monthlyGoal: (o.settings && o.settings.goal) || 0, campaigns: list("campaigns").map((c) => ({ ...pick(c, "name brand status start end base minViews cpm cap maxVideos flat tiers tierMode postsPerDay slotDays slotTimes payEvery payDay rules platforms"), paid: list("payments").filter((p) => p.campaignId === c.id).reduce((s, p) => s + n(p.amount), 0) })) };
  if (name === "ledger_videos") {
    let v = list("posts"); if (a.campaign) v = v.filter((x) => campaign(x).toLowerCase().includes(String(a.campaign).toLowerCase())); if (n(a.days) > 0) { const from = day(new Date(Date.now() - n(a.days) * 864e5)); v = v.filter((x) => String(x.postedOn || "") >= from); }
    v = [...v].sort(a.sort === "views" ? (x, y) => n(y.views) - n(x.views) : (x, y) => String(y.postedOn || "").localeCompare(String(x.postedOn || "")));
    return { total: v.length, videos: v.slice(0, Math.max(1, Math.min(200, n(a.limit) || 30))).map((x) => ({ ...pick(x, "title platform postedOn views likes comments shares skipRate watchSecs trial url secs topic hook"), campaign: campaign(x) })) };
  }
  if (name === "ledger_studio") return { studio: list("studio").map((x) => ({ ...pick(x, "title caption when ok posted made trial stats"), campaign: campaign(x), edited: !!x.out, ...(x.grade ? { score: x.grade.score } : {}), ...(x.job ? { posting: x.job.status } : {}) })), planned: list("plans").filter((x) => !x.postId).map((x) => ({ ...pick(x, "title date script"), campaign: campaign(x) })) };
  return null;
}
function answer(line) {
  const m = parse(line); if (!isObj(m) || m.id == null) return null; const p = m.params || {}, ok = (result) => ({ jsonrpc: "2.0", id: m.id, result }), no = (code, message) => ({ jsonrpc: "2.0", id: m.id, error: { code, message } });
  if (m.method === "initialize") return ok({ protocolVersion: p.protocolVersion || "2025-06-18", capabilities: { tools: {} }, serverInfo: { name: "ugc-ledger", version } });
  if (m.method === "ping") return ok({}); if (m.method === "tools/list") return ok({ tools });
  if (m.method === "tools/call") { const r = call(p.name, isObj(p.arguments) ? p.arguments : {}); return r ? ok({ content: [{ type: "text", text: JSON.stringify(r) }] }) : no(-32602, "No such tool"); }
  return no(-32601, "Not supported");
}
if (require.main === module) { let rest = ""; process.stdin.setEncoding("utf8"); process.stdin.on("data", (d) => { rest += d; const l = rest.split("\n"); rest = l.pop(); for (const x of l) { const a = answer(x); if (a) process.stdout.write(JSON.stringify(a) + "\n"); } }); }
module.exports = { answer, call };
