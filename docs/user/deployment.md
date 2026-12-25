# Deployment Guide

**Run Nomarr on a home server with Docker**

---

## Before You Deploy

- [ ] Nomarr is **beta software**. Read [SECURITY.md](../../SECURITY.md) first: don't expose it directly to the internet; put it behind a reverse proxy with TLS
- [ ] Database migrations auto-apply on startup (forward-only, no rollback)
- [ ] Plan for regular backups
- [ ] GPU strongly recommended for acceptable performance
- [ ] Budget storage for the database: roughly 4–5 GB per 10,000 songs (about 21 GB for 46,000 songs on one install; embeddings dominate), plus a few GB for the image
- [ ] Ensure library storage is reasonably fast (SSD recommended)

---

## Server Requirements

### Minimum Production Server

- **CPU:** 4 cores (8+ recommended)
- **RAM:** 16 GB (32 GB recommended)
- **Storage:**
  - System: 50 GB SSD
  - Database: roughly 4–5 GB per 10,000 tracks (measured on one install)
- **GPU:** NVIDIA GTX 1660 or better (RTX series recommended)
- **Network:** 100 Mbps+ for remote library access

### Recommended Production Server

- **CPU:** 8+ cores (AMD Ryzen 7 / Intel i7 or better)
- **RAM:** 32 GB
- **Storage:** 100 GB NVMe SSD for system + database
- **GPU:** NVIDIA RTX 3060 (12 GB) or better
- **Network:** 1 Gbps or 10 Gbps for NAS

### Operating System

**Supported:**

- Ubuntu 22.04 LTS (recommended)
- Debian 12
- CentOS Stream 9 / Rocky Linux 9

---

## Initial Setup

### 1. Install Docker and Docker Compose

```bash
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose plugin
sudo apt install docker-compose-plugin

# Log out and back in for group changes
```

Verify installation:

```bash
docker --version
docker compose version
```

### 2. Install NVIDIA Container Toolkit

Required for GPU support:

```bash
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt update
sudo apt install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

Verify GPU access:

```bash
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
```

### 3. Get the Compose Files

```bash
sudo mkdir -p /opt/nomarr && sudo chown $USER:$USER /opt/nomarr
git clone https://github.com/xiaden/nomarr.git /opt/nomarr/src
cd /opt/nomarr/src/docker
cp nomarr.env.example nomarr.env
cp nomarr-postgres.env.example nomarr-postgres.env
```

The commands below assume you run Compose from `/opt/nomarr/src/docker`; adjust paths in the scripts if you copy the files elsewhere.

---

## Production Configuration

### 1. Environment Files

Two files, both in `docker/`:

- **`nomarr.env`** — gives the app `PG_DATABASE_URL` (required; Nomarr will not start without it). The example points at the `nomarr-postgres` service.
- **`nomarr-postgres.env`** — `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` for the database container. These must match the user, password and database in `PG_DATABASE_URL`. Replace the `change-me` password with your own in both files before first start (changing it later does not change an existing database).

### 2. Optional `config/config.yaml`

Nomarr reads `/app/config/config.yaml` (host: `./config/config.yaml`) when present; none is required. Every key can also be set as an `NOMARR_<KEY>` environment variable (for example `NOMARR_TAGGER_WORKER_COUNT=2`). Values from the file and the environment are read into the database **on the first start only**; after that the stored value wins, so later edits to `config.yaml` or `NOMARR_*` variables change nothing for a setting that is already stored. Change those settings in **Settings** in the web UI. `library_root` and `models_dir` have no Settings field, so set them correctly before the first start. `./config` must be writable by uid 1000.

```yaml
library_root: "/media"
```

 | Setting | Default | Description |
 | --------- | --------- | ------------- |
 | `library_root` | `/media` | Base path of the library folder picker, inside the container |
 | `tagger_worker_count` | automatic | The most ML worker processes that may run (1–8). Unset: as many as GPU memory, RAM and CPU have room for |
 | `admin_password` | unset | Initial admin password (at least 8 characters, at most 72 bytes, not a common one); only used on first start. Otherwise one is generated and logged once |

Spotify (`spotify_client_id`, `spotify_client_secret`) and Navidrome (`navidrome_api_url`, `navidrome_api_key`) settings, and personal-mix settings (`pp_*`), are in the same file. Most settings can also be changed in **Settings** at runtime; `library_root` and `admin_password` cannot.

### 3. Production `compose.yaml`

Start from `docker/compose.yaml` in the repository. It runs two services, `nomarr` and `nomarr-postgres`. For production, the changes you normally make:

```yaml
services:
  nomarr:
    image: ghcr.io/xiaden/nomarr:latest   # or pin a version tag, e.g. :1.2.3
    user: "1000:1000"
    # ports: remove "8356:8356" if a reverse proxy on a shared Docker network reaches nomarr:8356
    networks: [default, front_network]
    volumes:
      - ./config:/app/config
      - /path/to/your/music:/media         # writable: Nomarr writes tags (see below)
  nomarr-postgres:
    networks: [default]   # not published on the host

networks:
  front_network:
    external: true   # your reverse proxy network
```

**Notes:**

- Models are packaged in the image; no model volume is needed
- The container runs as non-root `1000:1000`; `./config` and the music folder must be writable by it
- Mount the music folder `:ro` **only** if every library writes no tags and you never use Curate → Formats (which rewrites files and deletes originals)
- The `nomarr` service waits for the database health check
- The GPU reservation (`deploy.resources.reservations.devices`) stays in `compose.yaml`; for CPU-only, add `-f compose.yaml -f compose.cpu.yaml` to every `docker compose` command
- Database data lives in the `pg_data` volume; `docker compose down -v` deletes it

---

## Reverse Proxy Setup (Nginx)

### 1. Install Nginx

```bash
sudo apt install nginx certbot python3-certbot-nginx
```

### 2. Configure Nginx

Create `/etc/nginx/sites-available/nomarr`:

```nginx
upstream nomarr {
    # nginx on the Docker host: publish 8356 in compose and use 127.0.0.1:8356.
    # nginx in a container on the same Docker network: use nomarr:8356.
    server 127.0.0.1:8356;
    keepalive 32;
}

# HTTP → HTTPS redirect
server {
    listen 80;
    listen [::]:80;
    server_name nomarr.yourdomain.com;

    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    location / {
        return 301 https://$server_name$request_uri;
    }
}

# HTTPS server
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name nomarr.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/nomarr.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/nomarr.yourdomain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;

    # Nomarr sends its own Content-Security-Policy, nosniff and Referrer-Policy headers. This one is the
    # proxy's: only it knows that the site is always reached over HTTPS.
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    client_max_body_size 100M;

    # Main proxy
    location / {
        proxy_pass http://nomarr;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
    }

    # Play links carry a signature in the address that opens one song for a while: keep them out of the log
    location ~ ^/api/web/library/file/[^/]+/audio$ {
        access_log off;
        proxy_pass http://nomarr;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_buffering off;
    }

    # Server-Sent Events (SSE) endpoint
    location /api/web/events {
        proxy_pass http://nomarr;
        proxy_http_version 1.1;
        proxy_set_header Connection '';
        proxy_set_header Cache-Control 'no-cache';
        proxy_set_header X-Accel-Buffering 'no';
        proxy_buffering off;
        proxy_cache off;
        chunked_transfer_encoding on;
        tcp_nodelay on;
        proxy_read_timeout 24h;
    }
}
```

> **Tip:** If you use a reverse proxy manager like Nginx Proxy Manager or Traefik, configure it to proxy to `nomarr:8356` on the `front_network` Docker network.

### 3. Enable Site and Get SSL Certificate

```bash
sudo ln -s /etc/nginx/sites-available/nomarr /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# Get Let's Encrypt certificate
sudo certbot --nginx -d nomarr.yourdomain.com

# Test auto-renewal
sudo certbot renew --dry-run
```

---

## GPU Configuration

### Optimize GPU Settings

```bash
# Check GPU status
nvidia-smi

# Enable persistence mode (reduces startup latency)
sudo nvidia-smi -pm 1
sudo systemctl enable nvidia-persistenced
```

### Monitor GPU Usage

```bash
# Real-time monitoring
watch -n 1 nvidia-smi

# Or install nvtop for a better UI
sudo apt install nvtop
nvtop
```

### More Than One GPU

Nomarr uses one GPU, the first one it sees. To choose another, give the container only that one:

```yaml
services:
  nomarr:
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              device_ids: ["1"]
              capabilities: [gpu]
```

---

## Logging

**View Docker logs:**

```bash
docker compose logs -f nomarr
```

**Export logs to external system:**

```yaml
# In compose.yaml
services:
  nomarr:
    logging:
      driver: "syslog"
      options:
        syslog-address: "tcp://logserver:514"
        tag: "nomarr"
```

### Health Checks

```bash
# From inside Docker network
docker exec nomarr curl -sf http://localhost:8356/info
```

(`/info` needs no login and returns `{"status":"healthy",...}`; the `/api/web/*` endpoints require a session and return 401 without one.) The container also has a built-in health check, visible in `docker compose ps`.

**Simple automated monitoring** (`/opt/nomarr/monitor.sh`):

```bash
#!/bin/bash
HEALTH_URL="http://localhost:8356/info"
LOG_FILE="/var/log/nomarr-monitor.log"

response=$(docker exec nomarr curl -s -o /dev/null -w "%{http_code}" "$HEALTH_URL")

if [ "$response" != "200" ]; then
    echo "$(date): Health check failed (HTTP $response)" >> "$LOG_FILE"
    docker compose -f /opt/nomarr/src/docker/compose.yaml restart nomarr
else
    echo "$(date): OK" >> "$LOG_FILE"
fi
```

```bash
crontab -e
# Add: check every 5 minutes
*/5 * * * * /opt/nomarr/monitor.sh
```

### Tracing (optional)

Nomarr can send request traces to an OpenTelemetry collector (Jaeger, Tempo, an OTel Collector, and so on). It is off unless you set an OTLP endpoint; with none set, nothing is loaded and nothing is sent.

Add to `docker/nomarr.env`:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318   # OTLP over HTTP
OTEL_SERVICE_NAME=nomarr                                 # how the service is named in traces
```

- One trace is sent per HTTP request, holding every SQL statement that request ran.
- `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` works instead of the general endpoint, and the other standard `OTEL_*` exporter variables (headers, timeouts) apply.
- `OTEL_SDK_DISABLED=true` turns tracing off even when an endpoint is set.
- Health checks (`/info`, `/api/web/health`) and static files are not traced, and neither is database work outside a request (worker polls, background jobs).

---

## Backup Strategy

### Database Backup

The database runs in the `nomarr-postgres` container; run `pg_dump` there (the `nomarr` container has no `pg_dump`). Use the user and database name from `nomarr-postgres.env`:

**Automated backup script** (`/opt/nomarr/backup.sh`):

```bash
#!/bin/bash
BACKUP_DIR="/opt/nomarr/backups"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

docker exec nomarr-postgres pg_dump -U nomarr nomarr > "$BACKUP_DIR/nomarr_$DATE.sql"
gzip "$BACKUP_DIR/nomarr_$DATE.sql"

# Keep only last 7 days
find "$BACKUP_DIR" -name "nomarr_*.sql.gz" -type f -mtime +7 -delete

echo "$(date): Backup completed: nomarr_$DATE.sql.gz"
```

**Schedule daily backups:**

```bash
crontab -e
# Add (backup at 3 AM):
0 3 * * * /opt/nomarr/backup.sh >> /var/log/nomarr-backup.log 2>&1
```

### Configuration Backup

```bash
tar -czf /opt/nomarr/backups/config_$(date +%Y%m%d).tar.gz \
  /opt/nomarr/src/docker/config \
  /opt/nomarr/src/docker/compose.yaml \
  /opt/nomarr/src/docker/nomarr.env \
  /opt/nomarr/src/docker/nomarr-postgres.env
```

The config folder holds `secret.key`, which Nomarr makes on first start and uses to encrypt the Navidrome API key, the Spotify client secret and the Lidarr API key in the database. Keep it with your backups but apart from database dumps: a dump without the key holds no usable secret, and a restore without it means entering those two settings again. Set `NOMARR_SECRET_KEY_FILE` to keep the key somewhere else (for example a Docker secret).

---

## Performance Optimization

### Database

For large libraries, put the `pg_data` volume on fast storage (SSD/NVMe).

### Disk I/O

Keep the music library on fast storage; slow network mounts bottleneck scanning. Use the Poll watch mode on network shares.

### Analysis Workers

Nomarr chooses the number of analysis workers itself. It runs as many as the free GPU memory, RAM and CPU cores have room for, adds one when there is room for more, and stops one when another program needs the memory. One GPU worker is counted with about 1.5 GB of GPU memory, 2 GB of RAM and two CPU cores. If a worker turns out to need more, Nomarr counts with that instead.

To leave more of the machine to other programs, set a number under **Home → Analyse → Songs analysed at once** (also in Settings → Analysis): Nomarr then runs at most that many. Choose **Automatic** to go back. A container memory limit (`mem_limit`) is respected.

---

## Security Hardening

### Firewall Configuration

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow ssh
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

### Container Security

The compose file already runs as non-root (`user: "1000:1000"`). For additional hardening:

```yaml
services:
  nomarr:
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
```

### Authentication

Nomarr includes built-in admin password authentication for the Web UI. The first-start password is generated and logged once (`docker compose logs nomarr | grep -A2 "AUTO-GENERATED ADMIN PASSWORD"`). It only serves to choose your own at the first sign-in, so a copy left in the logs is worthless afterwards. Change your password under **Settings → App → Signing in**, or, if you forgot it:

```bash
docker exec -it nomarr nom manage-password reset
```

Either way every earlier session ends.

Failed logins (and wrong Navidrome enrolment codes) are throttled: after 5 failures in a minute a client gets HTTP 429 with a `Retry-After` header until the minute has passed. Clients are told apart by IP address. Behind a reverse proxy every request arrives from the proxy, so set `NOMARR_TRUSTED_PROXIES` to the proxy's address or network (comma-separated, e.g. `172.18.0.0/16`); Nomarr then reads the client from `X-Forwarded-For`. Left empty (the default), the header is ignored, and everyone behind the proxy counts as one client: five wrong passwords from anyone then keep you out for a minute too. `/api/v1/info` needs the API key; `/info` stays open and returns only the version.

There is no API key until you make one in **Settings**. Nomarr stores only a fingerprint of it, so the key is shown once, when it is made; if you lose it, make a new one.

---

## Updating Nomarr

### Update Procedure

```bash
cd /opt/nomarr/src/docker

# Backup database first
/opt/nomarr/backup.sh

# Pull latest image (if you build locally, git pull and rebuild instead)
docker compose pull

# Restart with new image
docker compose down
docker compose up -d

# Check logs for migration messages
docker compose logs -f nomarr
```

> **Warning:** Database migrations are forward-only. Always back up before updating. Rollback requires restoring from backup.

### Image Tags

If you pull published images from GHCR instead of building locally, use these tags:

- `ghcr.io/xiaden/nomarr:latest` — newest stable release (tagged `vX.Y.Z`); until 1.0.0 is out, its newest release candidate
- `ghcr.io/xiaden/nomarr:X.Y.Z` — pinned stable release (also `:X.Y` and `:vX.Y.Z`)
- `ghcr.io/xiaden/nomarr:X.Y.Z-<suffix>` — pre-release build (from a `vX.Y.Z-<suffix>` tag)
- `ghcr.io/xiaden/nomarr:sha-<commit>` — commit-specific image for an exact build
- `ghcr.io/xiaden/nomarr:preview` and `:develop` — moving tags, set only by a manual publish

### Rollback Procedure

```bash
# Stop current version
docker compose down

# Use previous image version
# Edit compose.yaml to pin: image: ghcr.io/xiaden/nomarr:<previous-tag>
docker compose up -d

# If database is incompatible, restore from backup:
gunzip -c /opt/nomarr/backups/nomarr_YYYYMMDD_HHMMSS.sql.gz | \
  docker exec -i nomarr-postgres psql -U nomarr nomarr
```

---

## Troubleshooting Production Issues

### High CPU / Memory Usage

```bash
docker stats nomarr
nvidia-smi  # GPU memory
```

**Common causes:** Analysis of many new songs, scanning a very large library

**Solutions:** Set a lower number of **Songs analysed at once** (Home → Analyse). It takes effect at once

### Slow Processing

**Common causes:** GPU not being used (CPU fallback), disk I/O bottleneck on NAS

**Solutions:**

1. Verify GPU: `docker exec -it nomarr nvidia-smi`
2. Move the database volume to fast SSD
3. Close other programs that use the GPU: models that find no room there run on the CPU until there is some

### Connection Refused

```bash
docker compose ps
docker exec nomarr curl -sf http://localhost:8356/info
sudo nginx -t
```

**Common causes:** Container not running, port binding conflict, Nginx misconfiguration

---

## Additional Resources

- [Getting Started](getting_started.md) — Initial setup guide
- [Navidrome Integration](navidrome.md) — Smart playlists for Navidrome
- [Troubleshooting](troubleshooting.md) — Common issues and solutions
- [Worker System](../dev/workers.md) — Worker architecture (developer reference)
- [Architecture](../dev/architecture.md) — System design (developer reference)
- Interactive API docs at `http://localhost:8356/docs`
