alter table public.current_affairs add column if not exists exam_hook text;

notify pgrst, 'reload schema';
