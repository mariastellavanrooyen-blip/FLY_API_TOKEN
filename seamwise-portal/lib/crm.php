<?php
// CRM: deals (sales pipeline), contact history and follow-up tasks.
// Loaded by lib/app.php, so the portal pages and the API share these rules.
declare(strict_types=1);

const DEAL_STAGES = ['lead' => 'New', 'discovery' => 'Discovery call', 'proposal' => 'Proposal sent', 'negotiation' => 'Negotiation', 'won' => 'Won', 'lost' => 'Lost'];
const OPEN_DEAL_STAGES = ['lead', 'discovery', 'proposal', 'negotiation'];
// Chance of winning at each stage, used for the forecast.
const DEAL_ODDS = ['lead' => 10, 'discovery' => 25, 'proposal' => 50, 'negotiation' => 75, 'won' => 100, 'lost' => 0];
const INTERACTION_KINDS = ['call' => 'Call', 'email' => 'Email', 'meeting' => 'Meeting', 'whatsapp' => 'WhatsApp', 'note' => 'Note'];

function money(int|string|null $v): string { return 'R' . number_format((int) $v, 0, '.', ','); }
function parse_money(string $v): int { return (int) round((float) preg_replace('/[^\d.]/', '', str_replace(',', '', $v))); }
function today(): string { return date('Y-m-d'); }
function is_iso_date(string $d): bool { return (bool) preg_match('/^\d{4}-\d{2}-\d{2}$/', $d) && strtotime($d) !== false; }

/** Who/what a deal is with, for display. */
function deal_party(array $d): string {
    $org = $d['company_name'] ?? null ?: $d['org_name'];
    return trim(($org ?: '') . ($d['contact_name'] ? ($org ? ' · ' : '') . $d['contact_name'] : ''));
}

function find_deal(int $id): ?array {
    return one('SELECT d.*, c.name AS company_name FROM deals d LEFT JOIN companies c ON c.id = d.company_id WHERE d.id = ?', [$id]);
}

/** Links (deal/company/lead) for a new history entry or task: a deal brings its client and lead with it. */
function crm_links(?int $dealId, ?int $companyId, ?int $leadId): array {
    if ($dealId && ($d = one('SELECT company_id, lead_id FROM deals WHERE id = ?', [$dealId]))) {
        $companyId = $companyId ?: ($d['company_id'] ? (int) $d['company_id'] : null);
        $leadId = $leadId ?: ($d['lead_id'] ? (int) $d['lead_id'] : null);
    } else $dealId = null;
    if ($leadId && !$companyId && ($l = one('SELECT company_id FROM leads WHERE id = ?', [$leadId])) && $l['company_id']) $companyId = (int) $l['company_id'];
    return ['deal_id' => $dealId, 'company_id' => $companyId ?: null, 'lead_id' => $leadId ?: null];
}

function log_interaction(string $kind, string $body, array $links, ?string $by = null): int {
    return insert('interactions', $links + ['kind' => $kind, 'body' => mb_substr($body, 0, 10000), 'user_id' => current_user()['id'] ?? null, 'via' => $by, 'created_at' => now()]);
}

function add_task(string $title, string $due, array $links): int {
    return insert('tasks', $links + ['title' => mb_substr($title, 0, 200), 'due_date' => is_iso_date($due) ? $due : today(), 'done_at' => null, 'created_at' => now()]);
}

/** Moves a deal to a stage and records it in the history. */
function set_deal_stage(array $d, string $stage, string $lostReason = '', ?string $by = null): void {
    if (!isset(DEAL_STAGES[$stage]) || $stage === $d['stage']) return;
    $closed = in_array($stage, ['won', 'lost'], true);
    update('deals', (int) $d['id'], ['stage' => $stage, 'updated_at' => now(), 'closed_at' => $closed ? now() : null, 'lost_reason' => $stage === 'lost' ? mb_substr($lostReason, 0, 500) : null]);
    log_interaction('stage', 'Moved to ' . DEAL_STAGES[$stage] . ($stage === 'lost' && $lostReason !== '' ? ': ' . $lostReason : ''), crm_links((int) $d['id'], null, null), $by);
    if ($closed) q('UPDATE tasks SET done_at = ? WHERE deal_id = ? AND done_at IS NULL', [now(), $d['id']]);
}

/** When a lead becomes a client, everything logged against the lead moves to the client too. */
function crm_link_lead_to_company(int $leadId, int $companyId): void {
    foreach (['deals', 'interactions', 'tasks'] as $t) q("UPDATE $t SET company_id = ? WHERE lead_id = ? AND company_id IS NULL", [$companyId, $leadId]);
}

function pipeline_numbers(): array {
    $open = all("SELECT stage, value FROM deals WHERE stage IN ('lead','discovery','proposal','negotiation')");
    $since = date('Y-m-d H:i:s', strtotime('-90 days'));
    $won90 = (int) val("SELECT COUNT(*) FROM deals WHERE stage = 'won' AND closed_at >= ?", [$since]);
    $lost90 = (int) val("SELECT COUNT(*) FROM deals WHERE stage = 'lost' AND closed_at >= ?", [$since]);
    return [
        'open_value' => array_sum(array_column($open, 'value')),
        'open_count' => count($open),
        'forecast' => (int) round(array_sum(array_map(fn($d) => $d['value'] * DEAL_ODDS[$d['stage']] / 100, $open))),
        'won_month' => (int) val("SELECT COALESCE(SUM(value),0) FROM deals WHERE stage = 'won' AND closed_at >= ?", [date('Y-m-01 00:00:00')]),
        'win_rate' => $won90 + $lost90 ? (int) round($won90 * 100 / ($won90 + $lost90)) : null,
    ];
}

function tasks_due_count(): int { return (int) val('SELECT COUNT(*) FROM tasks WHERE done_at IS NULL AND due_date <= ?', [today()]); }
