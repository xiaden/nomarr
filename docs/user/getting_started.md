# Getting Started with Nomarr

**Quick Start Guide for Installing and Running Nomarr**

---

## Beta software

Nomarr is **beta** software: in daily use, but new to the public.

- Breaking changes come only with a new major version, and the release notes say so
- Database schema changes include forward-only migrations (auto-applied on startup)
- No rollback support — backups recommended before major updates
- GPU strongly recommended for acceptable ML inference performance

---

## System Requirements

### Minimum Requirements

- **OS:** Linux (Ubuntu 22.04+ recommended) or Windows/macOS with Docker Desktop
- **RAM:** 8 GB minimum, 16 GB recommended
- **Storage:** a few GB for the image, plus database space of roughly 4–5 GB per 10,000 songs (measured on one install), plus your music library
- **Docker:** Docker 24.0+ and Docker Compose 2.20+

### GPU Requirements (Strongly Recommended)

Nomarr uses ONNX Runtime for audio analysis. CPU-only inference works but is much slower than GPU: about 4.6 seconds per song on 8 cores, so 1,000 songs take a little over an hour.

**Supported GPUs:**

- **NVIDIA:** GTX 16xx / RTX 20xx (Turing) or newer, with driver 580 or newer on the host. The image uses CUDA 13, which has no library support for older cards.

**Not supported:**

- Intel integrated GPUs
- Older NVIDIA cards (Pascal, such as the GTX 10xx, and earlier): Nomarr runs on the CPU there
- AMD GPUs (no ONNX Runtime ROCm support in Nomarr currently)

> **Performance example:** one 40,000-song library took about 4.5 hours on an RTX 2080 Ti. See [How Nomarr works](how_it_works.md#how-fast-it-is) for the CPU figure.

---

## Installation (Docker)

Docker is the only supported installation method for end users.

### 1. Install Docker and Docker Compose

**Linux (Ubuntu/Debian):**

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
# Log out and log back in for group changes to take effect

# Install Docker Compose
sudo apt install docker-compose-plugin
```

**macOS:**

```bash
brew install --cask docker
# Start Docker Desktop from Applications
```

**Windows:**

- Install Docker Desktop from [docker.com](https://www.docker.com/products/docker-desktop)
- Enable WSL2 backend in Docker Desktop settings

### 2. Install NVIDIA Container Toolkit (Linux + NVIDIA GPU)

Required for GPU acceleration in Docker:

```bash
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
  sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

sudo apt update
sudo apt install -y nvidia-container-toolkit
sudo systemctl restart docker
```

Verify GPU access:

```bash
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
```

### 3. Get the Compose Files

```bash
git clone https://github.com/xiaden/nomarr.git
cd nomarr/docker
cp nomarr.env.example nomarr.env
cp nomarr-postgres.env.example nomarr-postgres.env
```

Set a database password: replace `change-me` with the same new password in both files.

The `docker/` directory holds everything Compose needs:

- `compose.yaml` — two services: `nomarr` (the app, port 8356) and `nomarr-postgres` (PostgreSQL 17 with pgvector)
- `compose.cpu.yaml` — optional overlay for hosts without an NVIDIA GPU (see below). `compose.dev.yaml` is for developers and is not needed to run Nomarr.
- `nomarr.env` — gives the app its database connection (`PG_DATABASE_URL`); the example already points at the `nomarr-postgres` service
- `nomarr-postgres.env` — the database's `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB`; the user, password and database name in `PG_DATABASE_URL` must match them

> **Warning:** The database is a separate container and is **required**. Nomarr will not start without `PG_DATABASE_URL`. PostgreSQL is not published on the host: only the `nomarr` container reaches it, over the compose network.

### 4. Point Compose at Your Music

Edit `compose.yaml` and change the music volume on the `nomarr` service:

```yaml
    volumes:
      - ./config:/app/config
      - /path/to/your/music:/media   # CHANGE THIS to your music library path
```

- The container runs as user `1000:1000`. `./config` must be writable by that user (`mkdir -p config && sudo chown 1000:1000 config`).
- Nomarr writes tags into your files (and Curate → Formats rewrites and deletes files), so the music folder must be **writable** by uid 1000. Only mount it `:ro` if every library is set to not write tags and you will not use Curate → Formats.
- No NVIDIA GPU, or no NVIDIA Container Toolkit? Add `-f compose.yaml -f compose.cpu.yaml` to every `docker compose` command (for example `docker compose -f compose.yaml -f compose.cpu.yaml up -d`). It drops the GPU reservation. CPU analysis works but is slow.

### 5. Optional: `config/config.yaml`

Nomarr reads `/app/config/config.yaml` (that is `./config/config.yaml` on the host) if it exists. You do not need one; libraries are added in the Web UI and most settings are editable in **Settings**. A minimal file:

```yaml
# Where music lives inside the container, and the base for the library picker
library_root: "/media"
```

Any setting can also be set as an `NOMARR_<KEY>` environment variable in `nomarr.env` (for example `NOMARR_LIBRARY_ROOT=/media`). The file and environment are read on the first start only; afterwards change settings in Settings in the web UI. Defaults and the full list are in [Deployment](deployment.md).

### 6. Start Nomarr

Models are **pre-packaged** in the Docker image — no separate download needed.

```bash
docker compose up -d
```

The first start runs database migrations and can take a minute. View logs:

```bash
docker compose logs -f nomarr
```

Stop Nomarr:

```bash
docker compose down
```

---

## First-Time Setup

### 1. Log In

Open `http://localhost:8356` (or your reverse proxy address; Nomarr listens on port **8356**).

On first start Nomarr generates an admin password and prints it **once** in the logs:

```bash
docker compose logs nomarr | grep -A2 "AUTO-GENERATED ADMIN PASSWORD"
```

Sign in with it once: Nomarr then asks you to choose your own password (at least 8 characters, and not one of the 10,000 most used). The generated one opens nothing else. You can change your password later under **Settings → App → Signing in**; that signs out every other browser.

If you missed it or forgot your password, set a new one with `docker exec -it nomarr nom manage-password reset`. (Setting `admin_password` in `config.yaml` only works before the first start; after that the stored password wins.)

### 2. Add Your Music Library

On a fresh install the **Home** area shows a three-step setup; later, use **Settings → Libraries → Add library**.

1. **Your music** — pick the folder (the picker browses inside the container, under `library_root`) and name the library.
2. **Your files** — choose whether Nomarr may write results into your files as `nom:` tags (mood tiers). "No" keeps your files untouched; you can change it later.
3. **Keep watching** — whether Nomarr picks up new music on its own (Poll, Event or Off).

Click **Start**: the library is created and a full scan begins.

> **Note:** The folder must exist inside the container. If the picker shows nothing, check the music volume in `compose.yaml`.

### 3. Scan, Analysis and Tag Writing

**Home** shows four steps: read files, analyse, prepare search, write tags. They run on their own, and songs become searchable while the analysis still runs. Scanning finds audio files, reads their tags and fingerprints them; new and changed files are then queued for analysis.

Open **Read files** for **Scan now** (new and changed files only). **More controls** there has **Full rescan** and **Repair tags** (re-read every file's tags). Whether tags are written is under **Write tags**. Removing a library is in **Settings → Libraries**.

### 4. File Watching

Each library has a watch mode, set at creation, and later under **Home → Read files** or **Settings → Libraries**:

 | Mode | How it works | Best for |
 | ------ | ------------- | ---------- |
 | **Poll** (setup default) | Checks for changes every few minutes | Any drive, including NFS/SMB |
 | **Event** | Reacts instantly to filesystem events | Local disks only |
 | **Off** | Nothing; scan by hand | Libraries you also edit in another app |

A scan takes the tags of every file that changed since the last one, and Curate edits not yet written to those files are lost. With **Off**, you decide when that happens; see [Files another app changed](curate.md#files-another-app-changed).

### 5. Pausing and Monitoring

Analysis runs automatically; there is no pause switch in the UI. Watch progress on **Home**. To stop work, use **Cancel scan** or stop the container. To use less of the GPU, set a low number under **Home → Analyse → Songs analysed at once**. To free it, stop Nomarr.

### 6. Moods

Each model head gives raw scores. Nomarr places them on one common scale with a 5th and a 95th percentile that it ships for every label, measured on 46,668 songs, and that scaled score decides the mood tiers. A song has its moods as soon as it is analysed, with no minimum library size. When a new release ships different values, or you change a label's cut-offs, **Home → Analyse** shows **Updating moods** while every song is decided again from its stored scores; see [Calibration and Mood Updates](../dev/calibration-troubleshooting.md).

---

## Common Workflows

### Adding New Music Files

Copy files into the library folder. With watching on, they are found and analysed on their own; otherwise open **Read files** on **Home** and press **Scan now**.

### Export to Navidrome

**Playlists** has **Make a mix** (from a song, a mood, song to song or a blend), **Smart playlists** (tag-based rules) and **Import** (Spotify/Deezer to M3U). The connection to Navidrome is in **Settings**, under Playlists and Navidrome. See [Navidrome Integration](navidrome.md).

### Fix Tags and Convert Formats

**Curate** has tabs for **Genres** (songs that don't sound like their genre, probable genres), **Small genres**, **All values** (rename, merge, split, remove), **Edit one song**, **Seasonal** (songs for Christmas, Halloween and other holidays), **Formats**, **Duplicates** and **Re-acquire**.

- **Formats** converts the whole library to one format and bitrate (for example Opus 160k). **Originals are deleted** once their conversion checks out, and players that track songs by file path will lose them. Songs worth replacing with a better source (for example a 128k MP3) are flagged and listed on **Re-acquire**, which is rebuilt from your files if the library data is ever cleared. Back up first.
- Curate edits change Nomarr's record immediately; a banner on the Curate page (**Write them now**) puts them into the files.

### Explore and Research

**Explore** is for getting to know your library. **Map** shows it as a zoomable map where songs that sound alike sit close together (distances are approximate): colour it by strongest mood, one mood or genre, tap a song, or make a playlist from a box or a line you draw. **Find songs** searches by name, or by a description of the sound. **Charts** counts what you have. **Research** has blind experiments, score charts and the models.

---

## CLI Reference

Nomarr provides a small set of CLI commands for maintenance tasks that run **outside** the main application:

 | Command | Description |
 | --------- | ------------- |
 | `nom cleanup` | Delete tag definitions that no song uses |
 | `nom manage-password show` | Display current password hash |
 | `nom manage-password verify` | Test if a password is correct |
 | `nom manage-password reset` | Change the admin password |

**Running CLI commands in Docker:**

```bash
# Delete tag definitions no song uses
docker exec -it nomarr nom cleanup

# Change admin password
docker exec -it nomarr nom manage-password reset
```

> **Note:** Library management, scanning, and worker control are handled through the Web UI, not the CLI.

---

## Troubleshooting

### GPU Not Detected

**Symptoms:** Processing is extremely slow, or logs show CPU-only inference.

**Solutions:**

1. **Verify GPU access in the container:**

    ```bash
    docker exec -it nomarr nvidia-smi
    ```

    Should show GPU info. If not, check NVIDIA Container Toolkit installation.

2. **Check compose.yaml has GPU config:**

    ```yaml
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    ```

3. **Verify ONNX Runtime sees GPU:**

    ```bash
    docker exec -it nomarr python3 -c "import onnxruntime; print(onnxruntime.get_available_providers())"
    ```

    Should include `CUDAExecutionProvider`. If only `CPUExecutionProvider`, the GPU is not available to ONNX Runtime.

### Workers Not Processing

**Symptoms:** Files are scanned but nothing is being processed.

**Solutions:**

1. **Check logs:**

    ```bash
    docker compose logs -f nomarr
    ```

    Look for worker startup errors.

2. **Check Home:** make sure a step is not waiting on an earlier one (for example a scan still running).

3. **Restart Nomarr:**

    ```bash
    docker compose restart nomarr
    ```

### Database Connection Errors

**Symptoms:** "Connection refused" or "database unavailable" errors.

**Solutions:**

1. **Check logs for database errors:**

    ```bash
    docker compose logs nomarr | grep -i database
    ```

2. **Restart services:**

    ```bash
    docker compose restart
    ```

3. **Check the database container is healthy:**

    ```bash
    docker compose ps
    docker compose logs nomarr-postgres
    ```

    Also confirm `PG_DATABASE_URL` in `nomarr.env` matches the credentials in `nomarr-postgres.env`. Nomarr retries the connection for about 60 seconds at startup.

### Permission Denied When Writing Tags or Config

The container runs as `1000:1000`. Make `./config` and your music folder writable by that user, and do not mount the music `:ro` if tag writing is enabled.

### Moods

- **Home → Analyse** shows whether moods are being updated
- See [Calibration and Mood Updates](../dev/calibration-troubleshooting.md)

---

## Next Steps

1. **Explore the API** → Visit `http://localhost:8356/docs` for interactive API documentation
2. **Configure Navidrome Integration** → [Navidrome Integration](navidrome.md)
3. **Import Streaming Playlists** → [Playlist Import](playlist_import.md)
4. **Production Deployment** → [Deployment Guide](deployment.md)
5. **Troubleshooting** → [Troubleshooting](troubleshooting.md)

---

## Getting Help

**Before asking for help:**

1. Check logs: `docker compose logs -f nomarr | grep -i error`
2. Check **Home** in the Web UI
3. Verify GPU status: `docker exec -it nomarr nvidia-smi`
4. Check the [Troubleshooting](troubleshooting.md) guide

**Community support:**

- [GitHub Issues](https://github.com/xiaden/nomarr/issues): bugs, feature requests and questions

**When reporting issues, include:**

- Nomarr version (`curl http://localhost:8356/info`)
- Relevant logs (last 50 lines)
- GPU hardware and driver version
- Steps to reproduce
