# Monitor personale

App web per fissare obiettivi e fare il check-in serale delle abitudini (sonno, allenamento, programmazione, spese…).

- **Oggi**: compili la giornata con sì/no, numeri o testo e vedi la striscia degli ultimi 7 giorni.
- **Obiettivi**: obiettivi con orizzonte, scadenza e barra di progresso.
- **Campi**: definisci tu le voci del check-in e il loro ordine.
- **Il mio /ciao**: genera il testo del check-in e una skill pronta da copiare.
- **Amici**: cerchi le persone per nome, mandi una richiesta e, se viene accettata, vedete a vicenda obiettivi, campi e andamento degli ultimi 14 giorni.
- Esportazione dei dati in JSON.

## Tecnologie

- HTML, CSS e JavaScript senza framework, in un solo file (`index.html`), pubblicato su GitHub Pages
- [Supabase](https://supabase.com): login con email e password e database Postgres
- Regole di accesso per riga (RLS) in `supabase/schema.sql`: ognuno scrive solo i propri dati, gli amici accettati li possono leggere
- Libreria `@supabase/supabase-js` 2.120.0 inclusa in `vendor/supabase.js`

## Configurazione Supabase

1. In Supabase apri **SQL Editor**, incolla tutto `supabase/schema.sql` e premi **Run**. Si può rieseguire senza perdere dati.
2. In **Authentication > URL Configuration** metti come Site URL l'indirizzo del sito, per esempio `https://francescomarchione.github.io/monitor-personale/`.
3. Per il pulsante "Entra con Google": **Authentication > Providers > Google**, attivalo con Client ID e Secret di Google Cloud (nella console Google aggiungi come redirect URI quello che ti mostra Supabase).
4. In **Project Settings > API** copia Project URL e chiave anon/publishable in `supabase-config.js`. La chiave service_role non va mai nel sito.

## Dati

- `profili`: nome pubblico per la ricerca, creato da solo alla registrazione
- `impostazioni`, `campi`, `obiettivi`, `giorni`: dati personali
- `richieste`: amicizie (`in attesa` o `accettata`); si accetta con la funzione `accetta_richiesta`

## Avvio in locale

Servi la cartella, per esempio con `python -m http.server`, e apri http://localhost:8000.
Aggiungi `http://localhost:8000` tra i Redirect URL di Supabase se usi la conferma via email.
