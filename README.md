<div align="center">

<img src="static/favicon.svg" width="72" height="72" alt="The Keep logo">

# The Keep

**One private place for your house, money, health and plans, on your own server**

![Version](https://img.shields.io/badge/version-2026--12--29-2563eb)
![Python](https://img.shields.io/badge/python-3.12%20·%20stdlib%20only-3776AB)
![TrueNAS SCALE](https://img.shields.io/badge/TrueNAS%20SCALE-24.10%2B-0095D5)
![Docker](https://img.shields.io/badge/docker-ghcr.io%2Fseanwithanai%2Fthe--keep-2496ED)
![Dependencies](https://img.shields.io/badge/dependencies-none-16a34a)

*by SeanwithanAI*

</div>

![Home: to-dos, money left before payday, and one list of calendar, reminders, chores and bills](docs/screenshots/home.png)

---

## Overview

The Keep used to be called **PageVault**. It's now one app with sections: **House, Cars, Budget, Planner, Time off, Health, Language, Books and Games**. Most sections are trackers that also work by themselves as a single HTML file.

- **Home** shows a few numbers, what leaves checking before payday, and one list of your calendar, reminders, chores and bills.
- **House** draws your own plans in 3D: from outside, inside each floor, on a walk through the rooms, or behind the walls. Upkeep sits beside it, and Edit has the drawing tools. Lights, energy and cameras come in through Home Assistant.
- **Planner** is one page for your calendar, to-dos and what Hermes has scheduled.
- **AI usage** shows how much of your AI plan is left, what used it, and what to change so it lasts longer. It needs [one more script](#ai-usage-optional) next to the Hermes sync.
- **Wishlist**, in Budget, lists what you want to buy by year and shows what each year leaves for it after bills, savings, travel and other goals. Finished months use what you really earned and spent. Import a list from Excel, CSV or text, and let Hermes [check prices each week](#weekly-wishlist-prices-optional).
- **Coins** tracks what a coin collection cost and what it's worth, with metal prices, your own prices and graphs. It looks up metal prices and, if you turn it on, example pictures by coin name. Years, grades, prices and notes are never sent.
- **Travel** keeps the places you want to see on a map. Import a shared Apple Maps guide link or a CSV file, then set each place's region, kind, priority and visit length. Anything it can't place for certain is listed for you to fix, never guessed. **Trips** adds up what each trip costs: flying, driving or the train, getting around, hotels, food and a buffer. Every price is labeled live, estimate, yours or missing, and a refresh never changes the ones you typed. **Where can I go?** takes a budget and days off, starts from an airport or a town, and ranks your saved places by what fits and what nearly does. **Day by day** turns a trip into a schedule from real walking times, opening hours, your flight times and your pace, shows the cost as it adds up, and marks every nearby place as in, a stretch, or not fitting, with the reason. Save it as a PDF or PNG. **Plan my year** suggests trips within a yearly travel budget that use the least PTO, and shows the money and PTO left after each one. Nothing is saved until you approve it. **Savings** takes your card benefits off a trip when it qualifies, flags hotels in program lists you import, and can show [award seats and price alerts](#award-seats-and-price-alerts-optional). Places keep the names of the lists they came from, and any list can go to Google My Maps, an Apple Maps guide link or a CSV file. Live flight and hotel prices need a [free SerpApi key](#live-travel-prices-optional).
- **Settings** are in one place. Each section's own choices, imports and backups are under **Settings → Section settings**.
- **Ask AI** sums up the sections you pick. Connect [Hermes](#answers-from-hermes-optional) to get answers right in The Keep, or copy the summary into any AI. Nothing is sent until you press the button.
- **Your data stays on your server**, separately for each person who signs in.

It's one Python file and a `static/` folder, using only the Python standard library.

## Screenshots

| House | On a phone |
|---|---|
| ![House: a plan drawn in 3D](docs/screenshots/house.png) | ![Home on a phone](docs/screenshots/phone.png) |

<sub>Screenshots use made-up data.</sub>

## Features

### For everyone
- **App launcher.** A tile for each app they're allowed to use, with its logo and description. Works on phones, tablets and desktops.
- **Home and app switcher inside every app.** A small round button floats at the edge of each app. Tap it to go back to The Keep home page or jump straight to another app (in the person's launcher order, with their favorites first and hidden apps left out). Drag it anywhere and it snaps to the nearest side, and the spot is remembered for that person. It uses its own isolated styles, so it never changes an app's look, and it's hidden when printing.
- **Sort and arrange.** Each person can search their apps, sort them (*My order*, *Name A–Z*, *Recently opened*, *Most opened*), and tap **Arrange** to drag apps into their own order (or move them with ‹ ›), pin favorites to the top with ★, and hide apps they don't use. It's saved to their account, so it's the same on every device.
- **Standalone versions note.** Small print at the bottom of the launcher points to the GitHub repositories for anyone who wants to run the apps on their own, without The Keep.
- **Date, time and weather.** The bottom of the launcher shows the date, a live clock and today's weather: temperature, conditions, high/low, chance of rain, wind and sunrise/sunset. Each person sets their own city or ZIP code (°F/°C and a 12/24-hour clock too). The server fetches the weather from [Open-Meteo](https://open-meteo.com) (free, no key) and caches it for 15 minutes, so the TrueNAS app needs internet access, which it already uses for GitHub updates.
- **Their own data.** Each person's data in each app is private to them.
- **Shared with someone.** Apps can also keep data that a few people use together, such as a household budget in A Better Ledger. Each person still signs in with their own account; one invites the other by username from inside the app, and changes show up for both.
- **Bank sync.** Apps can read bank and credit card transactions through [SimpleFIN Bridge](https://bridge.simplefin.org) (read-only, $15 a year). The Keep keeps each person's bank key on the server, encrypted, and never sends it to a browser.
- **Backups.** Each app's ⋯ menu lets a person **export, restore or erase** their own data.
- **Download everything.** **Account → Download everything** gives one .zip with every app a person can open: each app as an HTML file that works on its own, their saved data (in the same format the ⋯ menu imports), their attachments and the shared spaces they belong to.
- **Own password.** New accounts must choose their own password at first sign-in.

### For admins
| Tab | What it does |
|---|---|
| **Manage apps** | Upload an `.html` file or a `.zip` of a whole site. Set the name, logo, description and link, and choose who can use it: selected people, everyone signed in, anyone with the link, or hidden while testing. Upload new versions without losing anyone's data. |
| **People** | Add accounts with a temporary password, choose each person's apps, reset passwords, promote or demote admins, and turn self sign-up on or off (off by default). |
| **Updates** | Watch one or more **private GitHub repos** and install new app versions automatically or with one tap. Roll back to any older version. Reminds you before the GitHub token expires. |
| **Account** | Change your password. |

### Built for reliable data
- **The server is the only copy** (see [Where app data is stored](#where-app-data-is-stored)). Browser storage (`localStorage`, IndexedDB, cookies, Cache Storage) is blocked inside apps. Apps that use `localStorage` work unchanged, because it's redirected to the server. Nothing is left in a browser to go out of sync.
- **Conflict protection.** Every saved value has a version. A stale tab or device can't overwrite newer data; it's asked to reload instead.
- **Saves on close.** Changes made right before a tab closes still reach the server.
- **Attachments.** Apps can store files such as receipts and PDFs, with no size limit by default.

## Where app data is stored

Where an app saves depends on **how it's opened**. It's always one place or the other, never both.

| How the app is opened | Where its data is saved | What the app shows |
|---|---|---|
| **Through The Keep** (from the launcher or an `/a/<app>/` link) | **On the server only**, in the `data` dataset, separately for each signed-in person. Nothing is kept in the browser, so it follows you to any device. | **Saved to your server** |
| **On its own** (the `.html` file opened directly in a browser) | **In that browser on that device only.** Other devices and other browsers won't see it. | **Saved on this device only** |

- **Signed out:** visitors to an app shared as *Anyone with the link* can use it, but nothing they do is saved.
- **Backup reminders:** inside The Keep the apps don't nag for backups, because the server keeps the data. Opened on their own, they remind you to download a backup now and then.
- **Moving data between the two:** use the app's own **Export / Back up** on one side and **Import / Restore** on the other. In The Keep, each app's **⋯** menu also has **Export my data** and **Import my data from a backup**.
- **Current versions with the status label:** A Better Ledger mk6+, A Better PTO Tracker mk4+, A Better Maintenance Tracker mk14+.

## Opening The Keep on your devices

Every app in The Keep runs from your server, so it works the same on every device and your data follows you.

- **iPhone and iPad:** open your The Keep address in **Safari** and sign in. Tap **Share** (on iOS 26, tap **•••** first, then **Share**), scroll down, and tap **Add to Home Screen**. If it isn't listed, tap **Edit Actions** at the bottom and add it. Do the same from inside any app (for example `/a/a-better-ledger/`) to give that app its own home-screen icon.
- **Android:** open The Keep in Chrome, sign in, then tap **⋮ → Add to Home screen** (or **Install app**). This also works from inside any app.
- **Desktop:** bookmark your The Keep address. In Chrome or Edge you can also use **⋮ → Cast, save and share → Install page as app** to give an app its own window.

Away from home, you'll need a way to reach your server, such as a VPN back to your home network.

## Installation

Pick **TrueNAS** or **Docker**. Both use the same ready-made image and both get updates the same easy way.

### TrueNAS SCALE (24.10+)

This server uses two datasets, created with the **Apps** dataset preset:

| Dataset | Holds |
|---|---|
| `Storage/Configs/The-Keep/apps` | Uploaded HTML apps |
| `Storage/Configs/The-Keep/data` | Accounts and everyone's saved data. **Snapshot this one.** |

1. **Install the app.** Go to **Apps → Discover Apps → ⋮ → Install via YAML**, name it `the-keep`, and paste [`truenas-app.yaml`](truenas-app.yaml). Change the dataset paths if yours differ.
2. **Open it.** Go to `http://<truenas-ip>:8095`. The first account created becomes the admin.
3. **Connect GitHub (optional).** In **Updates**, list your app repos and click **Add as new app** on each.

**If it won't start:** check **Apps → the-keep → Logs**. "Permission denied" means the `apps` user can't use a dataset. Fix it with **Datasets → Edit Permissions**.

### Docker (any Linux PC, Raspberry Pi, NAS…)

1. Make a folder (for example `~/the-keep`) and save [`docker-compose.yml`](docker-compose.yml) in it.
2. In that folder, run:
   ```sh
   docker compose up -d
   ```
3. Open `http://<this-computer's-ip>:8095`. The first account created becomes the admin.

Your data is kept in Docker volumes named `the-keep-data` and `the-keep-apps`, so it survives updates and restarts. The compose file also shows how to use plain folders instead. Works on regular PCs (amd64) and Raspberry Pi / ARM (arm64).

Prefer one command? This does the same thing:

```sh
docker run -d --name the-keep --restart unless-stopped -p 8095:8080 \
  -v the-keep-data:/data -v the-keep-apps:/apps ghcr.io/seanwithanai/the-keep:latest
```

## Updating The Keep

Every The Keep release is published as a new image. Your apps and data live outside it and are never touched by an update.

**TrueNAS:** when a release is out, **Apps → Installed** shows **Update available** on `the-keep` (TrueNAS checks for you). Click the app, then **Update**. The new version number appears next to The Keep name on the home screen. If the badge doesn't appear, make sure **Apps → Configuration → Settings → Check for docker image updates** is on. TrueNAS only checks every so often. To update right away: **Apps → Configuration → Manage Container Images → Pull Image**, enter `ghcr.io/seanwithanai/the-keep` with tag `latest`, then open the app and **Stop** and **Start** it. (Don't add `pull_policy: always` to the YAML: TrueNAS would then need internet every time it starts The Keep, so it could fail to start after a reboot or during an outage.)

**Works offline.** The Keep starts and runs with no internet connection: sign-in, the home screen and all your apps and data are served from your server. Only the weather and GitHub app updates need internet, and they show a short message until it's back.

**Docker, by hand:** in the folder with `docker-compose.yml`:

```sh
docker compose pull && docker compose up -d
```

**Docker, automatically:** open `docker-compose.yml`, remove the `#` in front of the `watchtower` section, and run `docker compose up -d` again. It checks once a day at 4 AM and updates only The Keep.

**Pinning or rolling back:** each release is also tagged with its version, e.g. `ghcr.io/seanwithanai/the-keep:2026-11-16-mk1`. Use that instead of `latest` to stay on one version.

### Coming from PageVault

The old image stays as it was, so PageVault won't turn into The Keep by itself. Stop PageVault, copy its `data` and `apps` folders into The Keep's datasets, then install [`truenas-app.yaml`](truenas-app.yaml). Copy `secret.key` along with the data.

## Answers from Hermes (optional)

With [Hermes Agent](https://github.com/NousResearch/hermes-agent) connected, Ask AI and the AI buttons in Health, Language, Books, Games and House show the answer in The Keep instead of copying a prompt.

1. In the Hermes shell, run [`extras/keep_answers.py`](extras/keep_answers.py). It turns on Hermes' API server for the `default`, `trackers` and `study` agents, with every tool off for API requests only, and shows a key once.
2. Publish Hermes' port `8642` on your home network only, then restart Hermes.
3. In The Keep, open **Settings → Answers from Hermes** and enter the address and key.

Fixed rules choose the agent, and you can change them: money, health, time off, cars, house and mixed questions go to `trackers`, language to `study`, books and games to `default`. Before each question The Keep checks that the agent's tools are off, and sends nothing if they aren't. The key is stored encrypted on your server. Your question goes to whatever AI model that agent uses, and The Keep clears it from Hermes' history after 7 days (set `AGENT_KEEP_DAYS` to change that).

## Weekly wishlist prices (optional)

Hermes can look up prices once a week for the Wishlist items planned for this year and next. It gets only their names, links and whether used is fine, never prices, notes or anything from your budget. The names and links go to the AI model that runs the job and may be used in its web searches.

**Check now:** the button leaves a note that `keep_sync.py` picks up within 10 minutes. It then runs this one job, once per press. The Keep can't start anything else in Hermes.

**Links:** paste a product's page into an item to say exactly which one you want. The script opens that page itself and passes on its name and price. Many stores block scripts; then the link is only used to work out the exact product to search for.

**Comparing stores:** the search collects each item's new price at up to 6 stores. Before the prices reach The Keep, `keep_sync.py` has `keep_wish.py` open each store's page, once and only over https. It confirms or corrects the price, and drops a store that's sold out or whose page shows a very different price. If a store blocks scripts, its price stays and is marked "From search". The stores see an ordinary page visit from your Hermes server. Prices don't include shipping or tax.

1. In The Keep, open **Settings → Hermes** and choose **Connect Hermes** to get a key.
2. Copy [`extras/keep_sync.py`](extras/keep_sync.py) and [`extras/keep_wish.py`](extras/keep_wish.py) into the `scripts` folder of a Hermes profile. The scripts expect a profile called `coder`; for another one, set `KEEP_SYNC_CONF` to where the settings file should go.
3. Run `python3 keep_sync.py --setup` there, enter The Keep's address and paste the key. Schedule `keep_sync.py` every 10 minutes as a script-only job.
4. Add a **daily** Hermes job named exactly `Weekly wishlist prices` (everything is checked on Sundays; other days only cover new items and new links, and use no AI when there are none), with the script `keep_wish.py`, the text of [`extras/keep_wish_prompt.txt`](extras/keep_wish_prompt.txt) as its prompt, and only the `search` toolset.

The job can search the web and nothing else, so a web page can't make it change anything. `keep_sync.py` checks its answer and passes it on, and The Keep drops anything that isn't a sensible price. With three or more stores, that includes a price nobody confirmed that's far below the others. Fixed rules, not the AI, then decide:

- **Buy now:** the lowest price in the past 12 months, at least 5% under the usual price, and within what's left this year.
- **Go used:** not at a yearly low, and used saves at least 25% (you can change this).
- **Wait:** anything else.

A yearly low needs a published price history covering about a year, or 8 weekly checks. Prices found by searching can be old or for a slightly different model, so check the page before you buy. Nothing is ever bought for you.

## App updates from GitHub

Sections you've installed update with The Keep, so there's nothing to set up. To add one you don't have yet, open **Settings → Updates** and press **Add** next to it. There's no file to upload and no repo to connect. The rest of this page is for apps that don't come with The Keep.

The Keep reads app names and versions from file names:

```
A-Better-PTO-Tracker-2026-11-11-mk3.html             →  A Better PTO Tracker · 2026-11-11 mk3
A_Better_Ledger_2026-11-11_mk6_by_SeanwithanAI.html   →  A Better Ledger · 2026-11-11 mk6
A_Better_Ledger_2026-11-12_by_SeanwithanAI.html       →  A Better Ledger · 2026-11-12
```

Each new version is a new file in the app's repo. The newest date wins; on the same day, `mk1` is newer than the plain date, `mk2` newer than `mk1`, and so on. Updates keep the app's link, name, logo, access and everyone's data. With **Install updates automatically** on, The Keep checks on the schedule you choose.

## Writing apps for The Keep

- **Paths:** use relative paths (`assets/app.js`, not `/assets/app.js`).
- **Saving data:** `localStorage` is saved to the server automatically; nothing else is needed. `sessionStorage` works but isn't saved.
- **Extra API:** `window.PageStore` is available for more control.

```js
PageStore.setJSON("trips", list);              // save any JSON value
const list = PageStore.getJSON("trips", []);   // read it back
await PageStore.flush();                       // wait until it's on the server
PageStore.pending / PageStore.conflicted       // save status
const f = await PageStore.files.put(file);     // store an attachment
img.src = PageStore.files.url(f.id);           // show it
PageStore.user                                 // signed-in username
PageStore.persistent                           // false for signed-out visitors
const owned = await PageStore.relay(url);      // fetch an allowed outside service through the server
const art = await PageStore.relay(url, {auth: key}); // SteamGridDB only: sends your key as a Bearer token

// shared spaces: data a few people use together in this app
const {spaces, me} = await PageStore.shared.list();  // yours and invitations: {id, name, owner, me:'member'|'invited', members}
const {id} = await PageStore.shared.create("Our household");
await PageStore.shared.invite(id, "alex");          // they accept with PageStore.shared.accept(id)
await PageStore.shared.put(id, {"t:42": json}, ["t:41"]);    // save and remove keys (last save wins per key)
const {items, gone, ver} = await PageStore.shared.get(id, lastVer); // everything changed after lastVer

// links: small values your own apps share with each other (one app puts, another gets)
await PageStore.links.put("study-plan", JSON.stringify(plan));   // up to 1 MB of text
const {value, updated, from} = await PageStore.links.get("study-plan");  // value is null if nothing was shared

// bank sync through SimpleFIN (read-only); the bank key stays on the server
await PageStore.bank.connect(setupToken);          // a setup token from the SimpleFIN Bridge
const {accounts} = await PageStore.bank.fetch({start: unixSeconds}); // accounts with balances and transactions
```

**Links (`PageStore.links`).** A link is a named piece of text (up to 1 MB) that belongs to one person and that all of their apps can read and change, so one app can hand something to another. Names are lowercase letters, digits, dots, dashes and underscores. Other people never see them. `get` also says when it was last saved and which app saved it.

**Shared spaces (`PageStore.shared`).** Each space belongs to one app. A member invites someone by their The Keep username (they must be able to open the app), and that person accepts from inside the app. Members can read and change everything in the space; anyone can leave, and the person who set it up can remove others. A space with no members left is deleted. Every change gets the space's next version number, so an app can ask for just what changed.

**Bank sync (`PageStore.bank`).** The person pastes a SimpleFIN setup token; The Keep claims it and keeps the access key in the database, encrypted with `secret.key`. Only `*.simplefin.org` addresses are used. Each person has their own connection, and The Keep stops at 24 updates a day per person (SimpleFIN's own limit).

**Relay (`PageStore.relay`).** Some services, such as Steam's Web API, only answer servers, and some browsers (Brave on iPhone) block an app's own requests. `PageStore.relay(url)` asks The Keep to fetch the address and hand back the JSON. It only reaches these services:

| Service | Allowed |
|---|---|
| Steam Web API (`api.steampowered.com`) | Owned games, recently played games, player summaries, vanity-name lookup |
| RAWG game database (`api.rawg.io`) | Game, genre, tag, platform, developer, publisher, store and creator lookups |
| SteamGridDB (`www.steamgriddb.com`) | Game search and box-art (grid) lookups. The app passes the person's own key with `PageStore.relay(url, {auth: key})`; it's sent only to SteamGridDB. |
| Open Food Facts (`world.openfoodfacts.org`) | Barcode lookups and food search |
| USDA FoodData Central (`api.nal.usda.gov`) | Food search and food details (the app passes its own key in the address) |
| NIH Dietary Supplement Label Database (`api.ods.od.nih.gov`) | Supplement barcodes, search and Supplement Facts labels |
| Open Library (`openlibrary.org`) | Book search, book details and ISBN lookups |
| Google Books (`www.googleapis.com`) | Book search and book details (only the Books API) |
| Gold-API (`api.gold-api.com`) | Today's gold, silver, platinum and palladium prices, for Coins |
| Yahoo Finance (`query1.finance.yahoo.com`) | Past prices for the same four metals, for the Coins graph |
| Wikipedia and Wikimedia (`en.wikipedia.org`, `upload.wikimedia.org`, `thumb.wikimedia.org`) | Example pictures of coins, for Coins, only if you turn them on |
| Apple Maps (`maps.apple`, `maps.apple.com`) | For Travel: the places in a guide link you paste and, only if you turn it on, the name and coordinates on a place's public page. Apple's terms don't allow copying data out of Maps, so that part is off until you choose it |
| Photon (`photon.komoot.io`) | For Travel: finds a place by name or address in OpenStreetMap data |
| OpenFreeMap (`tiles.openfreemap.org`) | For Travel: the map itself |
| OSRM (`router.project-osrm.org`) | For Travel: driving distance between your home city and a trip's stops. Only coordinates are sent, rounded to about half a mile |
| OpenStreetMap Germany's OSRM (`routing.openstreetmap.de`) | For Travel's day-by-day plans: walking and driving times between places, and the roads to draw. Only coordinates of places near your stops and of hotels you set are sent, when you press Plan and when you change a plan |
| Overpass (`overpass-api.de`) | For Travel's day-by-day plans: opening hours in OpenStreetMap near a place's coordinates. No names are sent |
| Frankfurter (`api.frankfurter.dev`) | For Travel: daily exchange rates |

Only signed-in people can use it, only with GET, and it's limited to `RELAY_PER_MIN` requests a minute per person. Nothing is stored except pieces of the Travel map, kept in `mapcache` in the data folder (up to `MAP_CACHE_MB`, 150 by default; safe to delete). The address (which may contain an API key) isn't written to the log.

### Live travel prices (optional)

Travel can look up flight and hotel prices through [SerpApi](https://serpapi.com), which reads Google Flights and Google Hotels. Its free plan has 250 searches a month, 50 an hour. A trip with one hotel stop uses two. **Where can I go?** ranks with estimates first, which uses none, and each button says how many searches it can use before you press it.

1. Make a free account and copy the key from its API key page.
2. In Travel, open **Trips → Price settings → Add key** and paste it.

- **The key stays on your server.** It's encrypted with `secret.key`, belongs to the person who added it, and is never sent back to a browser. It isn't in Travel's own backup file.
- **What's sent:** airports, a city or a country, dates and the number of adults. Never your budget, your trip's name, notes or saved places.
- **Saved answers:** the same question within 6 hours reuses the last answer and uses no search. Removing the key deletes them.
- SerpApi collects prices from Google's pages, so it can break or stop. Every price can still be typed by hand.

### Award seats and price alerts (optional)

Travel can show flights you can book with points beside the cash price, through [seats.aero](https://seats.aero). You need a Pro account with API access, and not every account has it. Without one, everything else in Travel works the same.

1. In your seats.aero settings, open the API tab and create a key.
2. In Travel, open **Trips → Price settings → Award seats → Add key** and paste it.

- **Results aren't live.** seats.aero returns seats it saw earlier, so each one shows its age. Taxes or seat counts a program doesn't give are marked missing, never counted as zero.
- **What's sent:** airports, dates and cabin. The key is kept the same way as the SerpApi key. A search uses up to 2 of your 1,000 daily calls.
- **Alerts** watch one trip's route, dates, cabin and your limit in dollars or points. The server checks every day, every 3 days or every week, even with Travel closed. A hit shows in Travel and on Home. It tells you again only if the price drops another 5%, or goes well over your limit and comes back.
- A cash alert uses one SerpApi search each time it checks, and alerts never use your last 20 searches.
- **Copy Hermes prompt** writes a request you can send to an assistant to watch the trip instead. It holds only the route, dates, cabin and limit.

Card benefits and hotel program lists are saved with your trips on your server and aren't sent anywhere. The Keep never signs in to a card account.

### Showing something on Home

An app can publish one link named `home-<app>` with cards and dated to-dos:

```js
PageStore.links.put("home-ledger", JSON.stringify({ kind: "home-summary", v: 1,
  items: [{ id: "left", label: "Left to spend", value: "$640", unit: "", note: "5 days left", tone: "good", pct: 66, until: "2026-12-31" }],
  todos: [{ id: "a1", title: "Pay the electric bill", due: "2026-12-29" }, { id: "b1", title: "Day off", due: "2026-12-31", info: true }],
  chart: { label: "Spending this month", value: "$1,260", points: [0, 42, 96], days: 31, goal: 1900, note: "Under budget", tone: "good", until: "2026-12-31" } }));
```

`tone` is `good`, `late` or empty. After `until`, Home shows a dash instead of an old number. `info` marks a date to know about, not a job.

People turn cards on under **Customize**. Only the person whose app published it sees it.

## Configuration

Set in the `environment:` section of `truenas-app.yaml`:

| Variable | Default | Purpose |
|---|---|---|
| `STORE_QUOTA_MB` | 0 (no limit) | Saved data and files allowed per person |
| `MAX_VALUE_MB` | 0 (no limit) | Largest single saved value (each app's main save) |
| `MAX_FILE_MB` | 0 (no limit) | Largest attachment (pictures, receipts…) |
| `MAX_UPLOAD_MB` | 0 (no limit) | Largest app upload or data import |
| `MAX_IMAGE_MB` | 25 | Largest app image file (photos are shrunk to 512 px in the browser first) |
| `SESSION_DAYS` | 30 | How long a sign-in lasts |
| `VIEW_TOKEN_HOURS` | 24 | How long an open app keeps saving before it needs a reload |
| `COOKIE_SECURE` | 0 | Set to `1` when served over HTTPS |
| `RELAY_PER_MIN` | 600 | Relay requests allowed per person per minute |
| `APP_NAME` | `The Keep` | The name people see. |
| `CALDAV_URL` | `https://caldav.fastmail.com` | Where the calendar password is sent. Leave it alone for Fastmail. |
| `COOKIE_NAME` | `pv_session` | Give a second copy on the same address its own sign-in cookie. |
| `STANDALONE_URL` | `https://github.com/SeanwithanAI?tab=repositories` | Where the launcher's “Want the standalone versions?” note links. Set it to an empty value to hide the note. |

By default there's **no limit** on how much people save: the only limit is the free space on the `data` dataset. Attachments are streamed straight to disk, so big files don't use extra memory. If the NAS ever runs out of space, The Keep says so plainly and nothing already saved is affected. To set a cap, give the variable a number in MB, for example `STORE_QUOTA_MB: "500"`.

**Remote access:** The Keep speaks plain HTTP. For access away from home, use Tailscale, a Cloudflare Tunnel or a reverse proxy with HTTPS, and set `COOKIE_SECURE: "1"`. Don't expose the port directly to the internet.

## Security

- Every app runs in a **browser sandbox with its own isolated origin**. Apps can't read the sign-in cookie, call admin functions, or touch another app's or person's data.
- Passwords are hashed with **scrypt**. Sign-in is rate-limited, admin actions are protected against cross-site requests, and admin checks are enforced on the server.
- Zip uploads are checked for unsafe paths and zip bombs. Logos and attachments are type-checked and served sandboxed.
- The GitHub token is stored only in the `data` dataset and is never sent to browsers.
- Bank sync keys are encrypted with `secret.key` (so losing that file means connecting the bank again), are only sent to SimpleFIN, and are never sent to browsers.
- Shared spaces only let in people who were invited and accepted, and only through the app the space belongs to.
- Weather lookups go from the server to Open-Meteo and, for the temperature now in the US, the National Weather Service, with only the rounded coordinates of the place a person picked. A person's location is saved only in their own launcher settings, and browsers never contact the weather service directly.

## Backups

Snapshot the **`data`** dataset; it holds `pagevault.db`, `secret.key` and attachments. Snapshot **`apps`** too, or simply re-install apps from GitHub. People can also export their own data from each app's ⋯ menu.

## Project structure

```
server.py            the whole server (Python standard library)
static/
  app.html, app.js   dashboard: launcher, Manage apps, People, Updates, Account
  login.html/.js     sign-in, first-run admin setup
  sdk.js             injected into every app: server storage, files, conflict protection
  style.css          styles (light and dark)
  favicon.svg        logo
  splash.js          plays the logo intro once per visit
  icon-*.png, apple-touch-icon.png, manifest.webmanifest   home-screen icons for phones
truenas-app.yaml     TrueNAS "Install via YAML" definition
docker-compose.yml   Docker setup (with optional automatic updates)
Dockerfile           how the image is built
.github/workflows/   builds and publishes the image on every release
docs/screenshots/    README images
sections/            the trackers The Keep opens as sections
extras/keep_sync.py  sends Hermes tasks, reminders and wishlist prices to The Keep (optional)
extras/keep_usage.py  adds up what Hermes used, for the AI usage page (optional)
extras/keep_wish.py  gives the weekly price job the wishlist names to look up (optional)
extras/keep_wish_prompt.txt  the instructions for that job
extras/keep_answers.py  sets Hermes up to answer questions from The Keep (optional)
```

## AI usage (optional)

With Hermes connected, copy [`extras/keep_usage.py`](extras/keep_usage.py) into the same folder as `keep_sync.py`. The next update fills the AI usage page.

- Savings are measured: it goes through every AI call in Hermes' log, counts the ones that really loaded a whole chat again, and works out what the same chats would have cost with the suggested limit.
- It sends token counts, estimated costs, model and profile names, chat titles, plan limits and three Hermes settings. It never reads what was said in a chat.
- The `trackers` profile is never opened. To choose others, set `"usage_skip": ["name"]` in `keep-sync.json`. To count a profile without reading its chat titles, take it out of `usage_skip` and put it in `"usage_totals_only": ["name"]`. Set `"tz": "America/New_York"` there if your Hermes runs in another time zone.
- Services are recognized by their web address from Hermes' model catalog, so new services and models show up on their own. If one doesn't, name it: `"usage_providers": {"custom": "tinfoil"}`.
- **Budgets:** set a monthly amount for any service you top up, and the page says whether it will last.
- **Exact Tinfoil charges (optional):** run `python3 keep_usage.py --key tinfoil` and paste a Tinfoil admin key at the hidden prompt. It stays on the Hermes machine in `keep-usage-keys.json`. An admin key can also manage your Tinfoil API keys, so revoke it in Tinfoil if you stop using this. Without it, costs come from tokens and list prices.
- Suggestions come from fixed rules, so the page uses no AI. Commands are shown for you to run; The Keep can't change Hermes.
- Hermes deletes old chats, so 90 days of daily totals are kept in `keep-usage.json` next to the settings file.

## Changelog

| Version | Notes |
|---|---|
| **2027-01-01** | **Recurring works with your bank.** In Budget, when your bank brings in a transaction that pays a recurring item, that date clears by itself, so there's nothing to skip. If Recurring already added it, the bank's copy updates that entry instead of adding a second one. Ones already waiting clear the next time you open Budget. If a bill goes by another name at your bank, press **Match** once and the name is remembered. If a match is wrong, open the transaction and press **Not this one**. |
| **2026-12-31 mk5** | **Card benefits, points and price alerts.** Each trip has a Savings page. Add your card credits with their amount, reset period, amount used and conditions, and see the trip's cost before and after them. A credit counts only when the trip meets its conditions, and never on two trips at once. Import hotel lists for The Edit, Fine Hotels + Resorts and The Hotel Collection to see which hotels are in them, with unsure matches marked for you to confirm. With a seats.aero Pro key, see award seats beside the cash price. Set a price alert in dollars or points and it shows on Home when the price drops to your limit. Your saved trips stay as they are. |
| **2026-12-31 mk4** | **Plan my year.** On Travel's Trips page, type a travel budget and press Suggest trips. It finds the windows where holidays and weekends stretch your PTO, then suggests trips to your saved places that fit both your money and your time off. Each one shows the PTO and money left after it, counting what you'll earn, your limits, what carries over on January 1 and days you've already booked. Approve the ones you want, or turn one down and it picks again. **Time off** (2026-12-31) shares your balances, rules, holidays and booked days with Travel, which can't change them. **Budget** (2026-12-31) can share the yearly amount of one category. That's off until you turn it on in Budget's settings. Both stay on your server. Open Time off once after updating, so Travel has your balances. |
| **2026-12-31 mk3** | **Plan a trip day by day.** Open a trip, choose Day by day and press Plan my days. Travel groups nearby places, puts them in order and fits them around opening hours, lunch, your flights and a relaxed, normal or packed pace. Must-sees go in first. Each place left out says why, and which day it could stretch into. Drag places to change the plan, lock the ones that have to stay, and save it as a PDF or PNG with the map and the running cost. Transit times are estimates, with a link to check each route. **Lists.** Places can be in more than one list, and you can filter by list. Export any list to Google My Maps, an Apple Maps guide link or a CSV file. CSV files from Google Takeout now use the location in a link when it has one. |
| **2026-12-31 mk2** | **Where can I go?** On Travel's Trips page, type a budget and your days off to see which saved places fit, and what would make the others work. Start from an airport, or from a town to compare the airports near it with gas and parking counted, and driving too. Dates can be fixed or anywhere in a window. Trips of 5 days or more can join nearby cities. Your usual costs, such as bags and airport parking, now fill in every trip until you type a price there. |
| **2026-12-31 mk1** | **What a trip costs.** Travel has a Trips page. Add your dates and stops to see the full cost, and compare flying, driving and the train. Hotels and food start from US government travel rates for each city. Add a free SerpApi key to look up live flight and hotel prices. Type over any price in dollars or local currency: a refresh never changes it, and one button goes back to the looked-up price. Prices that are missing are named, never counted as $0. |
| **2026-12-31** | **A Travel section.** Paste a shared Apple Maps guide link, or choose a CSV file, and see your places on a map. Set each one's region, kind, priority and visit length. Importing the same guide again skips what you have and keeps your edits. Places that can't be matched for certain go to Needs fixing. Add it in Settings → Updates. |
| **2026-12-30 mk1** | **Safer sign-in.** Changing your password now signs out every other device, and keeps the one you're on signed in. The sign-in page no longer gives away which usernames exist by how fast it answers. |
| **2026-12-30** | **Compare stores for your wishlist.** The price check now collects the new price at up to 6 stores for each item. Then a script opens each store's page: it confirms or corrects the price, and drops a store that's sold out. Tap **Compare stores** under an item to see them, cheapest first. Some stores, like Best Buy and Home Depot, block scripts, so their prices say "From search". **Links while you add:** type a name and **Find it at** opens that search at Amazon, Best Buy, Walmart, Target, B&H or Home Depot, so you can copy the product's link. When a name fits several products, the ones offered now link to big stores where possible. Comes with Budget 2026-12-30. Needs the updated `keep_wish.py`, `keep_sync.py` and prompt. |
| **2026-12-29 mk11** | **Your coins in a collector's tray.** Coins now shows each coin in its own round well with its name, grade and value underneath. A coin without a picture is a plain disc in its metal's color. The table is still there under List. Wheat cents now get a wheat cent picture instead of a modern penny. |
| **2026-12-29 mk10** | **One update for everything.** The trackers that come with The Keep no longer show up as separate files to check and install. Updating The Keep updates them all. Connecting a GitHub repo is only for other apps, and is tucked away in Settings → Updates. |
| **2026-12-29 mk9** | **Add sections with one button.** Settings → Updates lists every section that comes with The Keep. Press Add on the ones you don't have. No file to upload, and no repo to connect. |
| **2026-12-29 mk8** | **See what your coins look like.** Coins can find an example picture for each kind of coin on Wikipedia, once you turn it on. Only the coin's name is sent. When there's no clear match it leaves the coin blank, and you can choose a picture or use your own photo. Update A Better Coin Tracker to 2026-12-29 mk2 as well. |
| **2026-12-29 mk7** | **Coins has its own place.** It moves from Money to a new Collections heading in the menu, with its own color. If you moved it yourself, it stays where you put it. |
| **2026-12-29 mk6** | **A Coins section.** Import a coin list from an .ods, .xlsx or .csv file, check every coin before it's saved, and see what each coin and the whole collection are worth over time. Gold, silver, platinum and palladium follow the metal price, and you can enter your own price for each coin. Add it in Settings → Updates. |
| **2026-12-29 mk5** | **Help with wishlist prices.** When a name fits several products, Hermes offers up to four and you tap the right one. **Check now** gets prices for waiting items without waiting for the daily check. You can also paste a product's page into an item so Hermes prices exactly that one. New items and links are checked the next morning instead of the next Sunday, and items still waiting say so. Needs Budget 2026-12-29 mk2, which comes with this update, the updated `keep_wish.py`, `keep_sync.py` and prompt, and the price job set to run daily. |
| **2026-12-29 mk4** | **A Wishlist card on Home.** It shows what's worth buying after the weekly price check, with the price and the reason, or says there's nothing to buy yet. Tap it to open the Wishlist. Needs Budget 2026-12-29 mk1, which comes with this update. The Hermes sync script also shows reminders on the day Hermes will really bring them up. |
| **2026-12-29 mk3** | **Plans show as included.** In AI usage, a service covered by a plan, like Claude, says "Included in plan". Tap to see what the same use would cost per token. Suggestions for it show the share of your use you could save instead of dollars. |
| **2026-12-29 mk2** | **Budgets for every AI service.** AI usage lists each service you use, with what it cost. Set a monthly budget, like $10 for Tinfoil, and it says how much is left and whether it will last. New services and models are recognized on their own. Tinfoil's real charges can replace the estimate. Needs the updated `keep_usage.py` and `keep_sync.py`. |
| **2026-12-29 mk1** | **See what your AI plan goes to.** A new AI usage page, under Planning, shows how much of the plan is left and whether it will last until it resets. It lists what used the most, and what to change, with an estimated saving and the Hermes command for it. Needs the new `keep_usage.py` script. |
| **2026-12-29** | **The menu button stays put on phones.** Sections now fill the screen exactly, so the page around them can't slide the menu button up under the clock, including after you leave and reopen The Keep. **Ask AI can work with your lists.** Tick the Wishlist or grocery items under Budget, or the shopping list under Health, and it can read them and suggest edits. You see each change before and after, and nothing is saved until you press Apply. Notes are never shared. |
| **2026-12-28 mk2** | **Better on phones.** Tapping a text box no longer makes an iPhone zoom in and stay there; pinching to zoom still works. The menu button is now at the top left everywhere, not in the bottom bar on Home. |
| **2026-12-28 mk1** | **Wishlist import reads checkbox lists.** Paste or open a list like `- [ ] Lens $800 (after selling the old one)`. Words after the price become a note, and ticked items are left out. |
| **2026-12-28** | **A wishlist with a weekly price check.** Budget has a Wishlist page: what you want to buy by year, what each year leaves for shopping after bills, savings, travel and other goals, and whether it fits. Finished months use what you really earned and spent, so a cheaper month leaves more. Import the list from Excel, CSV or text. A weekly Hermes job can look up prices for this year's and next year's items, and fixed rules say when to buy, go used or wait. Only item names are sent. |
| **2026-12-27 mk16** | **Simpler Cars and Time off.** Time off has a Calendar part and a Setup part. Cars' Expenses keeps its totals and links to History instead of repeating the same list. Fixed: the year plans in Books and Games now say when you need more titles, not more hours. |
| **2026-12-27 mk15** | **What this week's food costs.** Health's Shopping page shows about how much the week's meals cost, at the prices you keep in Budget, and names anything without a price. Budget's Groceries page is now called Grocery costs, since the weekly shopping list is in Health. |
| **2026-12-27 mk14** | **A calmer Health.** Diary, Trends and Targets are split into short parts, and Diary names anything at, over or close to its limit so it isn't missed. Weight shows the latest ten weigh-ins, with the rest one tap away. Fixed: changing the sodium number on Targets no longer removes its limit. |
| **2026-12-27 mk13** | **Meals live in one place.** Budget's Groceries can use the meals from Health, so a meal is only changed once and its cost follows. It shows the total before and after, you choose when to switch, and you can switch back. Meals that are only in Budget can be brought into Health with one press. |
| **2026-12-27 mk12** | **A weekly shopping list, and a calmer Budget.** Health's Meal plan has a Shopping view that adds up a week of meals into one list to check off, for as many people as you like. In Budget, Future pay, Recurring and Tax refund are split into short parts, and Cash flow and Spending share one page. Nothing was removed. |
| **2026-12-27 mk11** | **House wiring keeps up with your plan.** Drag an inside or outside wall by hand and the outlets, switches, furniture and cables on it go along. **Wire this floor** suggests cables for every outlet, switch and light that has none, shows them on the plan, and adds only the ones you pick. For planning, not a wiring design. |
| **2026-12-27 mk10** | **What would it cost to build?** House's Budget page starts with one general number for the whole house, with a likely range and how it adds up. It's measured from your plan and based on a national builders' survey, and your own quotes replace its estimates. In Budget, the Life plan cards no longer leave open space between them. Health's Meal plan is now two simple views, This week and Cookbook. A recipe opens as its own page, with ingredients you can scale and cross off beside the steps. |
| **2026-12-27 mk9** | **Ask AI can make changes, with your OK.** Ask it to log a meal, raise a budget, book a day off and more. You see what's there now and what it would become, untick anything you don't want, then press Apply. Nothing is saved before that, and there's an Undo. Works in House, Budget, Health, Cars, Time off, Books and Games. For House, pick a house's Plan button first: it can add, move, change and remove rooms, walls, doors, windows, outlets, equipment, wires and pipes, plus reminders, costs and outside colors. Hermes can ask you questions first, with answers to tap. It keeps working while you use other sections, and The Keep tells you when it's done, even after a reload. The latest conversation is held in memory for up to a day and never written to disk by The Keep. Needs Hermes connected. |
| **2026-12-27 mk8** | **The right temperature.** In the US, the temperature now is what the nearest weather station measured, not a model's estimate, which could be many degrees off. The weather settings show which station and when. It also refreshes when you come back to the page. |
| **2026-12-27 mk7** | **Snap a meal goes to Hermes.** With Hermes connected, Snap meal and label photos in Health go straight to it, and the foods come back ready to check and add. No more copying and pasting. The first time, you see the photo and text before they're sent. |
| **2026-12-27 mk6** | **Lifelike 3D, and walk through your house.** House has sun and shadows, real siding, roofing and floors, and modeled furniture and fixtures. Materials come from your notes and Costs list, or choose them under Edit → Outside. **Walk** goes through the rooms at eye level: drag to look, tap the floor to move, tap an outlet or appliance for its details. Anything can be marked confirmed in a picture, measured, or a best guess, and the drill check looks wider around a guess. Porches have ceilings, and their steps line up with the door. Nothing you've saved has changed. |
| **2026-12-27 mk5** | **Menu fix.** The ⋯ menu in House and Cars opens under its button instead of at the edge of the page. |
| **2026-12-27 mk4** | **Your own house in 3D, and one Planner.** House opens on your own plans, seen from Outside, Inside or Behind walls, and has separate looking and editing modes. The house you live in shows Upkeep; houses you're planning show Budget. The example house is gone, and lights and cameras get a page once Home Assistant is connected. Calendar, To do and Scheduled are now one Planner. The first time a section sends something to Hermes it shows you exactly what, and Health and House swap names for codes. Nothing you've saved has changed. |
| **2026-12-27 mk3** | **Color, a simpler Home, and one place for settings.** Each area has its own color in the menu, on Home and inside its sections. Home opens with a drawing of the Keep under your own time of day and weather, says what's next, and shows each thing once: one list of what's coming up, calories left, and what's left by payday. Every section's settings moved to Settings → Section settings. House has one row of controls above the plan with the rest under Options, and the plan always opens fitted to your walls. Sections now update together with The Keep, and an older file in a repo is never installed over a newer one. Questions sent to Hermes are cleared from its history after 7 days. Nothing you've saved has changed. |
| **2026-12-27 mk2** | **Ask Hermes from The Keep.** Ask AI and the AI buttons in Health, Language, Books, Games and House can get answers from Hermes, with follow-up questions. Fixed rules choose the agent, and only agents with their tools off are used. Copying to another AI still works. |
| **2026-12-27** | **PageVault is now The Keep.** One app with sections instead of a launcher. Home shows your numbers, what leaves checking before payday, and one list of calendar (Fastmail, view only), reminders, chores and bills. House has a 3D view with lights, energy and cameras through Home Assistant. Reminders from Hermes can be ticked in either place. With several houses, only the one you live in counts for upkeep. Every section now shares one look in Dark and Day, and The Keep opens with a short animation. New image: `ghcr.io/seanwithanai/the-keep`. |
| **2026-12-19 mk2** | **Download everything.** A new **Download everything** button under **Account → Your data** downloads one .zip with every app you can open. Each app gets its own folder with the app as an HTML file you can open without PageVault, your saved data as `data.json` (import it back from the app's **⋯** menu), your attachments, and any shared spaces you're part of. It also includes a README explaining what's inside. Each person only gets their own data. |
| **2026-12-19 mk1** | **Easier-to-see Done button.** While arranging apps, the **Done** button used dark text on a blue background, which blended in (especially in dark mode). It now uses the same text color as the other buttons, with a blue outline and tint so it still stands out. |
| **2026-12-19** | **Bank sync waits for slow banks.** When a browser has to use PageVault's fallback way of sending requests (often on iPhone), it used to give up after 15 seconds, and SimpleFIN can take longer than that when it refreshes several banks, so bank sync showed **no answer from the server** even though the update went through. Bank updates now wait up to 2½ minutes (SimpleFIN itself gets 2 minutes), and an answer is kept for 10 minutes, so asking again after a dropped connection gets the same answer without using another of the day's updates. |
| **2026-12-15** | **Fixes.** Checking for and installing app updates is much faster: all repos are checked at the same time, and installing an app only downloads that app instead of listing every repo twice. Signing out, signing in and saving no longer hang while an update check runs (the check used to hold the database until GitHub answered). Sign out responds right away, and Back afterwards no longer shows the previous person's home screen. App images: phone photos are shrunk to 512 px before uploading, so they no longer fail as too large; the image is saved first, so a failed image doesn't leave a half-saved edit. Edit dialogs show **Saving…** and can't be saved twice, and Save works on older iPhones. **People → Apps** now lists every app, including ones open to everyone and admin-only ones, with how to change them. |
| **2026-12-14** | **Apps can share with each other.** A new `PageStore.links` lets one of your apps share a small value that your other apps can read, for example A Better Language Tracker sharing your study plan so A Better Life Tracker's week follows your study mode. Links belong to one person: only that person's own apps can read or change them. |
| **2026-12-12** | **Book lookups through the relay.** Apps can now look up books on Open Library (search, book details, ISBNs) and Google Books through `PageStore.relay`, so A Better Book Tracker's **Find books** works in PageVault, including in browsers that block an app's own requests. |
| **2026-12-09** | **Shared spaces and bank sync for apps.** Apps can keep data that a few people use together: one person invites another by username from inside the app, and changes show up for both. A Better Ledger uses this to share accounts and a household budget with a partner. Apps can also bring in bank and credit card transactions through SimpleFIN Bridge (read-only); the bank key stays on the server, encrypted. |
| **2026-11-30 mk5** | **Logo intro.** Opening PageVault plays a short, warm animation of the logo (the tiles pop in, the vault dial turns into place), then fades into the home screen. It plays once per visit, not on every reload, and is reduced to a simple fade if your device is set to reduce motion. |
| **2026-11-30 mk4** | **New logo**: app tiles with a vault dial, in the dashboard's blue-to-violet colors. Adding PageVault to a phone's home screen now shows the logo as a proper app icon. |
| **2026-11-30 mk3** | **New home screen.** PageVault now looks like an app suite: a sidebar on computers and a bottom tab bar on phones, a dashboard with a greeting, the clock and weather, quick stats (your apps, most used, saved data, and for admins people and app updates), a **Jump back in** row of recently opened apps, and redesigned app cards. Press **/** or **Ctrl+K** to search apps. Refreshed sign-in page. Light and dark mode. |
| **2026-11-30 mk2** | The relay can look up supplements for A Better Food Tracker in the **NIH Dietary Supplement Label Database**: barcodes, search and Supplement Facts labels, so vitamins and probiotics scan in browsers that block an app's own requests inside PageVault (Brave on iPhone). |
| **2026-11-30 mk1** | The relay can look up foods for A Better Food Tracker: barcodes and search on **Open Food Facts**, and search on **USDA FoodData Central**. Browsers that block an app's own requests inside PageVault (Brave on iPhone) can now scan barcodes and search foods there too. |
| **2026-11-30** | The PageVault button inside an app opens its menu on the first tap on phones. Before, the menu could close again right away (or a tap could land on a link in it), so it took several tries. |
| **2026-11-16 mk3** | Attachments are sent a piece at a time when opened or downloaded, so big files don't have to fit in memory. Works with the Ledger's backups that now include attachments (A Better Ledger 2026-11-16 mk4). |
| **2026-11-16 mk2** | **No storage limits.** People can save as much data and as many attachments as the NAS has room for: the 200 MB per person, 10 MB per save, 25 MB per file and 100 MB upload limits are gone (they can still be set if you want one). The home screen shows how much you've saved without an "of" limit. A clear message if the NAS runs out of space. **Existing installs:** remove the `MAX_UPLOAD_MB` and `STORE_QUOTA_MB` lines from the app's YAML, or the old limits stay in place. |
| **2026-11-16 mk1** | PageVault is now a ready-made image (`ghcr.io/seanwithanai/pagevault`), built automatically with every release. TrueNAS shows **Update available** and updates with one click, with no shell or `git pull`. New Docker setup (`docker-compose.yml`) with optional automatic updates. The `code` dataset is no longer needed; see [Moving an existing TrueNAS install](#moving-an-existing-truenas-install-to-the-image). |
| **2026-11-16** | The update check skips each repo's `docs/` folder and `index.html`, so an app's GitHub Pages copy doesn't show up as a separate app. |
| **2026-11-15** | An app's **app + data** zip now always contains the exact installed file, even when the app has been open longer than its 24-hour link (it used to fall back to the browser's own copy of the page). |
| **2026-11-14 mk6** | Apps can fetch their installed file for their **app + data** zip download. |
| **2026-11-14 mk5** | Apps can offer **Download this app**: PageVault hands over the app's file exactly as installed, under its original name (single-file apps only). |
| **2026-11-14 mk4** | Removed the imports folder added in mk3 (retro handheld playtime is now imported by hand in the tracker). If you added `IMPORTS_DIR` or an `imports` volume to the app's YAML, you can take them out. |
| **2026-11-14 mk3** | Imports folder for automatic Cocoon playtime (removed in mk4). |
| **2026-11-14 mk2** | Relay can reach SteamGridDB (box art) with the person's own key, which is sent only to SteamGridDB and never logged. |
| **2026-11-14 mk1** | Relay for apps (`PageStore.relay`): signed-in apps can fetch Steam's Web API and RAWG through the server, including in Brave on iPhone. Used by A Better Backlog Tracker for automatic Steam playtime sync. |
| **2026-11-14** | A home and app-switcher button inside every app (drag to move, position saved per person). Note at the bottom of the launcher linking to the standalone versions on GitHub (`STANDALONE_URL`). |
| **2026-11-13** | Launcher: search, sort (My order, Name A–Z, Recently opened, Most opened), **Arrange** mode (drag or ‹ › to reorder, ★ to pin to the top, Hide/Show), saved per person on the server. New date, time and weather bar at the bottom (Open-Meteo, set by city or ZIP, °F/°C, 12/24-hour). New tables `user_prefs` and `app_usage` are added automatically. |
| **2026-11-12** | Version numbering: the first release of a day is just the date, then `mk1`, `mk2`… for later releases that day. PageVault now sorts these correctly (a plain date comes before that day's `mk1`). |
| **2026-11-11 mk5** | The PageVault version is now shown to everyone (next to the PageVault name on the home screen), not just admins. |
| **2026-11-11 mk4** | Fix for **Brave on iPhone**: its blocker refuses requests from inside apps (*"WKWebView API client did not respond to this postMessage"*), so nothing saved. Apps now fall back to a background form submission when that happens, with the same conflict protection, attachments and error messages. Other browsers are unchanged. |
| **2026-11-11 mk3** | Save problems now say what went wrong: *"The server couldn't save your change (error 500: …)"* when the server refuses, *"Can't reach the server (no connection …)"* when the request never arrives, and a separate message when access is refused. Details are also written to the browser console. |
| **2026-11-11 mk2** | Fix: apps could get stuck showing *"Can't reach the server"* (seen in Brave/Chrome on phones) when a save contained characters like "–" or emoji. The size limit for saves made while a tab closes is now measured in bytes, and if the browser refuses one it's resent normally. |
| **2026-11-11 mk1** | First release. App launcher, admin portal (apps, people, logos, access), per-person server storage with conflict protection, attachments, GitHub updates for apps across several repos, token expiry reminders, forced password change at first sign-in. |

---

<div align="center"><sub>PageVault · by SeanwithanAI</sub></div>
