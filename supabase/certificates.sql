-- ============================================================
-- VELOR Academy — реестр сертификатов
-- Выполнить один раз: Supabase → SQL Editor → New query → вставить → Run.
-- Ключ хранится в базе только в виде хэша и в коде сайта не фигурирует.
-- ============================================================

create extension if not exists pgcrypto with schema extensions;

create table if not exists public.certificates (
  id          text primary key,                       -- VLR-2026-7F3K9Q
  full_name   text not null,
  course      text not null,
  hours       int,
  kind        text not null default 'completion',     -- completion | qualification | participation
  gender      text default 'f',                       -- f | m (для «прошёл/прошла»)
  issued_on   date not null default current_date,
  period      text,
  status      text not null default 'valid',          -- valid | revoked
  created_at  timestamptz not null default now()
);

alter table public.certificates enable row level security;

-- Читать может любой (страница проверки по QR). Писать напрямую — никто.
drop policy if exists "certificates public read" on public.certificates;
create policy "certificates public read" on public.certificates for select using (true);

-- Секретный ключ выдачи (только хэш). Таблица закрыта для всех.
create table if not exists public.cert_admin (
  id int primary key default 1,
  pass_hash text not null
);
alter table public.cert_admin enable row level security;

-- Пароль админки (он же право выпуска сертификатов) генерируется самой базой и показывается ОДИН раз в результате ниже.
-- Если ключ уже был создан раньше — он НЕ перезаписывается (чтобы сменить: delete from public.cert_admin; и запустить снова).
drop table if exists _cert_new_key;
create temp table _cert_new_key as
  select 'VLR-' || upper(substr(md5(random()::text || clock_timestamp()::text), 1, 4)) || '-'
              || upper(substr(md5(random()::text || clock_timestamp()::text), 1, 4)) || '-'
              || upper(substr(md5(random()::text || clock_timestamp()::text), 1, 4)) as key;

insert into public.cert_admin (id, pass_hash)
select 1, extensions.crypt(key, extensions.gen_salt('bf')) from _cert_new_key
on conflict (id) do update set pass_hash = excluded.pass_hash;

create or replace function public.cert_check(p_pass text) returns boolean
language sql security definer set search_path = public, extensions as $$
  select exists (select 1 from public.cert_admin where id = 1 and pass_hash = extensions.crypt(p_pass, pass_hash));
$$;

-- Вход в админку сайта: проверяет пароль (он же право выпуска сертификатов)
create or replace function public.cert_login(p_pass text) returns boolean
language sql security definer set search_path = public, extensions as $$
  select public.cert_check(p_pass);
$$;

create or replace function public.cert_issue(
  p_pass text, p_id text, p_name text, p_course text, p_hours int,
  p_kind text, p_issued date, p_period text, p_gender text
) returns public.certificates
language plpgsql security definer set search_path = public, extensions as $$
declare r public.certificates;
begin
  if not public.cert_check(p_pass) then raise exception 'Неверный ключ выдачи'; end if;
  insert into public.certificates (id, full_name, course, hours, kind, issued_on, period, gender)
  values (upper(p_id), p_name, p_course, p_hours, coalesce(p_kind, 'completion'),
          coalesce(p_issued, current_date), p_period, coalesce(p_gender, 'f'))
  returning * into r;
  return r;
end $$;

create or replace function public.cert_set_status(p_pass text, p_id text, p_status text) returns void
language plpgsql security definer set search_path = public, extensions as $$
begin
  if not public.cert_check(p_pass) then raise exception 'Неверный ключ выдачи'; end if;
  if p_status not in ('valid', 'revoked') then raise exception 'Неверный статус'; end if;
  update public.certificates set status = p_status where id = p_id;
end $$;

create or replace function public.cert_delete(p_pass text, p_id text) returns void
language plpgsql security definer set search_path = public, extensions as $$
begin
  if not public.cert_check(p_pass) then raise exception 'Неверный ключ выдачи'; end if;
  delete from public.certificates where id = p_id;
end $$;

revoke all on function public.cert_check(text) from public, anon, authenticated;
grant execute on function public.cert_issue(text,text,text,text,int,text,date,text,text) to anon, authenticated;
grant execute on function public.cert_set_status(text,text,text) to anon, authenticated;
grant execute on function public.cert_delete(text,text) to anon, authenticated;
grant execute on function public.cert_login(text) to anon, authenticated;

-- Показать сгенерированный ключ (только при первой установке)
select case when (select count(*) from public.cert_admin) = 1
             and extensions.crypt((select key from _cert_new_key), (select pass_hash from public.cert_admin where id = 1))
                 = (select pass_hash from public.cert_admin where id = 1)
            then (select key from _cert_new_key)
            else 'пароль уже был создан раньше — новый: запустите reset_key.sql' end as "ПАРОЛЬ АДМИНКИ (сохраните)";
