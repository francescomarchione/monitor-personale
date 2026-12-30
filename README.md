# Monitor personale

App web per fissare obiettivi e fare il check-in serale delle abitudini (sonno, allenamento, programmazione, spese…), con più utenti e amici.

- **Oggi**: compili la giornata con sì/no, numeri o testo e vedi la striscia degli ultimi 7 giorni.
- **Obiettivi**: obiettivi con orizzonte, scadenza e barra di progresso.
- **Campi**: definisci tu le voci del check-in e il loro ordine.
- **Il mio /ciao**: genera il testo del check-in e una skill pronta da copiare.
- **Amici**: cerchi le persone per nome, mandi una richiesta e, se viene accettata, vedete a vicenda obiettivi, campi e andamento degli ultimi 14 giorni.
- Esportazione dei dati in JSON.

## Tecnologie

- Frontend: HTML, CSS e JavaScript senza framework, in `public/index.html`
- Backend: Python con Flask (`app.py`)
- Database: **Postgres** in produzione (Neon), **SQLite** in locale se non c'è `DATABASE_URL`
- Login con email e password (password salvate come hash, sessione in cookie firmato)

## Avvio in locale

```bash
python -m venv .venv
source .venv/bin/activate        # su Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Poi apri http://127.0.0.1:5000. Senza `DATABASE_URL` i dati vanno in `monitor.db` (SQLite).
Per provare con Postgres: `DATABASE_URL=postgresql://utente:password@host/db python app.py`.

## Pubblicazione su Vercel con Neon (gratis)

1. Entra su [vercel.com](https://vercel.com/signup) con il tuo account GitHub.
2. **Add New > Project**, importa `monitor-personale` e premi **Deploy**.
3. Nel progetto apri **Storage > Create Database > Neon**, piano Free, e collegalo al progetto.
   Vercel aggiunge da solo la variabile `DATABASE_URL`.
4. Rifai il deploy (Deployments > ... > Redeploy). Le tabelle si creano da sole al primo avvio.

La `SECRET_KEY` delle sessioni, se non la imposti tu come variabile d'ambiente, viene creata una volta e salvata nel database.

## API

Tutte sotto `/api`, in JSON. Le richieste che modificano dati richiedono l'header `X-Requested-With: monitor`.

| Metodo | Percorso | Cosa fa |
|---|---|---|
| POST | `/registrati`, `/accedi`, `/esci` | Account |
| GET | `/io` | Utente collegato |
| PUT | `/profilo` | Cambia il nome pubblico |
| GET, PUT | `/impostazioni` | Comando /ciao |
| GET · PUT, DELETE | `/campi` · `/campi/<id>` | Campi del check-in |
| GET · PUT, DELETE | `/obiettivi` · `/obiettivi/<id>` | Obiettivi |
| GET · GET, PUT | `/giorni?da=&a=` · `/giorni/<data>` | Giornate |
| GET | `/esporta` | Tutti i miei dati |
| GET | `/utenti?q=` | Cerca persone per nome |
| GET, POST | `/richieste` | Richieste ricevute e inviate, nuova richiesta |
| POST | `/richieste/<id>/accetta` | Accetta |
| DELETE | `/richieste/<id>` | Rifiuta, annulla o togli amico |
| GET | `/amici/<id>?da=&a=` | Campi, obiettivi e giornate di un amico |
