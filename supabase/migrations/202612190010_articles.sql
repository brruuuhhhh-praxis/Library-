-- Run once in Supabase Dashboard > SQL Editor (safe to re-run).
create table if not exists public.library_articles (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(title) between 3 and 200),
  summary text check (summary is null or char_length(summary) <= 400),
  body text not null check (char_length(body) between 10 and 60000),
  cover_url text,
  status text not null default 'draft' check (status in ('draft', 'published')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  published_at timestamptz
);
create index if not exists library_articles_pub_idx on public.library_articles (published_at desc) where status = 'published';

alter table public.library_articles enable row level security;
grant select on public.library_articles to anon, authenticated;
grant insert, update, delete on public.library_articles to authenticated;

drop policy if exists "Public reads published articles" on public.library_articles;
create policy "Public reads published articles" on public.library_articles
  for select to anon, authenticated
  using (status = 'published' or (auth.uid() is not null and public.is_library_admin()));
drop policy if exists "Admins insert articles" on public.library_articles;
create policy "Admins insert articles" on public.library_articles
  for insert to authenticated with check (public.is_library_admin());
drop policy if exists "Admins update articles" on public.library_articles;
create policy "Admins update articles" on public.library_articles
  for update to authenticated using (public.is_library_admin()) with check (public.is_library_admin());
drop policy if exists "Admins delete articles" on public.library_articles;
create policy "Admins delete articles" on public.library_articles
  for delete to authenticated using (public.is_library_admin());

-- Image storage (public read, admin-only upload/delete)
insert into storage.buckets (id, name, public) values ('article-images', 'article-images', true)
  on conflict (id) do nothing;
drop policy if exists "Public read article images" on storage.objects;
create policy "Public read article images" on storage.objects
  for select to anon, authenticated using (bucket_id = 'article-images');
drop policy if exists "Admins upload article images" on storage.objects;
create policy "Admins upload article images" on storage.objects
  for insert to authenticated with check (bucket_id = 'article-images' and public.is_library_admin());
drop policy if exists "Admins delete article images" on storage.objects;
create policy "Admins delete article images" on storage.objects
  for delete to authenticated using (bucket_id = 'article-images' and public.is_library_admin());

notify pgrst, 'reload schema';
