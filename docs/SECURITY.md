# Security and API-key handling

BharatVoice is a public repository. Treat every value committed to Git, including
values later deleted from a file, as potentially disclosed.

## Credential boundaries

- Provider credentials belong only in the backend deployment's encrypted
  environment variables or secret-file facility. Do not put them in frontend
  source, browser-extension code, build-time client variables, or values whose
  names start with `NEXT_PUBLIC_`.
- Google Cloud Vision reads `GOOGLE_CLOUD_VISION_API_KEY` from backend settings
  and sends it from the server to Google in the `X-goog-api-key` request header.
  The browser does not need this key.
- Gemini speech uses Google Application Default Credentials on the backend.
  Store its service-account JSON using the hosting platform's secret-file
  feature, then set `GOOGLE_APPLICATION_CREDENTIALS` to that runtime file path.
  Never commit the JSON file.
- Keep `SECRET_KEY`, database credentials, Redis credentials, S3 credentials,
  Sarvam/Bodhan/Resend tokens, and all other provider credentials in the backend
  secret store. Do not log settings objects or authorization headers.

## Google Cloud configuration

1. Create a dedicated key for BharatVoice rather than reusing a personal or
   general-purpose key.
2. Restrict the key to the Cloud Vision API. Add an IP-address application
   restriction only when the backend host provides stable outbound IP addresses
   that can be maintained.
3. Set `GOOGLE_CLOUD_VISION_API_KEY` in the backend service's environment
   settings (for example, Render). Do not add it to Vercel or the frontend.
4. For Gemini/Vertex AI, use a dedicated least-privilege service account and
   store its JSON as a deployment secret file. Set the project ID, location,
   and `GOOGLE_APPLICATION_CREDENTIALS` path in the backend environment.
5. Confirm the deployment works with the new credential before disabling any
   old credential.

## Local development

- Copy `backend/.env.example` to `backend/.env` and fill it locally.
- Keep local environment files, Google service-account JSON, private key files,
  and credential directories out of Git.
- The repository's `.gitignore` explicitly ignores environment-file variants
  while allowing the checked-in `.env.example` templates.

## If a credential is ever committed

1. Disable or rotate it immediately in the provider console. Deleting the file
   or adding it to `.gitignore` does not invalidate a credential.
2. Review provider usage, quotas, billing, and audit logs from the earliest
   possible exposure time.
3. Remove the credential from every affected branch and, where practical,
   rewrite Git history with a coordinated force-push. Coordinate this carefully
   because existing clones and forks may retain the old history.
4. Replace the credential in the backend deployment secret store and redeploy.
5. Verify that the old credential no longer works.

## Automated checks

The Secret scanning workflow checks pull requests, pushes to `main`, and runs
daily. It checks out all branches and tags with full history, verifies the
Gitleaks CLI release checksum, then scans Git history across all fetched refs.
A successful run means Gitleaks found no matches under its current detection
rules in the history it received. It cannot guarantee that every possible
secret format is detectable and does not inspect private deployment settings.

Keep GitHub's built-in Secret Protection / secret-scanning alerts enabled as an
independent check of supported GitHub content. Review alerts in the repository's
Security and quality area and rotate any credential that may have been exposed.


## Production API and infrastructure

- Interactive Swagger, ReDoc and OpenAPI schema routes are disabled by default
  and require explicit `API_DOCS_ENABLED=true` in development. Production and
  staging reject that setting. Do not re-enable public API documentation on the production API.
  Publish a reviewed, static API reference separately when external developers
  need documentation.
- The public `/ready` endpoint returns only an aggregate `ready` or
  `not_ready` status. It does not return individual database, Redis or worker
  checks. Run `python -m app.ops.production_preflight` from a controlled
  operator environment for dependency-level diagnostics; do not expose or
  publish its JSON report.
- Keep PostgreSQL and Redis on private networking. Do not expose their ports to
  the public internet. Use provider-managed TLS where connections cross an
  untrusted network, rotate credentials, and restrict access to the API/worker
  services that need them.
- Use a dedicated least-privilege PostgreSQL application role. Do not run the
  application with a database superuser. Keep backups, point-in-time recovery
  and restore testing enabled. Apply migrations deliberately before deploying
  application code that depends on them.
- Redis backs both rate limiting and ARQ jobs in the current application.
  Protect it with private networking and authentication/ACLs; do not share its
  credentials with browser code or frontend services. Account for the configured
  per-process connection cap across every API instance and worker.
- Database connection pools are bounded and query/idle-transaction timeouts are
  applied by the API engine. Tune the configured limits against the database
  provider's connection quota and observed workload; do not increase them
  blindly.
- Background job failures are stored as stable, user-safe messages. Do not
  persist raw exception strings, provider response bodies, connection URLs or
  stack traces in fields returned by user-facing APIs.


## Reverse-proxy client addresses

The API does not trust `X-Forwarded-For` from arbitrary clients. Set
`TRUSTED_PROXY_CIDRS` only to the documented CIDRs of the immediate reverse
proxies that connect to the backend. The API walks the forwarded chain from
right to left and selects the nearest untrusted address. Do not copy a client
IP, a broad public range, or an unverified network into this setting. Without
the allowlist, rate limits use the direct TCP peer address; on a proxy-hosted
deployment that may group visitors behind the same proxy. Verify the hosting
provider's actual proxy behavior before enabling this setting.
