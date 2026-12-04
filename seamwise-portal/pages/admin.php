<?php
// Admin portal (Maria): dashboard, requests, clients, projects, leads, emails.
declare(strict_types=1);

function send_invite(int $userId): void {
    $u = one('SELECT u.*, c.name AS company_name FROM users u LEFT JOIN companies c ON c.id = u.company_id WHERE u.id = ?', [$userId]);
    $token = issue_token($userId, 24 * 7);
    send_mail($u['email'], 'Your Seamwise client portal', "Hi " . explode(' ', $u['name'])[0] . ",\n\nYou now have a login for the Seamwise client portal" . ($u['company_name'] ? " for {$u['company_name']}" : '') . ". "
        . "It's where you can see your project progress, send us support requests and keep every reply in one place.\n\nChoose your password here (the link works for 7 days):\n"
        . abs_url('set-password', ['t' => $token]) . "\n\nAfter that, sign in any time at:\n" . abs_url('login') . signature(), 'invite:' . $userId);
}

function admin_dashboard(): void {
    $u = require_role('admin');
    $open = all("SELECT r.*, c.name AS company_name FROM requests r JOIN companies c ON c.id = r.company_id WHERE r.status NOT IN ('resolved','closed') ORDER BY r.due_at");
    $overdue = array_values(array_filter($open, 'is_overdue'));
    $attention = array_values(array_filter($open, fn($r) => is_overdue($r) || $r['status'] === 'new'));
    $leads = all("SELECT * FROM leads WHERE status IN ('new','contacted','call_booked') ORDER BY created_at DESC LIMIT 6");
    $projects = all("SELECT p.*, c.name AS company_name FROM projects p JOIN companies c ON c.id = p.company_id WHERE p.status = 'active' ORDER BY p.due_date IS NULL, p.due_date");
    $stat = fn($n, $l, $route, $cls = '') => '<a class="card stat" href="' . h(url($route)) . '"><div class="n ' . $cls . '">' . $n . '</div><div class="l">' . $l . '</div></a>';
    $body = '<div class="grid g4">' . $stat(count(array_filter($open, fn($r) => $r['status'] === 'new')), 'NEW REQUESTS', 'admin/requests')
        . $stat(count($overdue), 'PAST REPLY TIME', 'admin/requests', count($overdue) ? 'overdue' : '')
        . $stat(tasks_due_count(), 'FOLLOW-UPS DUE', 'admin/tasks', tasks_due_count() ? 'overdue' : '')
        . '<a class="card stat" href="' . h(url('admin/crm')) . '"><div class="n small-n">' . money(pipeline_numbers()['open_value']) . '</div><div class="l">OPEN PIPELINE</div></a></div>';
    $due = crm_tasks('t.done_at IS NULL AND t.due_date <= ?', [today()]);
    $body .= '<div class="grid g2 gap-top"><section><h2>Needs a reply</h2>' . request_rows($attention, 'admin', 'All caught up.') . '</section><section>'
        . ($due ? '<h2>Follow-ups due</h2><div class="card">' . crm_task_list($due, 'admin', 0, true) . '</div><h2 class="gap-top">Active projects</h2>' : '<h2>Active projects</h2>');
    if (!$projects) $body .= '<div class="list"><div class="empty">No active projects.</div></div>';
    else { $body .= '<div class="list">'; foreach ($projects as $p) $body .= '<a class="item" href="' . h(url('admin/client', ['id' => $p['company_id']])) . '#projects"><span class="ref">' . h(STAGES[$p['stage']] ?? $p['stage']) . '</span><span class="t">' . h($p['name']) . '</span><span class="tags"><span class="badge">' . (int) $p['progress'] . '%</span></span><span class="meta">' . h($p['company_name']) . ($p['due_date'] ? ' · due ' . h(fmt_d($p['due_date'])) : '') . '</span><span class="bar"><i style="width:' . (int) $p['progress'] . '%"></i></span></a>'; $body .= '</div>'; }
    $body .= '<h2 class="gap-top">Open leads</h2>';
    if (!$leads) $body .= '<div class="list"><div class="empty">No open leads.</div></div>';
    else { $body .= '<div class="list">'; foreach ($leads as $l) $body .= '<a class="item" href="' . h(url('admin/leads', ['id' => $l['id']])) . '"><span class="ref">' . h(strtoupper(LEAD_STATUSES[$l['status']] ?? $l['status'])) . '</span><span class="t">' . h($l['name']) . ($l['company'] ? ' · ' . h($l['company']) : '') . '</span><span class="tags"></span><span class="meta">' . h($l['service'] ?: 'General enquiry') . ' · ' . h(ago($l['created_at'])) . '</span></a>'; $body .= '</div>'; }
    $body .= '</section></div>';
    page('Hello, ' . h(explode(' ', $u['name'])[0]), $body, '<a class="btn primary" href="' . h(url('admin/clients', ['add' => 1])) . '">' . icon('plus') . '<span class="lbl">Add client</span></a>');
}

function admin_requests(): void {
    require_role('admin');
    $status = (string) ($_GET['status'] ?? 'open');
    $company = (int) ($_GET['company'] ?? 0);
    $search = trim((string) ($_GET['q'] ?? ''));
    $where = []; $args = [];
    if ($status === 'open') $where[] = "r.status NOT IN ('resolved','closed')";
    elseif (isset(REQUEST_STATUSES[$status])) { $where[] = 'r.status = ?'; $args[] = $status; }
    if ($company) { $where[] = 'r.company_id = ?'; $args[] = $company; }
    if ($search !== '') { $where[] = '(r.subject LIKE ? OR c.name LIKE ? OR r.id = ?)'; $args[] = "%$search%"; $args[] = "%$search%"; $args[] = (int) preg_replace('/\D/', '', $search) - 1000; }
    $rows = all('SELECT r.*, c.name AS company_name FROM requests r JOIN companies c ON c.id = r.company_id' . ($where ? ' WHERE ' . implode(' AND ', $where) : '') . ' ORDER BY r.updated_at DESC LIMIT 300', $args);
    usort($rows, fn($a, $b) => [is_overdue($b), $b['updated_at']] <=> [is_overdue($a), $a['updated_at']]);
    $companies = all('SELECT id, name FROM companies ORDER BY name');
    $body = '<form class="filters" method="get"><input type="hidden" name="r" value="admin/requests"><input type="search" name="q" value="' . h($search) . '" placeholder="Search subject, client or SW-number" aria-label="Search">'
        . '<select name="status" aria-label="Status"><option value="open">All open</option><option value="all"' . ($status === 'all' ? ' selected' : '') . '>Everything</option>' . options(REQUEST_STATUSES, $status) . '</select>'
        . '<select name="company" aria-label="Client"><option value="0">All clients</option>' . options(array_column($companies, 'name', 'id'), (string) $company) . '</select><button class="btn" type="submit">Filter</button></form>'
        . '<p class="small muted">' . count($rows) . ' request' . (count($rows) === 1 ? '' : 's') . '</p>' . request_rows($rows, 'admin', 'No requests match.');
    page('Requests', $body);
}

function admin_request(): void {
    $me = require_role('admin');
    $id = (int) ($_GET['id'] ?? 0);
    $req = one('SELECT r.*, c.name AS company_name, c.plan FROM requests r JOIN companies c ON c.id = r.company_id WHERE r.id = ?', [$id]);
    if (!$req) not_found('request');
    $requester = $req['user_id'] ? one('SELECT * FROM users WHERE id = ?', [$req['user_id']]) : null;
    $recipients = $requester && $requester['active'] ? [$requester] : company_contacts((int) $req['company_id']);

    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $action = post('action');
        if ($action === 'reply') {
            $body = post('body');
            $internal = !empty($_POST['internal']);
            if ($body === '') { flash('Write a message first.', 'err'); redirect('admin/request', ['id' => $id]); }
            insert('messages', ['request_id' => $id, 'user_id' => $me['id'], 'body' => $body, 'internal' => $internal ? 1 : 0, 'created_at' => now()]);
            $newStatus = pick(post('status'), REQUEST_STATUSES, $req['status'] === 'new' ? 'open' : $req['status']);
            if ($newStatus !== $req['status']) log_activity('Status changed to ' . REQUEST_STATUSES[$newStatus], $id);
            update('requests', $id, ['status' => $newStatus, 'updated_at' => now(), 'closed_at' => in_array($newStatus, ['resolved', 'closed'], true) ? now() : null]);
            if ($internal) log_activity('Private note added', $id);
            else {
                foreach ($recipients as $c) send_mail($c['email'], 'Re: [' . ref($id) . '] ' . $req['subject'],
                    "Hi " . explode(' ', $c['name'])[0] . ",\n\n$body\n\nStatus: " . REQUEST_STATUSES[$newStatus] . "\nReply or see the full thread in your portal:\n" . abs_url('client/request', ['id' => $id]) . signature(), 'request:' . $id);
                log_activity('Replied to the client', $id);
            }
            flash($internal ? 'Private note saved.' : 'Reply sent to ' . count($recipients) . ' contact' . (count($recipients) === 1 ? '' : 's') . '.');
        } elseif ($action === 'update') {
            $status = pick(post('status'), REQUEST_STATUSES, $req['status']);
            $priority = pick(post('priority'), PRIORITIES, $req['priority']);
            $category = in_array(post('category'), CATEGORIES, true) ? post('category') : $req['category'];
            $projectId = (int) post('project_id') ?: null;
            if ($projectId && !one('SELECT id FROM projects WHERE id = ? AND company_id = ?', [$projectId, $req['company_id']])) $projectId = null;
            $row = ['status' => $status, 'priority' => $priority, 'category' => $category, 'project_id' => $projectId, 'updated_at' => now()];
            if ($priority !== $req['priority']) { $row['due_at'] = due_at((string) $req['plan'], $priority); log_activity('Priority changed to ' . PRIORITIES[$priority], $id); }
            if ($status !== $req['status']) {
                $row['closed_at'] = in_array($status, ['resolved', 'closed'], true) ? now() : null;
                log_activity('Status changed to ' . REQUEST_STATUSES[$status], $id);
                if (!empty($_POST['notify'])) foreach ($recipients as $c) send_mail($c['email'], '[' . ref($id) . '] is now: ' . REQUEST_STATUSES[$status],
                    "Hi " . explode(' ', $c['name'])[0] . ",\n\nYour request " . ref($id) . " \"{$req['subject']}\" is now: " . REQUEST_STATUSES[$status] . ".\n\n" . abs_url('client/request', ['id' => $id]) . signature(), 'request:' . $id);
            }
            update('requests', $id, $row);
            flash('Saved.');
        }
        redirect('admin/request', ['id' => $id]);
    }

    $projects = all('SELECT id, name FROM projects WHERE company_id = ? ORDER BY created_at DESC', [$req['company_id']]);
    $acts = all('SELECT * FROM activity WHERE request_id = ? ORDER BY created_at DESC, id DESC', [$id]);
    $templates = [
        'Acknowledge' => "Thanks for sending this through. I've logged it as " . ref($id) . " and will come back to you " . (PLANS[$req['plan']]['reply'] ?? 'soon') . '.',
        'Need more detail' => "To look into this properly, could you send:\n- a screenshot of what you see\n- roughly when it started\n- which system or automation it is in",
        'Fixed' => "Good news: this is fixed. Please check on your side, and reply here if anything still isn't right. I'll mark it resolved for now.",
        'Scheduled' => "I've scheduled this for [DAY]. I'll update you here once it's done.",
    ];
    $tplJson = h(json_encode($templates));
    $body = '<div class="detail"><div class="stack">'
        . '<div class="card"><p class="eyebrow">' . h($req['company_name']) . ' · ' . h($req['category']) . '</p><h2>' . h($req['subject']) . '</h2><div class="tags">' . prio_badge($req['priority']) . ' ' . status_badge($req['status']) . (is_overdue($req) ? ' <span class="badge p-urgent">Past reply time</span>' : '') . '</div></div>'
        . thread($req, true)
        . '<form class="card" method="post" id="reply">' . csrf_field() . '<input type="hidden" name="action" value="reply">'
        . '<div class="row"><div class="field"><label for="tpl">Quick reply</label><select id="tpl" data-templates="' . $tplJson . '"><option value="">Choose…</option>' . options(array_combine(array_keys($templates), array_keys($templates)), null) . '</select></div>'
        . '<div class="field"><label for="st">Then set status to</label><select id="st" name="status"><option value="">' . ($req['status'] === 'new' ? 'In review' : 'Keep: ' . h(REQUEST_STATUSES[$req['status']])) . '</option>' . options(REQUEST_STATUSES, null) . '</select></div></div>'
        . '<div class="field"><label for="body">Message</label><textarea id="body" name="body" required rows="6"></textarea></div>'
        . '<label class="check"><input type="checkbox" name="internal" value="1"> Private note (the client won\'t see it and no email is sent)</label>'
        . '<p class="small muted">Emails go to: ' . h(implode(', ', array_map(fn($c) => $c['name'] . ' <' . $c['email'] . '>', $recipients)) ?: 'no active contacts') . '</p>'
        . '<button class="btn primary" type="submit">Send</button></form></div>'
        . '<aside class="stack"><form class="card" method="post">' . csrf_field() . '<input type="hidden" name="action" value="update">'
        . '<div class="field"><label for="s2">Status</label><select id="s2" name="status">' . options(REQUEST_STATUSES, $req['status']) . '</select></div>'
        . '<div class="field"><label for="p2">Priority</label><select id="p2" name="priority">' . options(PRIORITIES, $req['priority']) . '</select></div>'
        . '<div class="field"><label for="c2">Type</label><select id="c2" name="category">' . options(CATEGORIES, $req['category'], false) . '</select></div>'
        . '<div class="field"><label for="pr2">Project</label><select id="pr2" name="project_id"><option value="">None</option>' . options(array_column($projects, 'name', 'id'), (string) $req['project_id']) . '</select></div>'
        . '<label class="check"><input type="checkbox" name="notify" value="1" checked> Email the client if the status changes</label>'
        . '<button class="btn primary wide" type="submit">Save</button></form>'
        . '<div class="card"><dl class="kv"><dt>Reference</dt><dd class="mono">' . ref($id) . '</dd><dt>Client</dt><dd><a href="' . h(url('admin/client', ['id' => $req['company_id']])) . '">' . h($req['company_name']) . '</a></dd>'
        . '<dt>Care plan</dt><dd>' . h(PLANS[$req['plan']]['label'] ?? '') . '</dd><dt>From</dt><dd>' . ($requester ? h($requester['name']) . '<br><a href="mailto:' . h($requester['email']) . '">' . h($requester['email']) . '</a>' : '—') . '</dd>'
        . '<dt>Logged</dt><dd>' . h(fmt_dt($req['created_at'])) . '</dd><dt>Reply by</dt><dd class="' . (is_overdue($req) ? 'overdue' : '') . '">' . h(fmt_dt($req['due_at'])) . '</dd></dl></div>'
        . '<div class="card"><h3>Activity</h3><ul class="timeline">';
    foreach ($acts as $a) $body .= '<li>' . h($a['text']) . '<br><span class="small muted">' . h(fmt_dt($a['created_at'])) . '</span></li>';
    $body .= ($acts ? '' : '<li>Nothing yet</li>') . '</ul></div></aside></div>'
        . '<script>document.getElementById("tpl").addEventListener("change",function(){var t=JSON.parse(this.dataset.templates)[this.value];if(t){document.getElementById("body").value=t;if(this.value==="Fixed")document.getElementById("st").value="resolved";}});</script>';
    page('<a class="back" href="' . h(url('admin/requests')) . '" aria-label="Back to requests">‹</a> ' . ref($id), $body);
}

function admin_clients(): void {
    require_role('admin');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $name = post('company'); $email = strtolower(post('email'));
        if ($name === '' || post('contact') === '' || !filter_var($email, FILTER_VALIDATE_EMAIL)) { flash('Fill in the company, contact name and a valid email.', 'err'); redirect('admin/clients', ['add' => 1]); }
        if (one('SELECT id FROM users WHERE email = ?', [$email])) { flash('That email already has a portal login.', 'err'); redirect('admin/clients', ['add' => 1]); }
        $cid = create_client($name, pick(post('plan'), PLANS, 'none'), post('contact'), $email, post('phone'), !empty($_POST['invite']));
        redirect('admin/client', ['id' => $cid]);
    }
    $rows = all("SELECT c.*, (SELECT COUNT(*) FROM requests r WHERE r.company_id = c.id AND r.status NOT IN ('resolved','closed')) AS open_requests,
        (SELECT COUNT(*) FROM projects p WHERE p.company_id = c.id AND p.status = 'active') AS active_projects,
        (SELECT COUNT(*) FROM users u WHERE u.company_id = c.id AND u.active = 1) AS contacts FROM companies c ORDER BY c.name");
    $add = !empty($_GET['add']);
    $body = '<details class="card"' . ($add ? ' open' : '') . '><summary><b>Add a client</b></summary><form method="post" class="gap-top">' . csrf_field()
        . '<div class="row"><div class="field"><label for="co">Company</label><input id="co" name="company" required></div><div class="field"><label for="pl">Care plan</label><select id="pl" name="plan">' . options(array_map(fn($p) => $p['label'], PLANS), 'none') . '</select></div></div>'
        . '<div class="row"><div class="field"><label for="ct">Contact name</label><input id="ct" name="contact" required></div><div class="field"><label for="em">Contact email</label><input id="em" name="email" type="email" required></div><div class="field"><label for="ph">Phone</label><input id="ph" name="phone" type="tel"></div></div>'
        . '<label class="check"><input type="checkbox" name="invite" value="1" checked> Email them a link to set up their portal login</label><button class="btn primary" type="submit">Add client</button></form></details>';
    $body .= '<div class="table-wrap gap-top"><table><thead><tr><th>Client</th><th>Care plan</th><th>Contacts</th><th>Open requests</th><th>Active projects</th></tr></thead><tbody>';
    foreach ($rows as $c) $body .= '<tr><td><a href="' . h(url('admin/client', ['id' => $c['id']])) . '"><b>' . h($c['name']) . '</b></a></td><td>' . h(PLANS[$c['plan']]['label'] ?? $c['plan']) . '</td><td>' . (int) $c['contacts'] . '</td><td>' . (int) $c['open_requests'] . '</td><td>' . (int) $c['active_projects'] . '</td></tr>';
    $body .= ($rows ? '' : '<tr><td colspan="5" class="empty">No clients yet. Add your first one above, or convert a lead.</td></tr>') . '</tbody></table></div>';
    page('Clients', $body);
}

function create_client(string $company, string $plan, string $contact, string $email, string $phone, bool $invite): int {
    $cid = insert('companies', ['name' => $company, 'plan' => $plan, 'phone' => $phone, 'notes' => '', 'created_at' => now()]);
    $uid = insert('users', ['role' => 'client', 'company_id' => $cid, 'name' => $contact, 'email' => strtolower($email), 'phone' => $phone, 'active' => 1, 'created_at' => now()]);
    log_activity('Client added', null, $cid);
    if ($invite) send_invite($uid);
    flash('Client added' . ($invite ? ' and invite emailed to ' . $email : '') . '.');
    return $cid;
}

function admin_client(): void {
    require_role('admin');
    $id = (int) ($_GET['id'] ?? 0);
    $c = one('SELECT * FROM companies WHERE id = ?', [$id]);
    if (!$c) not_found('client');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $a = post('action');
        if ($a === 'company') {
            update('companies', $id, ['name' => post('name') ?: $c['name'], 'plan' => pick(post('plan'), PLANS, $c['plan']), 'phone' => post('phone'), 'notes' => post('notes')]);
            flash('Client saved.');
        } elseif ($a === 'add_contact') {
            $email = strtolower(post('email'));
            if (!filter_var($email, FILTER_VALIDATE_EMAIL) || post('name') === '') flash('Add a name and a valid email.', 'err');
            elseif (one('SELECT id FROM users WHERE email = ?', [$email])) flash('That email already has a portal login.', 'err');
            else { $uid = insert('users', ['role' => 'client', 'company_id' => $id, 'name' => post('name'), 'email' => $email, 'phone' => post('phone'), 'active' => 1, 'created_at' => now()]); if (!empty($_POST['invite'])) send_invite($uid); flash('Contact added.'); }
        } elseif ($a === 'invite' || $a === 'toggle') {
            $u = one("SELECT * FROM users WHERE id = ? AND company_id = ? AND role = 'client'", [(int) post('user_id'), $id]);
            if ($u && $a === 'invite') { send_invite((int) $u['id']); flash('Invite emailed to ' . $u['email'] . '.'); }
            if ($u && $a === 'toggle') { update('users', (int) $u['id'], ['active' => $u['active'] ? 0 : 1]); flash($u['active'] ? 'Login switched off.' : 'Login switched on.'); }
        } elseif ($a === 'project') {
            $pid = (int) post('project_id');
            $row = ['name' => post('name') ?: 'Project', 'stage' => pick(post('stage'), STAGES, 'audit'), 'status' => pick(post('status'), PROJECT_STATUSES, 'planned'),
                'progress' => max(0, min(100, (int) post('progress'))), 'start_date' => post('start_date') ?: null, 'due_date' => post('due_date') ?: null, 'summary' => post('summary'), 'updated_at' => now()];
            if ($pid && one('SELECT id FROM projects WHERE id = ? AND company_id = ?', [$pid, $id])) { update('projects', $pid, $row); flash('Project updated. The client sees this on their Projects page.'); }
            else { insert('projects', $row + ['company_id' => $id, 'created_at' => now()]); flash('Project added.'); }
        } elseif ($a === 'delete_project') {
            q('DELETE FROM projects WHERE id = ? AND company_id = ?', [(int) post('project_id'), $id]); flash('Project deleted.');
        } elseif ($a === 'delete_client' && post('confirm') === $c['name']) {
            q('DELETE FROM companies WHERE id = ?', [$id]); flash('Client deleted.'); redirect('admin/clients');
        }
        redirect('admin/client', ['id' => $id]);
    }
    $contacts = all("SELECT * FROM users WHERE company_id = ? AND role = 'client' ORDER BY name", [$id]);
    $projects = all('SELECT * FROM projects WHERE company_id = ? ORDER BY created_at DESC', [$id]);
    $reqs = all('SELECT r.*, ? AS company_name FROM requests r WHERE r.company_id = ? ORDER BY r.updated_at DESC LIMIT 50', [$c['name'], $id]);
    $editId = (int) ($_GET['project'] ?? 0);
    $pform = function (?array $p) use ($id) {
        $p ??= ['id' => 0, 'name' => '', 'stage' => 'audit', 'status' => 'planned', 'progress' => 0, 'start_date' => '', 'due_date' => '', 'summary' => ''];
        return '<form method="post" class="pform">' . csrf_field() . '<input type="hidden" name="action" value="project"><input type="hidden" name="project_id" value="' . (int) $p['id'] . '">'
            . '<div class="row"><div class="field"><label>Name</label><input name="name" value="' . h($p['name']) . '" required placeholder="e.g. CRM + Xero integration"></div><div class="field"><label>Stage</label><select name="stage">' . options(STAGES, $p['stage']) . '</select></div><div class="field"><label>Status</label><select name="status">' . options(PROJECT_STATUSES, $p['status']) . '</select></div></div>'
            . '<div class="row"><div class="field"><label>Progress %</label><input name="progress" type="number" min="0" max="100" value="' . (int) $p['progress'] . '"></div><div class="field"><label>Start</label><input name="start_date" type="date" value="' . h($p['start_date']) . '"></div><div class="field"><label>Due</label><input name="due_date" type="date" value="' . h($p['due_date']) . '"></div></div>'
            . '<div class="field"><label>Update for the client (they see this)</label><textarea name="summary" rows="3">' . h($p['summary']) . '</textarea></div><button class="btn primary" type="submit">' . ($p['id'] ? 'Save project' : 'Add project') . '</button></form>';
    };
    $body = '<div class="detail"><div class="stack"><section id="projects"><h2>Projects</h2>';
    foreach ($projects as $p) {
        $body .= '<div class="card project"><div class="phead"><div><p class="eyebrow">' . h(STAGES[$p['stage']] ?? '') . ' · ' . h(PROJECT_STATUSES[$p['status']] ?? '') . '</p><h3>' . h($p['name']) . '</h3></div><b class="pct">' . (int) $p['progress'] . '%</b></div><div class="bar"><i style="width:' . (int) $p['progress'] . '%"></i></div>'
            . '<p class="small muted">' . ($p['start_date'] ? 'Started ' . h(fmt_d($p['start_date'])) : '') . ($p['due_date'] ? ' · due ' . h(fmt_d($p['due_date'])) : '') . ' · updated ' . h(ago($p['updated_at'])) . '</p>'
            . ($editId === (int) $p['id'] ? $pform($p) . '<form method="post" class="inline gap-top" onsubmit="return confirm(\'Delete this project?\')">' . csrf_field() . '<input type="hidden" name="action" value="delete_project"><input type="hidden" name="project_id" value="' . (int) $p['id'] . '"><button class="btn sm danger" type="submit">Delete project</button></form>'
               : ($p['summary'] ? '<p class="pre">' . nl2br(h($p['summary'])) . '</p>' : '') . '<a class="btn sm" href="' . h(url('admin/client', ['id' => $id, 'project' => $p['id']])) . '#projects">Edit</a>') . '</div>';
    }
    $body .= '<details class="card"' . (!$projects ? ' open' : '') . '><summary><b>Add a project</b></summary>' . $pform(null) . '</details></section>'
        . '<section><h2>Requests</h2>' . request_rows($reqs, 'admin', 'No requests from this client yet.') . '</section>' . crm_company_section($c) . '</div>'
        . '<aside class="stack"><form class="card" method="post">' . csrf_field() . '<input type="hidden" name="action" value="company">'
        . '<div class="field"><label for="cn">Company</label><input id="cn" name="name" value="' . h($c['name']) . '" required></div>'
        . '<div class="field"><label for="cp">Care plan</label><select id="cp" name="plan">' . options(array_map(fn($p) => $p['label'], PLANS), $c['plan']) . '</select></div>'
        . '<div class="field"><label for="cph">Phone</label><input id="cph" name="phone" value="' . h($c['phone']) . '"></div>'
        . '<div class="field"><label for="cno">Private notes</label><textarea id="cno" name="notes" rows="4">' . h($c['notes']) . '</textarea></div><button class="btn primary wide" type="submit">Save</button></form>'
        . '<div class="card"><h3>Portal logins</h3>';
    foreach ($contacts as $u) {
        $state = !$u['active'] ? 'switched off' : ($u['password_hash'] ? 'last in ' . ago($u['last_login']) : 'invite not accepted yet');
        $body .= '<div class="contact"><div><b>' . h($u['name']) . '</b><br><a class="small" href="mailto:' . h($u['email']) . '">' . h($u['email']) . '</a><br><span class="small muted">' . h($state) . '</span></div><div class="btns">'
            . '<form method="post">' . csrf_field() . '<input type="hidden" name="action" value="invite"><input type="hidden" name="user_id" value="' . (int) $u['id'] . '"><button class="btn sm" type="submit">' . ($u['password_hash'] ? 'Send reset link' : 'Resend invite') . '</button></form>'
            . '<form method="post">' . csrf_field() . '<input type="hidden" name="action" value="toggle"><input type="hidden" name="user_id" value="' . (int) $u['id'] . '"><button class="btn sm" type="submit">' . ($u['active'] ? 'Switch off' : 'Switch on') . '</button></form></div></div>';
    }
    $body .= '<details class="gap-top"><summary>Add another contact</summary><form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="action" value="add_contact">'
        . '<div class="field"><label>Name</label><input name="name" required></div><div class="field"><label>Email</label><input name="email" type="email" required></div><div class="field"><label>Phone</label><input name="phone"></div>'
        . '<label class="check"><input type="checkbox" name="invite" value="1" checked> Email them an invite</label><button class="btn" type="submit">Add contact</button></form></details></div>'
        . '<details class="card"><summary class="small">Delete this client</summary><form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="action" value="delete_client"><p class="small">This deletes the client, their logins, projects and requests. Type <b>' . h($c['name']) . '</b> to confirm.</p><input name="confirm" required><button class="btn danger gap-top" type="submit">Delete for good</button></form></details>'
        . '</aside></div>';
    page('<a class="back" href="' . h(url('admin/clients')) . '" aria-label="Back to clients">‹</a> ' . h($c['name']), $body);
}

function admin_leads(): void {
    require_role('admin');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $lead = one('SELECT * FROM leads WHERE id = ?', [(int) post('id')]);
        if (!$lead) not_found('lead');
        if (post('action') === 'convert') {
            if (one('SELECT id FROM users WHERE email = ?', [$lead['email']])) { flash('That email already has a portal login.', 'err'); redirect('admin/leads', ['id' => $lead['id']]); }
            $cid = create_client($lead['company'] ?: $lead['name'], 'none', $lead['name'], $lead['email'], (string) $lead['phone'], !empty($_POST['invite']));
            update('leads', (int) $lead['id'], ['status' => 'won', 'company_id' => $cid]);
            crm_link_lead_to_company((int) $lead['id'], $cid);
            redirect('admin/client', ['id' => $cid]);
        }
        update('leads', (int) $lead['id'], ['status' => pick(post('status'), LEAD_STATUSES, $lead['status']), 'notes' => post('notes')]);
        flash('Lead saved.');
        redirect('admin/leads', ['id' => $lead['id']]);
    }
    $filter = (string) ($_GET['status'] ?? 'open');
    $rows = $filter === 'open' ? all("SELECT * FROM leads WHERE status NOT IN ('won','lost') ORDER BY created_at DESC")
        : (isset(LEAD_STATUSES[$filter]) ? all('SELECT * FROM leads WHERE status = ? ORDER BY created_at DESC', [$filter]) : all('SELECT * FROM leads ORDER BY created_at DESC LIMIT 500'));
    $openId = (int) ($_GET['id'] ?? 0);
    $body = crm_tabs('admin/leads') . '<p class="muted small">Enquiries from the contact form and Health Check on seamwise.co.za land here.</p><form class="filters" method="get"><input type="hidden" name="r" value="admin/leads"><select name="status" aria-label="Show" onchange="this.form.submit()"><option value="open">Open leads</option><option value="all"' . ($filter === 'all' ? ' selected' : '') . '>All</option>' . options(LEAD_STATUSES, $filter) . '</select><noscript><button class="btn">Show</button></noscript></form><div class="stack">';
    foreach ($rows as $l) {
        $body .= '<details class="card lead" id="lead' . (int) $l['id'] . '"' . ($openId === (int) $l['id'] ? ' open' : '') . '><summary><span class="badge l-' . h($l['status']) . '">' . h(LEAD_STATUSES[$l['status']] ?? $l['status']) . '</span> <b>' . h($l['name']) . '</b>' . ($l['company'] ? ' · ' . h($l['company']) : '') . ' <span class="muted small">· ' . h($l['service'] ?: 'General') . ' · ' . h(ago($l['created_at'])) . ' · ' . h($l['source']) . '</span></summary>'
            . '<dl class="kv gap-top"><dt>Email</dt><dd><a href="mailto:' . h($l['email']) . '">' . h($l['email']) . '</a></dd>' . ($l['phone'] ? '<dt>Phone</dt><dd><a href="tel:' . h($l['phone']) . '">' . h($l['phone']) . '</a> · <a href="https://wa.me/' . h(preg_replace('/\D/', '', preg_replace('/^0/', '27', (string) $l['phone']))) . '">WhatsApp</a></dd>' : '') . '<dt>Received</dt><dd>' . h(fmt_dt($l['created_at'])) . '</dd></dl>'
            . ($l['message'] ? '<p class="pre">' . nl2br(h($l['message'])) . '</p>' : '')
            . '<form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="id" value="' . (int) $l['id'] . '"><div class="row"><div class="field"><label>Status</label><select name="status">' . options(LEAD_STATUSES, $l['status']) . '</select></div></div>'
            . '<div class="field"><label>Notes</label><textarea name="notes" rows="2">' . h($l['notes']) . '</textarea></div><button class="btn" type="submit">Save</button></form>'
            . crm_lead_actions($l)
            . ($l['company_id'] ? '<p class="gap-top"><a href="' . h(url('admin/client', ['id' => $l['company_id']])) . '">Open client →</a></p>'
               : '<form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="id" value="' . (int) $l['id'] . '"><input type="hidden" name="action" value="convert"><label class="check"><input type="checkbox" name="invite" value="1" checked> Email them a portal invite</label><button class="btn primary" type="submit">Turn into a client</button></form>')
            . '</details>';
    }
    $body .= ($rows ? '' : '<div class="card empty">No leads here.</div>') . '</div>';
    page('Leads', $body, '<a class="btn primary" href="' . h(url('admin/crm', ['add' => 1])) . '#add">' . icon('plus') . '<span class="lbl">New deal</span></a>');
}

function admin_emails(): void {
    require_role('admin');
    $rows = all('SELECT * FROM emails ORDER BY created_at DESC, id DESC LIMIT 200');
    $body = (cfg('mail_mode') !== 'mail' ? '<div class="callout">Test mode: emails are saved here but not sent. Set <span class="mono">mail_mode</span> to <span class="mono">mail</span> in config.php on the live site.</div>' : '')
        . '<div class="stack gap-top">';
    foreach ($rows as $e) $body .= '<details class="card"><summary><span class="badge' . ($e['status'] === 'failed' ? ' p-urgent' : '') . '">' . h($e['status']) . '</span> <b>' . h($e['subject']) . '</b> <span class="muted small">→ ' . h($e['to_email']) . ' · ' . h(fmt_dt($e['created_at'])) . '</span></summary><p class="pre gap-top">' . nl2br(h($e['body'])) . '</p></details>';
    $body .= ($rows ? '' : '<div class="card empty">No emails yet.</div>') . '</div>';
    page('Emails', $body);
}

function admin_api(): void {
    require_role('admin');
    $newKey = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        if (post('action') === 'create') {
            $newKey = 'sw_' . bin2hex(random_bytes(24));
            insert('api_keys', ['name' => mb_substr(post('name') ?: 'Automation', 0, 80), 'key_hash' => hash('sha256', $newKey), 'key_hint' => substr($newKey, 0, 7) . '…' . substr($newKey, -4), 'created_at' => now()]);
            $_SESSION['new_api_key'] = $newKey;
            flash('Key created. Copy it now: it is shown only once.');
        } elseif (post('action') === 'revoke') {
            q('UPDATE api_keys SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL', [now(), (int) post('id')]);
            flash('Key revoked. Anything using it stops working straight away.');
        }
        redirect('admin/api');
    }
    $newKey = $_SESSION['new_api_key'] ?? ''; unset($_SESSION['new_api_key']);
    $keys = all('SELECT * FROM api_keys ORDER BY revoked_at IS NOT NULL, id DESC');
    $base = rtrim((string) cfg('base_url'), '/') . '/api.php';
    $body = ($newKey ? '<div class="card newkey"><p class="eyebrow">YOUR NEW API KEY · SHOWN ONCE</p><p><code class="mono big" id="newkey">' . h($newKey) . '</code></p><button class="btn sm" type="button" onclick="navigator.clipboard.writeText(document.getElementById(\'newkey\').textContent);this.textContent=\'Copied\'">Copy</button><p class="small muted gap-top">Paste it into n8n, Make or Zapier as a header: <span class="mono">Authorization: Bearer ' . h($newKey) . '</span>. Keep it secret, like a password.</p></div>' : '')
        . '<div class="detail"><div class="stack"><div class="card"><h2>What the API does</h2><p class="muted">It lets your automation tools work with the portal: send new leads in from anywhere, work with your pipeline and follow-ups, create clients, update project progress, and open or update support requests.</p>'
        . '<div class="table-wrap"><table><thead><tr><th>Call</th><th>What it does</th></tr></thead><tbody>';
    $eps = [['GET', 'ping', 'Check the key works'], ['GET', 'leads&status=new', 'List leads (filters: status, since=2026-12-01)'], ['POST', 'leads', 'Add a lead {name, email, company, phone, service, message, source}'],
        ['PATCH', 'leads&id=5', 'Update a lead {status, notes}'], ['GET', 'clients', 'List clients'], ['GET', 'clients&id=2', 'One client with contacts and projects'],
        ['POST', 'clients', 'Add a client {company, contact, email, phone, plan, invite: true}'], ['GET', 'projects&client_id=2', 'List projects'], ['POST', 'projects', 'Add a project {client_id, name, stage, status, progress, due_date, summary}'],
        ['PATCH', 'projects&id=3', 'Update a project {progress, status, stage, summary, due_date}'], ['GET', 'requests&status=open', 'List support requests (status: open, all, new, …)'],
        ['GET', 'requests&id=7', 'One request with its messages'], ['POST', 'requests', 'Open a request {client_id, subject, details, priority, category}'],
        ['PATCH', 'requests&id=7', 'Update a request {status, priority}'], ['POST', 'notes', 'Private note on a request {request_id, body}'],
        ['GET', 'deals&stage=open', 'CRM pipeline (stage: open, all, won, lost, proposal, …) with totals'], ['GET', 'deals&id=4', 'One deal with its history and follow-ups'],
        ['POST', 'deals', 'Add a deal {title, value, stage, client_id, lead_id, company, contact_name, contact_email, expected_close, next_step}'],
        ['PATCH', 'deals&id=4', 'Update a deal {stage, lost_reason, value, expected_close, next_step, …}'], ['GET', 'tasks&due=today', 'Follow-ups (due: open, today, done, all)'],
        ['POST', 'tasks', 'Add a follow-up {title, due_date, deal_id or client_id or lead_id}'], ['PATCH', 'tasks&id=9', 'Tick off a follow-up {done: true}'],
        ['POST', 'history', 'Log a call, meeting, email or note {kind, body, deal_id or client_id or lead_id}']];
    foreach ($eps as [$m, $p, $d]) $body .= '<tr><td class="mono nowrap"><b>' . $m . '</b> ?r=' . h($p) . '</td><td>' . h($d) . '</td></tr>';
    $body .= '</tbody></table></div><h3 class="gap-top">Try it</h3><pre class="code">curl -H "Authorization: Bearer YOUR_KEY" \\\n  "' . h($base) . '?r=ping"\n\ncurl -X POST -H "Authorization: Bearer YOUR_KEY" \\\n  -H "Content-Type: application/json" \\\n  -d \'{"name":"Sam","email":"sam@example.com","message":"Hi"}\' \\\n  "' . h($base) . '?r=leads"</pre>'
        . '<p class="small muted">If your tool can\'t send PATCH, send POST with the header <span class="mono">X-HTTP-Method-Override: PATCH</span>. Everything is JSON. Errors come back as {"error": "…"} with a 4xx status.</p></div></div>'
        . '<aside class="stack"><form class="card" method="post">' . csrf_field() . '<input type="hidden" name="action" value="create"><h3>Create a key</h3><div class="field"><label for="kn">Name (where it will be used)</label><input id="kn" name="name" placeholder="e.g. n8n, Make, HubSpot" required maxlength="80"></div><button class="btn primary wide" type="submit">Create key</button><p class="small muted gap-top">Use a separate key for each tool, so you can switch one off without breaking the others.</p></form>'
        . '<div class="card"><h3>Your keys</h3>';
    foreach ($keys as $k) $body .= '<div class="contact"><div><b>' . h($k['name']) . '</b><br><span class="mono small">' . h($k['key_hint']) . '</span><br><span class="small muted">' . ($k['revoked_at'] ? 'revoked ' . h(fmt_d($k['revoked_at'])) : 'last used ' . h($k['last_used'] ? ago($k['last_used']) : 'never')) . '</span></div>'
        . (!$k['revoked_at'] ? '<form method="post" onsubmit="return confirm(\'Revoke this key? Tools using it will stop working.\')">' . csrf_field() . '<input type="hidden" name="action" value="revoke"><input type="hidden" name="id" value="' . (int) $k['id'] . '"><button class="btn sm danger" type="submit">Revoke</button></form>' : '') . '</div>';
    $body .= ($keys ? '' : '<p class="small muted">No keys yet.</p>') . '</div></aside></div>';
    page('API', $body);
}
