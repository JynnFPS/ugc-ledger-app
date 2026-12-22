# UGC Ledger

A Mac app that keeps track of your UGC campaigns, videos, earnings and payouts.

**[Download UGC Ledger](https://github.com/JynnFPS/ugc-ledger-app/releases/latest/download/UGC-Ledger.dmg)** (free, macOS 13 or newer, Apple and Intel Macs)

![UGC Ledger's Home page with sample data](screenshot.png)

## Opening it the first time

1. Open the download and drag UGC Ledger onto Applications.
2. Open it from Applications. Your Mac says it can't check the app, because it isn't from the App Store. Press **Done**.
3. Open **System Settings > Privacy & Security**, scroll down, and press **Open Anyway** next to UGC Ledger.

You only do this once.

## Getting started

The app's Home page lists what to set up. You can start with just a campaign, or press **Try it with sample data** to look around.

- **Campaigns:** enter the pay, bonuses and posting rules, and it works out what each video earned and what you're owed.
- **Instagram views and auto-DMs:** these use your own small server on Railway. The Auto-DMs page walks you through making it. Railway's trial is free for 30 days, then it's $5 a month. You also make a free Meta developer app, and each step is checked as you go.
- **Studio:** drop in a raw video and Claude edits and grades it. This needs Claude Code and the video editor linked at the bottom. Posting on a schedule isn't in the public server yet, so for now save the finished video and post it yourself.
- **TikTok and YouTube views:** these need your own free developer keys. The app lists the steps.

## Your data

Your campaigns and earnings are kept on your Mac, and sign-ins are kept in its Keychain. If you connect your own server, a small summary for the phone page is sent there. You can turn that off in Settings.

## Building it yourself

The code here is the same version as the download, 2.19.2. To build it, you need a Mac with macOS 13 or newer and Apple's Command Line Tools (the installer offers them if they're missing).

```
git clone https://github.com/JynnFPS/ugc-ledger-app.git
cd ugc-ledger-app
bash install.sh
```

That builds the app and puts it in `~/Applications`. The app is one web page (`index.html`) in a small Swift window. [GUIDE.md](GUIDE.md) explains every page, how earnings are worked out, and which file does what.

- **Auto-DM server:** [JynnFPS/auto-dm](https://github.com/JynnFPS/auto-dm)
- **Video editor used by Studio:** [JynnFPS/ugc-editor](https://github.com/JynnFPS/ugc-editor), which runs through Claude Code

Made by [@jynnscales](https://www.instagram.com/jynnscales/).
