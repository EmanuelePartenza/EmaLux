EmaLux

EmaLux è una piccola web-app privata pensata per due persone (Ema & Lux) che permette:

Gestione progetti personali

Progetti di tipo Conti (registro prestiti tra 2 persone)

Progetti di tipo Blog (articoli condivisi tra gli stessi utenti)

Accesso tramite login (utenti definiti in USERS_JSON)

Dati salvati in SQLite in locale e Postgres in produzione (Render)

Funzionalità
🔐 Autenticazione

Login solo per utenti registrati

Password salvate hashate

In locale le credenziali sono lette da Users_Json.txt

Su Render le credenziali sono lette da USERS_JSON (variabile di ambiente)

💸 Progetti Conti

Due partecipanti fissi: Ema e Lux

Inserimento prestiti (es. Ema + 500 oppure Lux 22,43)

Calcolo saldo automatico:

Saldo > 0 → Lux deve soldi a Ema

Saldo < 0 → Ema deve soldi a Lux

Modifica ed eliminazione singola transazione

📝 Progetti Blog

Creazione articoli con titolo, slug, contenuto

Lista articoli

Modifica ed eliminazione articoli

Stile minimal

Tecnologia
Componente	Utilizzo
Flask	Backend e routing
SQLAlchemy	ORM per DB
SQLite	Database locale (sviluppo)
Postgres	Database su Render (produzione)
Jinja2	Template HTML
Bootstrap	Stile UI (nel template base)
python-slugify	Generazione slug URL-safe
Installazione Locale
git clone https://github.com/tuo-username/EmaLux.git
cd EmaLux
pip install -r requirements.txt

Configura gli utenti:

Modifica Users_Json.txt oppure rigenera:

python3 make_users_json.py

Avvia in locale:
python3 wsgi.py


Apri:
👉 http://localhost:5000

Deploy su Render

Crea servizio Web Service

Imposta Start Command:

gunicorn wsgi:app


In Environment Variables aggiungi:

SECRET_KEY = una_chiave_casuale_lunga
USERS_JSON = {"Ema": "...hash...", "Lux": "...hash..."}
DATABASE_URL = (URL interno del Postgres)
SESSION_COOKIE_SECURE = true


Deploy 

Struttura del Progetto
emalux/
│── __init__.py        ← crea l’app, carica DB e utenti
│── auth.py            ← login / logout
│── models.py          ← tabelle SQLAlchemy
│── projects.py        ← logica progetti e blog
│── utils.py           ← funzioni comuni
│── templates/         ← HTML
│── static/            ← CSS
instance/
│── data.db            ← database locale
wsgi.py                ← entry point produzione
Users_Json.txt         ← utenti locali
requirements.txt

Backup / Migrazione Dati

Locale → Render (SQLite → Postgres)
Consigliato usare pgloader oppure esportare CSV e reimportare con script dedicato.
Se vuoi, posso generarti un comando automatico.

Roadmap (idee future)

Aggiungere categorie ai post

Aggiungere allegati/impostazioni

Tema scuro / chiaro

Supporto per più coppie utenti