-- FeedChain database schema (PostgreSQL / Supabase).
-- Run once in the Supabase SQL editor. Safe to re-run.

create extension if not exists pgcrypto;

create table if not exists users (
    id            uuid primary key default gen_random_uuid(),
    email         text unique,
    password_hash text,
    role          text not null check (role in ('donor', 'ngo', 'admin')),
    org_name      text,
    -- NGOs must be approved by an admin before they can claim food
    verified      boolean not null default false,
    created_at    timestamptz not null default now()
);

create table if not exists food_posts (
    id          uuid primary key default gen_random_uuid(),
    donor_id    uuid not null references users(id),
    food_type   text not null,
    quantity    text not null,
    expiry_time timestamptz not null,
    pickup_lat  double precision,
    pickup_lng  double precision,
    status      text not null default 'POSTED'
                check (status in ('POSTED', 'CLAIMED', 'PICKED', 'CLOSED')),
    created_at  timestamptz not null default now()
);
create index if not exists food_posts_status_expiry_idx on food_posts (status, expiry_time);
create index if not exists food_posts_donor_idx on food_posts (donor_id);

create table if not exists claims (
    id                    uuid primary key default gen_random_uuid(),
    food_post_id          uuid not null references food_posts(id),
    ngo_id                uuid not null references users(id),
    status                text not null default 'CLAIMED'
                          check (status in ('CLAIMED', 'PICKED', 'DISTRIBUTED', 'CANCELLED')),
    claimed_at            timestamptz not null default now(),
    picked_at             timestamptz,
    distributed_at        timestamptz,
    people_served         integer,
    distribution_location text,
    impact_note           text
);
-- Database-level lock: at most ONE active (non-cancelled) claim per food post.
-- This is what makes claiming race-condition safe.
create unique index if not exists claims_one_active_per_post
    on claims (food_post_id) where status <> 'CANCELLED';
create index if not exists claims_ngo_idx on claims (ngo_id);

create table if not exists pickup_verification (
    id          uuid primary key default gen_random_uuid(),
    claim_id    uuid not null references claims(id),
    method      text not null default 'OTP',
    otp_code    text not null,
    expires_at  timestamptz not null,
    attempts    integer not null default 0,
    verified    boolean not null default false,
    verified_at timestamptz,
    created_at  timestamptz not null default now()
);
create index if not exists pickup_verification_claim_idx on pickup_verification (claim_id);

-- The API uses the service-role key (server-side only). Lock the tables down
-- so they are not reachable through Supabase's public anon API.
alter table users                enable row level security;
alter table food_posts           enable row level security;
alter table claims               enable row level security;
alter table pickup_verification  enable row level security;
