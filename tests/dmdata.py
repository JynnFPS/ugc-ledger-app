# Made-up answers from an auto-DM server, in the shapes the real one gives.
import datetime, json
IG, IG2, DMHOST = "17841400000000001", "17841400000000002", "https://dm.example.com"
NOW = datetime.datetime.now(datetime.timezone.utc)
def ago(minutes): return (NOW - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
def utcday(n): return (NOW - datetime.timedelta(days=n)).strftime("%Y-%m-%d")
def reel(i): return f"https://www.instagram.com/reel/ABC{i}x/"
LEDGER = [{"ig_id": IG, "username": "clips.daily", "health": {}, "posts": []}, {"ig_id": IG2, "username": "second.page", "health": {}, "posts": []}]
ACCOUNTS = [{"ig_id": IG, "username": "clips.daily", "created_at": ago(90000)}, {"ig_id": IG2, "username": "second.page", "created_at": ago(9000)}]
CAPS = ["How I study physics in half the time #study #physics", "The notes app nobody told you about", "POV: finals week and you found this", "3 tabs I keep open every day", "Stop highlighting your textbook"]
STATS = {"totalLeads": 1284, "leadsToday": 31, "leadsThisWeek": 212, "dmsSent": 1496, "dmsSentToday": 38, "commentsReceived": 1733, "commentsToday": 44, "storyMentions": 3,
    "topKeywords": [{"rule_matched": "link", "count": 902}, {"rule_matched": "follow-gate", "count": 388}, {"rule_matched": "every-comment", "count": 151}, {"rule_matched": "follow-gate:not-yet", "count": 55}],
    "dailyActivity": [{"date": utcday(n), "comments": 120 + (n * 37) % 160, "dms": 90 + (n * 29) % 130, "stories": 0} for n in range(0, 30) if n != 3],
    "hourlyActivity": [{"hour": h, "count": (h * 13) % 47 + (40 if 16 < h < 23 else 0)} for h in range(24)],
    "followers": {"current": 4821, "change": 163, "since": ago(1440 * 40), "updated": ago(10)}, "followGate": {"asked": 388, "tapped": 291, "confirmed": 236, "nudged": 55, "followedAfterNudge": 21},
    "funnel": {"commented": 1210, "dmed": 1161, "followed": 236, "clicked": 548, "totalClicks": 803, "linksSent": 1161, "trackingSince": ago(1440 * 30)}, "insights": "on", "reminders": {"sent": 84, "tappedAfter": 19, "skippedTapped": 40, "skippedWindow": 3, "waiting": 12},
    "posts": [{"post_id": f"180000{i}", "comments": 610 - i * 120, "dms": 540 - i * 110, "follows": 90 - i * 20, "clicks": 260 - i * 61, "caption": CAPS[i], "media_type": "VIDEO", "thumbnail_url": "", "permalink": reel(i), "posted_at": ago(1440 * (i + 2)), "like_count": 900, "comments_count": 610, "insights": json.dumps({"views": 91000 // (i + 1)}) if i < 4 else None} for i in range(5)]}
KINDS = [("comment", "link", "", ""), ("dm_sent", "", "Hey! Here's the link you asked for: https://dm.example.com/l/x1", "link"), ("link_clicked", "", "", ""), ("follow_confirmed", "", "", ""), ("dm_sent", "", "Follow me first, then tap the button", "follow-gate"), ("comment", "what app is that?? 😭", "", ""), ("story_mention", "", "", ""), ("dm_sent", "", "Did you get a chance to look?", "tap-reminder")]
MEDIA = [{"id": f"180000{i}", "caption": CAPS[i % 5], "media_type": "VIDEO", "thumbnail_url": "", "permalink": reel(i), "posted_at": ago(1440 * (i + 2))} for i in range(14)]
AB = [{"rule_id": "link", "variant": "A", "sent": 120, "tapped": 48}, {"rule_id": "link", "variant": "B", "sent": 118, "tapped": 66}]
CONFIG = {"link": "https://example.com/app", "linkButton": {"enabled": True, "text": "Get the link"}, "trackClicks": True, "tapReminder": {"enabled": True, "delayHours": 3, "message": "Did you get a chance to look? {link}"}, "replyToAll": {"enabled": True, "message": "Thanks for the comment! {link}"},
    "rules": [{"id": "link", "keywords": ["link", "app"], "reply": "Hey! Here's the link you asked for: {link}", "postIds": [], "answerDms": True, "link": "", "replyB": "Got you. It's here: {link}"}, {"id": "notes", "keywords": ["notes"], "reply": "Here are my notes: {link}", "postIds": ["1800001"], "answerDms": False, "link": "https://example.com/notes", "replyB": ""}],
    "followGate": {"enabled": True, "askMessage": "Hey! Follow {account} first, then tap the button and I'll send it over.", "notFollowingMessage": "Looks like you're not following yet. Follow and tap again!", "buttonText": "I followed ✅"}, "publicReply": {"enabled": True, "messages": ["Sent you a DM!", "Check your DMs"]}, "storyMention": {"enabled": False, "reply": ""},
    "flows": [{"id": "keep-me"}], "settings": {"replyOncePerUser": True}, "accountUsername": "clips.daily", "accountAvatar": "", "buttonTaps": True, "publicBase": DMHOST}
ANSWERS = {"accounts": ACCOUNTS, "stats": STATS, "media": MEDIA, "ab": AB, "config": CONFIG}
LEDGERDATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Glow", "status": "active", "base": 20, "platforms": ["Instagram"], "accounts": ["instagram:" + IG]}], "posts": [{"id": f"p{i}", "campaignId": "c1", "title": CAPS[i], "platform": "Instagram", "postedOn": (datetime.date.today() - datetime.timedelta(days=i + 2)).isoformat(), "views": 90000 // (i + 1), "url": reel(i)} for i in range(3)],
    "settings": {"dmUrl": DMHOST + "/dashboard/", "dmSource": "deployed", "goal": 2000}}
# Answers every question the page asked since the last call.
async def answer(pg, over=None, only=None):
    await pg.evaluate("""([A, only]) => { window.__ANS__ = window.__ANS__ || 0; const ms = window.__MSGS__, todo = ms.slice(window.__ANS__); window.__ANS__ = ms.length;
      for (const m of todo) if (m.tool && m.tool.op === 'dmRead' && (!only || only.includes(m.tool.what))) { const a = A[m.tool.what]; ledgerTool({kind: 'dmGot', what: m.tool.what, account: m.tool.account, key: m.tool.key, from: m.tool.url, ...(a && a.__error ? {error: a.__error} : {data: JSON.parse(JSON.stringify(a))})}); } }""", [{**ANSWERS, **(over or {})}, only])
