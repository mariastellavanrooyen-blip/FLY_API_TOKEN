# Seamwise: engineering support website

One website with three parts:

| Part | Address | Who uses it |
|---|---|---|
| **Public website** | `#/` | Anyone. Services, how it works, and a "Report an issue" form. |
| **Client portal** | `#/client` | Clients log issues, follow progress, read and reply to emails, edit their profile. |
| **Admin portal** | `#/admin` | Admins and engineers triage issues, assign engineers, change status and priority, email clients (with templates), add internal notes, and manage people, emails and settings. |

**The connector** between the two portals is the issue and its email thread:

- Client logs an issue → the team gets a "new issue" email and the client gets a confirmation with the reference (`SW-1005`, …).
- Admin replies → the client sees it in their Inbox and on the issue. Internal notes stay hidden from clients.
- Admin changes the status → the client is emailed automatically (you can untick this).
- Client replies to an issue that's "Waiting on client" → it goes back to the team's queue.
- Website form from someone without an account → shows up as a "Website enquiry". The admin can turn it into a client account and send a welcome email.
- Every issue has a response target (urgent 4h, high 24h, normal 3 days, low 7 days). Overdue issues are flagged on the dashboard.

It works on phones: on small screens the portals get a bottom tab bar and everything stacks into one column.
It can also be installed as an app ("Add to Home Screen" / the install icon in Chrome or Edge).

## Test it offline

No installs and no internet needed, only Node.js:

```bash
node seamwise/serve.mjs
```

Then open http://localhost:8090. The terminal also prints an address you can open on your phone
when it's on the same Wi-Fi, so you can test the mobile layout.

Test accounts (these are offline demo data; change or disable them before real use):

| Portal | Email | Password |
|---|---|---|
| Admin | `admin@seamwise.test` | `admin123` |
| Admin (engineer) | `sam@seamwise.test` | `engineer123` |
| Client | `client@acme.test` | `client123` |

On the login screens you can tap a test account to fill it in. **Settings → Reset to demo data** puts everything back to the start.

In offline mode the database lives in the browser (localStorage), so each browser/device has its own copy.
Emails are kept in the **Emails** outbox and shown in both portals. **Open in mail app** sends any of them from your own email.
Once the page has loaded one time, it opens even with no internet, because the service worker keeps a copy.

## Connect a real database (Supabase)

The portals are a static website (GitHub Pages), so they need a database that a browser can reach directly. Supabase does this.

1. Create a free project at supabase.com.
2. Open **SQL Editor**, paste in [`supabase-schema.sql`](supabase-schema.sql) and click **Run**.
3. In Supabase, go to **Project Settings → API** and copy the **Project URL** and the **anon public** key.
4. In Seamwise, go to **Admin → Settings → Database connector**, choose **Supabase cloud database**,
   paste both values and click **Save & connect**. If the cloud database is empty, your local data is uploaded.

Each device keeps a working copy, so the portals still work offline. Changes made offline are queued and uploaded when you're back online.

> **Security note:** the starter policies in the schema let anyone holding the anon key read and write the tables, and the portal logins are simple test logins.
> That's fine for testing. Before you put real client data in, move the logins to Supabase Auth and tighten the row-level security policies.

## Send real emails

Go to **Admin → Settings → Email connector** and paste a webhook URL. Each outgoing email is POSTed there as JSON:

```json
{ "to": "client@example.com", "from": "team@yourdomain", "replyTo": "engineer@yourdomain", "subject": "…", "text": "…", "issueId": "SW-1005" }
```

Point it at anything that can send mail: a Supabase Edge Function using Resend or SendGrid, a Zapier or Make "catch hook" with an email step, or your own server.
The Emails page shows the delivery state of each email (sent, queued while offline, or failed) and has a **Retry** button.

## Deploy on GitHub Pages

The repo's Pages workflow copies this folder to `/seamwise/`. Once the branch is merged into the default branch, open
**Actions → Deploy … to GitHub Pages → Run workflow**. The site will be at
`https://mariastellavanrooyen-blip.github.io/FLY_API_TOKEN/seamwise/`.

## Files

```
index.html             the whole site: website, client portal, admin portal (no build step)
sw.js                  offline support (service worker)
manifest.webmanifest   makes it installable as an app
serve.mjs              offline test server: node seamwise/serve.mjs
supabase-schema.sql    tables for the optional cloud database
icon-*.png             app icons
```
