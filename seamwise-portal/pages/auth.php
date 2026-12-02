<?php
// Install, sign in, sign out, forgotten password, invite links, own account.
declare(strict_types=1);

function auth_card(string $title, string $intro, string $form): string {
    return '<div class="card auth-card"><div class="brand dark">SEAMWISE</div><p class="eyebrow">CLIENT &amp; ADMIN PORTAL</p><h1>' . $title . '</h1>'
        . ($intro ? '<p class="muted">' . $intro . '</p>' : '') . $form . '</div>';
}

function page_install(): void {
    if (cfg('db_driver') === 'mysql') { try { migrate(); } catch (Throwable $e) { page('Setup', auth_card('Database problem', '', '<p class="err">Could not create the tables: ' . h($e->getMessage()) . '</p><p class="muted">Check db_host, db_name, db_user and db_pass in config.php.</p>')); } }
    if (installed()) redirect('login');
    $err = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $email = strtolower(post('email'));
        $pw = (string) ($_POST['password'] ?? '');
        if (!filter_var($email, FILTER_VALIDATE_EMAIL)) $err = 'Enter a valid email address.';
        elseif ($e = password_problem($pw)) $err = $e;
        else {
            insert('users', ['role' => 'admin', 'company_id' => null, 'name' => post('name') ?: 'Admin', 'email' => $email, 'password_hash' => password_hash($pw, PASSWORD_DEFAULT), 'active' => 1, 'created_at' => now()]);
            flash('Your admin account is ready. Sign in below.');
            redirect('login');
        }
    }
    page('Set up', auth_card('Set up your admin account', 'This only appears once. After this, the portal asks everyone to sign in.',
        ($err ? '<p class="err">' . h($err) . '</p>' : '') . '<form method="post">' . csrf_field() . '
        <label for="n">Your name</label><input id="n" name="name" value="' . h(post('name', 'Maria Stella van Rooyen')) . '" required>
        <label for="e">Email</label><input id="e" name="email" type="email" value="' . h(post('email', 'maria@seamwise.co.za')) . '" required autocomplete="username">
        <label for="p">Password (at least 10 characters)</label><input id="p" name="password" type="password" required minlength="10" autocomplete="new-password">
        <button class="btn primary wide" type="submit">Create admin account</button></form>'));
}

function page_login(): void {
    if (current_user()) redirect('');
    $err = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $err = attempt_login(post('email'), (string) ($_POST['password'] ?? ''));
        if (!$err) redirect('');
    }
    page('Sign in', auth_card('Sign in', '',
        ($err ? '<p class="err">' . h($err) . '</p>' : '') . '<form method="post">' . csrf_field() . '
        <label for="e">Email</label><input id="e" name="email" type="email" value="' . h(post('email')) . '" required autocomplete="username" autofocus>
        <label for="p">Password</label><input id="p" name="password" type="password" required autocomplete="current-password">
        <button class="btn primary wide" type="submit">Sign in</button></form>
        <p class="small"><a href="' . h(url('forgot')) . '">Forgotten your password?</a></p>
        <p class="small muted">New client? Your login arrives by email from Seamwise once your project starts. <a href="https://seamwise.co.za/">Back to seamwise.co.za</a></p>'));
}

function page_logout(): void {
    if ($_SERVER['REQUEST_METHOD'] === 'POST') { $_SESSION = []; session_regenerate_id(true); flash('You are signed out.'); }
    redirect('login');
}

function page_forgot(): void {
    $done = false;
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $u = one('SELECT * FROM users WHERE email = ? AND active = 1', [strtolower(post('email'))]);
        if ($u && !too_many_attempts()) {
            $token = issue_token((int) $u['id'], 2);
            send_mail($u['email'], 'Reset your Seamwise portal password', "Hi " . explode(' ', $u['name'])[0] . ",\n\nUse this link within 2 hours to choose a new password:\n" . abs_url('set-password', ['t' => $token]) . "\n\nIf you didn't ask for this, you can ignore this email." . signature(), 'reset:' . $u['id']);
        }
        insert('login_attempts', ['ip' => client_ip(), 'email' => strtolower(post('email')), 'created_at' => now()]);
        $done = true; // same answer whether or not the email exists
    }
    page('Forgotten password', auth_card('Forgotten password', 'We\'ll email you a link to choose a new password.',
        $done ? '<p class="ok-text">If that email has a portal account, a reset link is on its way. It works for 2 hours.</p><p><a href="' . h(url('login')) . '">Back to sign in</a></p>'
        : '<form method="post">' . csrf_field() . '<label for="e">Email</label><input id="e" name="email" type="email" required autocomplete="username">
          <button class="btn primary wide" type="submit">Email me a link</button></form><p class="small"><a href="' . h(url('login')) . '">Back to sign in</a></p>'));
}

function page_set_password(): void {
    $token = (string) ($_GET['t'] ?? '');
    $u = user_for_token($token);
    if (!$u) page('Link expired', auth_card('This link has expired', 'Ask for a new one on the sign-in page, or ask Seamwise to resend your invite.', '<p><a class="btn primary" href="' . h(url('forgot')) . '">Get a new link</a></p>'));
    $err = '';
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $pw = (string) ($_POST['password'] ?? '');
        if ($e = password_problem($pw)) $err = $e;
        elseif ($pw !== (string) ($_POST['password2'] ?? '')) $err = 'The two passwords are different.';
        else {
            update('users', (int) $u['id'], ['password_hash' => password_hash($pw, PASSWORD_DEFAULT), 'token_hash' => null, 'token_expires' => null]);
            session_regenerate_id(true);
            $_SESSION['uid'] = (int) $u['id'];
            flash('Password saved. Welcome, ' . explode(' ', $u['name'])[0] . '!');
            redirect('');
        }
    }
    page('Choose a password', auth_card('Choose your password', 'For ' . h($u['email']) . '.',
        ($err ? '<p class="err">' . h($err) . '</p>' : '') . '<form method="post" action="' . h(url('set-password', ['t' => $token])) . '">' . csrf_field() . '
        <label for="p">New password (at least 10 characters)</label><input id="p" name="password" type="password" required minlength="10" autocomplete="new-password">
        <label for="p2">Type it again</label><input id="p2" name="password2" type="password" required minlength="10" autocomplete="new-password">
        <button class="btn primary wide" type="submit">Save password</button></form>'));
}

function page_account(): void {
    $u = current_user();
    if (!$u) redirect('login');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $email = strtolower(post('email'));
        if (!filter_var($email, FILTER_VALIDATE_EMAIL)) { flash('Enter a valid email address.', 'err'); redirect('account'); }
        if (one('SELECT id FROM users WHERE email = ? AND id <> ?', [$email, $u['id']])) { flash('Another account already uses that email.', 'err'); redirect('account'); }
        $row = ['name' => post('name') ?: $u['name'], 'email' => $email, 'phone' => post('phone')];
        $new = (string) ($_POST['new_password'] ?? '');
        if ($new !== '') {
            if (!password_verify((string) ($_POST['current_password'] ?? ''), (string) $u['password_hash'])) { flash('Your current password is not right.', 'err'); redirect('account'); }
            if ($e = password_problem($new)) { flash($e, 'err'); redirect('account'); }
            $row['password_hash'] = password_hash($new, PASSWORD_DEFAULT);
        }
        update('users', (int) $u['id'], $row);
        flash('Saved.');
        redirect('account');
    }
    page('Your account', '<form class="card narrow" method="post">' . csrf_field() . '
      <div class="row"><div class="field"><label for="n">Name</label><input id="n" name="name" value="' . h($u['name']) . '" required></div>
      <div class="field"><label for="ph">Phone</label><input id="ph" name="phone" type="tel" value="' . h($u['phone']) . '"></div></div>
      <div class="field"><label for="e">Email (you sign in with this)</label><input id="e" name="email" type="email" value="' . h($u['email']) . '" required></div>
      <h2>Change password</h2><p class="small muted">Leave blank to keep your current password.</p>
      <div class="row"><div class="field"><label for="cp">Current password</label><input id="cp" name="current_password" type="password" autocomplete="current-password"></div>
      <div class="field"><label for="np">New password</label><input id="np" name="new_password" type="password" minlength="10" autocomplete="new-password"></div></div>
      <button class="btn primary" type="submit">Save</button></form>');
}
