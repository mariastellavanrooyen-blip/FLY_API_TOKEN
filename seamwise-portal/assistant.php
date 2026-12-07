<?php
// Chat endpoint used by assets/assistant.js on seamwise.co.za.
// POST JSON {"messages":[{"role":"user"|"assistant","content":"..."}]}  ->  {"reply":"...","lead_saved":bool}
declare(strict_types=1);

require __DIR__ . '/lib/app.php';
require __DIR__ . '/lib/assistant.php';

// Sites allowed to show the chat. Default: the portal's own domain, with and without www.
function allowed_origins(): array {
    $set = cfg('assistant_allowed_origins');
    if (is_array($set) && $set) return $set;
    $u = parse_url((string) cfg('base_url', ''));
    if (empty($u['host'])) return [];
    $host = preg_replace('/^www\./', '', $u['host']);
    $scheme = $u['scheme'] ?? 'https';
    return ["$scheme://$host", "$scheme://www.$host"];
}

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store');

$origin = (string) ($_SERVER['HTTP_ORIGIN'] ?? '');
if ($origin !== '' && in_array($origin, allowed_origins(), true)) {
    header('Access-Control-Allow-Origin: ' . $origin);
    header('Vary: Origin');
    header('Access-Control-Allow-Methods: POST, OPTIONS');
    header('Access-Control-Allow-Headers: Content-Type');
}
function reply_json(int $code, array $data): never { http_response_code($code); echo json_encode($data); exit; }

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') reply_json(204, []);
if (cfg('assistant_mode', 'demo') === 'off') reply_json(503, ['error' => 'The assistant is switched off.']);
if ($_SERVER['REQUEST_METHOD'] === 'GET') reply_json(200, ['ok' => true, 'mode' => cfg('assistant_mode', 'demo')]);
if ($_SERVER['REQUEST_METHOD'] !== 'POST') reply_json(405, ['error' => 'Use POST.']);
if ($origin !== '' && !in_array($origin, allowed_origins(), true)) reply_json(403, ['error' => 'This website is not allowed to use the assistant.']);

migrate();

// Per-visitor hourly limit so the AI bill stays predictable.
$ip = client_ip();
q('DELETE FROM assistant_log WHERE created_at < ?', [date('Y-m-d H:i:s', time() - 86400)]);
if ((int) val('SELECT COUNT(*) FROM assistant_log WHERE ip = ? AND created_at > ?', [$ip, date('Y-m-d H:i:s', time() - 3600)]) >= (int) cfg('assistant_hourly_limit', 30)) {
    reply_json(429, ['error' => "You've sent a lot of messages. Please try again in a little while, or email maria@seamwise.co.za."]);
}

// Validate the chat: alternating plain-text turns, ending with the visitor, kept to a sensible size.
$body = json_decode((string) file_get_contents('php://input'), true);
$in = is_array($body['messages'] ?? null) ? array_slice($body['messages'], -20) : [];
$transcript = [];
foreach ($in as $m) {
    $role = ($m['role'] ?? '') === 'assistant' ? 'assistant' : 'user';
    $text = trim(mb_substr((string) ($m['content'] ?? ''), 0, 2000));
    if ($text === '') continue;
    if ($transcript && end($transcript)['role'] === $role) { $transcript[array_key_last($transcript)]['content'] .= "\n" . $text; continue; }
    $transcript[] = ['role' => $role, 'content' => $text];
}
while ($transcript && $transcript[0]['role'] !== 'user') array_shift($transcript);
if (!$transcript || end($transcript)['role'] !== 'user') reply_json(400, ['error' => 'Send at least one visitor message.']);

insert('assistant_log', ['ip' => $ip, 'created_at' => now()]);
@set_time_limit(90);
try {
    reply_json(200, assistant_reply($transcript));
} catch (Throwable $e) {
    reply_json(502, ['error' => assistant_error_message($e)]);
}
