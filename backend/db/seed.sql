-- Sample feeders and poles for demo/testing.
-- Safe to re-run: updates the sample records in place if you change the
-- centre coordinates or section name below.

set search_path to public, extensions;

do $$
declare
    -- Edit these three values to relocate all sample feeders and poles:
    base_lat double precision := 11.8745;
    base_lon double precision := 75.3704;
    section_name text := 'Kannur (sample data)';
begin
    -- Sample feeders
    insert into public.feeders (id, name, section)
    values
        ('FDR-KNR-01', 'Kannur Town Feeder 1 (sample)', section_name),
        ('FDR-KNR-02', 'Kannur Town Feeder 2 (sample)', section_name)
    on conflict (id) do update
    set name = excluded.name,
        section = excluded.section;

    -- Sample poles (PostGIS ST_MakePoint takes longitude first, then latitude)
    -- POLE-KNR-01..04 are all on FDR-KNR-01 within 50 m of (base_lat, base_lon):
    --   POLE-KNR-01: ~0 m
    --   POLE-KNR-02: ~23 m
    --   POLE-KNR-03: ~27 m
    --   POLE-KNR-04: ~35 m
    -- POLE-KNR-05 is on FDR-KNR-01 at ~82 m (outside the 50 m radius).
    -- POLE-KNR-06..08 are on FDR-KNR-02 (~170 m to ~260 m away).
    insert into public.poles (id, feeder_id, location)
    values
        ('POLE-KNR-01', 'FDR-KNR-01', ST_SetSRID(ST_MakePoint(base_lon + 0.00000, base_lat + 0.00000), 4326)::geography),
        ('POLE-KNR-02', 'FDR-KNR-01', ST_SetSRID(ST_MakePoint(base_lon + 0.00010, base_lat + 0.00018), 4326)::geography),
        ('POLE-KNR-03', 'FDR-KNR-01', ST_SetSRID(ST_MakePoint(base_lon + 0.00020, base_lat - 0.00015), 4326)::geography),
        ('POLE-KNR-04', 'FDR-KNR-01', ST_SetSRID(ST_MakePoint(base_lon - 0.00020, base_lat + 0.00025), 4326)::geography),
        ('POLE-KNR-05', 'FDR-KNR-01', ST_SetSRID(ST_MakePoint(base_lon + 0.00025, base_lat + 0.00070), 4326)::geography),
        ('POLE-KNR-06', 'FDR-KNR-02', ST_SetSRID(ST_MakePoint(base_lon + 0.00140, base_lat + 0.00060), 4326)::geography),
        ('POLE-KNR-07', 'FDR-KNR-02', ST_SetSRID(ST_MakePoint(base_lon + 0.00175, base_lat + 0.00085), 4326)::geography),
        ('POLE-KNR-08', 'FDR-KNR-02', ST_SetSRID(ST_MakePoint(base_lon + 0.00210, base_lat + 0.00110), 4326)::geography)
    on conflict (id) do update
    set feeder_id = excluded.feeder_id,
        location = excluded.location;
end
$$;
