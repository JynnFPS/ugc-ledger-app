# The UGC Ledger guide

What every page does, how the money is worked out, and how the app is built. New here? Start with the [README](README.md).

**Using it:** [Campaigns](#campaigns) · [How earnings are worked out](#how-earnings-are-worked-out) · [Home](#home) · [Studio](#studio) · [Videos](#videos) · [Calendar](#calendar) · [Earnings](#earnings) · [Auto-DMs](#auto-dms) · [Phone page and media kit](#phone-page-and-media-kit)

**Setting it up:** [Linking accounts](#linking-accounts) · [Your data and backups](#your-data-and-backups) · [Shortcuts](#shortcuts)

**Building it:** [For developers](#for-developers)

## Campaigns

A campaign is usually one brand account you post to. Press **New campaign** and fill in the deal, or paste the brief at the top of the form (or choose a PDF, Word or text file). Claude Code reads it and you look over what it found before using it.

- **Pay per video:** base pay, the views a video needs to earn it, pay per 1,000 views, and a cap per video. **Paid videos a month** means videos past that number earn nothing.
- **View bonuses:** rows of "at N views, +$X". Type them, upload the brand's sheet as CSV or TSV, or copy the cells from Google Sheets or Excel and use **Paste from a sheet**. Choose whether only the highest bonus counts or they add up.
- **Posting:** posts per day, posting times, platforms, handles and the accounts that feed the campaign.
- **Payment:** how often they pay and on which day (like "Friday", "1, 15" or "last"), how they pay, one-time fees, contact, rules and notes.

**Deleted one by mistake?** Deleted campaigns are kept whole for 90 days in **Settings > Data > Deleted campaigns**.

## How earnings are worked out

For each video:

1. The base pay, once it reaches the minimum views.
2. Plus the highest bonus it reached, or all of them if they add up.
3. Plus its views times the rate per 1,000.
4. Then the cap, if there is one.

**An example.** A deal pays $50 a video, with bonuses of $25 at 10K, $75 at 50K and $150 at 100K, where only the highest counts. A video with 58,400 views earns $50 + $75 = **$125**. At 100K it earns $50 + $150 = **$200**.

- **Which month it lands in:** every views update is saved with its date. A video that passed the minimum in November and a bonus in December earns part in each.
- **One-time fees** count on the date you say they're earned.
- **Commission and referrals** go in as **Add earnings**.
- **Owed** is what you earned minus the payments you logged.

## Home

What came in since you last looked, this month against your goal, your newest video next to what's normal at its age, a square for every day you posted, your next move, 30 days of views, and what's taking off.

- Point at a square or a bar for that day. Click it to open the calendar.
- Lighter bars are days before the app started counting, so they're estimates.
- **Plan a follow-up** appears on a video up to 2 days old that already beats 3 in 4 of the campaign's older ones. It needs 8 older videos to compare with.
- **Close to a bonus:** a notification tells you when a video gets close and when it gets there, while the app is open.
- **Weekly recap** covers the last finished week.

## Studio

> **On Windows** the video editor isn't available yet, so Studio takes finished videos: Claude grades them, they're compared with your last posts, and you pick when they go out. Anything below about editing, hooks or the timeline is Mac only. If a video from an iPhone shows no picture, export it as H.264 (called "Most Compatible" on the phone).

Drop a raw video anywhere on the window. It's copied into the campaign's folder, then Claude edits it with the [ugc-editor](https://github.com/JynnFPS/ugc-editor) skill and grades it against your best videos.

- **Review:** watch it as it looks on Instagram or TikTok. Space plays, A approves, F asks for a fix, and the arrows move between videos.
- **Try 3 hooks** makes the same edit with three different openings. Like the editor below, it needs a newer video editor than the public one.
- **Open the editor** to move shots, captions and music yourself. Drag a shot to move it or its edges to trim it. **Pointers** are Claude's suggestions, each with **Show me** and **Do it**.
- **Posting on a schedule** needs a server that has it. The public one doesn't yet, so save the video and post it yourself.
- **Chat with Claude** continues a copy of your own editing chats from the Claude app. The chats themselves are never changed.

Studio needs [Claude Code](https://claude.com/claude-code). Which tools Claude may use, and the model, are in **Settings > Editing**.

## Videos

Pick a campaign, a platform and a time range. Click a big number to chart it, and a day to see what was posted.

- **What's working** groups videos by hook, opening, topic, length and day, using typical (median) views. It's worked out from captions. Use **Edit** on a video to correct it.
- **All videos** lists every post. Videos the app found but couldn't place show at the top, where you add each to a campaign or dismiss it.

## Calendar

Each day shows its videos, views and money, with stronger color on bigger days, plus paydays and planned videos. Drag a plan to another day. When a new video comes in, it ticks off the nearest plan for its campaign.

## Earnings

Who owes you and when, and a forecast from your last two weeks.

- **Log payment** when money lands.
- **Statement** saves a PDF with every paying video, its link, views, base, bonus and the balance due. Home reminds you after 3 days until it's paid.
- **Export CSV** is there for your taxes or your own spreadsheet.

## Auto-DMs

When someone comments your word, your server sends them your link in a DM.

- **Results:** DMs sent, followers, and how many people tapped your link, for each video.
- **Automations:** your link, the words, follow first, reminders and public replies, next to a preview of what people get. Changes go live when you press **Save**.

This runs on [your own server](https://github.com/JynnFPS/auto-dm), so it works while your computer is off. The page takes you through making one on Railway and setting up Meta, checking each step. After that, **Connect my server** asks for its address and password once.

## Phone page and media kit

Both are served by your auto-DM server.

- **Phone page:** a small summary at `<your server>/phone`, behind your server's password. Turn it on or off in **Settings > Alerts and phone**. Turning it off removes the copy on the server.
- **Media kit:** a page of your numbers for brands, from the top of **Videos**. It's off until you share it, and turning it off kills the link.

## Linking accounts

Accounts belong to a campaign. Link them in the campaign's setup or in **Settings > Linked accounts**, as many per platform as you need. Views, likes, comments and shares then update when the app opens, every few hours while it's open, and when you press **Sync**. New videos join the campaign by themselves.

| | What you set up once |
|---|---|
| **Instagram** | Your auto-DM server, with a Meta developer app. Then press **Connect** in a campaign. |
| **YouTube** | A Google Cloud project with YouTube Data API v3 on, and an OAuth client of type *Desktop app*. Press *Publish app* on the consent screen, or Google signs you out every 7 days. |
| **TikTok** | A developer app with Login Kit (Desktop) and Display API, scopes `user.info.basic` and `video.list`, and the redirects `http://127.0.0.1:53682/callback/`, `http://127.0.0.1:53683/callback/` and `http://127.0.0.1:53684/callback/`. In Sandbox, add your account as a target user. |

**Set up** on each platform's row lists the same steps.

**Good to know**

- Short links (`vm.tiktok.com`, `instagram.com/share`) can't be matched by themselves. Tie them to a video once.
- Instagram's numbers can be up to 48 hours behind, and albums have no views.
- Disconnecting an account keeps the numbers its videos already have.

## Your data and backups

Everything is in one file. On a Mac it's `~/Library/Application Support/UGC Ledger/data.json`, and on Windows `%APPDATA%\UGC Ledger\data.json`. Installing a new version never touches it.

- **Every day:** a copy from before that day's first change is kept in `backups/`, for the last 30 days.
- **Before an import or Delete everything:** another copy, for the last 20.
- **If the file is ever damaged:** it's set aside and the newest good backup opens instead.
- **By hand:** export or import a backup in Settings.

App keys and sign-ins are never in this file or its backups. A Mac keeps them in the Keychain. On Windows they're in `sign-ins.json`, encrypted by Windows for your user account, so they only open there.

Uninstalling on Windows leaves your data where it is. Delete the `UGC Ledger` folder yourself if you want it gone.

## Shortcuts

| Mac | Windows | What it does |
|---|---|---|
| ⌘K | Ctrl+K | Search |
| ⌘N | Ctrl+N | New campaign |
| ⇧⌘P | Ctrl+Shift+P | Log a post |
| ⇧⌘Y | Ctrl+Shift+Y | Log a payment |
| ⇧⌘E | Ctrl+Shift+E | Export a backup |
| ⇧⌘I | Ctrl+Shift+I | Import a backup |
| ⌘, | Ctrl+, | Settings |
| ⌘R | Ctrl+R | Reload |

Tab reaches every card and row, Enter opens it, and Escape closes it.

## For developers

One web page, in a small Swift window on the Mac and a small Electron window on Windows. The page has no frameworks, and the Mac app needs nothing beyond Apple's Command Line Tools.

| File | What's in it |
|---|---|
| `app/index.html` | The whole interface and all the math |
| `app/App.swift` | The window, menus, saving, backups, import and export |
| `app/Social.swift` | Linked accounts: sign-in, Keychain, fetching videos |
| `app/Tools.swift` | Running Claude Code, reading briefs, and talking to the auto-DM server |
| `app/Studio.swift` | Studio's files, covers, uploads and scheduling |
| `app/Timeline.swift` | The editor's files and exports |
| `app/DMs.swift` | The Auto-DMs page's requests |
| `app/MCP.swift` | Lets Claude Code read your numbers, read-only |
| `app/Extras.swift` | Notifications, statement PDFs and the phone page's QR code |
| `app/MenuBar.swift` | The menu at the top of the screen |
| `app/Check.swift`, `app/Screens.swift` | Comparing a video with your last ones |
| `app/Finds.swift` | Hooks and sounds that are doing well |
| `windows/main.js` | Windows: the window, saving, and small jobs like PDFs and covers |
| `windows/lib/` | Windows: the same parts as the Swift files, in JavaScript |
| `windows/page.js` | Windows: makes its page from `app/index.html`, swapping the words that only fit a Mac |

| To do this | Run |
|---|---|
| Build it and put it in `~/Applications` | `bash install.sh` |
| Build it somewhere else | `./build.sh "/where/UGC Ledger.app"` |
| Make the download, for Apple and Intel | `bash package.sh` |
| Open it with empty data, away from yours | `UGC_LEDGER_TRY=test "$HOME/Applications/UGC Ledger.app/Contents/MacOS/UGCLedger"` |

### Tests

They open the page in Chromium with made-up data. Nothing leaves your computer.

```bash
pip install playwright && playwright install chromium
python3 tests/fast.py        # every page and all the math
python3 tests/studiotest.py  # Studio
python3 tests/edtest.py      # the editor
python3 tests/dmtest.py      # Auto-DMs
python3 tests/pagetest.py    # video pages, hooks and colors
```

The rest of `tests/` covers one feature each and runs the same way. On Windows, from the `windows` folder:

```bash
npm install
npm test        # opens the real app and uses it, with made-up data
npm run dist    # makes dist/UGC-Ledger-Setup.exe
```

`tests/dmlive.py` runs the app's Swift code against a real copy of the server: `DM_SERVER=<its folder> python3 tests/dmlive.py`.
