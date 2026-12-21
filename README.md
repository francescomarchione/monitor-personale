# Monitor personale

App web per fissare obiettivi e fare il check-in serale delle abitudini (sonno, allenamento, programmazione, spese…).

- **Oggi**: compili la giornata con sì/no, numeri o testo e vedi la striscia degli ultimi 7 giorni.
- **Obiettivi**: obiettivi con orizzonte, scadenza e barra di progresso.
- **Campi**: definisci tu le voci del check-in e il loro ordine.
- **Il mio /ciao**: genera il testo del check-in e una skill pronta da copiare.
- **Amici**: cerchi le persone per nome, mandi una richiesta e, se viene accettata, vedete a vicenda obiettivi, campi e andamento degli ultimi 14 giorni.
- Esportazione dei dati in JSON.

## Tecnologie

- HTML, CSS e JavaScript senza framework, in un solo file
- Firebase Authentication (accesso con Google)
- Cloud Firestore, con regole che isolano i dati di ogni utente e li aprono solo agli amici accettati
- Hosting su GitHub Pages

## Avvio in locale

1. Crea un progetto su [Firebase](https://console.firebase.google.com), attiva **Authentication > Google** e **Firestore**.
2. Copia la configurazione web in `firebase-config.js`.
3. Incolla il contenuto di `firestore.rules` in **Firestore > Regole** e pubblica.
4. Servi la cartella, ad esempio con `npx serve .`, e aggiungi `localhost` ai domini autorizzati se serve.

## Dati su Firestore

- `data/users/{uid}/...`: impostazioni, campi, obiettivi e giorni di ogni utente.
- `profili/{uid}`: nome e foto pubblici, usati dalla ricerca.
- `richieste/{da}_{a}`: richieste di amicizia, con `stato` `in attesa` o `accettata`.

Dopo ogni modifica a `firestore.rules`, incolla di nuovo il file in **Firestore > Regole** e pubblica.
