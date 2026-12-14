# ShowList for Mac – setup directions

ShowList lists upcoming live shows at Boston venues, venue by venue. It also:

- shows which of your favourite Last.fm artists are playing;
- links to ticket pages;
- can email you the list every week.

These directions take you from the zip file to a working app. It takes about **15 minutes, once**. You don't need to know anything about programming; you'll copy two short commands into Terminal.

---

## What you need

- A Mac running macOS 12 (Monterey) or newer.
- An internet connection.
- **Optional: Google Chrome**, free from https://www.google.com/chrome/. You only need it for the Last.fm feature **if you don't use a Last.fm API key** (see "Last.fm" below). With a free API key, ShowList needs no browser at all; Safari is fine.

---

## Step 1 – Unzip ShowList

Double-click **showlist.zip**, which is probably in your Downloads folder. A folder called **showlist** appears. Inside it there's another **showlist** folder. That inner folder, containing `build.command` and this file, is the one you need.

## Step 2 – Install Python (one time)

ShowList is built with a free tool called Python. The version from python.org is needed, because it includes the window toolkit ShowList uses.

1. Go to **https://www.python.org/downloads/** and click the yellow **Download Python 3.x** button.
2. Open the downloaded `.pkg` file and click through the installer (Continue → Agree → Install). Enter your Mac password when asked.
3. When it finishes, a Finder window opens. **Double-click `Install Certificates.command`** in that window. A Terminal window flashes some text. It helps Python make secure connections. ShowList also carries its own certificate list, so this step isn't essential, but it does no harm. You can close that window when it says it's done.

## Step 3 – Build the app

1. Open **Terminal**: press **⌘ Space**, type **Terminal**, and press Return.
2. Type `cd` followed by a **space**. Don't press Return yet.
3. **Drag the inner `showlist` folder** (from Step 1) from Finder into the Terminal window. Its location appears after `cd`. Now press **Return**.
4. Type this and press **Return**:

   ```
   bash build.command
   ```

5. Wait 5–10 minutes while it downloads what it needs and builds the app. Lots of text scrolls past; that's normal.
6. When it says **Done!**, a Finder window opens with **ShowList.dmg** selected.

If it stops with an error instead, copy all the text from the Terminal window and send it to whoever gave you ShowList.

## Step 4 – Install it

1. Double-click **ShowList.dmg**.
2. In the window that opens, **drag ShowList onto the Applications folder**.
3. Eject the ShowList disk on the left of Finder's sidebar. You can then delete the `showlist` folder and the zip if you like.

## Step 5 – Open it

Open **Applications** and double-click **ShowList**. It starts by scanning all the venues, which takes a minute or two.

**If macOS says it "can't verify" ShowList or that it's from an unidentified developer:** this is normal for apps that aren't sold through Apple.
- **macOS 15 (Sequoia) or newer:** click **Done**. Open **System Settings → Privacy & Security**, scroll down to the message about ShowList, and click **Open Anyway**. Then open ShowList again and click **Open**.
- **Older macOS:** **Control-click** ShowList in Applications, choose **Open**, then click **Open**.

You only need to do this once.

---

## Using ShowList

The menu on the left has six pages:

- **Upcoming Shows**: pick a venue to see its shows, soonest first. The **Sort** menu above the venue list switches between **A–Z**, **Z–A** and **My order**. The venue's web address is under its name.
- **Matched Artists**: shows by your top Last.fm artists. See "Last.fm" below.
- **Search**: find a band at any venue. **⌘F** jumps here from anywhere.
- **My Calendar**: shows you've saved, on a calendar and in a list. **Export** makes a file for the Calendar app or Google Calendar.
- **Venues**: add, edit or remove the websites ShowList reads. **Remove all venues…** clears the list so you can add your own.
- **Settings**: Last.fm, the weekly email and scanning options.

**Tips:**
- **Click a show:** if it has a ticket link, the **Tickets ↗** button turns blue; click it to open the ticket page.
- **Click the ♡ on a show (or double-click it):** saves it to My Calendar. Saved shows have a filled ♥.
- **Control-click, or click with two fingers, on a show:** opens more options.
- **Scan Now** is at the bottom of the menu. ShowList also scans by itself when you open it, if the list is more than 12 hours old.

## Last.fm

1. Go to **Settings**, type your Last.fm username, paste your free API key (see below), and click **Update LastFM Profile**. With a key, that's it: your artists load in a few seconds.
2. **Without a key,** a **Chrome window** opens on your Last.fm library. If Last.fm asks you to **sign in**, or to **type some characters**, do that in the Chrome window. You have **2 minutes**, and ShowList carries on by itself afterwards.
3. ShowList reads your **top 1,000 artists of all time**, which takes about a minute, then closes the window.
4. The **Matched Artists** page lists upcoming shows by those artists.

The Chrome window remembers you, so you usually won't need to sign in again next time.

**Optional but recommended: a free Last.fm API key.** With a key, updates take a few seconds and no browser window opens.
1. Click **Get a free key ↗** next to the API key box in Settings. On Last.fm's page, fill in any application name (for example "ShowList") and a short description, and submit. Leave the other fields blank.
2. Copy the **API key** it shows. Not the "Shared secret": ShowList never needs that, so keep it private.
3. Paste it into the **API key** box and click **Update LastFM Profile**.

The key is stored encrypted on this Mac only (in the Keychain). It's never part of ShowList itself, so each person who uses ShowList enters their own.

**Forget Last.fm profile** in Settings clears the username, the key, the artist list and the Last.fm window's sign-in in one click.


## Weekly email

On **Settings**:

1. Tick **Email me the show list every week**, choose the day and time, and enter the address to send it to.
2. Fill in your email account details. **Gmail needs an App Password**, not your normal password. In your Google Account, go to Security → 2-Step Verification → App passwords.
3. Click **Send email now** to test it, then **Save Settings**.

Your email password is stored in the Mac's **Keychain**.

**When it runs:** the Mac needs to be **on, with you signed in**. If it's asleep at the scheduled time, the email is sent when it wakes up. If it's switched off, that week's email is skipped.

---

## Privacy

ShowList never comes with anyone's details. A new install starts with an empty username, no API key, no email settings and no matched artists. Anything you enter stays only on this Mac. The build script checks this and stops if it finds personal information in the folder.

## Removing ShowList

1. In **Settings**, untick the weekly email and click **Save Settings**. This removes the weekly job.
2. Drag **ShowList** from Applications to the Trash.
3. Optionally, delete your saved data. In Finder choose **Go → Go to Folder…**, type `~/Library/Application Support/ShowList`, and delete that folder.

## If something goes wrong

- **Settings → Open data folder** opens the folder containing `showlist.log`, a record of every scan and email. Send it along when asking for help.
- **The email doesn't send:** ShowList says which step failed (connecting, encryption, signing in or sending) and what to check. Full details are in `showlist.log`.
- **"Python from python.org was not found" during the build:** do Step 2 again, using the installer from python.org rather than another source.
- **A venue shows a red error:** its website may have changed. The other venues keep working.
