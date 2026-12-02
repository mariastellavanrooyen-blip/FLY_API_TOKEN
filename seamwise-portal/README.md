# Seamwise portal: admin + client logins for seamwise.co.za

A back end for **seamwise.co.za** with two sides:

| Who | What they can do |
|---|---|
| **Admin (you, Maria)** | See every client request, reply by email (with quick replies), add private notes, change status/priority. Add clients and send them a login invite. Track each client's projects (Systems check → Audit → Build → Care) with progress and updates the client can see. See every enquiry from your contact form and Health Check as a **lead**, and turn a lead into a client with one click. See a log of every email the portal sends. |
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

## 2. Put it on seamwise.co.za (cPanel)

1. **Create the database.** In cPanel, open **MySQL® Database Wizard**. Create a database (e.g. `seamwise`), a user with a strong password, and tick **ALL PRIVILEGES**. Note the full names cPanel shows; they start with your cPanel username, e.g. `abcd_seamwise`.
2. **Upload the files** into `public_html/portal/`, either:
   - **with GitHub** (recommended): add the three FTP secrets listed at the top of `.github/workflows/deploy-seamwise-portal.yml`, then **Actions → Deploy Seamwise portal → Run workflow**; or
   - by hand: upload everything in this folder except `dev/` using cPanel **File Manager**.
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

To make sure emails reach inboxes, check that **cPanel → Email Deliverability** shows SPF and DKIM as valid for seamwise.co.za.

## Security built in

- Passwords are stored hashed (`password_hash`). Invite and reset links are single-use, expire, and only a hash of them is stored.
- Every form has CSRF protection. Logins are locked for 15 minutes after 8 failed attempts.
- Clients can only ever see their own company's projects and requests. Private notes never reach clients.
- `.htaccess` blocks web access to `config.php`, `lib/`, `pages/`, `storage/` and `dev/`, and forces https.
- Session cookies are `HttpOnly`, `SameSite=Lax`, and `Secure` on https.

## Files

```
index.php            every page goes through here
lib/app.php          database, logins, security, email, business rules
lib/layout.php       page frame and shared pieces
pages/auth.php       setup, sign in, forgotten password, invite links, account
pages/admin.php      admin portal
pages/client.php     client portal
lead-capture.php     connects contact.php to the Leads page
assets/              styling and icon
config.sample.php    settings template (copy to config.php; never committed)
dev/                 offline test tools (not uploaded)
```
