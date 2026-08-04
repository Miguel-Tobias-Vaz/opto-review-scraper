-- Quarentena de specs incompletas (scraper).
-- Rode no SQL Editor do Supabase (schema public — funciona com flat e Opto).

create table if not exists public.scraper_quarantine (
  id text primary key,
  loja text not null,
  link text not null,
  categoria text,
  motivo text not null default 'specs_incompletas',
  marcado_em timestamptz not null default now()
);

create index if not exists scraper_quarantine_loja_idx
  on public.scraper_quarantine (loja);

alter table public.scraper_quarantine enable row level security;

-- service_role ignora RLS; sem policy para anon (só backend do scraper).
