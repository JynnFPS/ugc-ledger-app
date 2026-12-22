<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/hero-night.webp">
    <img src="docs/hero-day.webp" alt="UGC Ledger, in big white letters behind three giant slashes standing in still water" width="100%">
  </picture>
</p>

<h3 align="center">Edit the video, post it, and know exactly what it earned.</h3>
<p align="center">A free Mac app for people who make UGC for brands.</p>

<p align="center">
  <a href="https://github.com/JynnFPS/ugc-ledger-app/releases/latest/download/UGC-Ledger.dmg"><img src="docs/download.png" alt="Download for Mac" width="230"></a>
</p>
<p align="center">macOS 13 or newer, Apple and Intel &nbsp;·&nbsp; <a href="#install">How to open it</a> &nbsp;·&nbsp; <a href="GUIDE.md">Full guide</a> &nbsp;·&nbsp; <a href="https://github.com/JynnFPS/ugc-ledger-app/releases">What's new</a></p>

<p align="center"><img src="docs/tour.webp" alt="A tour of the app: a raw clip is dropped in, Claude edits and grades it, the timeline plays, commenters get a link, views turn into earnings, and a list shows who owes what" width="100%"></p>

## Every deal pays differently. It does the math.

Put in the deal once: base pay, the views a video needs, bonuses, pay per 1,000 views, caps. Or paste the brand's brief and Claude fills it in. As views come in, every video's earnings update, and pay lands in the month it was earned.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/home-dark.webp">
  <img src="docs/home-light.webp" alt="Home: $1,485 earned of a $2,000 goal, the newest video at 13 times normal views, a 19 day posting streak and the next move" width="100%">
</picture>

## Drop in a raw clip. Get back a finished edit.

Studio hands your clip to Claude, which cuts the pauses, adds captions and grades the result against your best videos. Approve it, or say what to fix.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/review-dark.webp">
  <img src="docs/review-light.webp" alt="Reviewing a finished edit: the video as it looks on Instagram, Claude's grade of 8 out of 10, two things worth fixing, the caption and a choice of covers" width="100%">
</picture>

Want to change something yourself, or try the same edit with three different hooks? Drag shots, captions and music around on a timeline. The raw clip stays underneath, so you can see what was cut and pull it back. *(Coming to the public video editor soon.)*

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/editor-dark.webp">
  <img src="docs/editor-light.webp" alt="The editor: a preview, the words on screen, suggestions from Claude, and a timeline of shots, captions and music above the raw clip" width="100%">
</picture>

## Someone comments. They get your link.

Pick a word, and everyone who comments it gets your link in a DM. Ask them to follow first, remind the ones who didn't tap, and see how many did. It runs on your own small server, so it works while your Mac is off.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dms-dark.webp">
  <img src="docs/dms-light.webp" alt="Auto-DM settings next to a preview of the messages people get" width="100%">
</picture>

## See what's working, then make more of it.

Your videos are grouped by how they open, their topic, length and day, using typical views so one lucky hit doesn't fool you.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/working-dark.webp">
  <img src="docs/working-light.webp" alt="Opening styles compared: asking a question gets a typical 11K views, personal openings get 5.9K" width="100%">
</picture>

## Know who owes you, and when.

Every payday is in one list. Send a statement with each video, its views and what it earned, and log the payment when it lands.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/earnings-dark.webp">
  <img src="docs/earnings-light.webp" alt="Earnings: $1,430 owed across three brands, with how much each has paid and the next payday" width="100%">
</picture>

## Plan the month and keep the streak.

Drag planned videos between days. Each day shows what you posted, its views and what it made.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/calendar-dark.webp">
  <img src="docs/calendar-light.webp" alt="A calendar month with video thumbnails, views, money and planned videos on each day" width="100%">
</picture>

## Something to send, something to check, something to pitch with.

A payout statement for the brand, a summary page for your phone, and a media kit that keeps its own numbers up to date.

<img src="docs/share.webp" alt="A payout statement, the phone summary and a media kit side by side" width="100%">

## Your color, light or dark.

<img src="docs/colors.webp" alt="The posting streak in indigo, teal, orange and green" width="100%">

*The creator, brands and numbers in these pictures are made up. The app is real.*

## Install

1. **[Download UGC Ledger](https://github.com/JynnFPS/ugc-ledger-app/releases/latest/download/UGC-Ledger.dmg)**, open it, and drag the app onto Applications.
2. Open it. Your Mac says it can't check the app, because it isn't from the App Store. Press **Done**.
3. Go to **System Settings > Privacy & Security**, scroll down, and press **Open Anyway**. You only do this once.

Then add your first campaign, or press **Try it with sample data** to look around.

**Updating?** Drag the new version over the old one. Your data stays where it is.

## What you need for each part

Start with none of it. Add a part when you want it, and the app walks you through each one.

| To do this | You need | Cost |
|---|---|---|
| Track campaigns, earnings, paydays and plans | Nothing else | Free |
| Get Instagram views and run auto-DMs | [Your own server](https://github.com/JynnFPS/auto-dm) and a Meta developer app | Railway: free for 30 days, then $5 a month |
| Get YouTube and TikTok views | A free developer key for each | Free |
| Edit and grade videos in Studio | [Claude Code](https://claude.com/claude-code) and the [video editor](https://github.com/JynnFPS/ugc-editor) | A Claude plan |

> [!NOTE]
> Two parts of the app are ahead of the public tools they rely on: **the timeline and Try 3 hooks** need a newer [video editor](https://github.com/JynnFPS/ugc-editor), and **posting on a schedule** needs a newer [server](https://github.com/JynnFPS/auto-dm). Everything else on this page works today. Until then, ask Claude for changes and post the finished video yourself.

## Your data stays yours

- Campaigns, earnings and payments are in one file on your Mac, backed up every day you use the app. There's no UGC Ledger account.
- Sign-ins are kept in your Mac's Keychain, never in that file or its backups.
- If you connect a server, it's your own. A small summary goes there for the phone page, and you can turn that off.
- If you use Studio or have a brief read, those clips and that text go to Claude.

## How it fits together

```mermaid
flowchart LR
  subgraph mac [Your Mac]
    app[UGC Ledger] --- data[(Your data)]
    app --- key[(Keychain)]
    app <--> claude[Claude Code and the video editor]
  end
  app <--> yt[YouTube and TikTok]
  app <--> server[Your auto-DM server]
  server <--> ig[Instagram]
  server --> phone[Phone page and media kit]
```

The whole interface is one web page, `app/index.html`, with no frameworks. A small Swift app gives it a window, files, sign-ins and notifications.

## Build it yourself

[![Checks](https://github.com/JynnFPS/ugc-ledger-app/actions/workflows/check.yml/badge.svg)](https://github.com/JynnFPS/ugc-ledger-app/actions/workflows/check.yml)

You need Apple's Command Line Tools. The installer offers them if they're missing.

```bash
git clone https://github.com/JynnFPS/ugc-ledger-app.git
cd ugc-ledger-app
bash install.sh
```

Every change is built and opened on both kinds of Mac, and put through more than 700 checks. [The guide](GUIDE.md#for-developers) says which file does what and how to run them.

## Stuck?

[Tell me what happened](https://github.com/JynnFPS/ugc-ledger-app/issues/new/choose). Leave out brand names, earnings and passwords, since anyone can read it.

<p align="center">Made by <a href="https://www.instagram.com/jynnscales/">@jynnscales</a></p>
