-- Leitura pública das tabelas usadas pelo scraper/dashboard no Opto.
-- Rode no SQL Editor do projeto Opto se quiser acesso via anon key no browser.

alter table public.scraper_latest enable row level security;
alter table public.produtos enable row level security;
alter table public.precos enable row level security;

drop policy if exists "scraper_latest_public_read" on public.scraper_latest;
create policy "scraper_latest_public_read"
  on public.scraper_latest
  for select
  to anon, authenticated
  using (true);

drop policy if exists "produtos_public_read" on public.produtos;
create policy "produtos_public_read"
  on public.produtos
  for select
  to anon, authenticated
  using (true);

drop policy if exists "precos_public_read" on public.precos;
create policy "precos_public_read"
  on public.precos
  for select
  to anon, authenticated
  using (true);

grant select on public.scraper_latest to anon, authenticated;
grant select on public.produtos to anon, authenticated;
grant select on public.precos to anon, authenticated;
