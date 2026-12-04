<?php
// Seamwise portal API, for n8n, Make, Zapier, your CRM or your own scripts.
// Every call needs an API key (create one in the portal: Admin > API):
//   Authorization: Bearer sw_...
// Calls look like:  GET https://seamwise.co.za/portal/api.php?r=leads
// Full list: Admin > API page, or README.md.
declare(strict_types=1);

require __DIR__ . '/lib/app.php';

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store');

function out(int $code, array $data): never { http_response_code($code); echo json_encode($data, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT); exit; }
function fail(int $code, string $msg): never { out($code, ['error' => $msg]); }

if (cfg('db_driver') !== 'mysql') migrate();

/* ---- authentication ---- */
$auth = (string) ($_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '');
$key = preg_match('/^Bearer\s+(\S+)$/i', $auth, $m) ? $m[1] : (string) ($_SERVER['HTTP_X_API_KEY'] ?? '');
if ($key === '') fail(401, 'Missing API key. Send it as "Authorization: Bearer sw_..." or "X-API-Key: sw_...".');
$apiKey = one('SELECT * FROM api_keys WHERE key_hash = ? AND revoked_at IS NULL', [hash('sha256', $key)]);
if (!$apiKey) fail(401, 'That API key is not valid or has been revoked.');
update('api_keys', (int) $apiKey['id'], ['last_used' => now()]);

/* ---- request ---- */
$method = strtoupper((string) ($_SERVER['HTTP_X_HTTP_METHOD_OVERRIDE'] ?? $_SERVER['REQUEST_METHOD']));
$r = (string) ($_GET['r'] ?? '');
$id = (int) ($_GET['id'] ?? 0);
$raw = (string) file_get_contents('php://input');
$in = $raw !== '' ? json_decode($raw, true) : $_POST;
if ($raw !== '' && !is_array($in)) fail(400, 'The request body must be JSON.');
$in = is_array($in) ? $in : [];
$str = fn(string $k, int $max = 5000) => mb_substr(trim((string) ($in[$k] ?? '')), 0, $max);

/* ---- shapes returned to callers ---- */
function lead_out(array $l): array { return ['id' => (int) $l['id'], 'name' => $l['name'], 'company' => $l['company'], 'email' => $l['email'], 'phone' => $l['phone'], 'service' => $l['service'], 'message' => $l['message'], 'source' => $l['source'], 'status' => $l['status'], 'notes' => $l['notes'], 'client_id' => $l['company_id'] ? (int) $l['company_id'] : null, 'created_at' => $l['created_at']]; }
function client_out(array $c): array { return ['id' => (int) $c['id'], 'name' => $c['name'], 'plan' => $c['plan'], 'phone' => $c['phone'], 'created_at' => $c['created_at']]; }
function project_out(array $p): array { return ['id' => (int) $p['id'], 'client_id' => (int) $p['company_id'], 'name' => $p['name'], 'stage' => $p['stage'], 'status' => $p['status'], 'progress' => (int) $p['progress'], 'start_date' => $p['start_date'], 'due_date' => $p['due_date'], 'summary' => $p['summary'], 'updated_at' => $p['updated_at']]; }
function request_out(array $q): array { return ['id' => (int) $q['id'], 'reference' => ref((int) $q['id']), 'client_id' => (int) $q['company_id'], 'project_id' => $q['project_id'] ? (int) $q['project_id'] : null, 'subject' => $q['subject'], 'category' => $q['category'], 'priority' => $q['priority'], 'status' => $q['status'], 'reply_by' => $q['due_at'], 'overdue' => is_overdue($q), 'created_at' => $q['created_at'], 'updated_at' => $q['updated_at']]; }
function deal_out(array $d): array { return ['id' => (int) $d['id'], 'title' => $d['title'], 'stage' => $d['stage'], 'value' => (int) $d['value'], 'client_id' => $d['company_id'] ? (int) $d['company_id'] : null, 'lead_id' => $d['lead_id'] ? (int) $d['lead_id'] : null,
    'company' => $d['company_name'] ?? null ?: $d['org_name'], 'contact_name' => $d['contact_name'], 'contact_email' => $d['contact_email'], 'contact_phone' => $d['contact_phone'], 'service' => $d['service'],
    'expected_close' => $d['expected_close'], 'next_step' => $d['next_step'], 'lost_reason' => $d['lost_reason'], 'created_at' => $d['created_at'], 'updated_at' => $d['updated_at'], 'closed_at' => $d['closed_at']]; }
function task_out(array $t): array { return ['id' => (int) $t['id'], 'title' => $t['title'], 'due_date' => $t['due_date'], 'done' => (bool) $t['done_at'], 'done_at' => $t['done_at'], 'deal_id' => $t['deal_id'] ? (int) $t['deal_id'] : null, 'client_id' => $t['company_id'] ? (int) $t['company_id'] : null, 'lead_id' => $t['lead_id'] ? (int) $t['lead_id'] : null]; }
function deal_or_404(int $id): array { return find_deal($id) ?? fail(404, 'No deal with id ' . $id . '.'); }
function client_or_404(int $id): array { return one('SELECT * FROM companies WHERE id = ?', [$id]) ?? fail(404, 'No client with id ' . $id . '.'); }

$route = $method . ' ' . $r . ($id ? '/{id}' : '');
switch ($route) {
    case 'GET ping':
        out(200, ['ok' => true, 'key' => $apiKey['name'], 'time' => date('c')]);

    /* ----- leads ----- */
    case 'GET leads':
        $where = []; $args = [];
        if (isset($_GET['status'])) { $where[] = 'status = ?'; $args[] = (string) $_GET['status']; }
        if (isset($_GET['since'])) { $where[] = 'created_at >= ?'; $args[] = date('Y-m-d H:i:s', strtotime((string) $_GET['since']) ?: 0); }
        out(200, ['data' => array_map('lead_out', all('SELECT * FROM leads' . ($where ? ' WHERE ' . implode(' AND ', $where) : '') . ' ORDER BY id DESC LIMIT 200', $args))]);
    case 'GET leads/{id}':
        out(200, ['data' => lead_out(one('SELECT * FROM leads WHERE id = ?', [$id]) ?? fail(404, 'No lead with id ' . $id . '.'))]);
    case 'POST leads':
        if ($str('name', 120) === '' || !filter_var($str('email', 200), FILTER_VALIDATE_EMAIL)) fail(422, 'name and a valid email are required.');
        $newId = save_lead($in, $str('source', 40) ?: 'API: ' . $apiKey['name']);
        out(201, ['data' => lead_out(one('SELECT * FROM leads WHERE id = ?', [$newId]))]);
    case 'PATCH leads/{id}':
        $l = one('SELECT * FROM leads WHERE id = ?', [$id]) ?? fail(404, 'No lead with id ' . $id . '.');
        $row = [];
        if (isset($in['status'])) { if (!isset(LEAD_STATUSES[$in['status']])) fail(422, 'status must be one of: ' . implode(', ', array_keys(LEAD_STATUSES))); $row['status'] = $in['status']; }
        if (isset($in['notes'])) $row['notes'] = $str('notes');
        if ($row) update('leads', $id, $row);
        out(200, ['data' => lead_out(one('SELECT * FROM leads WHERE id = ?', [$id]))]);

    /* ----- clients ----- */
    case 'GET clients':
        out(200, ['data' => array_map('client_out', all('SELECT * FROM companies ORDER BY name'))]);
    case 'GET clients/{id}':
        $c = client_or_404($id);
        $contacts = array_map(fn($u) => ['id' => (int) $u['id'], 'name' => $u['name'], 'email' => $u['email'], 'phone' => $u['phone'], 'active' => (bool) $u['active'], 'has_logged_in' => (bool) $u['last_login']], company_contacts($id));
        out(200, ['data' => client_out($c) + ['contacts' => $contacts, 'projects' => array_map('project_out', all('SELECT * FROM projects WHERE company_id = ? ORDER BY id DESC', [$id]))]]);
    case 'POST clients':
        $email = strtolower($str('email', 200));
        if ($str('company', 160) === '' || $str('contact', 120) === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) fail(422, 'company, contact and a valid email are required.');
        if (one('SELECT id FROM users WHERE email = ?', [$email])) fail(409, 'That email already has a portal login.');
        $cid = insert('companies', ['name' => $str('company', 160), 'plan' => pick($str('plan', 20), PLANS, 'none'), 'phone' => $str('phone', 40), 'notes' => '', 'created_at' => now()]);
        $uid = insert('users', ['role' => 'client', 'company_id' => $cid, 'name' => $str('contact', 120), 'email' => $email, 'phone' => $str('phone', 40), 'active' => 1, 'created_at' => now()]);
        log_activity('Client added through the API (' . $apiKey['name'] . ')', null, $cid);
        if (!empty($in['invite'])) { require_once __DIR__ . '/pages/admin.php'; send_invite($uid); }
        out(201, ['data' => client_out(client_or_404($cid)), 'invite_sent' => !empty($in['invite'])]);

    /* ----- projects ----- */
    case 'GET projects':
        $cid = (int) ($_GET['client_id'] ?? 0);
        out(200, ['data' => array_map('project_out', $cid ? all('SELECT * FROM projects WHERE company_id = ? ORDER BY id DESC', [$cid]) : all('SELECT * FROM projects ORDER BY id DESC LIMIT 200'))]);
    case 'POST projects':
        client_or_404((int) ($in['client_id'] ?? 0));
        if ($str('name', 160) === '') fail(422, 'client_id and name are required.');
        $pid = insert('projects', ['company_id' => (int) $in['client_id'], 'name' => $str('name', 160), 'stage' => pick($str('stage', 20), STAGES, 'audit'), 'status' => pick($str('status', 20), PROJECT_STATUSES, 'planned'),
            'progress' => max(0, min(100, (int) ($in['progress'] ?? 0))), 'start_date' => $str('start_date', 10) ?: null, 'due_date' => $str('due_date', 10) ?: null, 'summary' => $str('summary'), 'created_at' => now(), 'updated_at' => now()]);
        out(201, ['data' => project_out(one('SELECT * FROM projects WHERE id = ?', [$pid]))]);
    case 'PATCH projects/{id}':
        $p = one('SELECT * FROM projects WHERE id = ?', [$id]) ?? fail(404, 'No project with id ' . $id . '.');
        $row = ['updated_at' => now()];
        if (isset($in['progress'])) $row['progress'] = max(0, min(100, (int) $in['progress']));
        if (isset($in['status'])) $row['status'] = pick((string) $in['status'], PROJECT_STATUSES, $p['status']);
        if (isset($in['stage'])) $row['stage'] = pick((string) $in['stage'], STAGES, $p['stage']);
        foreach (['name' => 160, 'summary' => 5000, 'start_date' => 10, 'due_date' => 10] as $k => $n) if (array_key_exists($k, $in)) $row[$k] = $str($k, $n) ?: ($k === 'name' ? $p['name'] : null);
        update('projects', $id, $row);
        out(200, ['data' => project_out(one('SELECT * FROM projects WHERE id = ?', [$id]))]);

    /* ----- support requests ----- */
    case 'GET requests':
        $where = []; $args = [];
        $st = (string) ($_GET['status'] ?? 'open');
        if ($st === 'open') $where[] = "status NOT IN ('resolved','closed')"; elseif ($st !== 'all') { $where[] = 'status = ?'; $args[] = $st; }
        if (!empty($_GET['client_id'])) { $where[] = 'company_id = ?'; $args[] = (int) $_GET['client_id']; }
        out(200, ['data' => array_map('request_out', all('SELECT * FROM requests' . ($where ? ' WHERE ' . implode(' AND ', $where) : '') . ' ORDER BY updated_at DESC LIMIT 200', $args))]);
    case 'GET requests/{id}':
        $q = one('SELECT * FROM requests WHERE id = ?', [$id]) ?? fail(404, 'No request with id ' . $id . '.');
        $msgs = all('SELECT m.body, m.internal, m.created_at, u.name, u.role FROM messages m LEFT JOIN users u ON u.id = m.user_id WHERE m.request_id = ? ORDER BY m.id', [$id]);
        out(200, ['data' => request_out($q) + ['messages' => array_map(fn($m) => ['from' => $m['name'], 'from_seamwise' => $m['role'] === 'admin', 'private_note' => (bool) $m['internal'], 'body' => $m['body'], 'created_at' => $m['created_at']], $msgs)]]);
    case 'POST requests':
        $c = client_or_404((int) ($in['client_id'] ?? 0));
        if ($str('subject', 200) === '' || $str('details') === '') fail(422, 'client_id, subject and details are required.');
        $priority = pick($str('priority', 10), PRIORITIES, 'normal');
        $rid = insert('requests', ['company_id' => $c['id'], 'user_id' => null, 'subject' => $str('subject', 200), 'category' => in_array($str('category', 60), CATEGORIES, true) ? $str('category', 60) : 'Other',
            'priority' => $priority, 'status' => 'new', 'due_at' => due_at((string) $c['plan'], $priority), 'created_at' => now(), 'updated_at' => now()]);
        insert('messages', ['request_id' => $rid, 'user_id' => null, 'body' => $str('details'), 'internal' => 0, 'created_at' => now()]);
        log_activity('Request created through the API (' . $apiKey['name'] . ')', $rid, (int) $c['id']);
        out(201, ['data' => request_out(one('SELECT * FROM requests WHERE id = ?', [$rid]))]);
    case 'PATCH requests/{id}':
        $q = one('SELECT * FROM requests WHERE id = ?', [$id]) ?? fail(404, 'No request with id ' . $id . '.');
        $row = ['updated_at' => now()];
        if (isset($in['status'])) { if (!isset(REQUEST_STATUSES[$in['status']])) fail(422, 'status must be one of: ' . implode(', ', array_keys(REQUEST_STATUSES))); $row['status'] = $in['status']; $row['closed_at'] = in_array($in['status'], ['resolved', 'closed'], true) ? now() : null; log_activity('Status changed to ' . REQUEST_STATUSES[$in['status']] . ' (API)', $id); }
        if (isset($in['priority'])) $row['priority'] = pick((string) $in['priority'], PRIORITIES, $q['priority']);
        update('requests', $id, $row);
        out(200, ['data' => request_out(one('SELECT * FROM requests WHERE id = ?', [$id]))]);
    case 'POST notes':
        // A private note on a request (never shown to the client), e.g. from an automation.
        $rid = (int) ($in['request_id'] ?? 0);
        one('SELECT id FROM requests WHERE id = ?', [$rid]) ?? fail(404, 'No request with id ' . $rid . '.');
        if ($str('body') === '') fail(422, 'request_id and body are required.');
        insert('messages', ['request_id' => $rid, 'user_id' => null, 'body' => '[' . $apiKey['name'] . '] ' . $str('body'), 'internal' => 1, 'created_at' => now()]);
        update('requests', $rid, ['updated_at' => now()]);
        out(201, ['ok' => true]);
    /* ----- CRM: deals, follow-ups, contact history ----- */
    case 'GET deals':
        $st = (string) ($_GET['stage'] ?? 'open');
        [$w, $args] = $st === 'open' ? ["d.stage IN ('lead','discovery','proposal','negotiation')", []] : ($st === 'all' ? ['1=1', []] : ['d.stage = ?', [$st]]);
        out(200, ['data' => array_map('deal_out', all("SELECT d.*, c.name AS company_name FROM deals d LEFT JOIN companies c ON c.id = d.company_id WHERE $w ORDER BY d.updated_at DESC LIMIT 500", $args)), 'totals' => pipeline_numbers()]);
    case 'GET deals/{id}':
        $d = deal_or_404($id);
        $hist = all('SELECT kind, body, via, created_at FROM interactions WHERE deal_id = ? ORDER BY id DESC LIMIT 200', [$id]);
        out(200, ['data' => deal_out($d) + ['history' => $hist, 'tasks' => array_map('task_out', all('SELECT * FROM tasks WHERE deal_id = ? ORDER BY due_date', [$id]))]]);
    case 'POST deals':
        if ($str('title', 200) === '') fail(422, 'title is required.');
        $cid = (int) ($in['client_id'] ?? 0); if ($cid) client_or_404($cid);
        $lid = (int) ($in['lead_id'] ?? 0); if ($lid && !one('SELECT id FROM leads WHERE id = ?', [$lid])) fail(404, 'No lead with id ' . $lid . '.');
        $stage = $str('stage', 20) ?: 'lead';
        if (!in_array($stage, OPEN_DEAL_STAGES, true)) fail(422, 'stage must be one of: ' . implode(', ', OPEN_DEAL_STAGES));
        $newId = insert('deals', ['title' => $str('title', 200), 'company_id' => $cid ?: null, 'lead_id' => $lid ?: null, 'org_name' => $str('company', 160) ?: ($cid ? (string) val('SELECT name FROM companies WHERE id = ?', [$cid]) : ''),
            'contact_name' => $str('contact_name', 120), 'contact_email' => strtolower($str('contact_email', 200)), 'contact_phone' => $str('contact_phone', 40), 'service' => in_array($str('service', 80), SERVICES, true) ? $str('service', 80) : '',
            'value' => max(0, (int) ($in['value'] ?? 0)), 'stage' => $stage, 'expected_close' => is_iso_date($str('expected_close', 10)) ? $str('expected_close', 10) : null, 'next_step' => $str('next_step', 255), 'notes' => $str('notes'), 'created_at' => now(), 'updated_at' => now()]);
        log_interaction('stage', 'Deal created through the API.', crm_links($newId, null, null), 'API: ' . $apiKey['name']);
        out(201, ['data' => deal_out(deal_or_404($newId))]);
    case 'PATCH deals/{id}':
        $d = deal_or_404($id);
        if (isset($in['stage'])) { if (!isset(DEAL_STAGES[$in['stage']])) fail(422, 'stage must be one of: ' . implode(', ', array_keys(DEAL_STAGES))); set_deal_stage($d, (string) $in['stage'], $str('lost_reason', 500), 'API: ' . $apiKey['name']); }
        $row = ['updated_at' => now()];
        if (isset($in['value'])) $row['value'] = max(0, (int) $in['value']);
        if (array_key_exists('expected_close', $in)) $row['expected_close'] = is_iso_date($str('expected_close', 10)) ? $str('expected_close', 10) : null;
        foreach (['title' => 200, 'next_step' => 255, 'notes' => 5000, 'contact_name' => 120, 'contact_email' => 200, 'contact_phone' => 40] as $k => $n) if (array_key_exists($k, $in)) $row[$k] = $str($k, $n) ?: ($k === 'title' ? $d['title'] : '');
        update('deals', $id, $row);
        out(200, ['data' => deal_out(deal_or_404($id))]);
    case 'GET tasks':
        $due = (string) ($_GET['due'] ?? 'open');
        [$w, $args] = match ($due) { 'today' => ['done_at IS NULL AND due_date <= ?', [today()]], 'done' => ['done_at IS NOT NULL', []], 'all' => ['1=1', []], default => ['done_at IS NULL', []] };
        out(200, ['data' => array_map('task_out', all("SELECT * FROM tasks WHERE $w ORDER BY due_date, id LIMIT 500", $args))]);
    case 'POST tasks':
        if ($str('title', 200) === '') fail(422, 'title is required (plus optional due_date, deal_id, client_id, lead_id).');
        $tid = add_task($str('title', 200), $str('due_date', 10), crm_links((int) ($in['deal_id'] ?? 0) ?: null, (int) ($in['client_id'] ?? 0) ?: null, (int) ($in['lead_id'] ?? 0) ?: null));
        out(201, ['data' => task_out(one('SELECT * FROM tasks WHERE id = ?', [$tid]))]);
    case 'PATCH tasks/{id}':
        $t = one('SELECT * FROM tasks WHERE id = ?', [$id]) ?? fail(404, 'No task with id ' . $id . '.');
        $row = [];
        if (isset($in['done'])) $row['done_at'] = $in['done'] ? ($t['done_at'] ?: now()) : null;
        if (isset($in['due_date']) && is_iso_date($str('due_date', 10))) $row['due_date'] = $str('due_date', 10);
        if (isset($in['title']) && $str('title', 200) !== '') $row['title'] = $str('title', 200);
        if ($row) update('tasks', $id, $row);
        out(200, ['data' => task_out(one('SELECT * FROM tasks WHERE id = ?', [$id]))]);
    case 'POST history':
        // Log a call, meeting, email or note against a deal, client or lead (e.g. from your phone system or calendar).
        $links = crm_links((int) ($in['deal_id'] ?? 0) ?: null, (int) ($in['client_id'] ?? 0) ?: null, (int) ($in['lead_id'] ?? 0) ?: null);
        if (!array_filter($links)) fail(422, 'Give a deal_id, client_id or lead_id that exists.');
        if ($str('body', 10000) === '') fail(422, 'body is required.');
        log_interaction(pick($str('kind', 20), INTERACTION_KINDS, 'note'), $str('body', 10000), $links, 'API: ' . $apiKey['name']);
        out(201, ['ok' => true]);
}
fail(404, "Unknown endpoint \"$method r=$r\". See the API page in the portal for the list.");
