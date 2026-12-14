-- Сгенерировать НОВЫЙ пароль админки (вход + выпуск сертификатов) и показать его.
-- Старый пароль сразу перестаёт работать.
-- Запуск: Supabase → SQL Editor → New query → вставить → Run.
-- (Если таблиц сертификатов ещё нет — сначала один раз запустите certificates.sql.)

with k as (
  select 'VLR-' || upper(substr(md5(random()::text || clock_timestamp()::text), 1, 4))
      || '-'    || upper(substr(md5(random()::text || clock_timestamp()::text), 5, 4))
      || '-'    || upper(substr(md5(random()::text || clock_timestamp()::text), 9, 4)) as key
), saved as (
  insert into public.cert_admin (id, pass_hash)
  select 1, extensions.crypt(key, extensions.gen_salt('bf')) from k
  on conflict (id) do update set pass_hash = excluded.pass_hash
  returning 1
)
select key as "НОВЫЙ ПАРОЛЬ АДМИНКИ — сохраните" from k, saved;
