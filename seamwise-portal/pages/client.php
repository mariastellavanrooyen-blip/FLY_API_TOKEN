<?php
// Client portal: overview, requests, new request, projects.
declare(strict_types=1);

function my_company(array $u): array { return one('SELECT * FROM companies WHERE id = ?', [$u['company_id']]) ?? ['id' => 0, 'name' => '', 'plan' => 'none']; }

function project_cards(array $projects): string {
    if (!$projects) return '<div class="card empty">No projects yet. Once we start working together, progress shows here.</div>';
    $o = '<div class="stack">';
    foreach ($projects as $p) $o .= '<div class="card project"><div class="phead"><div><p class="eyebrow">' . h(STAGES[$p['stage']] ?? '') . ' · ' . h(PROJECT_STATUSES[$p['status']] ?? '') . '</p><h3>' . h($p['name']) . '</h3></div><b class="pct">' . (int) $p['progress'] . '%</b></div>'
        . '<div class="bar"><i style="width:' . (int) $p['progress'] . '%"></i></div><p class="small muted">' . ($p['start_date'] ? 'Started ' . h(fmt_d($p['start_date'])) : '') . ($p['due_date'] ? ' · due ' . h(fmt_d($p['due_date'])) : '') . ' · updated ' . h(ago($p['updated_at'])) . '</p>'
        . ($p['summary'] ? '<p class="pre">' . nl2br(h($p['summary'])) . '</p>' : '') . '</div>';
    return $o . '</div>';
}

function client_dashboard(): void {
    $u = require_role('client');
    $c = my_company($u);
    $open = all("SELECT * FROM requests WHERE company_id = ? AND status NOT IN ('resolved','closed') ORDER BY updated_at DESC", [$c['id']]);
    $waiting = array_filter($open, fn($r) => $r['status'] === 'waiting');
    $projects = all("SELECT * FROM projects WHERE company_id = ? AND status IN ('active','planned') ORDER BY created_at DESC", [$c['id']]);
    $plan = PLANS[$c['plan']] ?? PLANS['none'];
    $body = '<div class="grid g3"><div class="card stat"><div class="n">' . count($open) . '</div><div class="l">OPEN REQUESTS</div></div>'
        . '<div class="card stat"><div class="n">' . count($projects) . '</div><div class="l">ACTIVE PROJECTS</div></div>'
        . '<div class="card stat"><div class="n small-n">' . h($plan['label']) . '</div><div class="l">WE REPLY ' . h(strtoupper($plan['reply'])) . '</div></div></div>';
    if ($waiting) { $body .= '<div class="callout warn gap-top">We need a reply from you on '; $body .= implode(', ', array_map(fn($r) => '<a href="' . h(url('client/request', ['id' => $r['id']])) . '">' . ref((int) $r['id']) . '</a>', $waiting)) . '.</div>'; }
    $body .= '<div class="grid g2 gap-top"><section><h2>Your open requests</h2>' . request_rows($open, 'client', 'Nothing open. Use “New request” whenever you need us.') . '</section><section><h2>Your projects</h2>' . project_cards($projects) . '</section></div>';
    page('Hi ' . h(explode(' ', $u['name'])[0]), $body, '<a class="btn primary" href="' . h(url('client/new')) . '">' . icon('plus') . '<span class="lbl">New request</span></a>');
}

function client_requests(): void {
    $u = require_role('client');
    $show = ($_GET['show'] ?? 'open') === 'all' ? 'all' : 'open';
    $rows = all('SELECT * FROM requests WHERE company_id = ?' . ($show === 'open' ? " AND status NOT IN ('resolved','closed')" : '') . ' ORDER BY updated_at DESC', [$u['company_id']]);
    $body = '<div class="seg"><a class="' . ($show === 'open' ? 'on' : '') . '" href="' . h(url('client/requests')) . '">Open</a><a class="' . ($show === 'all' ? 'on' : '') . '" href="' . h(url('client/requests', ['show' => 'all'])) . '">All</a></div><div class="gap-top">'
        . request_rows($rows, 'client', $show === 'open' ? 'Nothing open right now.' : 'No requests yet.') . '</div>';
    page('Requests', $body, '<a class="btn primary" href="' . h(url('client/new')) . '">' . icon('plus') . '<span class="lbl">New request</span></a>');
}

function client_new(): void {
    $u = require_role('client');
    $c = my_company($u);
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $subject = mb_substr(post('subject'), 0, 200); $details = post('details');
        if ($subject === '' || $details === '') { flash('Add a subject and some details.', 'err'); redirect('client/new'); }
        $priority = pick(post('priority'), PRIORITIES, 'normal');
        $category = in_array(post('category'), CATEGORIES, true) ? post('category') : 'Other';
        $projectId = (int) post('project_id') ?: null;
        if ($projectId && !one('SELECT id FROM projects WHERE id = ? AND company_id = ?', [$projectId, $c['id']])) $projectId = null;
        $id = insert('requests', ['company_id' => $c['id'], 'user_id' => $u['id'], 'project_id' => $projectId, 'subject' => $subject, 'category' => $category, 'priority' => $priority,
            'status' => 'new', 'due_at' => due_at((string) $c['plan'], $priority), 'created_at' => now(), 'updated_at' => now()]);
        insert('messages', ['request_id' => $id, 'user_id' => $u['id'], 'body' => $details, 'internal' => 0, 'created_at' => now()]);
        log_activity('Request logged by ' . $u['name'], $id, (int) $c['id']);
        $plan = PLANS[$c['plan']] ?? PLANS['none'];
        send_mail($u['email'], 'We received your request [' . ref($id) . ']', "Hi " . explode(' ', $u['name'])[0] . ",\n\nThanks, your request \"$subject\" is logged as " . ref($id) . ".\nOn your " . $plan['label'] . " plan we reply " . $plan['reply'] . ".\n\nFollow it here:\n" . abs_url('client/request', ['id' => $id]) . signature(), 'request:' . $id);
        if ($alert = cfg('admin_alert_email')) send_mail($alert, '[' . ref($id) . '] ' . ($priority === 'urgent' ? 'URGENT: ' : '') . $subject . ' · ' . $c['name'],
            "{$u['name']} ({$c['name']}) logged a request.\nType: $category · Priority: " . PRIORITIES[$priority] . "\n\n$details\n\nOpen: " . abs_url('admin/request', ['id' => $id]), 'request:' . $id);
        flash('Request ' . ref($id) . ' sent. We\'ve emailed you a confirmation.');
        redirect('client/request', ['id' => $id]);
    }
    $projects = all("SELECT id, name FROM projects WHERE company_id = ? AND status <> 'done' ORDER BY created_at DESC", [$c['id']]);
    $plan = PLANS[$c['plan']] ?? PLANS['none'];
    page('New request', '<form class="card narrow" method="post">' . csrf_field() . '
      <div class="field"><label for="s">What do you need?</label><input id="s" name="subject" required maxlength="200" placeholder="e.g. Website leads stopped reaching the CRM"></div>
      <div class="row"><div class="field"><label for="c">Type</label><select id="c" name="category">' . options(CATEGORIES, null, false) . '</select></div>
      <div class="field"><label for="p">How urgent?</label><select id="p" name="priority">' . options(PRIORITIES, 'normal') . '</select></div></div>
      ' . ($projects ? '<div class="field"><label for="pr">Related project (optional)</label><select id="pr" name="project_id"><option value="">None</option>' . options(array_column($projects, 'name', 'id'), null) . '</select></div>' : '') . '
      <div class="field"><label for="d">Details</label><textarea id="d" name="details" required rows="7" placeholder="What happened, when it started, and which system it is in. Include links if you have them."></textarea></div>
      <p class="small muted">Your plan: ' . h($plan['label']) . '. We reply ' . h($plan['reply']) . '. Urgent problems that stop your business are answered within 8 working hours.</p>
      <button class="btn primary" type="submit">Send request</button></form>');
}

function client_request(): void {
    $u = require_role('client');
    $id = (int) ($_GET['id'] ?? 0);
    $req = one('SELECT * FROM requests WHERE id = ? AND company_id = ?', [$id, $u['company_id']]);
    if (!$req) not_found('request');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $a = post('action');
        $c = my_company($u);
        if ($a === 'reply' && post('body') !== '') {
            insert('messages', ['request_id' => $id, 'user_id' => $u['id'], 'body' => post('body'), 'internal' => 0, 'created_at' => now()]);
            $status = in_array($req['status'], ['waiting', 'resolved'], true) ? 'open' : $req['status'];
            update('requests', $id, ['status' => $status, 'updated_at' => now(), 'closed_at' => null] + ($status !== $req['status'] ? ['due_at' => due_at((string) $c['plan'], $req['priority'])] : []));
            log_activity($u['name'] . ' replied', $id);
            if ($alert = cfg('admin_alert_email')) send_mail($alert, 'Re: [' . ref($id) . '] ' . $req['subject'] . ' · ' . $c['name'], "{$u['name']} replied:\n\n" . post('body') . "\n\nOpen: " . abs_url('admin/request', ['id' => $id]), 'request:' . $id);
            flash('Reply sent.');
        } elseif ($a === 'close' && $req['status'] !== 'closed') {
            update('requests', $id, ['status' => 'closed', 'updated_at' => now(), 'closed_at' => now()]);
            log_activity('Closed by ' . $u['name'], $id); flash('Request closed. Thank you!');
        }
        redirect('client/request', ['id' => $id]);
    }
    $project = $req['project_id'] ? one('SELECT name FROM projects WHERE id = ?', [$req['project_id']]) : null;
    $closed = $req['status'] === 'closed';
    $body = '<div class="detail"><div class="stack"><div class="card"><p class="eyebrow">' . h($req['category']) . '</p><h2>' . h($req['subject']) . '</h2><div class="tags">' . prio_badge($req['priority']) . ' ' . status_badge($req['status']) . '</div></div>'
        . thread($req, false)
        . ($closed ? '<div class="callout">This request is closed. Send a new request if you need anything else.</div>'
            : '<form class="card" method="post">' . csrf_field() . '<input type="hidden" name="action" value="reply"><div class="field"><label for="b">Your reply</label><textarea id="b" name="body" required rows="5"></textarea></div><button class="btn primary" type="submit">Send reply</button></form>')
        . '</div><aside class="stack"><div class="card"><dl class="kv"><dt>Reference</dt><dd class="mono">' . ref($id) . '</dd><dt>Status</dt><dd>' . status_badge($req['status']) . '</dd><dt>Priority</dt><dd>' . prio_badge($req['priority']) . '</dd>'
        . ($project ? '<dt>Project</dt><dd>' . h($project['name']) . '</dd>' : '') . '<dt>Sent</dt><dd>' . h(fmt_dt($req['created_at'])) . '</dd><dt>Reply by</dt><dd>' . h(in_array($req['status'], ['resolved', 'closed', 'waiting'], true) ? '—' : fmt_dt($req['due_at'])) . '</dd></dl></div>'
        . (!$closed ? '<form method="post" class="card" onsubmit="return confirm(\'Close this request?\')">' . csrf_field() . '<input type="hidden" name="action" value="close"><p class="small muted">All sorted?</p><button class="btn wide" type="submit">Close request</button></form>' : '')
        . '</aside></div>';
    page('<a class="back" href="' . h(url('client/requests')) . '" aria-label="Back to requests">‹</a> ' . ref($id), $body);
}

function client_projects(): void {
    $u = require_role('client');
    page('Projects', project_cards(all("SELECT * FROM projects WHERE company_id = ? ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'planned' THEN 1 WHEN 'on_hold' THEN 2 ELSE 3 END, created_at DESC", [$u['company_id']])));
}
