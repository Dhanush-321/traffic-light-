-- Phase 1 database schema for Supabase (PostgreSQL + PostGIS + Storage)
-- Safe to run multiple times in the Supabase SQL Editor.

create schema if not exists extensions;
create extension if not exists postgis with schema extensions;

-- Include both public and extensions so PostGIS types/functions resolve
-- whether PostGIS is installed in extensions or public.
set search_path to public, extensions;

-- 1. Feeders
create table if not exists public.feeders (
    id text primary key,
    name text not null,
    section text not null
);

-- 2. Poles
create table if not exists public.poles (
    id text primary key,
    feeder_id text not null references public.feeders(id) on delete restrict,
    location geography(Point, 4326) not null
);

create index if not exists poles_feeder_id_idx
    on public.poles (feeder_id);
create index if not exists poles_location_gist_idx
    on public.poles using gist (location);

-- 3. Tickets
create table if not exists public.tickets (
    id uuid primary key default gen_random_uuid(),
    feeder_id text null references public.feeders(id) on delete set null,
    hazard_type text not null default 'unknown'
        check (hazard_type in (
            'fallen_pole',
            'snapped_wire',
            'tree_on_line',
            'leaning_pole',
            'lamp_out',
            'unknown'
        )),
    priority text null
        check (priority is null or priority in ('P1', 'P2', 'P3')),
    status text not null default 'needs_review'
        check (status in (
            'needs_review',
            'reported',
            'verified',
            'assigned',
            'restored',
            'rejected'
        )),
    location geography(Point, 4326) not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists tickets_status_idx
    on public.tickets (status);
create index if not exists tickets_priority_idx
    on public.tickets (priority);
create index if not exists tickets_created_at_idx
    on public.tickets (created_at desc);
create index if not exists tickets_location_gist_idx
    on public.tickets using gist (location);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists tickets_set_updated_at on public.tickets;
create trigger tickets_set_updated_at
    before update on public.tickets
    for each row
    execute function public.set_updated_at();

-- 4. Reports
-- Note: image_url stores the object path in the private "reports" bucket
-- (e.g. reports/2026/12/<uuid>.jpg), not a public URL.
create table if not exists public.reports (
    id uuid primary key default gen_random_uuid(),
    ticket_id uuid not null references public.tickets(id) on delete cascade,
    image_url text not null,
    description text null,
    location geography(Point, 4326) not null,
    ai_result jsonb null,
    source text not null default 'citizen'
        check (source in ('citizen', 'simulator')),
    created_at timestamptz not null default now()
);

create index if not exists reports_ticket_id_idx
    on public.reports (ticket_id);

-- 5. Clusters (used in later clustering phase)
create table if not exists public.clusters (
    id uuid primary key default gen_random_uuid(),
    feeder_id text not null references public.feeders(id) on delete restrict,
    created_at timestamptz not null default now(),
    active boolean not null default true
);

create index if not exists clusters_feeder_active_idx
    on public.clusters (feeder_id, active);

-- 6. Cluster tickets join table
create table if not exists public.cluster_tickets (
    cluster_id uuid not null references public.clusters(id) on delete cascade,
    ticket_id uuid not null references public.tickets(id) on delete cascade,
    primary key (cluster_id, ticket_id)
);

-- Row Level Security: enabled on all tables with no public/anon policies.
-- Only the backend (connecting via privileged DB credentials) accesses these tables.
alter table public.feeders enable row level security;
alter table public.poles enable row level security;
alter table public.tickets enable row level security;
alter table public.reports enable row level security;
alter table public.clusters enable row level security;
alter table public.cluster_tickets enable row level security;

-- Private Storage bucket for uploaded report photos (5 MB max, JPEG/PNG only).
-- ON CONFLICT DO UPDATE ensures the bucket stays private even if it already exists.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('reports', 'reports', false, 5242880, array['image/jpeg', 'image/png'])
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;
