# Troubleshooting

**Common Issues and How to Fix Them**

---

## Docker & Networking

### Containers Can't Reach Each Other

**Symptoms:** Nomarr fails to start with "connection refused" to the database, or Navidrome push fails with timeout.

**Cause:** Docker containers on different networks can't communicate.

**Solution:**

1. Ensure both containers are on the same Docker network. The default compose file puts Nomarr and its database on the project's default network; to reach Navidrome, either attach both containers to one shared network or add Navidrome to this project's network (see [Deployment](deployment.md) for a reverse-proxy network example):

    ```yaml
    services:
      nomarr:
        networks: [default, shared]
    networks:
      shared:
        external: true
    ```

2. Use container names (not `localhost`) for inter-container communication:
    - Navidrome: `http://navidrome:4533` (if on a shared network)

3. Verify connectivity from inside the container:

    ```bash
    docker exec nomarr curl -s http://navidrome:4533/rest/ping
    ```

---

## GPU Not Detected

### GPU Not Available in Container

**Symptoms:** Processing is extremely slow. Logs may show CPU-only inference.

**Cause:** NVIDIA Container Toolkit not installed, or compose.yaml missing GPU configuration.

**Solution:**

1. **Verify GPU on the host:**

    ```bash
    nvidia-smi
    ```

    If this fails, install NVIDIA drivers first.

2. **Verify NVIDIA Container Toolkit:**

    ```bash
    docker run --rm --gpus all nvidia/cuda:13.5.1-base-ubuntu26.04 nvidia-smi
    ```

    If this fails, install the NVIDIA Container Toolkit (see [Getting Started](getting_started.md)).

3. **Verify compose.yaml has GPU config:**

    ```yaml
    services:
      nomarr:
        deploy:
          resources:
            reservations:
              devices:
                - driver: nvidia
                  count: 1
                  capabilities: [gpu]
    ```

4. **Verify GPU inside the Nomarr container:**

    ```bash
    docker exec -it nomarr nvidia-smi
    ```

5. **Check ONNX Runtime GPU support:**

    ```bash
    docker exec -it nomarr python3 -c "import onnxruntime; print(onnxruntime.get_available_providers())"
    ```

    Should include `CUDAExecutionProvider`. If only `CPUExecutionProvider` appears, the GPU is not available to the ML runtime.

### Docker Desktop (Windows/macOS) GPU Issues

**Symptoms:** GPU works on the host but not in Docker Desktop containers.

**Cause:** Docker Desktop on Windows requires WSL2 with GPU passthrough. macOS does not support NVIDIA GPU passthrough.

**Solution:**

- **Windows:** Enable WSL2 with GPU support in Docker Desktop settings. Requires Windows 11 or Windows 10 21H2+ with a compatible NVIDIA driver.
- **macOS:** NVIDIA GPU acceleration is not available in Docker on macOS.

---

## Database Issues

### Database Connection Errors

**Symptoms:** Nomarr starts but can't connect to the database. Logs show "connection refused", "authentication failed", or "Cannot connect to PostgreSQL after 30 attempts".

**Cause:** Nomarr uses a PostgreSQL database in its own container (`nomarr-postgres`). The connection settings are misconfigured or the database hasn't finished starting.

**Solution:**

1. Check that the database container is up and healthy:

    ```bash
    docker compose ps
    docker compose logs nomarr-postgres | tail -30
    ```

2. Check Nomarr logs for connection errors:

    ```bash
    docker compose logs nomarr | tail -30
    ```

3. Verify `PG_DATABASE_URL` in `nomarr.env` points at the database container and matches the user, password and database name in `nomarr-postgres.env`.

4. If the database data appears corrupted, reset it:

    ```bash
    docker compose down -v
    docker compose up -d
    ```

    !!! warning
        `down -v` deletes the `pg_data` volume, which holds the whole database (all libraries' analysis, edits and settings). Your music files are not touched. Restore from backup if you have data to keep.

---

## Model Loading Issues

### Models Not Found

**Symptoms:** Logs show "model not found" or "FileNotFoundError" for model files.

**Cause:** Models are pre-packaged in the Docker image. This usually means a custom `models_dir` is misconfigured or a custom image is missing models.

**Solution:**

1. If using the official image (`ghcr.io/xiaden/nomarr:latest`), models are included. Don't override `models_dir` unless you know what you're doing.

2. If you've mounted a custom models volume (`./models:/app/models`), ensure all required model files are present:

    ```bash
    docker exec -it nomarr ls /app/models/
    ```

3. A `models_dir` set in `config.yaml` or `NOMARR_MODELS_DIR` is stored on the first start only, so removing it later does not undo it. Remove the custom `./models:/app/models` volume instead, and start from a fresh `./config` and `pg_data` if the stored value is wrong.

---

## Scan Not Finding Files

### No Files Detected During Scan

**Symptoms:** A scan completes instantly with 0 files found.

**Cause:** Volume mount mismatch — the music directory isn't accessible inside the container at the expected path.

**Solution:**

1. **Verify the volume mount** in compose.yaml:

    ```yaml
    volumes:
      - /your/actual/music/path:/media
    ```

    The right side (`/media`) must match the `library_root` setting.

2. **Check files are visible inside the container:**

    ```bash
    docker exec -it nomarr ls /media/
    ```

    You should see your music directories.

3. **Check the library path** in the Web UI (Pipeline, **Add library**) — it must be a folder inside `library_root` (default `/media`).

### Lifecycle Conflict While Scanning or Writing

**Symptoms:** Starting a quick/full scan or file write returns HTTP `409 Conflict`, or logs say that watcher, pipeline, or hydration work was deferred.

**Cause:** Nomarr admits scans, tag writes, and hydration against one library-scoped lifecycle state. A scan cannot start during an admitted tag write; tag writing is blocked by an active scan, another write, or files still awaiting hydration. Background workers defer conflicting work rather than marking it permanently failed.

**Solution:**

1. Wait for the active scan, tag write, or hydration run to finish.
2. Retry the scan or file write from the Web UI/API. Deferred watcher and pipeline work is resumable and is picked up by a later run.
3. Use the conflict detail to check `scan_state`, `tag_write_state`, and `not_hydrated_count` before retrying.

### Permission Denied on Music Files

**Symptoms:** Scan finds files but processing fails with "Permission denied".

**Cause:** The container runs as user `1000:1000` and can't read the music files.

**Solution:**

1. Check file ownership:

    ```bash
    docker exec -it nomarr ls -la /media/
    ```

2. Ensure files are readable by UID 1000, or adjust the `user:` setting in compose.yaml to match your file ownership:

    ```yaml
    services:
      nomarr:
        user: "1000:1000"  # Change to match your music file ownership
    ```

3. Or make the files world-readable on the host:

    ```bash
    chmod -R a+r /path/to/your/music
    ```

### File Watcher Not Detecting Changes

**Symptoms:** New files added to the library aren't picked up automatically.

**Cause:** Event-based watching doesn't work reliably on network mounts (NFS, SMB/CIFS).

**Solution:**

Switch the library to polling: open **Pipeline**, then **Library controls** on the library's card, and set **Watch for changes** to **Poll**.

Polling mode checks for changes every 5 minutes, which is slower than event mode but works on any filesystem. If you prefer to scan by hand, set it to **Off** and use **Scan for changes**.

A watcher that could not start (the music share was not mounted yet when Nomarr started) or that stopped is started again within a minute once the folder is reachable; no restart is needed.

---

### Externally Modified File Remains Pending

**Symptoms:** A tag-write run leaves a file pending after the file was edited outside Nomarr (a tag editor, or an app such as Lidarr retagging). Curate shows "N of them were changed by another app".

**Cause:** Nomarr protects external edits by comparing the current file fingerprint with the persisted fingerprint before retrying. The result records `fingerprint_same`, `fingerprint_different`, or `fingerprint_indeterminate` evidence.

**Solution:**

1. In **Curate**, click **Write Nomarr's tags over them** to overwrite the files, or **Keep the files' tags** to take what the files have now (unwritten edits to those songs are lost). Or, in **Pipeline**, **Library controls**, **Write now, with authority**: **Trust Nomarr** writes Nomarr's tags over the files, **Trust files** takes the files' tags.
2. For `fingerprint_same`, those choices work as described. For `fingerprint_different`, review the external edit; Nomarr replaces the database record for re-import when the replacement path is available.
3. For `fingerprint_indeterminate`, or a `raced` retry, leave the file pending and retry after the file is stable. Pending work is resumable.

## Navidrome Connection Failures

### Ping Fails

**Symptoms:** **Test connection** on the Playlists, **Navidrome** tab shows an error instead of "Connected".

**Cause:** Wrong URL, network issue, or incorrect credentials.

**Solution:**

1. **Check the URL** — Must include the scheme and port: `http://navidrome:4533` (not just `navidrome`)
2. **Docker networking** — Navidrome must be on a network shared with Nomarr (see above).
3. **Test from inside the container:**

    ```bash
    docker exec nomarr curl -s "http://navidrome:4533/rest/ping?v=1.16.1&c=nomarr"
    ```

    Any reply from Navidrome, even an authentication error, proves the network path works.

4. **Verify credentials** — The username and password must be for a valid Navidrome user

### Plugin Playlists Missing or Songs Not Found

**Symptoms:** Personal playlists, mood mixes or Instant Mix from the Navidrome plugin are missing, or contain fewer tracks than expected.

**Cause:** The Nomarr backend does not maintain a song-to-Navidrome-ID mapping (that mapping lives in the Navidrome plugin). Problems usually mean the plugin cannot resolve Nomarr's track descriptors on the Navidrome side, or cannot reach Nomarr.

**Solution:**

1. Ensure both Nomarr and Navidrome point to the **same music files** (paths may differ between containers, but the actual files must be the same)
2. Verify the Navidrome plugin is configured (Nomarr URL and an enrolment code; see the [plugin README](https://github.com/xiaden/nomarr-navidrome-plugin)) and is granted library access and the users it writes for
3. Review the Navidrome plugin logs: every plugin line starts with `nomarr:`, and the plugin README's troubleshooting table lists each message and its cause

!!! note
    Descriptor resolution and playlist writes happen in the Navidrome plugin; the Nomarr backend performs no song-map sync.

---

## Calibration

### Calibration Won't Run

**Symptoms:** Calibration never starts, or the Research, **Calibration** tab says "Calibration hasn't been generated yet."

**Cause:** Calibration starts by itself once a library has at least 100 tagged files, after analysis finishes.

**Solution:**

1. Add and analyse more tracks: at least 100
2. Check **Pipeline** to see how far analysis has got
3. To run it by hand, open **Research**, then the **Calibration** tab, then **Run by hand**: **Measure again**, then **Apply to songs**

### When to Recalibrate

**Symptoms:** Tags seem less accurate after adding a large batch of new music.

**Cause:** Calibration thresholds are based on the distribution of your library. Adding a significant amount of new music changes that distribution.

**Solution:**

- Nomarr regenerates and applies calibration on its own once a library finishes analysis. To see the effect straight away, or after changing models, use **Run by hand** on the Research, **Calibration** tab
- See [Calibration Troubleshooting](../dev/calibration-troubleshooting.md) for advanced details

---

## General Tips

### Check Logs First

Most issues can be diagnosed from the logs:

```bash
# Follow Nomarr logs
docker compose logs -f nomarr

# Filter for errors
docker compose logs nomarr 2>&1 | grep -i error
```

### Restart Services

Many transient issues resolve with a restart:

```bash
# Restart just Nomarr
docker compose restart nomarr

# Restart everything
docker compose restart

# Full stop and start (recreates containers)
docker compose down && docker compose up -d
```

### Check Versions

Include the Nomarr version when reporting issues. It is in the `version` field of `http://localhost:8356/info`.

```bash
# Nomarr version
curl -s http://localhost:8356/info

# Check Docker versions
docker --version
docker compose version

# Check GPU driver
nvidia-smi
```

---

## Getting Help

If the solutions above don't resolve your issue:

1. Search [GitHub Issues](https://github.com/xiaden/nomarr/issues) for similar problems
2. Open a new issue with:
   - Nomarr version
   - Relevant logs (last 50 lines)
   - GPU hardware and driver version (if GPU-related)
   - Steps to reproduce
3. Join [GitHub Discussions](https://github.com/xiaden/nomarr/discussions) for questions and community help
