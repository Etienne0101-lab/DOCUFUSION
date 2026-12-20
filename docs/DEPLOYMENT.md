# Deployment

## Web app (GitHub Pages)
`.github/workflows/pages.yml` publishes `web/` on every push to `main`:
https://etienne0101-lab.github.io/DOCUFUSION/

## Backend (pick one)
The static site cannot hold the Gemini key, so AI/conversion/OCR/redaction
need this backend reachable from the browser. Set its URL in the app's
Settings tab.

- **Docker anywhere:** `DOCUFUSION_API=<key> docker compose up --build`
  (image includes Tesseract; add `libreoffice` to the Dockerfile apt line if
  you need legacy office formats — it roughly triples image size).
- **Render (chosen, free tier):** `render.yaml` blueprint in this repo —
  New > Blueprint in the Render dashboard, pick this repo, enter
  `DOCUFUSION_API` when prompted (stored as a secret env var). Free web
  services sleep after inactivity, so the first request after idle takes
  ~30-60s to wake. Then paste the service URL into the app's Settings.
- **Railway / Fly.io:** deploy this repo's Dockerfile, add env var
  `DOCUFUSION_API` from your secret store (same value as the GitHub repo
  secret), then paste the public URL into Settings.
- **Local:** `cd backend && DOCUFUSION_API=<key> uvicorn app.main:app --port 8000`

Restrict CORS in production: `DOCUFUSION_CORS=https://etienne0101-lab.github.io`

## GitHub Actions secret
Repo → Settings → Secrets and variables → Actions → `DOCUFUSION_API`
(Gemini API key). CI uses it only to verify presence and that the Gemini
models endpoint accepts it (status code only; the key is never printed).
