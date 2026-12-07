# Seamwise portal: admin + client logins for seamwise.co.za

A back end for **seamwise.co.za** with two sides:

| Who | What they can do |
|---|---|
| **Admin (you, Maria)** | See every client request, reply by email (with quick replies), add private notes, change status/priority. Add clients and send them a login invite. Track each client's projects (Systems check → Audit → Build → Care) with progress and updates the client can see. See every enquiry from your contact form and Health Check as a **lead**, track deals in a **CRM pipeline** with follow-ups and contact history, and turn a lead into a client with one click. See a log of every email the portal sends. |
| **Clients** | Sign in with their own email and password. See their projects and progress, send support requests, reply, close requests, and see how quickly you'll reply on their care plan (Care: 2 working days, Care Plus: next working day, Care Partner: same day; urgent: 8 working hours). |

It lives at **seamwise.co.za/portal/**, uses a **MySQL database** on your cPanel hosting, matches the look of your site and works on phones.

## 1. Test it offline on your computer

You need PHP 8.1 or newer (on Windows, install it from windows.php.net or use XAMPP). Then, from the repository folder:

```bash
bash seamwise-portal/dev/start.sh
```

Open http://localhost:8000. Offline it uses a small test database file (SQLite) instead of MySQL, and **emails are not sent**. Instead they appear on the admin **Emails** page, including invite links you can click.

| Test login | Email | Password |
|---|---|---|
| Admin | `admin@seamwise.test` | `admin-test-1` |
| Client | `client@seamwise.test` | `client-test-1` |

Run the command again to start over with fresh test data.

To try the **chat assistant** as a visitor would, open http://localhost:8000/dev/website-demo.html (a stand-in for your homepage) and click **Ask Seamwise** in the bottom corner.

## 2. Put it on seamwise.co.za (cPanel)

1. **Create the database.** In cPanel, open **MySQL® Database Wizard**. Create a database (e.g. `seamwise`), a user with a strong password, and tick **ALL PRIVILEGES**. Note the full names cPanel shows; they start with your cPanel username, e.g. `abcd_seamwise`.
2. **Upload the files** into `public_html/portal/`, either:
   - **with GitHub** (recommended): add the three FTP secrets listed at the top of `.github/workflows/deploy-seamwise-portal.yml`, then **Actions → Deploy Seamwise portal → Run workflow**; or
   - by hand: run `composer install --no-dev` in this folder first, then upload everything except `dev/` (including the `vendor/` folder it creates, which the AI assistant needs) using cPanel **File Manager**.
3. **Create `config.php`.** In File Manager, copy `portal/config.sample.php` to `portal/config.php` and edit it:
   - `'db_driver' => 'mysql'` plus the database name, user and password from step 1
   - `'base_url' => 'https://seamwise.co.za/portal'`
   - `'mail_mode' => 'mail'` so emails are really sent
4. **Open https://seamwise.co.za/portal/**. The first visit creates the tables and asks you to set up your admin login (use at least 10 characters). That setup page never appears again.
5. **Connect your website forms** so enquiries become leads. In `public_html/contact.php`, after the spam check and before it sends its email, add:
   ```php
   require_once __DIR__ . '/portal/lead-capture.php';
   seamwise_capture_lead($_POST);
   ```
   Both the homepage form and the Health Check form post to `contact.php`, so both are captured. Health Check enquiries are labelled "Health Check".
6. **Add a "Client login" link** to your site's menu pointing to `https://seamwise.co.za/portal/`.

**Updating later:** upload the new files over the old ones in `public_html/portal/` (your `config.php` and data are kept). Any new database tables are added automatically on the next visit.

To make sure emails reach inboxes, check that **cPanel → Email Deliverability** shows SPF and DKIM as valid for seamwise.co.za.

## 3. Extras: CRM, API, phone app and AI chat assistant

### CRM (sales pipeline)
Admin → **CRM** has three tabs:

- **Pipeline**: every deal as a card in New → Discovery call → Proposal sent → Negotiation. Drag a card to move it (on a phone, open the deal and tap its stage). The top shows open pipeline value, what's likely to close (value × chance at each stage: 10/25/50/75%), what you won this month, and your win rate over 90 days. **Export** downloads all deals as a spreadsheet (CSV).
- **Leads**: website, Health Check and AI-assistant enquiries, as before. Press **Add to pipeline** on one to start a deal with their details filled in.
- **Follow-ups**: everything you need to chase, grouped Overdue / Today / Coming up. Tick one off with one tap. Due follow-ups also show on your Dashboard and as a number on the CRM menu.

Each deal has a page with its value, close date, next step and contact (call, email, WhatsApp). There you can **log** a call, meeting, WhatsApp or note, with an optional follow-up date, and **send an email** from the portal (with your signature, and a copy kept in the history). When you mark a deal **Won**, one button turns them into a client with a portal login, and the whole history moves with them. **Lost** asks for a reason, so you can spot patterns later.

Each client's page also shows their deals, follow-ups and full contact history, for upselling Care plans or new projects.

### Phone app
The portal installs like an app (it is a PWA). On Android/Chrome or a computer, press **Install app** in the menu. On iPhone, open the portal in Safari, tap **Share → Add to Home Screen**. It opens full-screen with the Seamwise icon. Signed-in pages are never stored on the phone; with no signal it shows a short "you're offline" page.

### API (for n8n, Make, Zapier, your CRM)
Admin → **API** → give the key a name → **Create key**. The key is shown once; only a hash is stored. Revoke a key there at any time. Send it as a header:

```bash
curl -H "Authorization: Bearer sw_..." "https://seamwise.co.za/portal/api.php?r=leads&status=new"
```

The API page lists every call: leads, CRM deals, follow-ups and contact history, clients (with optional invite), projects, support requests and private notes. Everything is JSON. If a tool can't send PATCH, send POST with `X-HTTP-Method-Override: PATCH`.

### AI chat assistant on your website
1. Add this line before `</body>` on each page of seamwise.co.za where the chat should appear:
   ```html
   <script src="https://seamwise.co.za/portal/assets/assistant.js" defer></script>
   ```
2. In `config.php`, choose `assistant_mode`:
   - `'demo'`: set answers, no AI, no cost (the default; good for checking the look).
   - `'claude'`: real answers from Claude. Create an API key at **console.anthropic.com → Settings → API keys** and paste it into `anthropic_api_key`. Usage is billed by Anthropic.
   - `'off'`: chat switched off.
3. The assistant only knows what is in `lib/assistant.php` (services, prices, process). Update that text when your prices change.
4. When a visitor leaves their name and email, the assistant saves it as a **lead** (source "AI assistant") with the chat transcript.

The chat works on your own domain (with and without www) without any extra setting; `assistant_allowed_origins` is only needed for other sites.

Cost control: `assistant_hourly_limit` caps messages per visitor per hour, and only the sites in `assistant_allowed_origins` can use the chat. `assistant_model` sets the Claude model.

## Security built in

- Passwords are stored hashed (`password_hash`). Invite and reset links are single-use, expire, and only a hash of them is stored.
- Every form has CSRF protection. Logins are locked for 15 minutes after 8 failed attempts.
- Clients can only ever see their own company's projects and requests. Private notes never reach clients.
- `.htaccess` blocks web access to `config.php`, `lib/`, `pages/`, `storage/` and `dev/`, and forces https.
- API keys are stored hashed and can be revoked. The `vendor/` folder and `composer.*` files are blocked from the web.
- Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` on https.

## Files

```
index.php            every page goes through here
lib/app.php          database, logins, security, email, business rules
lib/layout.php       page frame and shared pieces
pages/auth.php       setup, sign in, forgotten password, invite links, account
pages/admin.php      admin portal
pages/client.php     client portal
pages/crm.php        CRM: pipeline, deals, follow-ups, contact history
lib/crm.php          CRM rules shared by the portal and the API
lead-capture.php     connects contact.php to the Leads page
api.php              API for automation tools
assistant.php        chat assistant endpoint (lib/assistant.php holds its knowledge)
manifest.webmanifest, sw.js, offline.html   installable phone app
assets/              styling, icons, app.js, assistant.js (the website chat)
composer.json        Anthropic PHP SDK (installed into vendor/)
config.sample.php    settings template (copy to config.php; never committed)
dev/                 offline test tools (not uploaded)
```
