# NEYZAJ GLOBAL

Hybrid marketplace for digital downloads and physical products, built with Flask.

## Setup

```bash
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env        # then fill in SECRET_KEY
```

## Run

```bash
python app.py
```

The app starts in production-safe mode (debugger off) unless `FLASK_DEBUG=1` is set in `.env`.

## Notes

- `APPROVED_PRODUCTS` and `USERS` in `app.py` are in-memory placeholders and reset on every restart - see the `# TODO` comments for where a real database belongs.
- Static assets live in `static/`; uploaded/served images live in `images/`.

## Firestore indexes

`firestore.indexes.json` defines the composite indexes the app's compound queries need (e.g.
seller/buyer-scoped lists that filter by email and sort by `created_at`). To create them in the live
Firebase project:

```bash
npm install -g firebase-tools   # if not already installed
firebase login
firebase use <your-project-id>
firebase deploy --only firestore:indexes
```
