-- Rode no Supabase SQL Editor se o banco já existia antes do campo grupo_produto

alter table public.produtos
  add column if not exists grupo_produto text;

create index if not exists produtos_grupo_idx on public.produtos (grupo_produto);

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

grant select on public.v_produtos_resumo to anon, authenticated;
