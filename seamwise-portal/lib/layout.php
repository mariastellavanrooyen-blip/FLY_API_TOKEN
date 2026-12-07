<?php
// Page frame and small UI pieces shared by both portals.
declare(strict_types=1);

function icon(string $n): string {
    $p = [
        'home' => '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
        'list' => '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
        'users' => '<circle cx="9" cy="8" r="3.5"/><path d="M2 20c1-3.5 3.8-5.5 7-5.5s6 2 7 5.5"/><path d="M16 4.5a3.5 3.5 0 010 7M18 14.8c2 .8 3.4 2.6 4 5.2"/>',
        'lead' => '<path d="M4 4h16v12H8l-4 4z"/>',
        'mail' => '<rect x="3" y="5" width="18" height="14" rx="1"/><path d="M3 7l9 6 9-6"/>',
        'user' => '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
        'plus' => '<path d="M12 5v14M5 12h14"/>',
        'out' => '<path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4M16 17l5-5-5-5M21 12H9"/>',
        'download' => '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
        'code' => '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>',
        'funnel' => '<path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/>',
        'layers' => '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
    ][$n] ?? '';
    return '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">' . $p . '</svg>';
}

/** Escapes text, keeps line breaks and makes web addresses tappable. */
function linkify(?string $text): string {
    return preg_replace('~https?://[^\s<]+[^\s<.,;:!?)\]]~', '<a href="$0" target="_blank" rel="noopener noreferrer">$0</a>', nl2br(h($text)));
}
function status_badge(string $s): string { return '<span class="badge s-' . h($s) . '">' . h(REQUEST_STATUSES[$s] ?? $s) . '</span>'; }
function prio_badge(string $p): string { return '<span class="badge p-' . h($p) . '">' . h(PRIORITIES[$p] ?? $p) . '</span>'; }
function options(array $map, ?string $sel, bool $useKeys = true): string {
    $o = '';
    foreach ($map as $k => $v) { $value = $useKeys ? (string) $k : (string) $v; $o .= '<option value="' . h($value) . '"' . ($value === (string) $sel ? ' selected' : '') . '>' . h($v) . '</option>'; }
    return $o;
}

function nav_items(array $u): array {
    if ($u['role'] === 'admin') {
        $newLeads = (int) val("SELECT COUNT(*) FROM leads WHERE status = 'new'");
        $newReq = (int) val("SELECT COUNT(*) FROM requests WHERE status = 'new'");
        return [['admin', 'Dashboard', 'home', 0], ['admin/requests', 'Requests', 'list', $newReq], ['admin/clients', 'Clients', 'users', 0], ['admin/crm', 'CRM', 'funnel', $newLeads + tasks_due_count()], ['admin/emails', 'Emails', 'mail', 0], ['admin/api', 'API', 'code', 0], ['account', 'Account', 'user', 0]];
    }
    $waiting = (int) val("SELECT COUNT(*) FROM requests WHERE company_id = ? AND status = 'waiting'", [$u['company_id']]);
    return [['client', 'Overview', 'home', 0], ['client/requests', 'Requests', 'list', $waiting], ['client/new', 'New request', 'plus', 0], ['client/projects', 'Projects', 'layers', 0], ['account', 'Account', 'user', 0]];
}

function page(string $title, string $body, string $actions = ''): never {
    $u = current_user();
    $route = $_GET['r'] ?? '';
    $f = flash();
    $biz = h(cfg('business_name', 'Seamwise'));
    header('Content-Type: text/html; charset=utf-8');
    echo '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        '<meta name="robots" content="noindex"><meta name="theme-color" content="#0E0F11"><title>', h(strip_tags($title)), ' · ', $biz, ' portal</title>',
        '<link rel="icon" href="assets/favicon.svg" type="image/svg+xml"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700&display=swap">',
        '<link rel="manifest" href="manifest.webmanifest"><link rel="apple-touch-icon" href="assets/icons/apple-touch-icon.png">',
        '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Seamwise"><meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">',
        '<link rel="stylesheet" href="assets/portal.css?v=4"><script src="assets/app.js?v=2" defer></script></head><body>';
    if (!$u) {
        echo '<main class="auth">', $f ? '<div class="flash ' . h($f['type']) . '" role="status">' . h($f['msg']) . '</div>' : '', $body, '</main></body></html>';
        exit;
    }
    $nav = nav_items($u);
    $active = '';
    foreach ($nav as [$r]) if ($route === $r || str_starts_with($route, $r . '/') || ($route === 'admin/request' && $r === 'admin/requests') || ($route === 'admin/client' && $r === 'admin/clients') || ($route === 'client/request' && $r === 'client/requests') || (in_array($route, ['admin/leads', 'admin/deal', 'admin/tasks'], true) && $r === 'admin/crm')) $active = $r;
    if ($route === '') $active = $u['role'] === 'admin' ? 'admin' : 'client';
    $link = function ($item, $cls) use ($active) {
        [$r, $label, $ic, $n] = $item;
        return '<a class="' . $cls . ($active === $r ? ' on' : '') . '" href="' . h(url($r)) . '">' . icon($ic) . '<span>' . h($label) . '</span>' . ($n ? '<b class="cnt">' . $n . '</b>' : '') . '</a>';
    };
    $who = $u['role'] === 'admin' ? 'Admin' : h((string) val('SELECT name FROM companies WHERE id = ?', [$u['company_id']]));
    echo '<div class="shell"><aside class="side"><a class="brand" href="', h(url()), '">SEAMWISE</a><div class="who">', $who, ' · ', h($u['name']), '</div><nav>';
    foreach ($nav as $item) echo $link($item, 'nav');
    echo '</nav><div class="grow"></div><button class="nav as-btn install-app" type="button" hidden>', icon('download'), '<span>Install app</span></button>', cfg('mail_mode') !== 'mail' ? '<div class="testmode">TEST MODE · emails are not sent</div>' : '',
        '<form method="post" action="', h(url('logout')), '">', csrf_field(), '<button class="nav as-btn" type="submit">', icon('out'), '<span>Sign out</span></button></form></aside>';
    echo '<div class="main"><header class="mhead"><a class="brand" href="', h(url()), '">SEAMWISE</a><span class="sp"></span>',
        '<button class="btn sm ghost-light install-app" type="button" hidden>Install app</button><form method="post" action="', h(url('logout')), '">', csrf_field(), '<button class="btn sm ghost-light" type="submit" aria-label="Sign out">', icon('out'), '</button></form></header>',
        '<div class="topbar"><h1>', $title, '</h1><span class="sp"></span>', $actions, '</div><div class="content">',
        $f ? '<div class="flash ' . h($f['type']) . '" role="status">' . h($f['msg']) . '</div>' : '', $body, '</div></div>',
        '<nav class="tabbar">';
    foreach ($nav as $item) echo $link($item, '');
    echo '</nav></div></body></html>';
    exit;
}

function not_found(string $what = 'page'): never {
    http_response_code(404);
    page('Not found', '<div class="card empty">That ' . h($what) . ' does not exist, or you don\'t have access to it.</div>');
}

function request_rows(array $rows, string $portal, string $empty): string {
    if (!$rows) return '<div class="list"><div class="empty">' . h($empty) . '</div></div>';
    $o = '<div class="list">';
    foreach ($rows as $r) {
        $o .= '<a class="item" href="' . h(url($portal . '/request', ['id' => $r['id']])) . '"><span class="ref">' . ref((int) $r['id']) . '</span>'
            . '<span class="t">' . h($r['subject']) . '</span><span class="tags">' . prio_badge($r['priority']) . ' ' . status_badge($r['status']) . '</span>'
            . '<span class="meta">' . ($portal === 'admin' ? '<span>' . h($r['company_name'] ?? '') . '</span>·' : '') . '<span>' . h($r['category']) . '</span>·<span>updated ' . h(ago($r['updated_at'])) . '</span>'
            . (is_overdue($r) ? '·<span class="overdue">past reply time</span>' : '') . '</span></a>';
    }
    return $o . '</div>';
}

function thread(array $req, bool $staff): string {
    $msgs = all('SELECT m.*, u.name AS author, u.role AS author_role FROM messages m LEFT JOIN users u ON u.id = m.user_id WHERE m.request_id = ?' . ($staff ? '' : ' AND m.internal = 0') . ' ORDER BY m.created_at, m.id', [$req['id']]);
    if (!$msgs) return '<div class="card empty">No messages yet.</div>';
    $me = current_user()['id'];
    $o = '<div class="thread">';
    foreach ($msgs as $m) {
        $cls = $m['internal'] ? 'note' : ((int) $m['user_id'] === (int) $me ? 'mine' : '');
        $who = $m['author'] ? h($m['author']) . ($m['author_role'] === 'admin' ? ' · Seamwise' : '') : 'Automation';
        $o .= '<article class="msg ' . $cls . '"><header>' . ($m['internal'] ? '<b>Private note</b> · ' : '') . '<b>' . $who . '</b><span class="sp"></span><time>' . h(fmt_dt($m['created_at'])) . '</time></header><div class="body">' . linkify($m['body']) . '</div></article>';
    }
    return $o . '</div>';
}
