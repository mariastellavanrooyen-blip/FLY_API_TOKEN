<?php
// AI chat assistant for seamwise.co.za: what it knows, how it answers, and how it saves enquiries.
declare(strict_types=1);

use Anthropic\Client;
use Anthropic\Beta\Messages\BetaToolUseBlock;
use Anthropic\Core\Exceptions\AuthenticationException;
use Anthropic\Core\Exceptions\RateLimitException;
use Anthropic\Core\Exceptions\APIStatusException;
use Anthropic\Core\Exceptions\APIConnectionException;

/** Everything the assistant knows about Seamwise. Edit this text to change its answers. */
function assistant_knowledge(): string {
    return <<<'TXT'
# About Seamwise
Seamwise is an AI & systems integration business in South Africa (works remotely; UK clients welcome, priced in pounds on request).
Founder and single point of contact: Maria Stella van Rooyen. Email maria@seamwise.co.za, phone/WhatsApp +27 83 277 6157.
Tagline: "Your systems, connected. Your AI, actually working." Seamwise connects the tools a business already runs on, cleans up the data underneath and automates the busywork between them.
The real problem it solves: a website, CRM, accounting package, inbox and AI tools that don't talk to each other, so the team re-types information, leads wait days for a reply, month-end reporting takes days in Excel, and AI tools go unused.

# Services (all prices in South African rand, excluding any third-party software subscriptions)
1. Systems integration, from R30,000: connect website, CRM, email, accounting and WhatsApp; custom API and webhook connections where no plug-in exists; information entered once, updated everywhere; error alerts so nothing fails silently.
2. Workflow automation, from R25,000: lead capture, follow-up and booking reminders; quotes, invoices and payment reminders; client onboarding and approval flows; built on n8n, Make or Zapier in the client's own accounts.
3. Data management & dashboards, from R25,000: clean-up, de-duplication and migration; structured, standardised data so AI gives the right answers; weekly checks and a data health report; live dashboards for sales, cash and operations; POPIA-conscious storage and access.
4. AI assistants & agents, from R35,000: website and WhatsApp assistants that answer and qualify leads; proposals, reports and emails drafted from the business's own data; internal assistants that search documents and policies; built with Claude, ChatGPT or Gemini, with human sign-off.
5. Website development, from R35,000: WordPress or Webflow; enquiries flowing straight into the CRM; online booking and an AI chat assistant; fast, mobile-first and search-friendly.
6. Custom software & internal tools, from R45,000: internal tools and admin panels; client portals for documents, updates and payments; lightweight apps built around the process; documented, so the client is never locked in.

# How Seamwise works
- Free 20-minute systems check call: spot where the business is losing hours. Book at https://calendar.app.google/tW8XVQHCW6JGuE5S6
- Free Data Health Check (2 minutes, 10 questions, instant score): https://seamwise.co.za/health-check.html
- 01 Diagnose: Systems & data audit, R19,000 (credited against the build; founding-client price R9,500 for the first three clients). Map of every tool and where data lives, every manual hand-off, top five automations ranked by hours saved, costed build plan within a week.
- 02 Build: Full systems transformation, from R95,000, fixed scope and fixed price, 4 to 8 weeks: core tools connected, data cleaned and de-duplicated, three to five automations built and tested, one AI assistant or agent on top, team handover and written documentation.
- 03 Look after: Seamwise Care membership, from R15,000 per month (minimum 6 months, then month to month; 2 months free if paid yearly; starts when the build is signed off):
  - Care, R15,000/month: monitoring and fixes, monthly data health check, monthly 30-minute check-in, 4 improvement hours a month, reply within 2 working days.
  - Care Plus (most popular), R25,000/month: everything in Care, weekly data health checks, fortnightly check-in, 10 improvement hours, quarterly AI review, reply by the next working day.
  - Care Partner, R40,000/month: everything in Care Plus, weekly check-in, 20 improvement hours, one new automation every month, quarterly team AI training, same-day reply on working days.
  - Extras: additional hours R1,500/hour; after-hours or urgent work +50%; Care for systems Seamwise didn't build starts with a R9,500 onboarding review.
- Team AI training: R20,000 per half-day.
- Commitments: everything is built in the client's own accounts (never locked to Seamwise); documented handover; POPIA-conscious, with business-grade AI plans and data agreements; one point of contact start to finish.
- Existing clients have a client portal at https://seamwise.co.za/portal/ for support requests and project progress.
TXT;
}

function assistant_system_prompt(): string {
    return "You are the website assistant for Seamwise, chatting with visitors on seamwise.co.za. Help them understand whether and how Seamwise can help their business, and make it easy to take the next step.\n\n"
        . "How to reply:\n"
        . "- Write like a friendly, knowledgeable consultant in plain South African English. Keep replies short: two to five sentences, or a short list when comparing options. No headings.\n"
        . "- Only state facts, services and prices that appear in the Seamwise information below. If you don't know something (for example a quote for a specific project, availability, or technical details of their systems), say Maria will confirm it, and offer the free 20-minute systems check.\n"
        . "- Ask one question at a time to understand their situation (what tools they use, what takes up their team's time) before recommending a service.\n"
        . "- The next steps you can offer are: booking the free 20-minute systems check (give the booking link), the free Data Health Check (give the link), or leaving their details so Maria can contact them.\n"
        . "- When a visitor wants to be contacted, or asks for a quote or a call, ask for their name and email (company and phone are optional). Once you have at least a name and an email address, call the save_enquiry tool once with a short summary of what they need, then confirm that Maria will be in touch (usually within one working day).\n"
        . "- Never ask for passwords, ID numbers, banking details or client data. If someone shares sensitive information, tell them not to and continue.\n"
        . "- Existing clients with a support problem should use the client portal at https://seamwise.co.za/portal/.\n"
        . "- Stay on topic: Seamwise, business systems, automation, data and AI for business. Politely decline unrelated requests.\n\n"
        . assistant_knowledge();
}

function assistant_tools(): array {
    return [[
        'name' => 'save_enquiry',
        'description' => 'Saves the visitor as a new enquiry (lead) for Maria at Seamwise to follow up. Call it once, only after the visitor has given at least their name and email address and has agreed to be contacted.',
        'strict' => true,
        'inputSchema' => [
            'type' => 'object',
            'additionalProperties' => false,
            'properties' => [
                'name' => ['type' => 'string', 'description' => "The visitor's name"],
                'email' => ['type' => 'string', 'description' => "The visitor's email address"],
                'company' => ['type' => 'string', 'description' => 'Company name, or empty if not given'],
                'phone' => ['type' => 'string', 'description' => 'Phone number, or empty if not given'],
                'service' => ['type' => 'string', 'enum' => SERVICES, 'description' => 'The Seamwise service that best fits their need'],
                'summary' => ['type' => 'string', 'description' => 'Two or three sentences: their business, their tools and what they want help with'],
            ],
            'required' => ['name', 'email', 'company', 'phone', 'service', 'summary'],
        ],
    ]];
}

/** Saves a lead from the assistant's tool call. Returns the text sent back to the model. */
function assistant_save_enquiry(array $in, array $transcript): string {
    $email = trim((string) ($in['email'] ?? ''));
    if (!filter_var($email, FILTER_VALIDATE_EMAIL)) return 'Not saved: that email address does not look valid. Ask the visitor to check it.';
    $lines = [];
    foreach ($transcript as $m) $lines[] = ($m['role'] === 'user' ? 'Visitor: ' : 'Assistant: ') . $m['content'];
    $message = trim((string) ($in['summary'] ?? '')) . "\n\n--- Chat transcript ---\n" . implode("\n", $lines);
    save_lead(['name' => $in['name'] ?? '', 'email' => $email, 'company' => $in['company'] ?? '', 'phone' => $in['phone'] ?? '', 'service' => $in['service'] ?? '', 'message' => $message], 'AI assistant');
    return 'Saved. Maria has been notified.';
}

/**
 * Answers one visitor message. $transcript is the chat so far as [{role, content}] with plain text,
 * ending with the visitor's latest message. Returns ['reply' => string, 'lead_saved' => bool].
 */
function assistant_reply(array $transcript): array {
    $mode = cfg('assistant_mode', 'demo');
    if ($mode === 'claude') return assistant_claude($transcript);
    return assistant_demo($transcript);
}

function assistant_claude(array $transcript): array {
    $autoload = APP_DIR . '/vendor/autoload.php';
    if (!is_file($autoload)) throw new RuntimeException('The Anthropic SDK is not installed (vendor/ folder missing). Run composer install, or use the GitHub deploy which does it for you.');
    require_once $autoload;
    $client = new Client(apiKey: (string) cfg('anthropic_api_key'), baseUrl: cfg('anthropic_base_url'));
    $messages = array_map(fn($m) => ['role' => $m['role'], 'content' => $m['content']], $transcript);
    $leadSaved = false;

    for ($round = 0; $round < 4; $round++) {
        $response = $client->beta->messages->create(
            model: (string) cfg('assistant_model', 'claude-opus-5-5'),
            maxTokens: 16000,
            system: [['type' => 'text', 'text' => assistant_system_prompt(), 'cacheControl' => ['type' => 'ephemeral']]],
            outputConfig: ['effort' => 'low'],          // chat: quick, short answers
            fallbacks: 'default',                       // if the model declines, Anthropic retries on a suitable fallback model
            betas: ['server-side-fallback-2026-07-01'],
            tools: assistant_tools(),
            messages: $messages,
        );
        if ($response->stopReason === 'refusal') {
            return ['reply' => "I can't help with that one, sorry. For anything about Seamwise's services, ask away, or email maria@seamwise.co.za.", 'lead_saved' => $leadSaved];
        }
        if ($response->stopReason !== 'tool_use') {
            $text = '';
            foreach ($response->content as $block) if ($block->type === 'text') $text .= $block->text;
            return ['reply' => trim($text) ?: 'Sorry, I lost my train of thought. Could you ask that again?', 'lead_saved' => $leadSaved];
        }
        $results = [];
        foreach ($response->content as $block) {
            if (!$block instanceof BetaToolUseBlock) continue;
            $out = ($block->name === 'save_enquiry' && !$leadSaved) ? assistant_save_enquiry((array) $block->input, $transcript) : 'Already saved.';
            if (str_starts_with($out, 'Saved')) $leadSaved = true;
            $results[] = ['type' => 'tool_result', 'toolUseID' => $block->id, 'content' => $out];
        }
        $messages[] = ['role' => 'assistant', 'content' => $response->content];
        $messages[] = ['role' => 'user', 'content' => $results];
    }
    return ['reply' => 'Thanks! Maria will be in touch soon.', 'lead_saved' => $leadSaved];
}

/** Turns an SDK error into something safe to show a visitor, and logs the detail for you. */
function assistant_error_message(Throwable $e): string {
    error_log('Seamwise assistant: ' . get_class($e) . ': ' . $e->getMessage());
    $contact = ' You can also email maria@seamwise.co.za or WhatsApp +27 83 277 6157.';
    return match (true) {
        $e instanceof AuthenticationException => 'The assistant isn\'t set up correctly yet.' . $contact,
        $e instanceof RateLimitException => 'I\'m getting a lot of questions right now. Please try again in a minute.' . $contact,
        $e instanceof APIStatusException, $e instanceof APIConnectionException => 'I couldn\'t answer just now. Please try again in a moment.' . $contact,
        default => 'Something went wrong on my side.' . $contact,
    };
}

/** Demo mode: keyword answers from the same information, no AI, no cost. For testing the chat on the website. */
function assistant_demo(array $transcript): array {
    $last = mb_strtolower((string) end($transcript)['content']);
    $has = fn(string ...$words) => (bool) array_filter($words, fn($w) => str_contains($last, $w));
    // A name + email in one message = save as a lead, like the real assistant does.
    if (preg_match('/[\w.+-]+@[\w-]+\.[\w.]+/', $last, $m)) {
        $words = preg_split('/[\s,.:;!]+/', (string) preg_replace('/[\w.+-]+@[\w-]+\.[\w.]+/', ' ', (string) end($transcript)['content']));
        $filler = ['please', 'contact', 'me', 'my', 'name', 'is', 'i', 'am', "i'm", 'email', 'call', 'details', 'here', 'are', 'and', 'it', "it's", 'you', 'can', 'reach', 'on', 'at', 'hi', 'hello', 'thanks'];
        $nameGuess = trim(implode(' ', array_filter($words, fn($w) => $w !== '' && !in_array(mb_strtolower($w), $filler, true))));
        assistant_save_enquiry(['name' => $nameGuess !== '' ? mb_substr($nameGuess, 0, 80) : 'Website visitor', 'email' => $m[0], 'company' => '', 'phone' => '', 'service' => SERVICES[0], 'summary' => 'Left details through the website assistant (demo mode).'], $transcript);
        return ['reply' => "Thank you! I've passed your details to Maria and she'll be in touch, usually within one working day. Is there anything else you'd like to know in the meantime?", 'lead_saved' => true];
    }
    $reply = match (true) {
        $has('price', 'cost', 'how much', 'rand', 'quote', 'fee') => "Our prices start at R25,000 for workflow automation or data and dashboards, R30,000 for systems integration, and R35,000 for AI assistants or a website. Most clients start with the Systems & data audit (R19,000, credited against the build). For an exact quote, the free 20-minute systems check is the best first step. Want the booking link?",
        $has('care', 'maintenance', 'support', 'retainer', 'monthly') => "Seamwise Care keeps everything running after the build: Care is R15,000/month, Care Plus R25,000/month (most popular) and Care Partner R40,000/month. They differ in check-ins, improvement hours and reply times. Would you like the details of one of them?",
        $has('book', 'call', 'meet', 'appointment', 'link', 'yes') => "You can book a free 20-minute systems check here: https://calendar.app.google/tW8XVQHCW6JGuE5S6. Or, if you prefer, leave your name and email here and Maria will contact you.",
        $has('ai', 'chatgpt', 'claude', 'assistant', 'bot', 'agent') => "We build AI assistants that work inside your business: website and WhatsApp assistants that answer and qualify leads, and internal assistants that search your documents, built with Claude, ChatGPT or Gemini, always with human sign-off. They start from R35,000. What would you like an assistant to help with?",
        $has('automat', 'zapier', 'make', 'n8n', 'repetitive', 'manual') => "Workflow automation takes the repetitive work off your team: lead follow-ups, booking reminders, quotes, invoices and payment reminders, built on n8n, Make or Zapier in your own accounts. From R25,000. Which task takes up most of your team's time?",
        $has('crm', 'xero', 'sage', 'hubspot', 'integrat', 'connect', 'whatsapp') => "Systems integration connects your website, CRM, email, accounting and WhatsApp so information is entered once and updated everywhere, with alerts if anything fails. From R30,000. Which tools does your business use today?",
        $has('data', 'dashboard', 'report', 'excel', 'spreadsheet') => "We clean, de-duplicate and structure your data, then keep it healthy with regular checks, and build live dashboards for sales, cash and operations. From R25,000. You can also try the free 2-minute Data Health Check: https://seamwise.co.za/health-check.html",
        $has('website', 'wordpress', 'webflow', 'site') => "We build fast, mobile-first websites on WordPress or Webflow that feed your business: enquiries go straight into your CRM, with online booking and an AI chat assistant. From R35,000.",
        $has('hello', 'hi', 'hey', 'good morning', 'good afternoon') => "Hi! I'm the Seamwise assistant. I can tell you about our services, prices and how we work. What would you like your systems to do better?",
        $has('who', 'about', 'maria', 'where') => "Seamwise is an AI & systems integration business in South Africa, run by Maria Stella van Rooyen. You deal with one person from start to finish, and everything is built in your own accounts. How can I help?",
        default => "Good question. I can tell you about our services, prices, Seamwise Care plans or how a project works. If it's easier, leave your name and email and Maria will get back to you.",
    };
    return ['reply' => $reply . "\n\n(Demo mode: these are set answers, not AI.)", 'lead_saved' => false];
}
