<?php
// Seamwise portal: every page goes through this file (index.php?r=...).
declare(strict_types=1);

require __DIR__ . '/lib/app.php';
require __DIR__ . '/lib/layout.php';
start_session();

if (cfg('db_driver') !== 'mysql') migrate(); // offline testing: tables are created automatically
if ($_SERVER['REQUEST_METHOD'] === 'POST') check_csrf();

$r = (string) ($_GET['r'] ?? '');
if (!installed() && $r !== 'install') redirect('install');

require __DIR__ . '/pages/auth.php';
require __DIR__ . '/pages/admin.php';
require __DIR__ . '/pages/client.php';
require __DIR__ . '/pages/crm.php';

$routes = [
    'install' => 'page_install', 'login' => 'page_login', 'logout' => 'page_logout', 'forgot' => 'page_forgot', 'set-password' => 'page_set_password', 'account' => 'page_account',
    'admin' => 'admin_dashboard', 'admin/requests' => 'admin_requests', 'admin/request' => 'admin_request', 'admin/clients' => 'admin_clients', 'admin/client' => 'admin_client',
    'admin/leads' => 'admin_leads', 'admin/emails' => 'admin_emails', 'admin/api' => 'admin_api',
    'admin/crm' => 'admin_crm', 'admin/deal' => 'admin_deal', 'admin/tasks' => 'admin_tasks', 'admin/crm-log' => 'admin_crm_log',
    'client' => 'client_dashboard', 'client/requests' => 'client_requests', 'client/new' => 'client_new', 'client/request' => 'client_request', 'client/projects' => 'client_projects',
];

if ($r === '') {
    $u = current_user();
    redirect($u ? ($u['role'] === 'admin' ? 'admin' : 'client') : 'login');
}
if (!isset($routes[$r])) not_found();
$routes[$r]();
