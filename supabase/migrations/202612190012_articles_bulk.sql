-- Run once in Supabase Dashboard > SQL Editor (safe to re-run). Needs migration 0010 (library_articles) first.
alter table public.library_articles
  add column if not exists kind text not null default 'issue' check (kind in ('issue', 'current_affairs')),
  add column if not exists category text,
  add column if not exists slug text,
  add column if not exists content_hash text,
  add column if not exists pub_date date;

create unique index if not exists library_articles_slug_uniq on public.library_articles (slug) where slug is not null;
create unique index if not exists library_articles_hash_uniq on public.library_articles (content_hash) where content_hash is not null;
create index if not exists library_articles_ca_idx on public.library_articles (pub_date desc, published_at desc)
  where kind = 'current_affairs' and status = 'published';

notify pgrst, 'reload schema';
