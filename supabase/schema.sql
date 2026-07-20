-- OPTO Review Scraper — schema de produção (Supabase)
-- Supabase Dashboard → SQL Editor → New query → Run

create extension if not exists "pgcrypto";

create table if not exists public.produtos (
  id text primary key,
  coletado_em timestamptz,
  loja text not null,
  categoria text,
  categoria_display text,
  tipo_categoria text,
  nome_original text,
  nome_limpo text,
  link text not null,
  disponivel boolean not null default true,
  preco numeric(12, 2),
  preco_sem_desconto numeric(12, 2),
  tem_desconto boolean not null default false,
  desconto_percentual numeric(5, 2),
  imagem_url text,
  marca text,
  modelo text,
  grupo_produto text,
  listing_hash text,
  especificacoes_padronizadas jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists produtos_link_loja_uidx
  on public.produtos (loja, link);

create index if not exists produtos_loja_idx on public.produtos (loja);
create index if not exists produtos_categoria_idx on public.produtos (categoria);
create index if not exists produtos_preco_idx on public.produtos (preco);
create index if not exists produtos_grupo_idx on public.produtos (grupo_produto);
create index if not exists produtos_listing_hash_idx on public.produtos (loja, listing_hash);
create index if not exists produtos_specs_gin_idx
  on public.produtos using gin (especificacoes_padronizadas);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists produtos_set_updated_at on public.produtos;
create trigger produtos_set_updated_at
  before update on public.produtos
  for each row execute function public.set_updated_at();

create table if not exists public.precos_historico (
  id uuid primary key default gen_random_uuid(),
  produto_id text not null references public.produtos (id) on update cascade on delete cascade,
  loja text not null,
  preco numeric(12, 2),
  preco_sem_desconto numeric(12, 2),
  coletado_em timestamptz not null default now()
);

create index if not exists precos_historico_produto_idx
  on public.precos_historico (produto_id, coletado_em desc);

create or replace function public.log_preco_historico()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if tg_op = 'INSERT'
     or new.preco is distinct from old.preco
     or new.preco_sem_desconto is distinct from old.preco_sem_desconto then
    insert into public.precos_historico (produto_id, loja, preco, preco_sem_desconto, coletado_em)
    values (
      new.id,
      new.loja,
      new.preco,
      new.preco_sem_desconto,
      coalesce(new.coletado_em, now())
    );
  end if;
  return new;
end;
$$;

drop trigger if exists produtos_log_preco_historico on public.produtos;
create trigger produtos_log_preco_historico
  after insert or update on public.produtos
  for each row execute function public.log_preco_historico();

create or replace view public.v_produtos_resumo
with (security_invoker = true)
as
select
  p.id,
  p.loja,
  p.categoria_display,
  p.nome_limpo,
  p.preco,
  p.preco_sem_desconto,
  p.tem_desconto,
  p.marca,
  p.modelo,
  p.grupo_produto,
  coalesce(g.qtd_lojas, 1) as qtd_lojas,
  coalesce(g.lojas_lista, p.loja) as lojas_lista,
  p.coletado_em,
  p.link
from public.produtos p
left join (
  select
    grupo_produto,
    count(distinct loja)::int as qtd_lojas,
    string_agg(distinct loja, ', ' order by loja) as lojas_lista
  from public.produtos
  where disponivel = true
    and grupo_produto is not null
    and btrim(grupo_produto) <> ''
  group by grupo_produto
) g on g.grupo_produto = p.grupo_produto
where p.disponivel = true
order by p.coletado_em desc nulls last;

-- RLS (produção): leitura pública; escrita só via service_role (scraper / CI)
alter table public.produtos enable row level security;
alter table public.precos_historico enable row level security;

drop policy if exists "produtos_public_read" on public.produtos;
create policy "produtos_public_read"
  on public.produtos
  for select
  to anon, authenticated
  using (disponivel = true);

drop policy if exists "precos_historico_public_read" on public.precos_historico;
create policy "precos_historico_public_read"
  on public.precos_historico
  for select
  to anon, authenticated
  using (true);

grant usage on schema public to anon, authenticated;
grant select on public.produtos to anon, authenticated;
grant select on public.precos_historico to anon, authenticated;
grant select on public.v_produtos_resumo to anon, authenticated;
