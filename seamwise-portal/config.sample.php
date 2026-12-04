<?php
// Seamwise portal settings.
// Copy this file to config.php and fill it in. config.php is never committed to GitHub.

return [
    // Database ------------------------------------------------------------
    // Live site (cPanel): 'mysql'. Offline testing on your computer: 'sqlite'.
    'db_driver' => 'sqlite',

    // MySQL (cPanel > MySQL Databases: create a database and a user, give the user ALL PRIVILEGES)
    'db_host' => 'localhost',
    'db_name' => 'cpaneluser_seamwise',
    'db_user' => 'cpaneluser_portal',
    'db_pass' => '',

    // SQLite file used for offline testing (created automatically)
    'sqlite_path' => __DIR__ . '/storage/seamwise.sqlite',

    // Site ----------------------------------------------------------------
    // The full web address of the portal, no slash at the end.
    'base_url' => 'http://localhost:8000',
    'business_name' => 'Seamwise',
    'timezone' => 'Africa/Johannesburg',

    // Email ---------------------------------------------------------------
    // 'mail' = really send with the hosting's mail server (use on the live site).
    // 'log'  = don't send, only save to the Emails page (use for offline testing).
    'mail_mode' => 'log',
    'mail_from' => 'maria@seamwise.co.za',
    'mail_from_name' => 'Seamwise',
    // Where "new request" and "new lead" alerts go.
    'admin_alert_email' => 'maria@seamwise.co.za',

    // AI chat assistant on seamwise.co.za ---------------------------------
    // 'demo'   = simple built-in answers, no AI and no cost (good for testing).
    // 'claude' = real answers from Claude. Needs an Anthropic API key from
    //            console.anthropic.com (Settings > API keys).
    // 'off'    = assistant switched off.
    'assistant_mode' => 'demo',
    'anthropic_api_key' => '',
    'assistant_model' => 'claude-opus-5-5',
    // Websites allowed to show the chat (your domain with and without www).
    'assistant_allowed_origins' => ['https://seamwise.co.za', 'https://www.seamwise.co.za', 'http://localhost:8000'],
    // Messages one visitor can send per hour (keeps the AI bill predictable).
    'assistant_hourly_limit' => 30,
];
