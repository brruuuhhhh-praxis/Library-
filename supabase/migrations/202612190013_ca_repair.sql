-- Run once in Supabase Dashboard > SQL Editor.
-- Fixes articles uploaded with the old parser: moves the lines before "CONTENT:" into a small quote line,
-- removes the "CONTENT:" word and rebuilds the short summary.
update public.library_articles
set
  body = case
    when length(trim(split_part(body, 'CONTENT:', 1))) > 0
      then '> ' || regexp_replace(trim(split_part(body, 'CONTENT:', 1)), E'\\s*\\n\\s*', ' · ', 'g')
           || E'\n\n' || trim(substr(body, position('CONTENT:' in body) + 8))
    else trim(substr(body, position('CONTENT:' in body) + 8))
  end,
  summary = left(regexp_replace(regexp_replace(trim(substr(body, position('CONTENT:' in body) + 8)), '[#*_>`|]', ' ', 'g'), '\s+', ' ', 'g'), 180),
  content_hash = null
where kind = 'current_affairs' and position('CONTENT:' in body) > 0;
