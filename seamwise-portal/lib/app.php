<?php
// Seamwise portal core: settings, database, sessions, security, email.
declare(strict_types=1);

const APP_DIR = __DIR__ . '/..';

$configFile = APP_DIR . '/config.php';
if (!is_file($configFile)) {
    http_response_code(500);
    exit('Seamwise portal: copy config.sample.php to config.php and fill it in.');
}
// Stored in $GLOBALS so it also works when this file is loaded from inside a function (lead-capture.php).
$GLOBALS['SEAMWISE_CONFIG'] = require $configFile;
date_default_timezone_set($GLOBALS['SEAMWISE_CONFIG']['timezone'] ?? 'Africa/Johannesburg');

function cfg(string $key, $default = null) { return $GLOBALS['SEAMWISE_CONFIG'][$key] ?? $default; }

/* ---------------- labels ---------------- */
const PLANS = [
    'none' => ['label' => 'No care plan', 'hours' => 48, 'reply' => 'within 2 working days'],
    'care' => ['label' => 'Care', 'hours' => 48, 'reply' => 'within 2 working days'],
    'care_plus' => ['label' => 'Care Plus', 'hours' => 24, 'reply' => 'by the next working day'],
    'care_partner' => ['label' => 'Care Partner', 'hours' => 8, 'reply' => 'the same working day'],
];
const REQUEST_STATUSES = ['new' => 'New', 'open' => 'In review', 'in_progress' => 'In progress', 'waiting' => 'Waiting on you', 'resolved' => 'Resolved', 'closed' => 'Closed'];
const PRIORITIES = ['urgent' => 'Urgent', 'high' => 'High', 'normal' => 'Normal', 'low' => 'Low'];
const CATEGORIES = ['Something is broken', 'Automation change', 'Data or dashboard', 'AI assistant', 'Website', 'New idea or improvement', 'Billing or admin', 'Other'];
const STAGES = ['check' => 'Systems check', 'audit' => 'Systems & data audit', 'build' => 'Build', 'care' => 'Seamwise Care'];
const PROJECT_STATUSES = ['planned' => 'Planned', 'active' => 'Active', 'on_hold' => 'On hold', 'done' => 'Done'];
const LEAD_STATUSES = ['new' => 'New', 'contacted' => 'Contacted', 'call_booked' => 'Call booked', 'won' => 'Became a client', 'lost' => 'Not now'];
const SERVICES = ['Not sure yet, start with a systems check', 'Systems integration', 'Workflow automation', 'Data management & dashboards', 'AI assistants & agents', 'Website development', 'Custom software & internal tools', 'Seamwise Care membership'];

/* ---------------- database ---------------- */
function db(): PDO {
    static $pdo = null;
    if ($pdo) return $pdo;
    if (cfg('db_driver') === 'mysql') {
        $pdo = new PDO('mysql:host=' . cfg('db_host') . ';dbname=' . cfg('db_name') . ';charset=utf8mb4', cfg('db_user'), cfg('db_pass'));
    } else {
        $path = cfg('sqlite_path', APP_DIR . '/storage/seamwise.sqlite');
        if (!is_dir(dirname($path))) mkdir(dirname($path), 0775, true);
        $pdo = new PDO('sqlite:' . $path);
        $pdo->exec('PRAGMA foreign_keys = ON');
    }
    $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $pdo->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    return $pdo;
}
function q(string $sql, array $args = []): PDOStatement { $st = db()->prepare($sql); $st->execute($args); return $st; }
function one(string $sql, array $args = []): ?array { $r = q($sql, $args)->fetch(); return $r ?: null; }
function all(string $sql, array $args = []): array { return q($sql, $args)->fetchAll(); }
function val(string $sql, array $args = []) { return q($sql, $args)->fetchColumn(); }
function insert(string $table, array $row): int {
    $cols = array_keys($row);
    q("INSERT INTO $table (" . implode(',', $cols) . ') VALUES (' . implode(',', array_fill(0, count($cols), '?')) . ')', array_values($row));
    return (int) db()->lastInsertId();
}
function update(string $table, int $id, array $row): void {
    $set = implode(',', array_map(fn($c) => "$c = ?", array_keys($row)));
    q("UPDATE $table SET $set WHERE id = ?", [...array_values($row), $id]);
}
function now(): string { return date('Y-m-d H:i:s'); }

function schema_sql(): array {
    $mysql = cfg('db_driver') === 'mysql';
    $pk = $mysql ? 'INT UNSIGNED AUTO_INCREMENT PRIMARY KEY' : 'INTEGER PRIMARY KEY AUTOINCREMENT';
    $fk = $mysql ? 'INT UNSIGNED' : 'INTEGER';
    $text = $mysql ? 'MEDIUMTEXT' : 'TEXT';
    $s = fn(int $n) => $mysql ? "VARCHAR($n)" : 'TEXT';
    $dt = $mysql ? 'DATETIME' : 'TEXT';
    $tail = $mysql ? ' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci' : '';
    return [
        "CREATE TABLE IF NOT EXISTS companies (id $pk, name {$s(160)} NOT NULL, plan {$s(20)} NOT NULL DEFAULT 'none', phone {$s(40)}, notes $text, created_at $dt NOT NULL)$tail",
        "CREATE TABLE IF NOT EXISTS users (id $pk, role {$s(10)} NOT NULL, company_id $fk NULL, name {$s(120)} NOT NULL, email {$s(200)} NOT NULL UNIQUE, phone {$s(40)}, password_hash {$s(255)}, active INTEGER NOT NULL DEFAULT 1,
            token_hash {$s(64)}, token_expires $dt, created_at $dt NOT NULL, last_login $dt,
            FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS projects (id $pk, company_id $fk NOT NULL, name {$s(160)} NOT NULL, stage {$s(20)} NOT NULL, status {$s(20)} NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
            start_date {$s(10)}, due_date {$s(10)}, summary $text, created_at $dt NOT NULL, updated_at $dt NOT NULL,
            FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS requests (id $pk, company_id $fk NOT NULL, user_id $fk NULL, project_id $fk NULL, subject {$s(200)} NOT NULL, category {$s(60)} NOT NULL,
            priority {$s(10)} NOT NULL, status {$s(20)} NOT NULL, due_at $dt, created_at $dt NOT NULL, updated_at $dt NOT NULL, closed_at $dt,
            FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS messages (id $pk, request_id $fk NOT NULL, user_id $fk NULL, body $text NOT NULL, internal INTEGER NOT NULL DEFAULT 0, created_at $dt NOT NULL,
            FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS leads (id $pk, name {$s(120)} NOT NULL, company {$s(160)}, email {$s(200)} NOT NULL, phone {$s(40)}, service {$s(80)}, message $text,
            source {$s(40)} NOT NULL, status {$s(20)} NOT NULL DEFAULT 'new', notes $text, company_id $fk NULL, created_at $dt NOT NULL)$tail",
        "CREATE TABLE IF NOT EXISTS emails (id $pk, to_email {$s(200)} NOT NULL, subject {$s(250)} NOT NULL, body $text NOT NULL, status {$s(40)} NOT NULL, related {$s(40)}, created_at $dt NOT NULL)$tail",
        "CREATE TABLE IF NOT EXISTS login_attempts (id $pk, ip {$s(64)} NOT NULL, email {$s(200)}, created_at $dt NOT NULL)$tail",
        "CREATE TABLE IF NOT EXISTS api_keys (id $pk, name {$s(80)} NOT NULL, key_hash {$s(64)} NOT NULL UNIQUE, key_hint {$s(20)} NOT NULL, created_at $dt NOT NULL, last_used $dt, revoked_at $dt)$tail",
        "CREATE TABLE IF NOT EXISTS assistant_log (id $pk, ip {$s(64)} NOT NULL, created_at $dt NOT NULL)$tail",
        "CREATE TABLE IF NOT EXISTS deals (id $pk, title {$s(200)} NOT NULL, company_id $fk NULL, lead_id $fk NULL, org_name {$s(160)}, contact_name {$s(120)}, contact_email {$s(200)}, contact_phone {$s(40)},
            service {$s(80)}, value INTEGER NOT NULL DEFAULT 0, stage {$s(20)} NOT NULL, expected_close {$s(10)}, next_step {$s(255)}, lost_reason {$s(500)}, notes $text,
            created_at $dt NOT NULL, updated_at $dt NOT NULL, closed_at $dt,
            FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE SET NULL, FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE SET NULL)$tail",
        "CREATE TABLE IF NOT EXISTS interactions (id $pk, deal_id $fk NULL, company_id $fk NULL, lead_id $fk NULL, user_id $fk NULL, kind {$s(20)} NOT NULL, body $text NOT NULL, via {$s(80)}, created_at $dt NOT NULL,
            FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE CASCADE, FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE, FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS tasks (id $pk, title {$s(200)} NOT NULL, due_date {$s(10)} NOT NULL, done_at $dt, deal_id $fk NULL, company_id $fk NULL, lead_id $fk NULL, created_at $dt NOT NULL,
            FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE CASCADE, FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE, FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE)$tail",
        "CREATE TABLE IF NOT EXISTS activity (id $pk, request_id $fk NULL, company_id $fk NULL, user_id $fk NULL, text {$s(255)} NOT NULL, created_at $dt NOT NULL)$tail",
    ];
}
function migrate(): void { foreach (schema_sql() as $sql) db()->exec($sql); }
// Bump this whenever schema_sql() gains a table, so an uploaded update adds it to the live database.
const SCHEMA_VERSION = 2;
/** Creates any missing tables. Offline (SQLite) on every request; on MySQL once per SCHEMA_VERSION. */
function ensure_schema(): void {
    if (cfg('db_driver') !== 'mysql') { migrate(); return; }
    $marker = APP_DIR . '/storage/schema-v' . SCHEMA_VERSION . '.done';
    if (is_file($marker)) return;
    try { migrate(); @file_put_contents($marker, now()); } catch (Throwable $e) { /* wrong database details: the setup page explains */ }
}
function installed(): bool {
    try { return (int) val("SELECT COUNT(*) FROM users WHERE role = 'admin'") > 0; } catch (Throwable $e) { return false; }
}

/* ---------------- output helpers ---------------- */
function h($v): string { return htmlspecialchars((string) ($v ?? ''), ENT_QUOTES, 'UTF-8'); }
function url(string $route = '', array $params = []): string {
    $qs = $route === '' ? $params : ['r' => $route] + $params;
    return 'index.php' . ($qs ? '?' . http_build_query($qs) : '');
}
function abs_url(string $route = '', array $params = []): string { return rtrim((string) cfg('base_url'), '/') . '/' . url($route, $params); }
function redirect(string $route = '', array $params = []): never { header('Location: ' . url($route, $params)); exit; }
function flash(?string $msg = null, string $type = 'ok'): ?array {
    if ($msg !== null) { $_SESSION['flash'] = ['msg' => $msg, 'type' => $type]; return null; }
    $f = $_SESSION['flash'] ?? null; unset($_SESSION['flash']); return $f;
}
function fmt_dt(?string $dt): string { return $dt ? date('j M Y, H:i', strtotime($dt)) : '—'; }
function fmt_d(?string $dt): string { return $dt ? date('j M Y', strtotime($dt)) : '—'; }
function ago(?string $dt): string {
    if (!$dt) return '—';
    $s = time() - strtotime($dt);
    if ($s < 60) return 'just now';
    if ($s < 3600) return floor($s / 60) . ' min ago';
    if ($s < 86400) return floor($s / 3600) . ' h ago';
    if ($s < 86400 * 7) return floor($s / 86400) . ' d ago';
    return fmt_d($dt);
}
function ref(int $id): string { return 'SW-' . (1000 + $id); }
function post(string $k, string $default = ''): string { return trim((string) ($_POST[$k] ?? $default)); }
function pick(string $value, array $allowed, string $fallback): string { return array_key_exists($value, $allowed) ? $value : $fallback; }

/* ---------------- sessions & security ---------------- */
function start_session(): void {
    $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https');
    session_name('seamwise_portal');
    session_set_cookie_params(['lifetime' => 0, 'path' => '/', 'secure' => $https, 'httponly' => true, 'samesite' => 'Lax']);
    session_start();
    header('X-Frame-Options: DENY');
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: same-origin');
}
function csrf_token(): string { return $_SESSION['csrf'] ??= bin2hex(random_bytes(32)); }
function csrf_field(): string { return '<input type="hidden" name="_csrf" value="' . h(csrf_token()) . '">'; }
function check_csrf(): void {
    if (!hash_equals(csrf_token(), (string) ($_POST['_csrf'] ?? ''))) { http_response_code(400); exit('This form expired. Go back, refresh the page and try again.'); }
}
function current_user(): ?array {
    static $u = false;
    if ($u !== false) return $u;
    $id = $_SESSION['uid'] ?? null;
    $u = $id ? one('SELECT * FROM users WHERE id = ? AND active = 1', [$id]) : null;
    if ($id && !$u) unset($_SESSION['uid']);
    return $u;
}
function require_role(string $role): array {
    $u = current_user();
    if (!$u) redirect('login');
    if ($u['role'] !== $role) redirect($u['role'] === 'admin' ? 'admin' : 'client');
    return $u;
}
function client_ip(): string { return substr((string) ($_SERVER['REMOTE_ADDR'] ?? '0'), 0, 64); }
function too_many_attempts(): bool {
    $since = date('Y-m-d H:i:s', time() - 900);
    return (int) val('SELECT COUNT(*) FROM login_attempts WHERE ip = ? AND created_at > ?', [client_ip(), $since]) >= 8;
}
function attempt_login(string $email, string $password): string {
    if (too_many_attempts()) return 'Too many attempts. Wait 15 minutes and try again.';
    $u = one('SELECT * FROM users WHERE email = ?', [strtolower($email)]);
    if (!$u || !$u['active'] || !$u['password_hash'] || !password_verify($password, $u['password_hash'])) {
        insert('login_attempts', ['ip' => client_ip(), 'email' => strtolower($email), 'created_at' => now()]);
        return 'That email and password do not match.';
    }
    if (password_needs_rehash($u['password_hash'], PASSWORD_DEFAULT)) update('users', (int) $u['id'], ['password_hash' => password_hash($password, PASSWORD_DEFAULT)]);
    session_regenerate_id(true);
    $_SESSION['uid'] = (int) $u['id'];
    update('users', (int) $u['id'], ['last_login' => now()]);
    q('DELETE FROM login_attempts WHERE ip = ?', [client_ip()]);
    return '';
}
function password_problem(string $pw): string { return strlen($pw) < 10 ? 'Use at least 10 characters for the password.' : ''; }

/** One-time link token for invites and password resets. Only its hash is stored. */
function issue_token(int $userId, int $hours): string {
    $token = bin2hex(random_bytes(24));
    update('users', $userId, ['token_hash' => hash('sha256', $token), 'token_expires' => date('Y-m-d H:i:s', time() + $hours * 3600)]);
    return $token;
}
function user_for_token(string $token): ?array {
    if ($token === '') return null;
    return one('SELECT * FROM users WHERE token_hash = ? AND token_expires > ? AND active = 1', [hash('sha256', $token), now()]);
}

/* ---------------- email ---------------- */
/** Sends (or, in test mode, only records) an email. Every email shows on the admin Emails page. */
function send_mail(string $to, string $subject, string $body, string $related = ''): void {
    $status = 'test mode (not sent)';
    if (cfg('mail_mode') === 'mail') {
        $fromName = str_replace(["\r", "\n", '"'], '', (string) cfg('mail_from_name', 'Seamwise'));
        $from = str_replace(["\r", "\n"], '', (string) cfg('mail_from'));
        $headers = "From: \"$fromName\" <$from>\r\nReply-To: $from\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=UTF-8\r\nContent-Transfer-Encoding: 8bit";
        $subj = '=?UTF-8?B?' . base64_encode($subject) . '?=';
        $ok = filter_var($to, FILTER_VALIDATE_EMAIL) && @mail($to, $subj, $body, $headers, '-f' . $from);
        $status = $ok ? 'sent' : 'failed';
    }
    insert('emails', ['to_email' => $to, 'subject' => $subject, 'body' => $body, 'status' => $status, 'related' => $related, 'created_at' => now()]);
}
function signature(): string { return "\n\nKind regards,\nMaria Stella van Rooyen\n" . cfg('business_name', 'Seamwise') . ' · AI & Systems Integration'; }

/* ---------------- business rules ---------------- */
/** Reply-by time from the client's care plan, counting weekdays only. Urgent is capped at 8 working hours. */
function due_at(string $plan, string $priority): string {
    $hours = PLANS[$plan]['hours'] ?? 48;
    if ($priority === 'urgent') $hours = min($hours, 8);
    $t = time();
    while ($hours > 0) { $t += 3600; if ((int) date('N', $t) < 6) $hours--; }
    return date('Y-m-d H:i:s', $t);
}
function is_overdue(array $r): bool { return !in_array($r['status'], ['waiting', 'resolved', 'closed'], true) && $r['due_at'] && strtotime($r['due_at']) < time(); }
function log_activity(string $text, ?int $requestId = null, ?int $companyId = null): void {
    insert('activity', ['request_id' => $requestId, 'company_id' => $companyId, 'user_id' => current_user()['id'] ?? null, 'text' => $text, 'created_at' => now()]);
}
function company_contacts(int $companyId): array { return all("SELECT * FROM users WHERE company_id = ? AND role = 'client' AND active = 1", [$companyId]); }

/** Saves a website enquiry (used by lead-capture.php and the portal itself). Returns the new lead id. */
function save_lead(array $in, string $source, bool $alert = true): int {
    $clip = fn($k, $n) => mb_substr(trim((string) ($in[$k] ?? '')), 0, $n);
    $id = insert('leads', ['name' => $clip('name', 120) ?: 'Unknown', 'company' => $clip('company', 160), 'email' => strtolower($clip('email', 200)), 'phone' => $clip('phone', 40),
        'service' => $clip('service', 80), 'message' => $clip('message', 5000), 'source' => mb_substr($source, 0, 40), 'status' => 'new', 'created_at' => now()]);
    if ($alert && ($to = cfg('admin_alert_email'))) {
        send_mail($to, 'New website enquiry: ' . ($clip('name', 120) ?: 'Unknown') . ($clip('company', 160) ? ' (' . $clip('company', 160) . ')' : ''),
            "Name: {$clip('name',120)}\nCompany: {$clip('company',160)}\nEmail: {$clip('email',200)}\nPhone: {$clip('phone',40)}\nService: {$clip('service',80)}\nSource: $source\n\n{$clip('message',5000)}\n\nOpen in the portal: " . abs_url('admin/leads'), 'lead:' . $id);
    }
    return $id;
}

require_once __DIR__ . '/crm.php';
