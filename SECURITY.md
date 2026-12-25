# Security Policy

## Project Status

**Nomarr is beta software** for a home network, under active development. **Do not expose it directly to the internet.**

## Supported Versions

Only the latest commit on the `main` branch (and the newest published image built from it) is supported.

 | Version | Supported |
 | ------- | ------------------ |
 | latest (main) | :white_check_mark: |
 | anything older | :x: |

## Security Considerations

### Current Security Features

- **One admin password** - at least 8 characters and not one of the 10,000 most used; only a bcrypt hash is stored. Change it under **Settings → App → Signing in**. The password Nomarr generates on first start only serves to choose your own
- **Sessions** - signing in gives a random token (256 bits) that ends after 24 hours, when you sign out, or when the password changes. The database holds only its digest
- **Every route needs a credential** - except the few in the table below. A session, the API key and a plugin credential each open only their own part
- **Guessing is slowed down** - see [Password guessing](#password-guessing)
- **Browser protection** - Nomarr's pages may run only Nomarr's own scripts (Content-Security-Policy); API answers cannot act as pages
- **Request size limit** - a request over 16 MB is refused as it arrives
- **Secrets at rest** - the Navidrome key, the Spotify secret and the Lidarr key are stored encrypted (AES-256-GCM), with the key in a file outside the database
- **Local ML** - models ship in the image and run locally; no analysis data is sent anywhere

How Nomarr stands against OWASP ASVS 5.0.0, level 1, requirement by requirement: [docs/dev/asvs.md](docs/dev/asvs.md).

### Who may do what

There is one account, the admin. It sees every library and every song; there are no per-user rights.

| Credential | Opens | Ends |
| ---------- | ----- | ---- |
| Web session (sign in with the password) | the web interface and its routes, `/api/web/...` | 24 hours, sign-out, password change |
| API key (made in Settings, shown once) | the integration routes, `/api/v1/...` | when you make a new one |
| Navidrome plugin credential (from a one-time code, valid 15 minutes) | `/api/v1/navidrome/...` only | when you sign the plugin out in Settings |
| Play link (made for a signed-in browser) | the audio of one song | 15 minutes after the song would end, sign-out, password change, or a restart |
| none | the sign-in page, changing the password with the current one, plugin enrolment with a code, `/info` (the version), and the API reference `/docs` | |

### Password guessing

Five wrong passwords (or enrolment codes) from one client within a minute, and that client gets HTTP 429 until the minute has passed. Signing in and changing the password count together. It slows guessing down to 5 a minute and never locks the account: other clients are not affected, and your own wait ends by itself.

Clients are told apart by IP address. Behind a reverse proxy, set `NOMARR_TRUSTED_PROXIES` to the proxy's address or network. Without it everyone behind the proxy counts as one client, and a stranger's wrong guesses keep you out too. List only the proxy: a trusted address can claim to be anyone.

### Work that takes long

Scans, analysis, tag writing, conversion, preparing search and building the map run in the background, and starting one that is already running is refused. Analysis uses as many workers as the free GPU memory, RAM and cores have room for, up to the limit you set; list requests have a maximum size. Nothing limits how often a signed-in client may ask.

### Known Limitations

- **No HTTPS of its own** - run it behind a reverse proxy (nginx, Traefik) for TLS and HSTS
- **One account, no second factor** - put an authentication proxy (Authelia, Cloudflare Access) in front if Nomarr can be reached from the internet
- **The session token is kept in the browser's local storage** - a script running on Nomarr's page could read it; the Content-Security-Policy is there so that none can
- **No audit log** - sign-ins and refused attempts are in the ordinary log only

### Recommended Deployment

**For self-hosted use:**

1. **Do not expose to internet** - Run on LAN/VPN only
2. **Use a reverse proxy** - nginx or Traefik with TLS termination
3. **Bind to localhost** - Publish the port as `127.0.0.1:8356:8356` (or publish none and share a Docker network) and proxy from the reverse proxy
4. **Strong password** - A few random words are easier to remember and harder to guess than one word with digits
5. **Regular updates** - Pull the newest release when it comes out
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

**Note:** As a project with a single maintainer, response times may vary. Critical vulnerabilities will be prioritized.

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
- Vulnerabilities in third-party dependencies that Nomarr does not make reachable (report those upstream)
- Issues that require user to run untrusted code
- DoS attacks (Nomarr has no DoS protection)

## Dependencies

Nomarr relies on:

- **Python 3.14** - Security updates via official Python channels
- **FastAPI** - Web framework security
- **PostgreSQL** (with pgvector) - Database security
- **ONNX Runtime** - ML inference
- **Essentia** - audio decoding and spectrogram preprocessing

**Dependency updates:** Renovate and Dependabot propose updates for Python (uv), npm, GitHub Actions and Docker every week, and CodeQL scans run on pushes and pull requests to `main`, and weekly. Versions are pinned in `uv.lock`, `ui/package-lock.json` and by digest in the Dockerfiles.

A known vulnerability in something Nomarr ships is dealt with in this time, counted from the day a fixed version is out:

| Severity | Fixed within |
| -------- | ------------ |
| Critical | days, as a hotfix |
| High | 2 weeks |
| Medium, low | the next release |

If the fix cannot be taken, [docs/dev/asvs.md](docs/dev/asvs.md) says why (15.2.1). Without a known vulnerability, updates go into the next release.

**What is in the image:** every published image carries a software bill of materials (SBOM) and a signed statement of the commit it was built from. Check one with `gh attestation verify oci://ghcr.io/xiaden/nomarr:<tag> --repo xiaden/nomarr`, and list its contents with `docker buildx imagetools inspect ghcr.io/xiaden/nomarr:<tag> --format '{{ json .SBOM }}'`.

## Future Security Roadmap

- [ ] HTTPS support with Let's Encrypt
- [ ] User management and RBAC
- [ ] Rate limiting and request throttling beyond failed logins
- [ ] Audit logging
- [x] CSP headers for web UI
- [x] Security scanning in CI/CD (CodeQL)
- [ ] Penetration testing

---

**Last Updated:** December 25, 2026
