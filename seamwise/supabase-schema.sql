-- Seamwise database for Supabase.
-- Paste this into Supabase > SQL Editor > New query, then Run.
-- Each table keeps one JSON document per row, so the app can add fields
-- without database changes.

create table if not exists seamwise_users    (id text primary key, data jsonb not null, updated_at timestamptz default now());
create table if not exists seamwise_issues   (id text primary key, data jsonb not null, updated_at timestamptz default now());
create table if not exists seamwise_messages (id text primary key, data jsonb not null, updated_at timestamptz default now());
create table if not exists seamwise_activity (id text primary key, data jsonb not null, updated_at timestamptz default now());
create table if not exists seamwise_settings (id text primary key, data jsonb not null, updated_at timestamptz default now());

-- Row Level Security: these starter policies let the app (using the public
-- anon key) read and write. That is fine for testing, but anyone who has
-- the key can read the data. Before real client data goes in, switch the
-- portals to Supabase Auth and tighten these policies.
do $$
declare t text;
begin
  foreach t in array array['seamwise_users','seamwise_issues','seamwise_messages','seamwise_activity','seamwise_settings'] loop
    execute format('alter table %I enable row level security', t);
    execute format('drop policy if exists "seamwise app access" on %I', t);
    execute format('create policy "seamwise app access" on %I for all to anon, authenticated using (true) with check (true)', t);
  end loop;
end $$;
