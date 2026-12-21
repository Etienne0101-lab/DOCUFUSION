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
- **SnapDeploy (live, free tier, no card):**
  https://docufusion-api-c8365.containers.snapdeploy.app — Docker deploy from
  this repo, `DOCUFUSION_API` as a secret env var, CORS locked to the Pages
  origin. Sleeps after ~15 min idle (100 container-hours/month); the web app
  polls `/api/health` and retries through the wake-up page. Note: SnapDeploy's
  proxy intercepts JSON POSTs while waking, so the web app sends AI requests
  as form data (the API accepts both).
- **Render:** `render.yaml` blueprint included, but Render card-gates even
  free deploys ($1 authorization hold) as of 20 Dec 2026.
- **Railway / Fly.io:** deploy this repo's Dockerfile, add env var
  `DOCUFUSION_API` from your secret store (same value as the GitHub repo
  secret), then paste the public URL into Settings.
- **Local:** `cd backend && DOCUFUSION_API=<key> uvicorn app.main:app --port 8000`

Restrict CORS in production: `DOCUFUSION_CORS=https://etienne0101-lab.github.io`

## GitHub Actions secret
Repo → Settings → Secrets and variables → Actions → `DOCUFUSION_API`
(Gemini API key). CI uses it only to verify presence and that the Gemini
models endpoint accepts it (status code only; the key is never printed).
