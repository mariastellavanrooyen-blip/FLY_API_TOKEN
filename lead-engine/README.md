# Seamwise Lead Engine

An always-on lead finder for Seamwise. It searches all of South Africa, town by town, for
**law firms, private practices (medical, dental, allied health) and finance firms
(accountants, tax, financial advisers)**. It flags the ones that fit your ideal customer
profile (ICP) and adds them to a secure, backed-up lead list you open from your tablet or laptop.

![Dashboard](docs/dashboard.png)

## What it does

| Step | What happens |
|---|---|
| **Find** | Searches 174 towns and suburbs (all nine provinces, with many smaller towns, where online presence is weakest) × 11 practice types: attorneys, conveyancers, GPs, dentists, physios/psychologists/optometrists/OTs, speech therapists/audiologists/dietitians, chiropractors/podiatrists, accountants, tax and payroll, financial advisers, insurance brokers. Sources: Google Places (ratings, websites, phones), OpenStreetMap (free) and the Law Society of South Africa's public membership list (free; adds a named attorney for each firm). The most productive searches run first (see *Daily goal* below). |
| **Check** | Checks 5 websites at a time. Visits each firm's own website (max 3 pages, respects robots.txt) for the contact person, a business email, and signs it's outdated: no HTTPS, not mobile-friendly, old copyright year, no contact form or booking, or site down. |
| **Score** | ICP score 0–100 with reasons: **no website** (biggest weight; only claimed once Google confirms it, since registers and OpenStreetMap often just don't record websites), **rating under 4.0**, **outdated or broken site**, **small to medium firm**. Large national firms and chains (seen in 4+ towns, 400+ reviews, or a known big brand) are set aside automatically. |
| **Store** | One database, duplicates merged (same name, phone or website in the same town), every change logged. |
| **Email you** | Every morning at 07:00: your top 10 new leads (score 40+) since the last email, with contact details and why each was flagged. It also warns you if the search engine has stopped. |
| **Back up** | Every night: encrypted (AES-256) copy to your Google Drive, plus 7 copies on the server. |

**Each lead holds:** company, sector, town, province, address, contact person and role,
email (marked *generic* like info@ or *named*), phone, website, Google rating and review count,
firm size, ICP score, why it was flagged, status (new → contacted → replied → meeting → won/lost)
and your notes. Export any filtered view to CSV.

## Daily goal: 50–100 qualified leads a day

A lead is **qualified** when its ICP score reaches 40 (`QUALIFIED_SCORE`). The dashboard's first tile shows
today's count against the goal (`DAILY_GOAL_MIN`–`DAILY_GOAL_MAX`) with the last 7 days, and the morning
email says how yesterday went.

How the engine gets the most out of the free Google allowance (30 calls a day):

- **Most productive searches first.** Every search is logged. *System → What's working* shows qualified
  leads per Google call by source, practice type and town, and the engine ranks waiting searches by those
  numbers. New towns and types start at the overall average, so each gets a fair try.
- **Strong search keywords, learned per practice type.** Google is searched with 73 specific, high-intent
  keywords clients actually type, such as "divorce attorney", "RAF claims attorney", "conveyancer",
  "orthodontist", "biokineticist", "SARS tax practitioner" and "medical aid broker". Each surfaces firms the
  generic term misses. Each search uses the 3 keywords that have produced the most qualified leads per call
  so far; untested keywords get their turn, and a town keeps getting keywords it hasn't been searched with yet.
  A productive town comes back after 7 days for its untried keywords instead of waiting a month.
  *System → What's working → Best search keywords* shows which ones pay off. Edit the lists in
  `leadengine/targets.py`.
- **No paying twice for the same firms.** Google returns up to 3 pages (60 firms) per search. The engine
  reads the next page only while most results are new, and stops as soon as 70% of a page is firms it already has.
- **Dry searches wait longer.** A search that found fewer than 3 new firms is repeated after 90 days instead of 30.
- **Contact quality counts.** Emails whose domain can't receive mail are dropped (the check only runs when
  the server's DNS is reliable; otherwise emails are kept). Leads with an email, phone and named person rank
  higher; leads with no way to reach them rank lower.
- **Existing leads are watched.** Every website is checked again after 30 days (`RECHECK_DAYS`). A site that
  went down, or a Google rating that dropped (seen when a search repeats), can push a lead back over the bar.
  It then counts again today and is marked *back on the list* in the email.

**What to expect:** at first, most searches find mostly new firms, so the daily count should be highest in
the first weeks. South Africa has a limited number of small practices and firms in these sectors, so after
the first full sweep (a few months), the daily number will settle lower. From then on it mostly comes from
new firms and from existing firms whose rating or website gets worse. The yield tables show you where it comes from.

## Cold emails for each lead

Open any lead and scroll to **Cold email**. The engine writes a draft from what it found about that firm, picking the strongest angle in this order:

| Angle | Used when | What the email names |
|---|---|---|
| Website down | Their site didn't load on the last check | The domain that isn't loading |
| No website | Google has the firm, with no website | Their Google listing and review count |
| Rating dropped / low rating | Rating fell, or is under 4.0 | The actual rating and review count |
| Outdated website | Site has problems | Up to three real faults (not mobile-friendly, old © year, no enquiry form, not secure) |
| General | Nothing above applies | Their town and practice type |

Every draft follows the Seamwise voice: no em dashes, no "hope you're well", one specific problem, the Seamwise fix, one ask (a free systems check and a short call), and a plain opt-out line. Openings rotate so a batch doesn't read identically.

- **Copy**, **Open in email app** (opens your phone or laptop mail app, ready to send) and **Mark as sent** (sets the lead to *contacted* and adds a dated note).
- Edit anything before sending; the engine never sends cold emails itself.
- Firms on the do-not-contact list or excluded get no draft.
- **Download Excel** (Leads page) saves a workbook of the leads in the current filter, to upload to Claude:
  - *Qualified leads*: active leads scoring 40 or more, best first, with contact details, why each was flagged and its cold email draft.
  - *All leads*: everything in the filter.
  - *Read me*: what the columns mean and a ready-made prompt to paste into Claude with the file.
  - Firms on the do-not-contact list are never included. Text that looks like a spreadsheet formula is stored as plain text.
- **CSV** has the same columns (`email_subject`, `email_body`) for a mail merge.
- Set who signs the emails in the settings file: `OUTREACH_SENDER_NAME`, `OUTREACH_SENDER_TITLE`, `OUTREACH_SENDER_PHONE`, `OUTREACH_WEBSITE`. Until a name is set, drafts are signed "The Seamwise team".

**POPIA:** send one approach per firm and follow up only if they reply. Anyone who answers "no thanks" goes on the do-not-contact list (button in the same dialog).

![Cold email draft](docs/cold-email.png)

## Registers: what is and isn't used

| Register | Used? | Why |
|---|---|---|
| **Law Society of South Africa** membership list | Yes | Public page; its robots.txt allows automated access (checked before every read). About 110 firms, each with a named attorney. When Google later finds the same firm, the two records merge: the attorney's name stays and Google adds the rating, phone and website. |
| **Legal Practice Council** firm and practitioner lists | No | The LPC's robots.txt forbids automated access to these lists, and its attorneys' roll refuses automated requests. Respecting that protects Seamwise's reputation. |
| **FSCA** register of financial services providers | Not yet | The FSCA's register search (www2.fsca.co.za) was down when this was built (December 2026; every page returned "Bad Gateway"), and the FSCA says it is replacing it. Financial advisers are still found through Google and OpenStreetMap. The FSCA source can be added once the register is back. |

## Security

- **Login with password + 6-digit 2FA code** (Google/Microsoft Authenticator). Passwords hashed with Argon2.
- **Lockout** after 5 wrong attempts for 15 minutes.
- Sessions in secure, HTTP-only cookies; every change needs a CSRF token; strict browser security headers.
- **HTTPS only** (Caddy, automatic certificate). The app itself listens only inside the server.
- Services run as a locked-down user with no access outside their data folder; automatic security updates.
- The website checker refuses private and internal addresses, so a bad listing can't reach the server's internals.
- Exports are protected against spreadsheet formula injection. Scraped text is never run as code in the dashboard.
- **POPIA:** stores business contact details only and has a *Do-not-contact* list. Add an email, website or phone
  and every matching lead, current or future, is taken off your lists.

## Setup on your Android tablet (about 1 hour, free)

The engine runs on the tablet itself inside **Termux**, a free Linux app. It searches whenever the tablet is on (best plugged in), and the dashboard opens from a home-screen icon at `http://localhost:8000`: no Cloud Shell, no Preview. Only the tablet can open the dashboard.

1. **Install Termux from F-Droid** (f-droid.org → search *Termux*), not from the Play Store, whose version is outdated. Also install **Termux:Boot** from F-Droid and open it once, so the engine starts when the tablet switches on.
2. **Optional, to keep your Cloud Shell leads and login:** in Cloud Shell, stop the engine (Ctrl+C), then ⋮ menu → **Download** → `seamwise-data/leads.db`. It lands in the tablet's Downloads, and the installer offers to bring it over.
3. **Open Termux and paste, one line at a time.** The first line updates Termux itself (press Enter if it asks about a configuration file); skipping it makes git fail with *libcrypto.so not found*:
   ```bash
   pkg upgrade -y
   pkg install -y git
   git clone -b claude/stoic-goldberg-xhoga6 https://github.com/mariastellavanrooyen-blip/FLY_API_TOKEN.git
   bash FLY_API_TOKEN/lead-engine/deploy/android/install.sh
   ```
   The first install downloads and builds a lot (30–60 minutes, mostly quiet). It asks you to allow storage, fill in a short settings file and, unless you brought your leads over, create your login.
4. **Open Chrome at `http://localhost:8000`**, log in, then ⋮ → **Add to home screen** → **Install**.
5. **Stop Android closing it:** Settings → Apps → Termux → Battery → allow background activity. On Honor: Settings → Battery → App launch → Termux → *Manage manually* with all three switches on.

**App won't load ("Failed to fetch") or login refused?** In Termux run `bash ~/FLY_API_TOKEN/lead-engine/deploy/android/fix.sh`: it restarts the engine, waits for the dashboard, clears login lockouts and shows your saved username (capitals and spaces in the username don't matter).

**In Termux:** `bash ~/FLY_API_TOKEN/lead-engine/deploy/android/restart.sh` restarts the engine (after changing `~/seamwise-settings.env` or updating), `.../stop.sh` stops it, and `tail -30 ~/seamwise-data/engine.log` shows what it's doing. To update: `cd ~/FLY_API_TOKEN && git pull`, then restart. Backups are copied to the tablet's *Documents/Seamwise backups* folder; upload one to Google Drive now and then.

## Setup on your Windows laptop (about 30 minutes, free)

The engine runs on the laptop itself: it searches whenever the laptop is on and you're signed in,
and catches up on backups and the daily email the next time you open it. Nothing to pay.

### 1. Google Drive for desktop (for backups)
Install **Google Drive for desktop** from google.com/drive/download and sign in. Open File Explorer:
note the drive letter it shows for Google Drive (usually **G:**), and create a folder
**My Drive → Seamwise backups**.

### 2. Download the engine
1. Open https://github.com/mariastellavanrooyen-blip/FLY_API_TOKEN/archive/refs/heads/claude/stoic-goldberg-xhoga6.zip
   (once the pull request is merged, use the main branch's **Code → Download ZIP** instead).
2. In Downloads, right-click the ZIP → **Extract All**.

### 3. Install
Open the extracted folder → **lead-engine → deploy → windows** and double-click **install.cmd**.
If Windows shows "Windows protected your PC", click **More info → Run anyway** (the files aren't signed).
The installer:
- installs Python if it's missing (a few minutes),
- opens **settings.env** in Notepad: fill in `BACKUP_PASSPHRASE` (a long sentence; **save it in your
  password manager**), check the `BACKUP_COPY_DIR` drive letter, add your name under `OUTREACH_SENDER_NAME`,
  then save and close Notepad,
- asks you to choose a username and password, and opens a QR code to scan with Google Authenticator
  or Microsoft Authenticator,
- sets the engine to start by itself whenever you sign in to Windows, and puts a **Seamwise Leads**
  icon on your desktop.

The dashboard opens at **http://localhost:8000**. It only answers on this laptop.

### 4. Keep it searching
- Leave the laptop plugged in and signed in. With `KEEP_AWAKE=1` (the default) the engine stops Windows
  going to sleep by itself while it's on mains power; closing the lid still puts it to sleep.
- Searching pauses while the laptop sleeps or is off and carries on where it left off.

### 5. Daily email (optional, 10 minutes)
Same as the server's step 7 below: create a Gmail app password, put `SMTP_USER`, `SMTP_PASSWORD`
and `DIGEST_TO` in settings.env, then double-click **restart.cmd**. The email goes out at 07:00, or the
first time the laptop is on after that.

### What changes without a Google Places key
Until you add a key, the engine uses the free sources: the Law Society member list, OpenStreetMap and
firms' own websites. That means **no Google ratings and no confirmed "no website" leads**, and fewer
qualified leads a day than the 50–100 goal: Law Society entries have names and towns but no phone or
email, so they only qualify once a website or contact is found. When you're ready to pay Google's
prepayment, create a key (server step 3 below; under *Application restrictions* choose **None**, because
a home internet address changes, and keep the *API restrictions* and the 30-a-day cap), add it as
`GOOGLE_PLACES_API_KEY` in settings.env and run **restart.cmd**.

### Laptop files
| What | Where |
|---|---|
| Settings | `%LOCALAPPDATA%\SeamwiseLeads\settings.env` |
| Leads database and 7 local backups | `%LOCALAPPDATA%\SeamwiseLeads\data` |
| Log (if something seems stuck) | `%LOCALAPPDATA%\SeamwiseLeads\data\engine.log` |
| Update to a newer version | download and extract the new ZIP, run its **install.cmd** (your data and settings are kept) |
| Stop and remove auto-start | **uninstall.cmd** (keeps your data) |

## Later: always-on server on Google Cloud (about 45 minutes)
Searches 24/7 and lets you open the dashboard from the Honor tab anywhere. Google may ask new
South African accounts for a prepayment (about US$30) before the free tier starts.

### 1. Google Cloud account and free server
1. Go to console.cloud.google.com, sign in, create a project called `seamwise-leads`, and add a billing card
   (needed for the free tier; you will not be charged inside the free limits).
2. **Compute Engine → VM instances → Create instance**:
   - Region **us-central1**, **us-east1** or **us-west1** (only these are free)
   - Machine type **e2-micro**
   - Boot disk **Debian 12**, *Standard persistent disk*, **30 GB**
   - Firewall: tick **Allow HTTP** and **Allow HTTPS**
3. **VPC network → IP addresses**: reserve the VM's external IP as *static* (free while the VM runs).
4. **Billing → Budgets & alerts**: create a budget of R20 with alerts at 50% and 100%.

### 2. Point a subdomain at it
At your domain host for seamwise.co.za, add an **A record**: `leads` → the static IP.

### 3. Google Places key (for ratings)
1. **APIs & Services → Library**: enable **Places API (New)**.
2. **Credentials → Create credentials → API key**. Restrict it to *Places API (New)* only,
   and under *Application restrictions* choose *IP addresses* and enter the VM's static IP.
3. **APIs & Services → Places API (New) → Quotas**: set *requests per day* to **30**.
   Google gives a free monthly allowance per type of call; check the current numbers on its
   Places pricing page. Thirty calls a day is about 900 a month, and each call returns up to 20 firms.
   The engine also counts its own calls and stops at `GOOGLE_DAILY_CALL_LIMIT`.

### 4. Install
On the VM page click **SSH**, then:
```bash
sudo apt-get install -y git
git clone -b claude/stoic-goldberg-xhoga6 https://github.com/mariastellavanrooyen-blip/FLY_API_TOKEN.git   # or the main branch once merged
cd FLY_API_TOKEN/lead-engine
sudo bash deploy/setup.sh leads.seamwise.co.za
```
(If the repo is private, GitHub will ask you to sign in; use a personal access token as the password.)

### 5. Settings and login
```bash
sudo nano /etc/seamwise-leads.env
```
Fill in `GOOGLE_PLACES_API_KEY` and a long `BACKUP_PASSPHRASE`. **Save the passphrase in your
password manager: without it, backups can't be opened.** Then:
```bash
sudo systemctl restart seamwise-api seamwise-worker
sudo -u seamwise bash -c 'set -a; . /etc/seamwise-leads.env; cd /opt/seamwise-leads && venv/bin/python -m leadengine.cli create-user'
```
Scan the QR code with your authenticator app.

### 6. Google Drive backups
On the server:
```bash
sudo -u seamwise rclone config --config /var/lib/seamwise-leads/rclone.conf
```
Choose `n` (new remote), name it **gdrive**, storage **drive**, leave client id/secret empty,
scope **1** (full access), and answer **n** to "Use auto config?". It prints a command
(`rclone authorize "drive" ...`). Run it on any computer with a browser and rclone installed
(the Windows laptop later, or a friend's), sign in to Google, and paste the result back.
Until then, backups are still made nightly on the server. The System tab shows "local only".

### 7. Daily email
1. In your Google Account, turn on **2-Step Verification** (Security tab), then search for
   **App passwords**, create one called "Seamwise leads" and copy the 16-letter code.
   It only works for sending mail and you can cancel it at any time. Never use your real Gmail password here.
2. `sudo nano /etc/seamwise-leads.env` and fill in:
   `SMTP_USER` (your Gmail address), `SMTP_PASSWORD` (the app password),
   `DIGEST_TO` (where the email should go) and `DASHBOARD_URL`.
3. `sudo systemctl restart seamwise-api`, then in the dashboard open **System → Send me a test email**.

The email arrives every day at 07:00 South African time. Change how many leads it lists, or the
lowest score it includes, with `DIGEST_TOP_N` and `DIGEST_MIN_SCORE`.

![Daily email](docs/daily-email.png)

### 8. Install the dashboard on your Honor tab
Open **https://leads.seamwise.co.za** in Chrome → ⋮ menu → **Add to Home screen / Install app**.
Do the same on Windows later (Chrome or Edge → install icon in the address bar).

## Everyday use
- **Overview (the lead monitor):** opens first and refreshes every 30 seconds. Four cards for this week against last week (qualified leads, new firms found, new firms with an email, emails sent), a chart of qualified leads coming in per day for 30 days (law, health, finance), your pipeline by status, recent activity, the daily goal ring and follow-ups (leads that replied or booked a meeting). When new qualified leads arrive while it's open, a note pops up and the browser tab shows today's count.
- **Automatic website finder (free):** for firms listed without a website or email (mostly Law Society entries), the engine tries likely addresses such as *firmname.co.za*, *firmnameattorneys.co.za* or *firmnameinc.co.za*. It keeps a site only if the page names the firm and mentions its kind of work or town (one-word names need both), so parked and "for sale" pages are skipped. A found site is then read for emails, phone and contact names, and shows in Recent activity as *Website found*. About 20 firms per round; each firm is tried once. Turn off with `USE_WEBSITE_FINDER=0`.
- **Web search (free):** when no guessed address works, the engine searches the web for the firm's name and town (DuckDuckGo, no key needed). It skips directories and social media, opens up to 3 firm-looking sites and keeps one only if the page passes the same check. If a search result names the firm and shows a phone number, that number is saved too (*Phone found* in Recent activity). Searches are spaced 30 to 45 seconds apart and capped at 300 a day. If the search site asks the engine to slow down, it pauses for an hour, then 2, 4 and at most 6 hours while refusals continue; a search that works resets this. Settings: `USE_WEB_SEARCH=0` turns it off; `WEB_SEARCH_PER_DAY`, `WEB_SEARCH_GAP`; `BRAVE_SEARCH_KEY` uses the Brave Search API instead (it has a small free allowance).
- **Circling back for missing emails (free):** firms that still have no email are searched again up to 3 times, a week apart, with different wording each time (*firm + town + email*, *website + email*, *firm + contact details*). An address shown in a search result is kept only if the result names the firm and the address isn't a directory's own; addresses on the firm's own website domain win. Best-scoring firms go first, 10 per round, sharing the 300-searches-a-day allowance. Found emails show as *Email found* in Recent activity. Settings: `EMAIL_MAX_ATTEMPTS`, `EMAIL_RETRY_DAYS`, `EMAIL_FINDER_PER_CYCLE`.
- **Find contact details:** for firms with no phone, email or website (filter chip **Needs contact details**), open the lead and tap **Find contact details** (a Google search) or **Google Maps** (also shows their star rating). Paste the website, phone or email into the lead and press **Save**: the score updates at once, and a new website is checked by the engine within a few minutes. If you searched and the firm really has no website, tick **I checked: this firm has no website**; that counts like Google confirming it (+40), so with a phone or email the lead qualifies.
- **Leads tab:** best matches first. Tap a lead to see why it was flagged, update its status, add notes or the contact person.
- **System tab:** what the engine is doing right now, Google usage today, *Back up now*, *Send me a test email*, do-not-contact list, activity log.
- The dot at the bottom of the side bar is **green** when the engine is working and **red** if it has stopped for more than 15 minutes.
- Colours and type follow the pinned *Seamwise Lead Engine* design system (navy, slate, steel, mist, sand on cream).

![On the tablet](docs/tablet.png)

## Updating
```bash
cd ~/FLY_API_TOKEN && git pull && cd lead-engine && sudo bash deploy/setup.sh leads.seamwise.co.za
```

## Restoring a backup
```bash
sudo -u seamwise bash -c 'cd /opt/seamwise-leads && venv/bin/python -m leadengine.cli restore /var/lib/seamwise-leads/backups/leads-YYYYMMDD-HHMM.db.gz.enc'
```

## Tuning
Settings live in `/etc/seamwise-leads.env` (see `.env.example`). Towns, sectors, search phrases and the
large-firm list are in `leadengine/targets.py`. Score weights are in `leadengine/scoring.py`.

## Developing locally
```bash
pip install -r requirements.txt pytest
python -m pytest tests
COOKIE_SECURE=0 uvicorn leadengine.app:app --reload   # http://localhost:8000
```
