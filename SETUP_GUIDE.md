# GokuStark Movie Server — Setup & Upgrade Guide

## What Was Upgraded
1. **Header & Branding**: Removed logo image, added animated **GokuStark** title, removed Telegram & Edit icons.
2. **Poster Views & Top Views Sort**: Removed poster download icon, added live **👁 Views** badge on posters, added **Top Views** sort option.
3. **Details Page & Real Director**: Removed download button below title and static Download Links card. Clicking Download opens an automatic quality selector popup. Director is fetched from TMDB credits.
4. **High-Speed Downloads**: Implemented HTTP `Range / 206 Partial Content` support + 1MB async queue buffering + Pyrogram multi-transmission concurrency for fast downloads in Chrome, 1DM, ADM, and IDM.
5. **Multi-Genre Categories**: Added **Crime** category and fixed multi-genre filtering so movies like *Scene (2026)* appear in **Comedy, Romance, Crime, and Action**.
6. **Request / Report Tab**: Added **Request** tab next to My List that sends user movie requests & bug reports straight to your Telegram Bot.
7. **Auto Duplicate Cleaner**: Automatic duplicate prevention on upload + `/dedupe` command for existing database cleanup.
8. **Upgraded Telegram Bot**: Live percentage & progress bar on `/index` and `/refresh`, plus `/indexlist`, `/stop_index`, `/dedupe`, `/topviews`, `/requests`, `/backup`, `/announce`.

## After Deploying to Render (Important!)
1. Send `/dedupe` to your bot once to clean any existing duplicate movies/files in MongoDB.
2. Send `/refresh all` to your bot once to update all existing movies with **real Directors** and **full multi-genre Categories** (Comedy, Romance, Crime, Horror, Action).

## UI Update — Glass Design (mobile.html + pc.html)
- Rebuilt both pages with frosted **glass effects** (header, floating tab bar, cards, popups, buttons) and the **Font Awesome icons** back (no emoji icons).
- Kept all Gemini features: animated **GokuStark** title, **Views** badge + **Top Views** sort, quality **popup** on Download, **Crime** category, **Request / Report** tab, website **announcement** bar.
- Kept: top-5 auto-sliding hero, search that also queries the server, language chips, category boxes, long movie page with back button, 5-tab layout on mobile.
- Director shows the real TMDB director; if none is stored it shows `directorName` from `site_config.json` (default `Goku Stark`).
- Backend (`bot_server.py`) is unchanged — upload all files and redeploy.
