-- Rode no Supabase SQL Editor (projetos já existentes).
-- Hash dos dados básicos da listagem para o modo incremental.

alter table public.produtos
  add column if not exists listing_hash text;

create index if not exists produtos_listing_hash_idx
  on public.produtos (loja, listing_hash);
