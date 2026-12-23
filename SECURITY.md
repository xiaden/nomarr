# Security Policy

## Project Status

**Nomarr is alpha software** under active development. Security features are still being implemented and hardened. **Do not use Nomarr in production environments or expose it directly to the internet.**

## Supported Versions

Only the latest commit on the `main` branch (and the newest published image built from it) is supported. Version numbers are provisional during alpha.

 | Version | Supported |
 | ------- | ------------------ |
 | latest (main) | :white_check_mark: |
 | anything older | :x: |

## Security Considerations

### Current Security Features

- **API Key Authentication** - Bearer token auth for `/api/v1` endpoints (key made in Settings; only a hash is stored)
- **Navidrome plugin credentials** - the plugin enrols with a one-time code from the Nomarr UI (valid 15 minutes) and then uses its own credential
- **Login throttling** - 5 failed logins (or wrong enrolment codes) per client per minute, then HTTP 429 until the minute has passed; behind a reverse proxy set `NOMARR_TRUSTED_PROXIES` so clients are told apart
- **Session-based Auth** - Web UI logs in with the admin password and receives a session token sent as a Bearer token (expires after 24 hours)
- **Docker Isolation** - Runs in containerized environment
- **Database Authentication** - PostgreSQL requires credentials
- **Local ML** - Models ship in the image and run locally; no analysis data is sent anywhere

### Known Limitations (Alpha)

- **No HTTPS by default** - Run behind a reverse proxy (nginx, Traefik) for TLS
- **Rate limiting only on failed logins and enrolment codes** - every other route is unthrottled and can be abused if exposed to untrusted networks
- **No user management** - Single admin account only
- **Limited input validation** - File path validation is basic
- **No audit logging** - Security events are not tracked
- **Auto-generated credentials** - First-run passwords are logged to stdout

### Recommended Deployment

**For self-hosted use:**

1. **Do not expose to internet** - Run on LAN/VPN only
2. **Use a reverse proxy** - nginx or Traefik with TLS termination
3. **Bind to localhost** - Publish the port as `127.0.0.1:8356:8356` (or publish none and share a Docker network) and proxy from the reverse proxy
4. **Strong passwords** - Change auto-generated admin password immediately
5. **Regular updates** - Pull latest images frequently during alpha
6. **Filesystem permissions** - Nomarr writes tags into audio files by default (per-library write mode `full`/`minimal`/`none`). Mount the library read-only (`:ro`) only if you set the write mode to `none`; otherwise give it write access to the library and nothing else
7. **Backup database** - PostgreSQL data should be backed up regularly

**Docker security:**

```yaml
# Example docker-compose.yml security hardening
services:
  nomarr:
    read_only: true  # Filesystem read-only
    tmpfs:
      - /tmp
      - /run
    cap_drop:
      - ALL
    cap_add:
      - CHOWN  # Only if needed for file operations
    security_opt:
      - no-new-privileges:true
```

## Reporting a Vulnerability

**Do not open public issues for security vulnerabilities.**

### How to Report

Use GitHub's private vulnerability reporting:

1. Go to <https://github.com/xiaden/nomarr/security/advisories>
2. Click "Report a vulnerability"
3. Fill in the details

### What to Include

- Description of the vulnerability
- Steps to reproduce
- Affected versions/commits
- Potential impact
- Suggested fix (if known)

### What to Expect

- **Initial response:** Within 48-72 hours
- **Status update:** Within 7 days
- **Fix timeline:** Depends on severity
  - Critical: Hotfix within days
  - High: Patch within 2 weeks
  - Medium/Low: Included in next release

**Note:** As an alpha project with a single maintainer, response times may vary. Critical vulnerabilities will be prioritized.

## Security Best Practices for Users

### Environment Variables

- **Never commit `.env` files** to version control
- **Use strong passwords** for database credentials
- **Rotate API keys** if compromised

### File System Access

- **Mount music libraries read-only** when write mode is `none` (tag writing needs write access):

  ```yaml
  volumes:
    - /path/to/music:/media:ro
  ```

- **Limit Nomarr's write access** to only necessary directories
- **Use separate Docker volumes** for config and database

### Network Security

- **Run on trusted networks only** (LAN/VPN)
- **Use firewall rules** to restrict access
- **Enable HTTPS** via reverse proxy for remote access
- **Consider authentication proxy** (Authelia, oauth2-proxy) for additional security

### Updates

```bash
# Pull latest images regularly
docker compose pull
docker compose up -d

# Check for breaking changes in commit messages
git log --oneline
```

## Disclosure Policy

Once a vulnerability is fixed:

1. **Fix is merged** to main branch
2. **Security advisory is published** (GitHub Security Advisories)
3. **Release notes include** CVE/vulnerability details
4. **Users are notified** via GitHub Discussions

We follow **coordinated disclosure** - vulnerabilities are not made public until a fix is available.

## Out of Scope

- Issues requiring physical access to the host machine
- Social engineering attacks
- Vulnerabilities in third-party dependencies (report to upstream projects)
- Issues that require user to run untrusted code
- DoS attacks (alpha has no DoS protection)

## Dependencies

Nomarr relies on:

- **Python 3.14** - Security updates via official Python channels
- **FastAPI** - Web framework security
- **PostgreSQL** (with pgvector) - Database security
- **ONNX Runtime** - ML inference
- **Essentia** - audio decoding and spectrogram preprocessing

**Dependency updates:** Dependabot (`.github/dependabot.yml`) opens update PRs for Python (uv), npm, GitHub Actions and Docker. CodeQL scans run on pushes and pull requests to `main`, and weekly.

## Future Security Roadmap

- [ ] HTTPS support with Let's Encrypt
- [ ] User management and RBAC
- [ ] Rate limiting and request throttling beyond failed logins
- [ ] Audit logging
- [ ] CSP headers for web UI
- [ ] Input sanitization hardening
- [ ] Secrets management (HashiCorp Vault, etc.)
- [x] Security scanning in CI/CD (CodeQL)
- [ ] Penetration testing

---

**Last Updated:** December 23, 2026
