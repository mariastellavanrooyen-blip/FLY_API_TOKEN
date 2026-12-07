<?php
// Connects the seamwise.co.za contact form and Health Check to the portal's Leads page.
//
// In your existing contact.php (public_html/contact.php), add these two lines
// AFTER your spam/honeypot checks and BEFORE it sends its email/redirects:
//
//     require_once __DIR__ . '/portal/lead-capture.php';
//     seamwise_capture_lead($_POST);
//
// It never stops your form from working: if the database is down it quietly does nothing.

function seamwise_capture_lead(array $post, ?string $source = null): void {
    try {
        if (trim((string) ($post['website'] ?? '')) !== '') return;           // honeypot filled in = spam
        if (!filter_var(trim((string) ($post['email'] ?? '')), FILTER_VALIDATE_EMAIL)) return;
        require_once __DIR__ . '/lib/app.php';
        ensure_schema(); // creates the tables if they don't exist yet
        $source ??= (($post['service'] ?? '') === 'Free Data Health Check') ? 'Health Check' : 'Contact form';
        save_lead($post, $source, false); // contact.php already emails you, so no second alert
    } catch (Throwable $e) {
        error_log('Seamwise lead capture failed: ' . $e->getMessage());
    }
}
