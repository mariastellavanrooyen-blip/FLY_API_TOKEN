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
}
fail(404, "Unknown endpoint \"$method r=$r\". See the API page in the portal for the list.");
