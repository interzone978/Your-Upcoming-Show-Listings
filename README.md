# ShowList

**Upcoming live shows from the venue websites you choose, sorted by venue, on Windows and Mac.**

ShowList reads venue event pages, lists every upcoming show soonest-first, and can:

- show which of your **top Last.fm artists** are playing (**Matched Artists**);
- **search** every venue for a band;
- **save shows** to your own calendar (♥) and export them to Outlook, Google or Apple Calendar;
- link each show to its **ticket page**;
- **email you the list every week**.

It comes with 17 Boston-area venues built in. Remove them all with one click and add your own: any page that lists a venue's shows, such as a venue's events page or a bostonshows.org venue page.

Free for anyone to use, change and share, no credit needed (see [UNLICENSE](UNLICENSE)).

---

## Quick start

ShowList is built from this source on your own computer, which takes a few minutes, once.

### Windows
1. Install **Python 3.8 or newer** from [python.org](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** in the installer.
2. Download this repository: **Code → Download ZIP**, then unzip it.
3. Double-click **`build.bat`**. It creates **`ShowList.exe`**, plus **`ShowList-Setup.exe`** if [Inno Setup 6](https://jrsoftware.org/isdl.php) is installed.

### Mac
Follow **[README_MAC.md](README_MAC.md)**, a step-by-step guide that needs no programming knowledge. In short: install Python from python.org, run `bash build.command`, then drag ShowList from **`ShowList.dmg`** into Applications.

### Privacy
ShowList never contains anyone's personal details. Settings, saved shows, passwords and keys stay on your own computer (`%APPDATA%\ShowList` on Windows, `~/Library/Application Support/ShowList` on Mac). Both build scripts run **`privacy_check.py`** first, and refuse to build if any personal file or detail is in the folder. The `.gitignore` keeps such files out of Git.

---

A Windows app that reads venue websites and lists their upcoming shows, venue by venue, soonest first. It can also:

- show which of your top Last.fm artists are playing, on the **Matched Artists** page;
- search every venue for a band;
- save shows to your own calendar;
- link each show to its ticket page;
- email you the list every week.

## Built-in venues

| Venue | Page that is read |
|---|---|
| Brighton Music Hall | bostonshows.org/venues/brighton-music-hall.html |
| MGM Music Hall at Fenway | bostonshows.org/venues/mgm-music-hall.html |
| Roadrunner | bostonshows.org/venues/roadrunner.html |
| The Middle East | mideastclub.com, every room except Sonia, with the room shown in Notes |
| Sonia | mideastclub.com/sonia |
| Crystal Ballroom | bostonshows.org/venues/crystal-ballroom.html |
| The Sinclair | bostonshows.org/venues/the-sinclair.html |
| O'Brien's Pub | bostonshows.org/venues/obriens-pub.html |
| Paradise Rock Club | bostonshows.org/venues/paradise-rock-club.html |
| Arts at the Armory | bostonshows.org/venues/arts-at-the-armory.html |
| Deep Cuts | bostonshows.org/venues/deep-cuts.html |
| House of Blues | bostonshows.org/venues/house-of-blues.html |
| Leader Bank Pavilion | bostonshows.org/venues/leader-bank-pavilion.html |
| Rockwell | bostonshows.org/venues/the-rockwell.html |
| Royale | bostonshows.org/venues/royale.html |
| Suffolk Downs | bostonshows.org/venues/suffolk-downs.html |
| Warehouse XI | bostonshows.org/venues/warehouse-xi.html |

**After installing a new version,** ShowList rescans every venue the first time it opens, so new features show up straight away. Built-in venue addresses you haven't changed are updated automatically.

**If you used the earlier version:** your settings are updated automatically the first time you open this one. The Crystal Ballroom moves to its new address, The Sinclair and O'Brien's Pub are added, and any venues you added yourself are kept.

## Build ShowList.exe

1. Unzip this folder.
2. Double-click **`build.bat`**. After a few minutes, `ShowList.exe` appears in the same folder.
3. Move `ShowList.exe` wherever you like, for example to your Desktop.

### Making an installer (optional)

Install **Inno Setup 6** (free, from https://jrsoftware.org/isdl.php), then run `build.bat` again. It also creates **`ShowList-Setup.exe`**, a standard Windows installer you can keep or share. The installer:

- installs ShowList for your Windows account, with no administrator password needed;
- adds a Start Menu entry and an optional desktop icon;
- appears in Settings → Apps, so it can be uninstalled normally.

Uninstalling also removes the weekly email task. Your settings and saved shows are kept, in case you reinstall.

If you had set up the weekly email with a copy of `ShowList.exe` stored somewhere else, open **Settings** in the installed app and click **Save Settings** once. That points the weekly task at the installed copy.

## The app

The menu on the left has five pages:

- **Matched Artists**: upcoming shows by your top Last.fm artists, with your rank for each artist, for example "#12 Letters To Cleo". See below.
- **Upcoming Shows**: choose a venue from the list. The **Sort** menu above the list shows venues **A–Z**, **Z–A** or in **My order** (the order on the Venues page); the weekly email uses the same order. The venue's name, the address being read (click it to open the page) and its shows appear on the right. Highlighted rows are shows that are new this week.
- **Search**: type a band name to search every venue at once. Matching on support acts is on by default. Press **Ctrl+F** from any page to jump here.
- **My Calendar**: shows you've saved, on a month calendar and in a list. **Export to Outlook / Google (.ics)** makes a file you can open in Outlook or import into Google Calendar.
- **Venues**: add, edit, remove or reorder the sites that are read. **Remove all venues…** clears the list in one go, for starting from scratch; updates never add the built-in venues back. **Test this address** in the editor shows what ShowList finds before you save.
- **Settings**: the weekly email and scanning options.

To **buy tickets**, click any show. If it has a ticket link, **Tickets ↗** briefly flashes and turns solid blue; click it. This opens the show's ticket page (TicketWeb, Ticketmaster, AXS or the venue's own event page) in your web browser. If the show has no link, the button reads "No ticket link".

To **save a show**, click its **♡** (it turns into a filled ♥), double-click it, or select it and click **♡ Save to My Calendar**. You can also right-click a show for more options. A filled ♥ marks saved shows everywhere in the app.

**Scan Now** is at the bottom of the menu. ShowList also scans by itself when it opens if the last scan is more than 12 hours old.

## Matched Artists (Last.fm)

1. Go to **Settings**, type your Last.fm username in the **Last.fm** box, and click **Update LastFM Profile**.
2. **Without an API key** (see below), a browser window opens on your Last.fm library. ShowList reads your **top 1,000 artists of all time**, 20 pages of 50, which takes about a minute. The window then closes by itself. No Last.fm API is used.
3. **If Last.fm asks you to sign in, or to type some characters** (its "Client Challenge"), do that in the Last.fm window. You have **2 minutes**, and ShowList carries on by itself afterwards. The window remembers you, so you usually won't be asked again.
4. The **Matched Artists** page lists every upcoming show where one of those artists is the headliner or a support act.

**Optional but recommended: a free Last.fm API key.** With a key, updates take a few seconds and no browser window opens.
1. Click **Get a free key ↗** next to the API key box in Settings. On Last.fm's page, fill in any application name (for example "ShowList") and a short description, and submit. Leave the other fields blank.
2. Copy the **API key** it shows. Not the "Shared secret": ShowList never needs that, so keep it private.
3. Paste it into the **API key** box and click **Update LastFM Profile**.

The key is stored encrypted on this computer only. It's never part of ShowList itself, so each person who uses ShowList enters their own.

**Forget Last.fm profile** in Settings clears the username, the key, the artist list and the Last.fm window's sign-in in one click.

Your artist list is kept until you click **Update LastFM Profile** again, either in Settings or on the Matched Artists page. **Your artists…** shows the full list.

Notes:
- The Last.fm profile must be public.
- Matching ignores capitals, "The", "&" vs "and" and accents. It deliberately avoids loose matches, so an artist called "Low" won't match "Low Cut Connie".

## Weekly email

On the **Settings** page:

1. Tick **Email me the show list every week** and choose the day and time.
2. Enter the address to send to.
3. Fill in your email account details. Gmail needs an **App Password**: in your Google Account, go to Security → 2-Step Verification → App passwords.
4. Click **Send email now** to test it, then **Save Settings**.

The email starts with your Matched Artists shows, then your saved shows, then shows announced this week, then every venue's list. Each show has its ticket link on the line under the band name.

Saving creates a Windows scheduled task named "ShowList Weekly Email", which scans and sends without opening the window. Your PC needs to be on, with you signed in. If it was off at the scheduled time, the email is sent the next time you sign in.

## Window size

ShowList opens at 1200 × 760, a typical size for an app like this, or smaller if your screen needs it. If you resize or maximise the window, it opens that way next time.

## Where things are kept

Everything is kept in `%APPDATA%\ShowList`: settings, the latest results, your saved shows, your Last.fm artists, and `showlist.log`. **Settings → Open data folder** opens it.

## Privacy

ShowList never contains anyone's personal details. Every setting starts empty: no usernames, email addresses, passwords or keys. Everything you enter stays in the data folder on your own computer. `build.bat` runs a **privacy check** before building, and stops if any personal file or detail is in the project folder.
