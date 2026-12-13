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

The Secret scanning GitHub Actions workflow runs Gitleaks on pull requests,
pushes to `main`, and on a daily schedule. It checks the full history of the
checked-out branch. Keep GitHub's built-in Secret Protection / secret-scanning
alerts enabled for this public repository as an independent check of repository
history and other supported GitHub content.

A clean scanner run does not prove that every provider-specific secret type is
detectable, and it does not replace credential rotation after a confirmed leak.
