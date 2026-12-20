# Security

- `DOCUFUSION_API` (Gemini key) lives only in GitHub Actions secrets and the
  backend host's secret store. Never commit it, never put it in `web/`,
  never send it to the browser. `.env` is git-ignored; `.env.example` is blank.
- Password removal (`/api/pdf/decrypt`) requires the correct password —
  there is no bypass. Redaction permanently removes content; verify by
  extracting text from the output (tests do exactly this).
- Uploads are size-capped and processed in memory / temp dirs; the API does
  not persist documents. Put the backend behind HTTPS and restrict
  `DOCUFUSION_CORS` to your Pages origin in production.
- AI output is a draft: summaries/rewrites/translations can err. The
  natural-language command endpoint only applies whitelisted operations
  (replace_all, remove_page, set_title, add_watermark, summarize) and
  reports when nothing matched instead of guessing.
