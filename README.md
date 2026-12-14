# Monitor personale

Due versioni della stessa app, con lo stesso login e gli stessi dati:

| Versione | Cartella | Link |
|---|---|---|
| **Monitor JavaScript** | `/` | https://francescomarchione.github.io/monitor-personale/ |
| **Monitor TypeScript** (nuovo design animato) | `/typescript/` | https://francescomarchione.github.io/monitor-personale/typescript/ |

App web per fissare obiettivi e fare il check-in serale delle abitudini (sonno, allenamento, programmazione, spese…).

- **Oggi**: compili la giornata con sì/no, numeri o testo e vedi la striscia degli ultimi 7 giorni.
- **Obiettivi**: obiettivi con orizzonte, scadenza e barra di progresso.
- **Campi**: definisci tu le voci del check-in e il loro ordine.
- **Il mio /ciao**: genera il testo del check-in e una skill pronta da copiare.
- Esportazione dei dati in JSON.

## Tecnologie

- HTML, CSS e JavaScript senza framework, in un solo file
- Firebase Authentication (accesso con Google)
- Cloud Firestore, con regole che isolano i dati di ogni utente
- Hosting su GitHub Pages

## Avvio in locale

1. Crea un progetto su [Firebase](https://console.firebase.google.com), attiva **Authentication > Google** e **Firestore**.
2. Copia la configurazione web in `firebase-config.js`.
3. Incolla il contenuto di `firestore.rules` in **Firestore > Regole** e pubblica.
4. Servi la cartella, ad esempio con `npx serve .`, e aggiungi `localhost` ai domini autorizzati se serve.

## Versione TypeScript

Sorgenti in `typescript/src/` (`main.ts` per la logica, `types.d.ts` per i tipi di Firebase e Firestore), compilati in modalità `strict`.

```bash
cd typescript
npx tsc -p .        # compila src/ in dist/
python3 build.py    # inserisce dist/main.js in index.html
```

Usa lo stesso `firebase-config.js` della root.
