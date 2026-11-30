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
