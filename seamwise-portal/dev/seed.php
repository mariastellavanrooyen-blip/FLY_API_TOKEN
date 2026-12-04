<?php
// Fills the OFFLINE test database with example clients, projects, requests and leads.
//   php seamwise-portal/dev/seed.php
// Refuses to run against MySQL so it can never touch the live database.
declare(strict_types=1);
require __DIR__ . '/../lib/app.php';
if (cfg('db_driver') === 'mysql') exit("Seed only runs on the offline SQLite database.\n");
$path = cfg('sqlite_path', APP_DIR . '/storage/seamwise.sqlite');
if (is_file($path)) unlink($path);
migrate();
$ago = fn(float $days) => date('Y-m-d H:i:s', (int) (time() - $days * 86400));
$pw = fn(string $p) => password_hash($p, PASSWORD_DEFAULT);

insert('users', ['role' => 'admin', 'name' => 'Maria Stella van Rooyen', 'email' => 'admin@seamwise.test', 'password_hash' => $pw('admin-test-1'), 'active' => 1, 'created_at' => $ago(60)]);
$c1 = insert('companies', ['name' => 'Karoo Coffee Roasters', 'plan' => 'care_plus', 'phone' => '021 000 0000', 'notes' => 'Uses HubSpot, Xero and WhatsApp Business.', 'created_at' => $ago(40)]);
$c2 = insert('companies', ['name' => 'Bright Path Accounting', 'plan' => 'none', 'phone' => '', 'notes' => '', 'created_at' => $ago(10)]);
$u1 = insert('users', ['role' => 'client', 'company_id' => $c1, 'name' => 'Thandi Mokoena', 'email' => 'client@seamwise.test', 'password_hash' => $pw('client-test-1'), 'active' => 1, 'created_at' => $ago(40)]);
insert('users', ['role' => 'client', 'company_id' => $c2, 'name' => 'Pieter Botha', 'email' => 'pieter@brightpath.test', 'active' => 1, 'created_at' => $ago(10)]);

$p1 = insert('projects', ['company_id' => $c1, 'name' => 'Website → HubSpot → Xero integration', 'stage' => 'build', 'status' => 'active', 'progress' => 65, 'start_date' => date('Y-m-d', strtotime('-21 days')), 'due_date' => date('Y-m-d', strtotime('+14 days')),
    'summary' => "Website enquiries now flow into HubSpot automatically.\nNext: invoices from HubSpot deals into Xero, then payment reminders.", 'created_at' => $ago(21), 'updated_at' => $ago(1)]);
insert('projects', ['company_id' => $c1, 'name' => 'Systems & data audit', 'stage' => 'audit', 'status' => 'done', 'progress' => 100, 'start_date' => date('Y-m-d', strtotime('-35 days')), 'due_date' => date('Y-m-d', strtotime('-28 days')), 'summary' => 'Audit delivered with the top five automations ranked by hours saved.', 'created_at' => $ago(35), 'updated_at' => $ago(28)]);
insert('projects', ['company_id' => $c2, 'name' => 'Systems & data audit', 'stage' => 'audit', 'status' => 'planned', 'progress' => 0, 'start_date' => date('Y-m-d', strtotime('+3 days')), 'summary' => 'Kick-off call booked.', 'created_at' => $ago(5), 'updated_at' => $ago(5)]);

$r1 = insert('requests', ['company_id' => $c1, 'user_id' => $u1, 'project_id' => $p1, 'subject' => 'Web leads stopped arriving in HubSpot', 'category' => 'Something is broken', 'priority' => 'urgent', 'status' => 'new', 'due_at' => $ago(0.1), 'created_at' => $ago(0.5), 'updated_at' => $ago(0.5)]);
insert('messages', ['request_id' => $r1, 'user_id' => $u1, 'body' => "Since yesterday afternoon none of the website enquiries are showing in HubSpot. The website still says 'thank you'.", 'internal' => 0, 'created_at' => $ago(0.5)]);
$r2 = insert('requests', ['company_id' => $c1, 'user_id' => $u1, 'subject' => 'Add a monthly sales dashboard', 'category' => 'Data or dashboard', 'priority' => 'normal', 'status' => 'waiting', 'due_at' => $ago(-1), 'created_at' => $ago(4), 'updated_at' => $ago(2)]);
insert('messages', ['request_id' => $r2, 'user_id' => $u1, 'body' => 'Could we get a dashboard with sales per product per month?', 'internal' => 0, 'created_at' => $ago(4)]);
insert('messages', ['request_id' => $r2, 'user_id' => 1, 'body' => "Happy to. Which months should it cover, and do you want it split by shop and online?", 'internal' => 0, 'created_at' => $ago(2)]);
insert('messages', ['request_id' => $r2, 'user_id' => 1, 'body' => 'Fits in their Care Plus improvement hours.', 'internal' => 1, 'created_at' => $ago(2)]);

$l1 = insert('leads', ['name' => 'Lerato Dlamini', 'company' => 'Dlamini Logistics', 'email' => 'lerato@dlamini.test', 'phone' => '082 000 0000', 'service' => 'Workflow automation', 'message' => 'We retype every delivery note into Sage. Can this be automated?', 'source' => 'Contact form', 'status' => 'new', 'created_at' => $ago(0.2)]);
$l2 = insert('leads', ['name' => 'Ian Smith', 'company' => 'Smith & Co', 'email' => 'ian@smithco.test', 'phone' => '', 'service' => 'Free Data Health Check', 'message' => 'Data health score: 48/100', 'source' => 'Health Check', 'status' => 'call_booked', 'created_at' => $ago(3)]);

// CRM: deals across the pipeline, contact history and follow-ups
$day = fn(int $n) => date('Y-m-d', strtotime("$n days"));
$deal = function (array $row) use ($ago) { return insert('deals', $row + ['company_id' => null, 'lead_id' => null, 'org_name' => '', 'contact_phone' => '', 'service' => '', 'notes' => '', 'next_step' => '', 'expected_close' => null, 'lost_reason' => null, 'closed_at' => null, 'created_at' => $ago(12), 'updated_at' => $ago(1)]); };
$hist = fn(int $dealId, string $kind, string $body, float $days, ?int $cid = null, ?int $lid = null) => insert('interactions', ['deal_id' => $dealId, 'company_id' => $cid, 'lead_id' => $lid, 'user_id' => 1, 'kind' => $kind, 'body' => $body, 'created_at' => $ago($days)]);
$d1 = $deal(['title' => 'Sage delivery-note automation', 'lead_id' => $l1, 'org_name' => 'Dlamini Logistics', 'contact_name' => 'Lerato Dlamini', 'contact_email' => 'lerato@dlamini.test', 'contact_phone' => '082 000 0000', 'service' => 'Workflow automation', 'value' => 45000, 'stage' => 'discovery', 'expected_close' => $day(20), 'next_step' => 'Discovery call Tuesday 10:00']);
$hist($d1, 'stage', 'Added to the pipeline from a Contact form enquiry.', 0.15, null, $l1);
$hist($d1, 'call', "Quick intro call. ±60 delivery notes a day retyped into Sage by two people. Wants it live before March.", 0.1, null, $l1);
$d2 = $deal(['title' => 'Monthly sales dashboard', 'company_id' => $c1, 'org_name' => 'Karoo Coffee Roasters', 'contact_name' => 'Thandi Mokoena', 'contact_email' => 'client@seamwise.test', 'service' => 'Data management & dashboards', 'value' => 18000, 'stage' => 'proposal', 'expected_close' => $day(-2), 'next_step' => 'Chase proposal sent last week']);
$hist($d2, 'email', "To: client@seamwise.test\nSubject: Proposal: monthly sales dashboard\n\nHi Thandi, attached is the proposal we discussed.", 6, $c1);
$d3 = $deal(['title' => 'Systems & data audit', 'company_id' => $c2, 'org_name' => 'Bright Path Accounting', 'contact_name' => 'Pieter Botha', 'contact_email' => 'pieter@brightpath.test', 'service' => 'Not sure yet, start with a systems check', 'value' => 15000, 'stage' => 'won', 'closed_at' => $ago(5), 'created_at' => $ago(20)]);
$hist($d3, 'stage', 'Moved to Won', 5, $c2);
$d4 = $deal(['title' => 'Data health clean-up', 'lead_id' => $l2, 'org_name' => 'Smith & Co', 'contact_name' => 'Ian Smith', 'contact_email' => 'ian@smithco.test', 'service' => 'Data management & dashboards', 'value' => 28000, 'stage' => 'negotiation', 'expected_close' => $day(7), 'next_step' => 'Agree start date']);
$deal(['title' => 'AI quoting assistant', 'org_name' => 'Cape Joinery', 'contact_name' => 'Sipho Ndlovu', 'contact_email' => 'sipho@capejoinery.test', 'service' => 'AI assistants & agents', 'value' => 60000, 'stage' => 'lead', 'next_step' => 'Reply to LinkedIn message']);
$deal(['title' => 'Website rebuild', 'org_name' => 'Fynbos Guest House', 'contact_name' => 'Anna Muller', 'contact_email' => 'anna@fynbos.test', 'service' => 'Website development', 'value' => 25000, 'stage' => 'lost', 'lost_reason' => 'Budget next year', 'closed_at' => $ago(9)]);
insert('tasks', ['title' => 'Chase dashboard proposal', 'due_date' => $day(-1), 'deal_id' => $d2, 'company_id' => $c1, 'created_at' => $ago(6)]);
insert('tasks', ['title' => 'Prepare discovery call questions', 'due_date' => $day(0), 'deal_id' => $d1, 'lead_id' => $l1, 'created_at' => $ago(0.1)]);
insert('tasks', ['title' => 'Send start-date options', 'due_date' => $day(2), 'deal_id' => $d4, 'lead_id' => $l2, 'created_at' => $ago(1)]);

echo "Offline test data ready.\n  Admin:  admin@seamwise.test  /  admin-test-1\n  Client: client@seamwise.test /  client-test-1\n";
