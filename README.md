# Monitor personale

App web per fissare obiettivi e fare il check-in serale delle abitudini (sonno, allenamento, programmazione, spese…), con più utenti e amici.

- **Oggi**: compili la giornata con sì/no, numeri o testo e vedi la striscia degli ultimi 7 giorni.
- **Obiettivi**: obiettivi con orizzonte, scadenza e barra di progresso.
- **Campi**: definisci tu le voci del check-in e il loro ordine.
- **Il mio /ciao**: genera il testo del check-in e una skill pronta da copiare.
- **Amici**: cerchi le persone per nome, mandi una richiesta e, se viene accettata, vedete a vicenda obiettivi, campi e andamento degli ultimi 14 giorni.
- Esportazione dei dati in JSON.

## Tecnologie

- Frontend: HTML, CSS e JavaScript senza framework, in `index.html`
- Backend: Python con Flask (`app.py`)
- Database: SQLite (`monitor.db`, creato da solo al primo avvio)
- Login con email e password (password salvate come hash, sessione in cookie firmato)

## Avvio in locale

```bash
python -m venv .venv
source .venv/bin/activate        # su Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Poi apri http://127.0.0.1:5000

## Pubblicazione su PythonAnywhere (gratis)

1. Crea un account su [pythonanywhere.com](https://www.pythonanywhere.com) (piano Beginner).
2. Apri una **Bash console** e scrivi:
   ```bash
   git clone https://github.com/francescomarchione/monitor-personale.git
   cd monitor-personale
   mkvirtualenv monitor --python=python3.10
   pip install -r requirements.txt
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Copia la stringa lunga che stampa l'ultimo comando: è la tua `SECRET_KEY`.
3. Vai su **Web > Add a new web app > Manual configuration > Python 3.10**.
4. In **Virtualenv** scrivi `monitor`.
5. Apri il **WSGI configuration file** e sostituisci tutto con:
   ```python
   import os, sys
   os.environ["SECRET_KEY"] = "INCOLLA_QUI_LA_STRINGA_LUNGA"
   path = os.path.expanduser("~/monitor-personale")
   if path not in sys.path:
       sys.path.insert(0, path)
   from app import app as application
   ```
6. Attiva **Force HTTPS** e premi **Reload**. L'app è su `https://TUONOME.pythonanywhere.com`.

Per aggiornare: nella console `cd ~/monitor-personale && git pull`, poi **Reload** nella scheda Web.
Il database `monitor.db` resta nella cartella e non viene toccato da `git pull`.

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
