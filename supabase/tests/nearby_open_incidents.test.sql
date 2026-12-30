-- Nearby open incidents: SQL check of the duplicate radius rule.
--
-- Mirrors Application/Backend/app/duplicates.py: haversine distance on a
-- 6,371,000 m sphere, a 100 m radius, a 30-day window, and incidents with a
-- closed_at excluded. Known coordinates around one reference point in New
-- Delhi (28.613900, 77.209000) pin distances that were worked out by hand:
--   0.000450 deg north  -> 50.038 m  (inside)
--   0.001350 deg north  -> 150.113 m (outside)
--   0.000300 deg east   -> 29.284 m  (inside, used by the closed incident)
--   0.000300 deg west   -> 29.284 m  (inside, used by the 31-day-old incident)
-- Everything runs in one transaction and is rolled back; the frozen
-- migration is untouched and the helper lives in pg_temp only.

begin;
create extension if not exists pgtap with schema extensions;
select plan(7);

create function pg_temp.haversine_meters(
  latitude_a double precision,
  longitude_a double precision,
  latitude_b double precision,
  longitude_b double precision
)
returns double precision
language sql
immutable
as $$
  select 6371000.0 * 2 * asin(sqrt(
    sin(radians(latitude_b - latitude_a) / 2) ^ 2
    + cos(radians(latitude_a)) * cos(radians(latitude_b))
      * sin(radians(longitude_b - longitude_a) / 2) ^ 2
  ))
$$;

-- Distance checks against the hand-worked values.
select ok(
  pg_temp.haversine_meters(28.613900, 77.209000, 28.613900, 77.209000) = 0,
  'distance from a point to itself is 0 m'
);
select ok(
  abs(pg_temp.haversine_meters(28.613900, 77.209000, 28.614350, 77.209000) - 50.038) < 0.01,
  '0.00045 deg of latitude is about 50.04 m'
);
select ok(
  abs(pg_temp.haversine_meters(28.613900, 77.209000, 28.615250, 77.209000) - 150.113) < 0.01,
  '0.00135 deg of latitude is about 150.11 m'
);

insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-000000000101', 'nearby-reporter@safaios.test');

insert into public.incidents
  (id, reporter_id, title, description, latitude, longitude, lifecycle_status, closed_at, created_at)
values
  ('40000000-0000-0000-0000-000000000001', '00000000-0000-0000-0000-000000000101',
   'Open, 50 m away', 'Should match', 28.614350, 77.209000, 'SUBMITTED', null, now()),
  ('40000000-0000-0000-0000-000000000002', '00000000-0000-0000-0000-000000000101',
   'Open, 150 m away', 'Outside the radius', 28.615250, 77.209000, 'SUBMITTED', null, now()),
  ('40000000-0000-0000-0000-000000000003', '00000000-0000-0000-0000-000000000101',
   'Closed, 29 m away', 'Closed incidents never match', 28.613900, 77.209300, 'CLOSED', now(), now()),
  ('40000000-0000-0000-0000-000000000004', '00000000-0000-0000-0000-000000000101',
   'Open, 29 m away, 31 days old', 'Outside the 30-day window', 28.613900, 77.208700, 'SUBMITTED', null,
   now() - interval '31 days');

-- The closed and old incidents sit inside the radius, so their exclusion
-- below can only come from the closed_at and created_at rules.
select ok(
  pg_temp.haversine_meters(28.613900, 77.209000, latitude::float8, longitude::float8) < 100,
  'closed incident is inside 100 m'
)
from public.incidents
where id = '40000000-0000-0000-0000-000000000003';

select ok(
  pg_temp.haversine_meters(28.613900, 77.209000, latitude::float8, longitude::float8) < 100,
  'old incident is inside 100 m'
)
from public.incidents
where id = '40000000-0000-0000-0000-000000000004';

-- The open-duplicate lookup: open, recent, located, and within 100 m.
select results_eq(
  $$
    select id
    from public.incidents
    where reporter_id = '00000000-0000-0000-0000-000000000101'
      and latitude is not null
      and closed_at is null
      and created_at >= now() - interval '30 days'
      and pg_temp.haversine_meters(28.613900, 77.209000, latitude::float8, longitude::float8) <= 100
    order by id
  $$,
  $$ values ('40000000-0000-0000-0000-000000000001'::uuid) $$,
  'only the open, recent incident inside 100 m matches'
);

select is_empty(
  $$
    select id
    from public.incidents
    where reporter_id = '00000000-0000-0000-0000-000000000101'
      and latitude is not null
      and closed_at is null
      and created_at >= now() - interval '30 days'
      and pg_temp.haversine_meters(28.620000, 77.209000, latitude::float8, longitude::float8) <= 100
  $$,
  'a report about 678 m from every incident has no matches'
);

select * from finish();
rollback;
