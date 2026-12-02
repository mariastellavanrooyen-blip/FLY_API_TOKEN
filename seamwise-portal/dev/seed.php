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

insert('leads', ['name' => 'Lerato Dlamini', 'company' => 'Dlamini Logistics', 'email' => 'lerato@dlamini.test', 'phone' => '082 000 0000', 'service' => 'Workflow automation', 'message' => 'We retype every delivery note into Sage. Can this be automated?', 'source' => 'Contact form', 'status' => 'new', 'created_at' => $ago(0.2)]);
insert('leads', ['name' => 'Ian Smith', 'company' => 'Smith & Co', 'email' => 'ian@smithco.test', 'phone' => '', 'service' => 'Free Data Health Check', 'message' => 'Data health score: 48/100', 'source' => 'Health Check', 'status' => 'call_booked', 'created_at' => $ago(3)]);

echo "Offline test data ready.\n  Admin:  admin@seamwise.test  /  admin-test-1\n  Client: client@seamwise.test /  client-test-1\n";
