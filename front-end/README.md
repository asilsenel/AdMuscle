# AdMuscle Frontend

This directory now contains a working React + Vite frontend that applies the
screen pack in `front-end/*/code.html` to a live tenant/client-aware app shell.

## What is live

- Supabase email/password sign-in
- tenant selection from `GET /api/v1/tenants`
- client creation and selection from `GET/POST /api/v1/tenants/{tenant_id}/clients`
- Google/Meta connect initiation from
  `POST /api/v1/tenants/{tenant_id}/clients/{client_id}/accounts/{provider}/connect`
- Google callback handoff at `/integrations/google/callback`
- connected account listing, refresh, and disconnect
- simulated audit trigger from `POST /api/v1/audits/run`

## Env

Create `front-end/.env` from `.env.example`.

Required values:

- `VITE_API_BASE_URL`
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`

## Local run

Terminal 1:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/saas-backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

Make sure backend `.env` contains:

```bash
FRONTEND_BASE_URL=http://localhost:5173
GOOGLE_ADS_REDIRECT_URI=http://localhost:8000/api/v1/oauth/google/callback
```

Terminal 2:

```bash
cd /Users/asil/PycharmProjects/Omnichannel_B2B_Saas/front-end
npm install
cp .env.example .env
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

## Notes

- `front-end/*/code.html` and `screen.png` are kept as the original design references.
- The React app lives in `front-end/src`.
- The backend now enables CORS for `localhost:5173` and `FRONTEND_BASE_URL`.
