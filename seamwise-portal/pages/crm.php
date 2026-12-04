<?php
// CRM (admin only): pipeline board, deal pages, follow-ups and contact history.
declare(strict_types=1);

/* ---------------- shared pieces ---------------- */

function crm_tabs(string $on): string {
    $counts = ['admin/leads' => (int) val("SELECT COUNT(*) FROM leads WHERE status = 'new'"), 'admin/tasks' => tasks_due_count()];
    $o = '<nav class="seg crm-tabs" aria-label="CRM">';
    foreach (['admin/crm' => 'Pipeline', 'admin/leads' => 'Leads', 'admin/tasks' => 'Follow-ups'] as $r => $label) {
        $n = $counts[$r] ?? 0;
        $o .= '<a href="' . h(url($r)) . '"' . ($on === $r ? ' class="on" aria-current="page"' : '') . '>' . h($label) . ($n ? ' <b class="cnt">' . $n . '</b>' : '') . '</a>';
    }
    return $o . '</nav>';
}

/** Hidden fields every CRM form carries: what it is linked to, and which page to return to. */
function crm_hidden(array $links, string $backR, int $backId): string {
    $o = csrf_field();
    foreach ($links as $k => $v) if ($v) $o .= '<input type="hidden" name="' . h($k) . '" value="' . (int) $v . '">';
    return $o . '<input type="hidden" name="back_r" value="' . h($backR) . '"><input type="hidden" name="back_id" value="' . $backId . '">';
}

function crm_log_form(array $links, string $backR, int $backId): string {
    return '<form method="post" action="' . h(url('admin/crm-log')) . '" class="card">' . crm_hidden($links, $backR, $backId) . '<input type="hidden" name="action" value="log"><h3>Log a call, meeting or note</h3>'
        . '<div class="row"><div class="field"><label for="lk' . $backId . '">Type</label><select id="lk' . $backId . '" name="kind">' . options(INTERACTION_KINDS, 'call') . '</select></div></div>'
        . '<div class="field"><label for="lb' . $backId . '">What happened</label><textarea id="lb' . $backId . '" name="body" rows="3" placeholder="e.g. Call with Lerato: they retype every delivery note into Sage. Wants a quote by Friday."></textarea></div>'
        . '<div class="row"><div class="field"><label for="lt' . $backId . '">Follow-up (optional)</label><input id="lt' . $backId . '" name="task_title" maxlength="200" placeholder="e.g. Send proposal"></div>'
        . '<div class="field"><label for="ld' . $backId . '">On</label><input id="ld' . $backId . '" type="date" name="task_due" value="' . h(date('Y-m-d', strtotime('+2 weekdays'))) . '"></div></div>'
        . '<button class="btn primary" type="submit">Save</button></form>';
}

function crm_email_form(array $links, array $to, string $subject, string $backR, int $backId): string {
    if (!$to) return '';
    $first = explode(' ', (string) reset($to))[0];
    return '<details class="card"><summary><b>Send an email</b></summary><form method="post" action="' . h(url('admin/crm-log')) . '" class="gap-top">' . crm_hidden($links, $backR, $backId) . '<input type="hidden" name="action" value="email">'
        . '<div class="field"><label for="et' . $backId . '">To</label><select id="et' . $backId . '" name="to">' . implode('', array_map(fn($e, $n) => '<option value="' . h($e) . '">' . h($n . ' <' . $e . '>') . '</option>', array_keys($to), $to)) . '</select></div>'
        . '<div class="field"><label for="es' . $backId . '">Subject</label><input id="es' . $backId . '" name="subject" required maxlength="200" value="' . h($subject) . '"></div>'
        . '<div class="field"><label for="eb' . $backId . '">Message</label><textarea id="eb' . $backId . '" name="body" rows="7" required>' . h("Hi $first,\n\n") . '</textarea></div>'
        . '<p class="small muted">Your signature is added at the end. A copy is kept in the history below and on the Emails page.</p><button class="btn primary" type="submit">Send email</button></form></details>';
}

function crm_history(string $col, int $id, bool $showDeal = false): string {
    if (!in_array($col, ['deal_id', 'company_id', 'lead_id'], true)) return '';
    $rows = all("SELECT i.*, u.name AS author, d.title AS deal_title FROM interactions i LEFT JOIN users u ON u.id = i.user_id LEFT JOIN deals d ON d.id = i.deal_id WHERE i.$col = ? ORDER BY i.created_at DESC, i.id DESC LIMIT 200", [$id]);
    if (!$rows) return '<div class="card empty">Nothing logged yet. Calls, meetings, notes and emails you log appear here.</div>';
    $o = '<ol class="hist">';
    foreach ($rows as $i) {
        $who = $i['author'] ?: ($i['via'] ?: 'Automation');
        $o .= '<li class="k-' . h($i['kind']) . '"><header><span class="badge">' . h(INTERACTION_KINDS[$i['kind']] ?? 'Update') . '</span><span class="muted">' . h($who) . ' · ' . h(fmt_dt($i['created_at'])) . '</span>'
            . ($showDeal && $i['deal_title'] ? '<span class="muted">· <a href="' . h(url('admin/deal', ['id' => $i['deal_id']])) . '">' . h($i['deal_title']) . '</a></span>' : '') . '</header>'
            . '<div class="body">' . nl2br(h($i['body'])) . '</div></li>';
    }
    return $o . '</ol>';
}

function crm_tasks(string $where, array $args = [], string $order = 't.due_date, t.id'): array {
    return all("SELECT t.*, d.title AS deal_title, c.name AS company_name, l.name AS lead_name FROM tasks t LEFT JOIN deals d ON d.id = t.deal_id
        LEFT JOIN companies c ON c.id = t.company_id LEFT JOIN leads l ON l.id = t.lead_id WHERE $where ORDER BY $order", $args);
}

function due_label(string $date): string {
    $days = (int) round((strtotime($date) - strtotime(today())) / 86400);
    return match (true) { $days < 0 => 'overdue · ' . fmt_d($date), $days === 0 => 'today', $days === 1 => 'tomorrow', default => fmt_d($date) };
}

function crm_task_list(array $tasks, string $backR, int $backId, bool $showLinks, string $empty = 'No follow-ups.'): string {
    if (!$tasks) return '<p class="small muted">' . h($empty) . '</p>';
    $o = '<div class="tasks">';
    foreach ($tasks as $t) {
        $done = (bool) $t['done_at'];
        $link = '';
        if ($showLinks) {
            if ($t['deal_id']) $link = '<a href="' . h(url('admin/deal', ['id' => $t['deal_id']])) . '">' . h($t['deal_title']) . '</a>';
            elseif ($t['company_id']) $link = '<a href="' . h(url('admin/client', ['id' => $t['company_id']])) . '">' . h($t['company_name']) . '</a>';
            elseif ($t['lead_id']) $link = '<a href="' . h(url('admin/leads', ['id' => $t['lead_id'], 'status' => 'all'])) . '#lead' . (int) $t['lead_id'] . '">' . h($t['lead_name']) . '</a>';
        }
        $o .= '<div class="task' . ($done ? ' done' : ($t['due_date'] < today() ? ' late' : '')) . '"><form method="post" action="' . h(url('admin/crm-log')) . '">' . crm_hidden([], $backR, $backId)
            . '<input type="hidden" name="action" value="' . ($done ? 'undo' : 'done') . '"><input type="hidden" name="task_id" value="' . (int) $t['id'] . '">'
            . '<button class="tick" type="submit" aria-label="' . h(($done ? 'Mark not done: ' : 'Mark done: ') . $t['title']) . '" title="' . ($done ? 'Undo' : 'Mark done') . '">' . ($done ? '✓' : '') . '</button></form>'
            . '<div class="tt"><b>' . h($t['title']) . '</b><span class="small muted"><span class="when">' . h($done ? 'done ' . ago($t['done_at']) : due_label($t['due_date'])) . '</span>' . ($link ? ' · ' . $link : '') . '</span></div></div>';
    }
    return $o . '</div>';
}

/** Deal fields from a submitted form (new deal or edit). */
function deal_row_from_post(): array {
    $cid = (int) post('company_id');
    $cid = $cid && one('SELECT id FROM companies WHERE id = ?', [$cid]) ? $cid : null;
    $row = ['title' => mb_substr(post('title'), 0, 200), 'company_id' => $cid, 'org_name' => mb_substr(post('org_name'), 0, 160), 'contact_name' => mb_substr(post('contact_name'), 0, 120),
        'contact_email' => strtolower(mb_substr(post('contact_email'), 0, 200)), 'contact_phone' => mb_substr(post('contact_phone'), 0, 40), 'service' => in_array(post('service'), SERVICES, true) ? post('service') : '',
        'value' => parse_money(post('value')), 'expected_close' => is_iso_date(post('expected_close')) ? post('expected_close') : null, 'next_step' => mb_substr(post('next_step'), 0, 255), 'notes' => post('notes'), 'updated_at' => now()];
    if ($cid) {
        $row['org_name'] = $row['org_name'] ?: (string) val('SELECT name FROM companies WHERE id = ?', [$cid]);
        if ($row['contact_name'] === '' && ($u = company_contacts($cid)[0] ?? null)) { $row['contact_name'] = $u['name']; $row['contact_email'] = $row['contact_email'] ?: $u['email']; $row['contact_phone'] = $row['contact_phone'] ?: (string) $u['phone']; }
    }
    return $row;
}

function deal_fields(array $d, bool $withStage): string {
    $clients = ['' => 'Not a client yet'] + array_column(all('SELECT id, name FROM companies ORDER BY name'), 'name', 'id');
    return '<div class="field"><label>Deal name</label><input name="title" required maxlength="200" value="' . h($d['title']) . '" placeholder="e.g. Sage automation for Dlamini Logistics"></div>'
        . '<div class="row"><div class="field"><label>Value (R)</label><input name="value" inputmode="numeric" value="' . ($d['value'] ? (int) $d['value'] : '') . '" placeholder="30000"></div>'
        . ($withStage ? '<div class="field"><label>Stage</label><select name="stage">' . options(array_intersect_key(DEAL_STAGES, array_flip(OPEN_DEAL_STAGES)), $d['stage']) . '</select></div>' : '')
        . '<div class="field"><label>Expected to close</label><input type="date" name="expected_close" value="' . h($d['expected_close']) . '"></div></div>'
        . '<div class="field"><label>Service</label><select name="service"><option value="">—</option>' . options(SERVICES, $d['service'], false) . '</select></div>'
        . '<div class="field"><label>Next step</label><input name="next_step" maxlength="255" value="' . h($d['next_step']) . '" placeholder="e.g. Discovery call Tuesday 10:00"></div>'
        . '<div class="row"><div class="field"><label>Existing client</label><select name="company_id">' . options($clients, (string) ($d['company_id'] ?? '')) . '</select></div>'
        . '<div class="field"><label>Company (if not a client)</label><input name="org_name" maxlength="160" value="' . h($d['org_name']) . '"></div></div>'
        . '<div class="row"><div class="field"><label>Contact name</label><input name="contact_name" maxlength="120" value="' . h($d['contact_name']) . '"></div>'
        . '<div class="field"><label>Contact email</label><input type="email" name="contact_email" maxlength="200" value="' . h($d['contact_email']) . '"></div>'
        . '<div class="field"><label>Phone</label><input type="tel" name="contact_phone" maxlength="40" value="' . h($d['contact_phone']) . '"></div></div>'
        . '<div class="field"><label>Private notes</label><textarea name="notes" rows="3">' . h($d['notes']) . '</textarea></div>';
}

function wa_link(string $phone): string { return 'https://wa.me/' . preg_replace('/\D/', '', preg_replace('/^0/', '27', $phone)); }

/* ---------------- pipeline ---------------- */

function admin_crm(): void {
    require_role('admin');
    if (($_GET['export'] ?? '') === 'csv') crm_export();
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $a = post('action');
        if ($a === 'move') {
            $d = find_deal((int) post('id'));
            if ($d && isset(DEAL_STAGES[post('stage')])) { set_deal_stage($d, post('stage'), post('lost_reason')); flash('“' . $d['title'] . '” moved to ' . DEAL_STAGES[post('stage')] . '.'); }
            if (post('js') !== '') { http_response_code(204); exit; }
            redirect('admin/crm');
        }
        if ($a === 'from_lead') {
            $l = one('SELECT * FROM leads WHERE id = ?', [(int) post('lead_id')]) ?? not_found('lead');
            if ($existing = val('SELECT id FROM deals WHERE lead_id = ? ORDER BY id DESC', [$l['id']])) redirect('admin/deal', ['id' => $existing]);
            $id = insert('deals', ['title' => mb_substr(($l['service'] && !str_starts_with($l['service'], 'Not sure') ? $l['service'] : 'New project') . ' · ' . ($l['company'] ?: $l['name']), 0, 200),
                'company_id' => $l['company_id'], 'lead_id' => $l['id'], 'org_name' => $l['company'], 'contact_name' => $l['name'], 'contact_email' => $l['email'], 'contact_phone' => $l['phone'],
                'service' => in_array($l['service'], SERVICES, true) ? $l['service'] : '', 'value' => 0, 'stage' => 'lead', 'next_step' => 'Book a discovery call', 'notes' => '', 'created_at' => now(), 'updated_at' => now()]);
            log_interaction('stage', 'Added to the pipeline from a ' . $l['source'] . ' enquiry (' . fmt_d($l['created_at']) . ').', crm_links($id, null, null));
            if ($l['status'] === 'new') update('leads', (int) $l['id'], ['status' => 'contacted']);
            flash('Deal created. Add its value and next step.');
            redirect('admin/deal', ['id' => $id]);
        }
        if ($a === 'create') {
            $row = deal_row_from_post();
            if ($row['title'] === '') { flash('Give the deal a name.', 'err'); redirect('admin/crm', ['add' => 1]); }
            $id = insert('deals', $row + ['stage' => pick(post('stage'), array_flip(OPEN_DEAL_STAGES), 'lead'), 'created_at' => now()]);
            log_interaction('stage', 'Deal created in ' . DEAL_STAGES[(string) val('SELECT stage FROM deals WHERE id = ?', [$id])] . '.', crm_links($id, null, null));
            flash('Deal added.');
            redirect('admin/deal', ['id' => $id]);
        }
        redirect('admin/crm');
    }

    $deals = all("SELECT d.*, c.name AS company_name, (SELECT MIN(t.due_date) FROM tasks t WHERE t.deal_id = d.id AND t.done_at IS NULL) AS next_task
        FROM deals d LEFT JOIN companies c ON c.id = d.company_id WHERE d.stage IN ('lead','discovery','proposal','negotiation') ORDER BY d.expected_close IS NULL, d.expected_close, d.id DESC");
    $closed = all("SELECT d.*, c.name AS company_name FROM deals d LEFT JOIN companies c ON c.id = d.company_id WHERE d.stage IN ('won','lost') AND d.closed_at >= ? ORDER BY d.closed_at DESC", [date('Y-m-d H:i:s', strtotime('-60 days'))]);
    $n = pipeline_numbers();
    $stat = fn($v, $l) => '<div class="card stat"><div class="n small-n">' . $v . '</div><div class="l">' . $l . '</div></div>';
    $body = crm_tabs('admin/crm') . '<div class="grid g4">' . $stat(money($n['open_value']), 'OPEN PIPELINE · ' . $n['open_count'] . ' DEAL' . ($n['open_count'] === 1 ? '' : 'S'))
        . $stat(money($n['forecast']), 'LIKELY TO CLOSE') . $stat(money($n['won_month']), 'WON THIS MONTH') . $stat($n['win_rate'] === null ? '—' : $n['win_rate'] . '%', 'WIN RATE · 90 DAYS') . '</div>';

    $prefill = ['title' => '', 'value' => 0, 'stage' => 'lead', 'expected_close' => '', 'service' => '', 'next_step' => '', 'company_id' => (int) ($_GET['company_id'] ?? 0) ?: '', 'org_name' => '', 'contact_name' => '', 'contact_email' => '', 'contact_phone' => '', 'notes' => ''];
    $body .= '<details class="card gap-top" id="add"' . (!empty($_GET['add']) || (!$deals && !$closed) ? ' open' : '') . '><summary><b>New deal</b></summary><form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="action" value="create">'
        . deal_fields($prefill, true) . '<button class="btn primary" type="submit">Add deal</button></form></details>';

    $body .= '<p class="small muted gap-top board-hint">Drag a deal to another column to move it (on a phone, open the deal and tap its stage). Website enquiries arrive under <a href="' . h(url('admin/leads')) . '">Leads</a>; press “Add to pipeline” on one to start a deal.</p>'
        . '<div class="board" data-move="' . h(url('admin/crm')) . '" data-csrf="' . h(csrf_token()) . '">';
    foreach (OPEN_DEAL_STAGES as $st) {
        $col = array_values(array_filter($deals, fn($d) => $d['stage'] === $st));
        $body .= '<section class="col" data-stage="' . $st . '" aria-label="' . h(DEAL_STAGES[$st]) . '"><header><b>' . h(DEAL_STAGES[$st]) . '</b><span class="small muted">' . count($col) . ' · ' . money(array_sum(array_column($col, 'value'))) . ' · ' . DEAL_ODDS[$st] . '% likely</span></header><div class="cards">';
        foreach ($col as $d) {
            $late = $d['expected_close'] && $d['expected_close'] < today();
            $body .= '<a class="deal" draggable="true" data-id="' . (int) $d['id'] . '" href="' . h(url('admin/deal', ['id' => $d['id']])) . '"><b>' . h($d['title']) . '</b>'
                . (deal_party($d) ? '<span class="small muted">' . h(deal_party($d)) . '</span>' : '')
                . '<span class="dv"><b>' . money($d['value']) . '</b>' . ($d['expected_close'] ? '<span class="' . ($late ? 'overdue' : 'muted') . '">' . ($late ? 'was due ' : 'close ') . h(fmt_d($d['expected_close'])) . '</span>' : '') . '</span>'
                . ($d['next_step'] ? '<span class="small ns">→ ' . h($d['next_step']) . '</span>' : '')
                . ($d['next_task'] && $d['next_task'] <= today() ? '<span class="small overdue">Follow-up due</span>' : '') . '</a>';
        }
        $body .= ($col ? '' : '<p class="small muted none">No deals</p>') . '</div></section>';
    }
    $body .= '</div><div class="closezones"><div class="zone won" data-stage="won">Drop here: won</div><div class="zone lost" data-stage="lost">Drop here: lost</div></div>';

    $body .= '<h2 class="gap-top">Closed in the last 60 days</h2>';
    if (!$closed) $body .= '<div class="list"><div class="empty">Nothing closed yet.</div></div>';
    else {
        $body .= '<div class="list">';
        foreach ($closed as $d) $body .= '<a class="item" href="' . h(url('admin/deal', ['id' => $d['id']])) . '"><span class="ref">' . money($d['value']) . '</span><span class="t">' . h($d['title']) . '</span><span class="tags"><span class="badge ' . ($d['stage'] === 'won' ? 'l-won' : 'p-low') . '">' . h(DEAL_STAGES[$d['stage']]) . '</span></span><span class="meta"><span>' . h(deal_party($d)) . '</span>·<span>' . h(fmt_d($d['closed_at'])) . '</span>' . ($d['lost_reason'] ? '·<span>' . h($d['lost_reason']) . '</span>' : '') . '</span></a>';
        $body .= '</div>';
    }
    page('CRM', $body, '<a class="btn" href="' . h(url('admin/crm', ['export' => 'csv'])) . '">' . icon('download') . '<span class="lbl">Export</span></a><a class="btn primary" href="' . h(url('admin/crm', ['add' => 1])) . '#add">' . icon('plus') . '<span class="lbl">New deal</span></a>');
}

function crm_export(): never {
    $rows = all('SELECT d.*, c.name AS company_name FROM deals d LEFT JOIN companies c ON c.id = d.company_id ORDER BY d.id');
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="seamwise-deals-' . today() . '.csv"');
    $out = fopen('php://output', 'w');
    fwrite($out, "\xEF\xBB\xBF"); // so Excel reads accents correctly
    fputcsv($out, ['ID', 'Deal', 'Stage', 'Value (R)', 'Company', 'Contact', 'Email', 'Phone', 'Service', 'Expected close', 'Next step', 'Lost reason', 'Created', 'Closed']);
    // A leading = + - @ would make Excel treat the cell as a formula.
    $safe = fn($v) => is_string($v) && $v !== '' && strpbrk($v[0], '=+-@') !== false ? "'" . $v : $v;
    foreach ($rows as $d) fputcsv($out, array_map($safe, [$d['id'], $d['title'], DEAL_STAGES[$d['stage']] ?? $d['stage'], (int) $d['value'], $d['company_name'] ?: $d['org_name'], $d['contact_name'], $d['contact_email'], $d['contact_phone'], $d['service'], $d['expected_close'], $d['next_step'], $d['lost_reason'], $d['created_at'], $d['closed_at']]));
    exit;
}

/* ---------------- one deal ---------------- */

function admin_deal(): void {
    require_role('admin');
    $id = (int) ($_GET['id'] ?? 0);
    $d = find_deal($id) ?? not_found('deal');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $a = post('action');
        if ($a === 'save') {
            $row = deal_row_from_post();
            if ($row['title'] === '') $row['title'] = $d['title'];
            update('deals', $id, $row);
            if ($row['company_id']) q('UPDATE interactions SET company_id = ? WHERE deal_id = ? AND company_id IS NULL', [$row['company_id'], $id]);
            flash('Deal saved.');
        } elseif ($a === 'stage') {
            set_deal_stage($d, post('stage'), post('lost_reason'));
            if (post('stage') === 'won') flash('Won! ' . ($d['company_id'] ? 'Add the project on the client page.' : 'Turn them into a client below to give them a portal login.'));
        } elseif ($a === 'convert' && !$d['company_id']) {
            $email = strtolower((string) $d['contact_email']);
            if (!filter_var($email, FILTER_VALIDATE_EMAIL) || !$d['contact_name']) flash('Add the contact name and email first (Edit details).', 'err');
            elseif (one('SELECT id FROM users WHERE email = ?', [$email])) flash('That email already has a portal login. Choose the existing client under Edit details instead.', 'err');
            else {
                $cid = create_client($d['org_name'] ?: $d['contact_name'], pick(post('plan'), PLANS, 'none'), $d['contact_name'], $email, (string) $d['contact_phone'], !empty($_POST['invite']));
                update('deals', $id, ['company_id' => $cid]);
                foreach (['interactions', 'tasks'] as $t) q("UPDATE $t SET company_id = ? WHERE deal_id = ?", [$cid, $id]);
                if ($d['lead_id']) { update('leads', (int) $d['lead_id'], ['status' => 'won', 'company_id' => $cid]); crm_link_lead_to_company((int) $d['lead_id'], $cid); }
                redirect('admin/client', ['id' => $cid]);
            }
        } elseif ($a === 'delete') {
            q('DELETE FROM deals WHERE id = ?', [$id]);
            flash('Deal deleted.');
            redirect('admin/crm');
        }
        redirect('admin/deal', ['id' => $id]);
    }

    $links = crm_links($id, null, null);
    $stageIdx = array_search($d['stage'], array_keys(DEAL_STAGES), true);
    $body = '<form method="post" class="stepper" aria-label="Stage">' . csrf_field() . '<input type="hidden" name="action" value="stage">';
    foreach (array_merge(OPEN_DEAL_STAGES, ['won']) as $i => $st)
        $body .= '<button type="submit" name="stage" value="' . $st . '" class="' . ($st === $d['stage'] ? 'on ' : ($d['stage'] !== 'lost' && $i < $stageIdx ? 'done ' : '')) . $st . '"' . ($st === $d['stage'] ? ' aria-current="step"' : '') . '>' . h(DEAL_STAGES[$st]) . '</button>';
    $body .= '</form>';

    if ($d['stage'] === 'won' && !$d['company_id']) {
        $body .= '<form method="post" class="card callout-ok">' . csrf_field() . '<input type="hidden" name="action" value="convert"><h3>Won. Turn them into a client</h3><p class="small">Creates the client' . ($d['org_name'] ? ' <b>' . h($d['org_name']) . '</b>' : '') . ' with ' . h($d['contact_name'] ?: 'the contact') . ' (' . h($d['contact_email'] ?: 'no email yet') . ') as their portal login. The deal history moves with them.</p>'
            . '<div class="row"><div class="field"><label>Care plan</label><select name="plan">' . options(array_map(fn($p) => $p['label'], PLANS), 'none') . '</select></div></div>'
            . '<label class="check"><input type="checkbox" name="invite" value="1" checked> Email them a portal invite</label><button class="btn primary" type="submit">Create client</button></form>';
    } elseif ($d['stage'] === 'won') {
        $body .= '<div class="callout ok-callout">Won on ' . h(fmt_d($d['closed_at'])) . '. <a href="' . h(url('admin/client', ['id' => $d['company_id']])) . '#projects">Open ' . h($d['company_name']) . ' to add the project →</a></div>';
    } elseif ($d['stage'] === 'lost') {
        $body .= '<div class="callout warn">Lost on ' . h(fmt_d($d['closed_at'])) . ($d['lost_reason'] ? ': ' . h($d['lost_reason']) : '') . '. Press a stage above to reopen it.</div>';
    } else {
        $body .= '<details class="lostbox"><summary class="small muted">Mark as lost</summary><form method="post" class="row gap-top">' . csrf_field() . '<input type="hidden" name="action" value="stage"><input type="hidden" name="stage" value="lost">'
            . '<div class="field"><label for="lr">Why? (helps you spot patterns)</label><input id="lr" name="lost_reason" maxlength="500" placeholder="e.g. Budget next year"></div><div class="field"><label>&nbsp;</label><button class="btn danger" type="submit">Mark as lost</button></div></form></details>';
    }

    $to = [];
    if ($d['contact_email']) $to[$d['contact_email']] = $d['contact_name'] ?: $d['contact_email'];
    if ($d['company_id']) foreach (company_contacts((int) $d['company_id']) as $u) $to[$u['email']] ??= $u['name'];
    $tasks = crm_tasks('t.deal_id = ? AND (t.done_at IS NULL OR t.done_at >= ?)', [$id, date('Y-m-d H:i:s', strtotime('-7 days'))], 't.done_at IS NOT NULL, t.due_date');

    $body .= '<div class="detail gap-top"><div class="stack">' . crm_log_form($links, 'admin/deal', $id)
        . crm_email_form($links, $to, $d['title'], 'admin/deal', $id)
        . '<section><h2>History</h2>' . crm_history('deal_id', $id) . '</section></div><aside class="stack">'
        . '<div class="card"><p class="eyebrow">' . h(DEAL_STAGES[$d['stage']]) . ' · ' . DEAL_ODDS[$d['stage']] . '% likely</p><div class="big-money">' . money($d['value']) . '</div>'
        . '<dl class="kv gap-top">' . ($d['expected_close'] ? '<dt>Close by</dt><dd' . ($d['expected_close'] < today() && !$d['closed_at'] ? ' class="overdue"' : '') . '>' . h(fmt_d($d['expected_close'])) . '</dd>' : '')
        . ($d['next_step'] ? '<dt>Next step</dt><dd>' . h($d['next_step']) . '</dd>' : '') . ($d['service'] ? '<dt>Service</dt><dd>' . h($d['service']) . '</dd>' : '')
        . ($d['company_id'] ? '<dt>Client</dt><dd><a href="' . h(url('admin/client', ['id' => $d['company_id']])) . '">' . h($d['company_name']) . '</a></dd>' : ($d['org_name'] ? '<dt>Company</dt><dd>' . h($d['org_name']) . '</dd>' : ''))
        . ($d['contact_name'] ? '<dt>Contact</dt><dd>' . h($d['contact_name']) . '</dd>' : '')
        . ($d['contact_email'] ? '<dt>Email</dt><dd><a href="mailto:' . h($d['contact_email']) . '">' . h($d['contact_email']) . '</a></dd>' : '')
        . ($d['contact_phone'] ? '<dt>Phone</dt><dd><a href="tel:' . h($d['contact_phone']) . '">' . h($d['contact_phone']) . '</a> · <a href="' . h(wa_link($d['contact_phone'])) . '">WhatsApp</a></dd>' : '')
        . ($d['lead_id'] ? '<dt>From</dt><dd><a href="' . h(url('admin/leads', ['id' => $d['lead_id'], 'status' => 'all'])) . '#lead' . (int) $d['lead_id'] . '">Website enquiry</a></dd>' : '')
        . '<dt>Opened</dt><dd>' . h(fmt_d($d['created_at'])) . '</dd></dl>' . ($d['notes'] ? '<p class="pre small gap-top">' . nl2br(h($d['notes'])) . '</p>' : '') . '</div>'
        . '<div class="card"><h3>Follow-ups</h3>' . crm_task_list($tasks, 'admin/deal', $id, false, 'None yet. Add one when you log a call or note.') . '</div>'
        . '<details class="card"><summary><b>Edit details</b></summary><form method="post" class="gap-top">' . csrf_field() . '<input type="hidden" name="action" value="save">' . deal_fields($d, false) . '<button class="btn primary wide" type="submit">Save</button></form></details>'
        . '<details class="card"><summary class="small">Delete this deal</summary><form method="post" class="gap-top" onsubmit="return confirm(\'Delete this deal and its history?\')">' . csrf_field() . '<input type="hidden" name="action" value="delete"><p class="small">This deletes the deal, its history and follow-ups. The lead and client stay.</p><button class="btn danger" type="submit">Delete deal</button></form></details>'
        . '</aside></div>';
    page('<a class="back" href="' . h(url('admin/crm')) . '" aria-label="Back to pipeline">‹</a> ' . h($d['title']), $body);
}

/* ---------------- follow-ups ---------------- */

function admin_tasks(): void {
    require_role('admin');
    $open = crm_tasks('t.done_at IS NULL');
    $groups = ['Overdue' => fn($t) => $t['due_date'] < today(), 'Today' => fn($t) => $t['due_date'] === today(), 'Coming up' => fn($t) => $t['due_date'] > today()];
    $body = crm_tabs('admin/tasks') . '<div class="detail"><div class="stack">';
    foreach ($groups as $label => $test) {
        $rows = array_values(array_filter($open, $test));
        if ($label !== 'Coming up' && !$rows) continue;
        $body .= '<section class="card"><h2' . ($label === 'Overdue' ? ' class="err"' : '') . '>' . $label . ' <span class="muted small">' . count($rows) . '</span></h2>' . crm_task_list($rows, 'admin/tasks', 0, true, 'Nothing planned.') . '</section>';
    }
    $done = crm_tasks('t.done_at IS NOT NULL AND t.done_at >= ?', [date('Y-m-d H:i:s', strtotime('-14 days'))], 't.done_at DESC');
    $body .= '<details class="card"><summary><b>Done in the last 2 weeks</b> <span class="muted small">' . count($done) . '</span></summary><div class="gap-top">' . crm_task_list($done, 'admin/tasks', 0, true, 'Nothing yet.') . '</div></details></div>';
    $deals = ['' => 'Not linked'] + array_column(all("SELECT id, title FROM deals WHERE stage IN ('lead','discovery','proposal','negotiation') ORDER BY title"), 'title', 'id');
    $clients = ['' => 'Not linked'] + array_column(all('SELECT id, name FROM companies ORDER BY name'), 'name', 'id');
    $body .= '<aside><form method="post" action="' . h(url('admin/crm-log')) . '" class="card">' . crm_hidden([], 'admin/tasks', 0) . '<input type="hidden" name="action" value="task"><h3>Add a follow-up</h3>'
        . '<div class="field"><label for="tt">What</label><input id="tt" name="task_title" required maxlength="200" placeholder="e.g. Call Pieter about the audit"></div>'
        . '<div class="field"><label for="td">When</label><input id="td" type="date" name="task_due" value="' . h(today()) . '"></div>'
        . '<div class="field"><label for="tdl">Deal</label><select id="tdl" name="deal_id">' . options($deals, '') . '</select></div>'
        . '<div class="field"><label for="tcl">or client</label><select id="tcl" name="company_id">' . options($clients, '') . '</select></div>'
        . '<button class="btn primary wide" type="submit">Add</button></form></aside></div>';
    page('Follow-ups', $body);
}

/* ---------------- one handler for history, follow-ups and emails, from any page ---------------- */

function admin_crm_log(): void {
    require_role('admin');
    $back = function (): never {
        $r = post('back_r');
        $ok = ['admin', 'admin/crm', 'admin/deal', 'admin/client', 'admin/leads', 'admin/tasks'];
        $id = (int) post('back_id');
        redirect(in_array($r, $ok, true) ? $r : 'admin/crm', $id ? ['id' => $id] : []);
    };
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') redirect('admin/crm');
    $links = crm_links((int) post('deal_id') ?: null, (int) post('company_id') ?: null, (int) post('lead_id') ?: null);
    $a = post('action');
    if ($a === 'log' || $a === 'task') {
        $body = $a === 'log' ? post('body') : '';
        $task = post('task_title');
        if ($body === '' && $task === '') { flash($a === 'log' ? 'Write what happened, or add a follow-up.' : 'Say what the follow-up is.', 'err'); $back(); }
        if ($body !== '') log_interaction(pick(post('kind'), INTERACTION_KINDS, 'note'), $body, $links);
        if ($task !== '') add_task($task, post('task_due'), $links);
        if ($links['deal_id']) update('deals', $links['deal_id'], ['updated_at' => now()]);
        flash($body !== '' ? 'Saved to the history' . ($task !== '' ? ', with a follow-up on ' . fmt_d(is_iso_date(post('task_due')) ? post('task_due') : today()) : '') . '.' : 'Follow-up added.');
    } elseif ($a === 'done' || $a === 'undo') {
        $t = one('SELECT * FROM tasks WHERE id = ?', [(int) post('task_id')]);
        if ($t) { update('tasks', (int) $t['id'], ['done_at' => $a === 'done' ? now() : null]); flash($a === 'done' ? 'Done: ' . $t['title'] . '.' : 'Moved back to your follow-ups.'); }
    } elseif ($a === 'email') {
        $to = strtolower(post('to')); $subject = post('subject'); $msg = post('body');
        if (!filter_var($to, FILTER_VALIDATE_EMAIL) || $subject === '' || trim(preg_replace('/^Hi [^,\n]*,/', '', $msg)) === '') { flash('Choose who to send to and write a subject and message.', 'err'); $back(); }
        send_mail($to, mb_substr($subject, 0, 200), $msg . signature(), $links['deal_id'] ? 'deal:' . $links['deal_id'] : ($links['company_id'] ? 'client:' . $links['company_id'] : 'crm'));
        log_interaction('email', "To: $to\nSubject: $subject\n\n$msg", $links);
        if ($links['deal_id']) update('deals', $links['deal_id'], ['updated_at' => now()]);
        flash(cfg('mail_mode') === 'mail' ? 'Email sent to ' . $to . '.' : 'Test mode: the email was saved on the Emails page, not sent.');
    }
    $back();
}

/* ---------------- pieces used on other admin pages ---------------- */

/** "Sales & contact history" section on a client's page. */
function crm_company_section(array $c): string {
    $cid = (int) $c['id'];
    $deals = all('SELECT d.*, NULL AS company_name FROM deals d WHERE d.company_id = ? ORDER BY d.closed_at IS NOT NULL, d.updated_at DESC', [$cid]);
    $o = '<section id="crm"><h2>Deals & contact history</h2><div class="list">';
    foreach ($deals as $d) $o .= '<a class="item" href="' . h(url('admin/deal', ['id' => $d['id']])) . '"><span class="ref">' . money($d['value']) . '</span><span class="t">' . h($d['title']) . '</span><span class="tags"><span class="badge' . ($d['stage'] === 'won' ? ' l-won' : '') . '">' . h(DEAL_STAGES[$d['stage']]) . '</span></span>' . ($d['next_step'] && !$d['closed_at'] ? '<span class="meta">→ ' . h($d['next_step']) . '</span>' : '') . '</a>';
    $o .= ($deals ? '' : '<div class="empty">No deals with this client yet.</div>') . '</div><p class="gap-top"><a class="btn sm" href="' . h(url('admin/crm', ['add' => 1, 'company_id' => $cid])) . '#add">' . icon('plus') . ' New deal for ' . h($c['name']) . '</a></p>';
    $tasks = crm_tasks('t.company_id = ? AND t.done_at IS NULL', [$cid]);
    if ($tasks) $o .= '<div class="card gap-top"><h3>Follow-ups</h3>' . crm_task_list($tasks, 'admin/client', $cid, true) . '</div>';
    $to = array_column(company_contacts($cid), 'name', 'email');
    $o .= '<div class="stack gap-top">' . crm_log_form(['company_id' => $cid], 'admin/client', $cid) . crm_email_form(['company_id' => $cid], $to, '', 'admin/client', $cid) . crm_history('company_id', $cid, true) . '</div></section>';
    return $o;
}

/** "Add to pipeline" / "Open deal" on a lead. */
function crm_lead_actions(array $l): string {
    $dealId = val('SELECT id FROM deals WHERE lead_id = ? ORDER BY id DESC', [$l['id']]);
    if ($dealId) return '<p class="gap-top"><a class="btn sm" href="' . h(url('admin/deal', ['id' => $dealId])) . '">Open deal in the pipeline →</a></p>';
    return '<form method="post" action="' . h(url('admin/crm')) . '" class="gap-top">' . csrf_field() . '<input type="hidden" name="action" value="from_lead"><input type="hidden" name="lead_id" value="' . (int) $l['id'] . '"><button class="btn" type="submit">' . icon('plus') . ' Add to pipeline</button></form>';
}
