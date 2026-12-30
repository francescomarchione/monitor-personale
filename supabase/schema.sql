-- Monitor personale: tabelle, regole di accesso (RLS) e funzioni per Supabase.
-- Incolla tutto in Supabase > SQL Editor e premi Run. Si può rieseguire senza perdere dati.

-- ---------- Tabelle ----------

create table if not exists public.profili (
  id uuid primary key references auth.users (id) on delete cascade,
  nome text not null default '',
  nome_lower text generated always as (lower(nome)) stored
);
create index if not exists profili_nome_lower on public.profili (nome_lower text_pattern_ops);

create table if not exists public.impostazioni (
  utente_id uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  cmd text, nome text, intro text
);

create table if not exists public.campi (
  id text not null,
  utente_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  nome text not null,
  tipo text not null check (tipo in ('sn', 'num', 'txt')),
  regola text,
  ordine real not null default 0,
  primary key (utente_id, id)
);

create table if not exists public.obiettivi (
  id text not null,
  utente_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  campo_id text,
  titolo text not null,
  orizzonte text,
  scadenza text,
  progresso integer not null default 0 check (progresso between 0 and 100),
  nota text,
  primary key (utente_id, id)
);

create table if not exists public.giorni (
  utente_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  data text not null check (data ~ '^\d{4}-\d{2}-\d{2}$'),
  valori jsonb not null default '{}',
  note text,
  salvato timestamptz not null default now(),
  primary key (utente_id, data)
);

create table if not exists public.richieste (
  da uuid not null references auth.users (id) on delete cascade,
  a uuid not null references auth.users (id) on delete cascade,
  stato text not null default 'in attesa' check (stato in ('in attesa', 'accettata')),
  creata timestamptz not null default now(),
  accettata timestamptz,
  primary key (da, a),
  check (da <> a)
);

-- Colonne aggiunte dopo la prima versione
alter table public.obiettivi add column if not exists campo_id text;
alter table public.obiettivi add column if not exists progresso integer not null default 0;

-- ---------- Limiti contro abusi (testi troppo lunghi, troppe righe) ----------

do $$
declare c record;
begin
  for c in select * from (values
    ('profili', 'profili_nome_len', $c$char_length(nome) <= 80$c$),
    ('impostazioni', 'impostazioni_len', $c$char_length(coalesce(cmd, '')) <= 40 and char_length(coalesce(nome, '')) <= 80 and char_length(coalesce(intro, '')) <= 200$c$),
    ('campi', 'campi_len', $c$char_length(id) <= 40 and char_length(nome) <= 80 and char_length(coalesce(regola, '')) <= 200$c$),
    ('obiettivi', 'obiettivi_len', $c$char_length(id) <= 40 and char_length(titolo) <= 200 and char_length(coalesce(nota, '')) <= 300 and char_length(coalesce(orizzonte, '')) <= 40 and coalesce(scadenza, '') ~ '^(\d{4}-\d{2}-\d{2})?$'$c$),
    ('giorni', 'giorni_len', $c$char_length(coalesce(note, '')) <= 2000 and pg_column_size(valori) <= 20000$c$)
  ) as v(tab, nome, expr) loop
    if not exists (select 1 from pg_constraint where conname = c.nome) then
      execute format('alter table public.%I add constraint %I check (%s) not valid', c.tab, c.nome, c.expr);
    end if;
  end loop;
end $$;

-- Massimo di righe per utente: 50 campi, 100 obiettivi, 50 richieste inviate in attesa
create or replace function public.limite_righe() returns trigger
language plpgsql security definer set search_path = public as $$
declare n int; massimo int := tg_argv[0]::int;
begin
  if tg_table_name = 'richieste' then
    select count(*) into n from public.richieste where da = new.da and stato = 'in attesa';
  else
    -- un upsert su una riga che esiste già è una modifica, non una riga nuova
    execute format('select count(*) from public.%I where utente_id = $1 and id = $2', tg_table_name) into n using new.utente_id, new.id;
    if n > 0 then return new; end if;
    execute format('select count(*) from public.%I where utente_id = $1', tg_table_name) into n using new.utente_id;
  end if;
  if n >= massimo then
    raise exception 'Limite raggiunto: massimo % elementi', massimo;
  end if;
  return new;
end $$;

drop trigger if exists limite on public.campi;
create trigger limite before insert on public.campi for each row execute function public.limite_righe('50');
drop trigger if exists limite on public.obiettivi;
create trigger limite before insert on public.obiettivi for each row execute function public.limite_righe('100');
drop trigger if exists limite on public.richieste;
create trigger limite before insert on public.richieste for each row execute function public.limite_righe('50');

-- ---------- Profilo creato alla registrazione ----------

create or replace function public.nuovo_profilo() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profili (id, nome)
  values (new.id, coalesce(nullif(trim(new.raw_user_meta_data ->> 'nome'), ''), nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''), split_part(new.email, '@', 1)))
  on conflict (id) do nothing;
  return new;
end $$;

-- Profili per chi si era registrato prima di eseguire questo file
insert into public.profili (id, nome)
select u.id, coalesce(nullif(trim(u.raw_user_meta_data ->> 'nome'), ''), nullif(trim(u.raw_user_meta_data ->> 'full_name'), ''), split_part(u.email, '@', 1))
from auth.users u
on conflict (id) do nothing;

drop trigger if exists al_nuovo_utente on auth.users;
create trigger al_nuovo_utente after insert on auth.users
  for each row execute function public.nuovo_profilo();

-- ---------- Amicizia ----------

-- true se l'utente collegato e "altro" hanno un'amicizia accettata
create or replace function public.sono_amici(altro uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from public.richieste
    where stato = 'accettata'
      and ((da = auth.uid() and a = altro) or (da = altro and a = auth.uid()))
  );
$$;

-- Accetta la richiesta che "mittente" ha mandato all'utente collegato
create or replace function public.accetta_richiesta(mittente uuid) returns void
language sql security definer set search_path = public as $$
  update public.richieste set stato = 'accettata', accettata = now()
  where da = mittente and a = auth.uid() and stato = 'in attesa';
$$;

revoke execute on function public.accetta_richiesta(uuid) from public, anon;
grant execute on function public.accetta_richiesta(uuid) to authenticated;
revoke execute on function public.sono_amici(uuid) from public, anon;
grant execute on function public.sono_amici(uuid) to authenticated;

-- ---------- Regole di accesso ----------

-- Permessi sulle tabelle per gli utenti collegati (le righe visibili le decidono poi le regole RLS)
grant usage on schema public to authenticated;
grant select, insert, update on public.profili to authenticated;
grant select, insert, update, delete on public.impostazioni, public.campi, public.obiettivi, public.giorni to authenticated;
grant select, insert, delete on public.richieste to authenticated;

alter table public.profili enable row level security;
alter table public.impostazioni enable row level security;
alter table public.campi enable row level security;
alter table public.obiettivi enable row level security;
alter table public.giorni enable row level security;
alter table public.richieste enable row level security;

-- Profili: tutti gli utenti registrati li vedono (serve per la ricerca), ognuno cambia solo il suo nome.
drop policy if exists "profili leggibili" on public.profili;
create policy "profili leggibili" on public.profili for select to authenticated using (true);
drop policy if exists "crea profilo mio" on public.profili;
create policy "crea profilo mio" on public.profili for insert to authenticated with check (id = auth.uid());
drop policy if exists "profilo mio" on public.profili;
create policy "profilo mio" on public.profili for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

-- Dati personali: il proprietario fa tutto, gli amici possono solo leggere.
do $$
declare t text;
begin
  foreach t in array array['impostazioni', 'campi', 'obiettivi', 'giorni'] loop
    execute format('drop policy if exists "proprietario" on public.%I', t);
    execute format('create policy "proprietario" on public.%I for all to authenticated
                    using (utente_id = auth.uid()) with check (utente_id = auth.uid())', t);
    execute format('drop policy if exists "amici leggono" on public.%I', t);
    execute format('create policy "amici leggono" on public.%I for select to authenticated
                    using (public.sono_amici(utente_id))', t);
  end loop;
end $$;

-- Richieste: le vedono i due interessati; si manda solo a proprio nome e "in attesa";
-- si accetta solo con accetta_richiesta(); rifiutare, annullare o togliere l'amicizia: chiunque dei due.
drop policy if exists "richieste mie" on public.richieste;
create policy "richieste mie" on public.richieste for select to authenticated
  using (auth.uid() in (da, a));
drop policy if exists "invia richiesta" on public.richieste;
create policy "invia richiesta" on public.richieste for insert to authenticated
  with check (da = auth.uid() and stato = 'in attesa' and accettata is null);
drop policy if exists "togli richiesta" on public.richieste;
create policy "togli richiesta" on public.richieste for delete to authenticated
  using (auth.uid() in (da, a));
