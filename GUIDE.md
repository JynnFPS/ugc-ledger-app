# UGC Ledger: how everything works

A Mac app for tracking UGC campaigns, posts and earnings. A small Swift window (`App.swift`) around one web page (`index.html`).

## Install

Double-click **Install UGC Ledger.command** in this folder (or run the line below). If the build fails, the error is saved in `build.log`.

```
cd ugc-ledger-app
bash install.sh
```

It builds the app into `~/Applications/UGC Ledger.app` and opens it. Run it again after any change to the code.

## Giving it to other people

```
cd ugc-ledger-app
bash package.sh
```

makes `dist/UGC-Ledger.dmg`, for Apple and Intel Macs (macOS 13 or newer). It holds only the app, never your data. Nothing is uploaded. The app isn't notarized by Apple (that needs a $99 a year developer account), so people have to press **Open Anyway** once; the note inside the download says how.

A new person sees **Getting set up** on Home: add a campaign, get their own auto-DM server, connect Instagram on it, then connect the account to a campaign. Their server walks them through the Meta part and checks each step.

To see what they see without touching your data:

```
UGC_LEDGER_TRY=test "$HOME/Applications/UGC Ledger.app/Contents/MacOS/UGCLedger"
```

## Where your data lives

`~/Library/Application Support/UGC Ledger/data.json`. Reinstalling never touches it. Settings also has Export / Import backup and CSV export.

Backups are kept automatically in `backups/` next to it:

- `data-YYYY-MM-DD.json`: your data as it was before the first change of that day (last 30 days).
- `before-import-….json` and `before-wipe-….json`: taken right before an import or "Delete everything" (last 20).
- If `data.json` is ever damaged, the app moves it aside as `data.damaged-….json` and opens the newest good backup instead.

Your last edit is saved even if you quit, close the window or reload right after making it, including a number you're still typing. The sidebar says "All changes saved" only once the data is really on disk, and shows a warning if saving fails.

## Campaigns

Each campaign is usually one brand account you post to. Press **New campaign** and fill in the deal:

- **Pay per video:** base pay, the minimum views a video needs to earn it, pay per 1K views, and a cap per video. Also "paid videos a month" (videos past that number in a month earn nothing).
- **View bonuses:** rows of "at N views, +$X". Load them from the brand's bonus sheet: **Upload sheet** (CSV or TSV) or **Paste from a sheet** (copy the cells from Google Sheets or Excel). For an `.xlsx`, export it as CSV or copy the cells. Choose whether only the highest bonus reached counts or every bonus reached adds up.
- **Posting:** posts per day (this drives the to-dos on Home), platforms, handles, and the **linked accounts** that feed it. Press **+ Link TikTok account** (or Instagram, YouTube) right there: the account you sign in with is attached to this campaign.
- **Payment:** how often they pay and on which day (e.g. "Friday", "1, 15", "last"), how they pay, a one-time fee and its date, contact, brief, rules, notes, and the editing folder.

The Campaigns page groups them as Active, Paused and Ended, with a count on each, and each card names the accounts it's tracking.

## Home and Analytics

- **Home:** views over the last 7 days (with a bar per day and the change against the week before), what's owed to you and the next payday, and what you've earned this month (against last month by the same day, or your goal). Below that, **To do**, grouped by campaign: videos still to post today, paydays coming up, campaigns with no pay rules or no linked accounts, account errors, and new videos to sort. Then the posting calendar and this month by campaign.
- **Analytics:** pick a campaign and a platform, and 7 days, 30 days, 90 days or 1 year. Four big numbers (views, earnings, videos posted, earnings per 1,000 views) sit on top of the chart; click one to chart it. Point at a day to see that day's views, earnings, posts and top videos, and click it to open it in the calendar. Below: what matters, how far your videos get, where the money came from, top videos and engagement.

- **Close to a bonus** (Home): videos at 80% or more of their next bonus, or at least halfway and due to reach it within 2 days. A Mac notification tells you once when a video gets close and once when it gets there (after each sync, while the app is open).
- **What's working** (Analytics): videos grouped by how they open, topic, length and day, using the typical (median) views. Worked out from captions; set your own with **Edit** on a post. Instagram doesn't share video lengths.
- **Comments to DMs** (Analytics): comments, DMs, follows and link taps per video, from your hosted auto-DM server. A warning appears if that server stops answering, DMs fail, or comments stop arriving.
- **Phone view** (Settings → Alerts and phone): a small summary at `<your DM server>/phone`, behind the DMs dashboard password. Turning it off removes the copy on the server.

## Payout statements

**Earnings → Payout statement** (or in a campaign) saves a PDF with every paying video, its link, views, base, bonus and the balance due. Once saved, Home reminds you after 3 days until payments cover it.

## Deleting a campaign

Deleted campaigns are kept whole for 90 days: **Settings → Data → Deleted campaigns → Bring back**. If you reconnect an account that fed a deleted campaign, the app asks where its videos go and never guesses.

## How earnings are worked out

- A video earns: the base (once it reaches the minimum views) + the bonus for the highest tier reached (or all tiers, if they stack) + views × the per-1K rate, then the cap.
- Pay lands in the month it was reached: every views update is saved with its date, so if a video crossed the minimum in November and a bonus in December, each month gets its part.
- **One-time fee:** counts as earned on its "earned on" date; until then it shows as still to come.
- **Commission / referral:** add what you earned as "Other earnings" entries.
- **Owed** = earned minus payments logged.

## Linked accounts (TikTok, Instagram, YouTube)

Accounts are attached per campaign: link them from the campaign's setup, or manage them all in **Settings → Linked accounts** (the first group there). They keep views, likes, comments and shares update themselves: on launch, every few hours while the app is open (3 by default, set in Settings), and when you press Sync. Each update goes into the post's view history, so pay still lands in the right month.

You can connect several accounts per platform (one per brand). Each account feeds one campaign; from then on, new videos it posts on or after the campaign's start date are added to that campaign by themselves (turn this off in Settings).

- **Matching:** a video updates the post whose link points to it. Other videos from the last 90 days appear under **New videos** at the top of the Posts page (the Posts tab shows how many), where you add each one to a campaign, tie it to a post you logged without a link, or dismiss it (×).
- **Setup:** each platform needs a free developer app of your own. Press **Set up** on its row: the form lists the steps and the exact redirect address to register. Once, per platform:
  - **YouTube:** Google Cloud project, YouTube Data API v3 enabled, OAuth client of type *Desktop app*. Press *Publish app* on the consent screen, or Google signs you out every 7 days.
  - **TikTok:** developer app with Login Kit (Desktop) and Display API, scopes `user.info.basic` and `video.list`, redirects `http://127.0.0.1:53682/callback/`, `…:53683/callback/` and `…:53684/callback/` (the app uses the first free port). While it's in Sandbox, add your account as a target user. Only public videos come back.
  - **Instagram:** through your auto-DM server, with no keys in the app. Set Instagram up there once, then press **Connect @you** in a campaign. (Meta no longer offers new apps the "Instagram login" the key form needs; it stays for older apps.)
- **Privacy:** app keys and sign-in tokens are stored in the macOS Keychain (service `com.jynn.ugcledger.social`), never in `data.json` or backups. Signing in to YouTube and TikTok happens in your browser; Instagram signs in in a small window inside the app. Disconnect keeps the numbers your posts already have.
- **Limits:** short links (vm.tiktok.com, instagram.com/share/…) can't be matched automatically; tie them once under New videos. Instagram views come from Meta's insights and can lag up to 48 hours; albums have none.

## Editing tab

The Editing tab lists your client chats from the Claude app's Code sidebar, the ones that already hold each client's rules. Pick one and message it like you would in that chat: paste a video link and say what to edit.

The first message makes a copy of that chat (Claude Code's `--resume <chat> --fork-session`) in the chat's own folder, so Claude has everything said there. Later messages continue the copy. Your chat in the Claude app is never written to, and it doesn't show what you said here. **Start over from chat** drops the copy, so the next message starts again from the chat as it is now (with any rules you've added there since).

Which chats show: chats in your editing folder (`~/Movies/editing`) that were started for a client (from another chat, or named after a client folder), not archived, newest one per name. With no such chats, it falls back to one thread per campaign. Which tools Claude may use, the model and the permission mode are in Settings → Editing.

## DMs tab

Click **DMs** in the sidebar. It's a page like the others: **Results** (DMs, followers, how many commenters tapped your link, per video), **Automations** (your link, rules, follow first, public replies, story mentions, with a preview of what people see; changes go live when you press Save). With more than one Instagram account, pick one at the top right. Your auto-DM server still does the answering, so it works while your Mac is off. The first time, **Connect my server** asks for its address and password once.

If you run the server from a folder on this Mac (Settings → DMs → Auto-DM folder), UGC Ledger can start it when it opens and stops it when you quit. A green dot next to DMs means it's running. If it isn't running, DMs shows what's missing and a Start button, and your results show up as soon as it's running. Settings → DMs also has Start/Stop and the server log.

Instagram can only reach the server at a public https address, so for real DMs it needs to run somewhere online (or behind a tunnel). If you deploy it, put that dashboard address in Settings → DMs and choose **This Mac** or **Deployed** on the DMs page (Settings → DMs → Server log takes you there).

## Files

- `App.swift`: window, saving to disk, export/import dialogs, menu shortcuts
- `index.html`: the whole UI and logic
- `Social.swift`: linked accounts (sign-in, Keychain, fetching videos)
- `Tools.swift`: runs Claude Code for the Editing tab and the DM server
- `plusjakarta.woff2`: font (Plus Jakarta Sans)
- `icon.png`: app icon source
- `build.sh`: builds the app; `install.sh` puts it in your Applications; `package.sh` makes the download
- `tests/fast.py`: every check in `deeptest.py`, in parts at once; `tests/dmtest.py`: the DMs page; `tests/studiotest.py`: Studio; `tests/dmlive.py`: the DMs page, Swift and a real server together (`DM_SERVER=<folder>`); `tests/vis.py`: screenshots of every screen

Shortcuts: ⌘N new campaign, ⇧⌘P log post, ⇧⌘Y log payment, ⇧⌘E export backup, ⇧⌘I import backup, ⌘, settings, ⌘R reload.
With the keyboard: Tab to any campaign card or row, Enter opens it, Escape closes it.

## Calendar and the rest

- **Calendar** shows a month: each day's videos, views and money, with stronger color on bigger days (by views or earnings), paydays, and planned videos you can drag to another day. Click a day for its details. A new post ticks off the nearest plan for its campaign after a sync.
- **Home** opens with what came in since you last looked (a visit ends after an hour away). Then: this month against your goal (Settings → Monthly goal), your newest video next to what's normal for that campaign at the same age, a square for every day you posted, your next move, 30 days of views, and what's taking off. Point at a square or a bar for that day; click it to open the calendar. Lighter bars are days before the app started counting, so they're estimates. A video up to 2 days old that already beats 3 in 4 of the campaign's older ones gets a **Plan a follow-up** button (it needs 8 older videos).
- **Earnings** shows who owes you and when, with **Log payment** and **Statement** beside each, and forecasts the month from your last two weeks' pace.
- **Weekly recap** (top of Home) covers the last finished week.
- **Media kit** (top of Analytics) is a page for brands. It's off until you share it, and turning it off kills the link.
- **Read a brief** (top of the campaign form) fills in the deal from a pasted brief or a PDF, Word or text file, after you've looked it over.

## Studio (v2.15)

Drop a raw video anywhere on the window. It's copied into the campaign's folder, Claude edits it with the ugc-editor skill, then grades it against your best videos. Say yes, pick a time (or take the next open posting time from the campaign's setup), and your DM server posts it to Instagram, even with the Mac off. Settings, Claude connects your numbers to Claude Code, read-only.
