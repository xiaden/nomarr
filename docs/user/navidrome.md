# Navidrome Integration Guide

**Generate Smart Playlists for Navidrome Using Nomarr Tags**

---

## Overview

Nomarr can automatically generate smart playlists for [Navidrome](https://www.navidrome.org/) based on the tags it extracts from your music. This allows you to create dynamic playlists like "Energetic Electronic", "Mellow Acoustic", or "Danceable Pop" that update automatically as you process more music.

**What this integration provides:**
- **Automatic playlist generation** based on tag combinations
- **TOML format** compatible with Navidrome's smart playlist system
- **Regular exports** that sync with your processed tracks
- **Customizable rules** for different genres and moods

---

## How It Works

```
Nomarr Processing
    ↓
Audio Analysis (ML models)
    ↓
Tag Extraction (mood, genre, energy, etc.)
    ↓
Tag Storage (ArangoDB)
    ↓
Playlist Export (TOML files)
    ↓
Copy to Navidrome
    ↓
Smart Playlists in Navidrome
```

**Playlist format (example):**
```toml
# Energetic Electronic Music
name = "Energetic Electronic"
comment = "High-energy electronic tracks with strong beats"

[[rules]]
field = "tag"
operator = "contains"
value = "electronic"

[[rules]]
field = "tag"
operator = "contains"
value = "energetic"

[[rules]]
field = "tag"
operator = "contains"
value = "danceable"
```

---

## Prerequisites

1. **Nomarr installed and configured** (see [getting_started.md](getting_started.md))
2. **Music library processed** (at least partial processing complete)
3. **Calibration applied** (optional but recommended)
4. **Navidrome installed** and configured with your music library

**Navidrome requirements:**
- Version 0.49.0 or newer (smart playlist support)
- Access to Navidrome's playlist directory

---

## Configuration

### 1. Configure Nomarr Export Settings

Edit `config/config.yaml`:

```yaml
navidrome:
  export_dir: "/data/playlists"  # Where to write TOML files
  auto_export: true              # Export automatically after processing
  export_interval: 3600          # Export every hour (seconds)
  
  # Playlist generation rules
  playlists:
    # Mood-based playlists
    - name: "Energetic"
      comment: "High-energy tracks"
      rules:
        - tag: "energetic"
          tier: "strong"  # Only strong matches
    
    - name: "Mellow"
      comment: "Calm and relaxing"
      rules:
        - tag: "mellow"
          tier: "strong"
        - tag: "acoustic"
          tier: "moderate"
    
    # Genre-based playlists
    - name: "Electronic"
      comment: "Electronic music"
      rules:
        - tag: "electronic"
          tier: "strong"
    
    - name: "Rock"
      comment: "Rock music"
      rules:
        - tag: "rock"
          tier: "strong"
    
    # Combined playlists
    - name: "Danceable Pop"
      comment: "Danceable pop tracks"
      rules:
        - tag: "danceable"
          tier: "strong"
        - tag: "pop"
          tier: "moderate"
    
    - name: "Chill Electronic"
      comment: "Mellow electronic music"
      rules:
        - tag: "electronic"
          tier: "strong"
        - tag: "mellow"
          tier: "moderate"
```

**Rule options:**
- `tag`: Tag name (from Nomarr's tag vocabulary)
- `tier`: Tag strength (`strong`, `moderate`, `weak`)
- `operator`: How to combine rules (`and`, `or`)

### 2. Configure Navidrome Playlist Directory

**Option A: Docker volume mount (recommended)**

If both Nomarr and Navidrome run in Docker on the same host:

```yaml
# compose.yaml
services:
  nomarr:
    volumes:
      - navidrome-playlists:/data/playlists
  
  navidrome:
    volumes:
      - navidrome-playlists:/data/playlists:ro

volumes:
  navidrome-playlists:
```

**Option B: Copy to Navidrome directory**

If Navidrome runs elsewhere, set up periodic copy:

```bash
# Copy playlists to Navidrome
rsync -av /opt/nomarr/data/playlists/ navidrome-server:/var/lib/navidrome/playlists/
```

**Option C: Network share**

Mount shared directory on both systems:

```yaml
# compose.yaml (Nomarr)
services:
  nomarr:
    volumes:
      - /mnt<nas>/playlists:/data/playlists
```

---

## Generating Playlists

Nomarr provides a Web UI for generating Navidrome-compatible smart playlists.

### Using the Web UI

1. Navigate to the **Navidrome** page from the sidebar
2. **Preview Tags:** See available tags and their distribution across your library
3. **Use Templates:** Choose from predefined playlist templates (e.g., "Energetic", "Mellow Acoustic")
4. **Custom Queries:** Write custom tag queries for more control
5. **Preview Results:** See which tracks match before generating
6. **Generate Playlist:** Export the playlist as a `.nsp` file

### Template System

Templates are predefined playlist configurations. From the Navidrome page:

1. View available templates with descriptions
2. Click a template to preview matching tracks
3. Generate the playlist file

### Custom Playlist Queries

For more control, use the query builder:

1. Select tags and tiers (strong, moderate, weak)
2. Combine with AND/OR logic
3. Preview matching tracks
4. Adjust query until satisfied
5. Generate and export

### Automatic Export

Configure automatic playlist generation in `config/config.yaml`:

```yaml
navidrome:
  export_dir: "/data/playlists"  # Where to write .nsp files
  auto_export: true              # Export after processing
  export_interval: 3600          # Export every hour (seconds)
```

---

## Playlist Examples

### Simple Tag-Based

**High Energy:**
```yaml
playlists:
  - name: "High Energy"
    comment: "Tracks with high energy"
    rules:
      - tag: "energetic"
        tier: "strong"
```

### Multiple Tags (AND)

**Mellow Acoustic:**
```yaml
playlists:
  - name: "Mellow Acoustic"
    comment: "Calm acoustic tracks"
    operator: "and"  # All rules must match
    rules:
      - tag: "mellow"
        tier: "strong"
      - tag: "acoustic"
        tier: "moderate"
```

### Multiple Tags (OR)

**Rock or Metal:**
```yaml
playlists:
  - name: "Rock or Metal"
    comment: "Rock and metal tracks"
    operator: "or"  # Any rule can match
    rules:
      - tag: "rock"
        tier: "strong"
      - tag: "metal"
        tier: "strong"
```

### Complex Rules

**Upbeat Dance Music:**
```yaml
playlists:
  - name: "Upbeat Dance"
    comment: "High-energy danceable tracks"
    operator: "and"
    rules:
      - tag: "danceable"
        tier: "strong"
      - tag: "energetic"
        tier: "strong"
    exclude:
      - tag: "acoustic"  # No acoustic versions
      - tag: "slow"
```

### Nested Rule Groups (Advanced)

For complex boolean logic, use parentheses to group rules together. This allows combining AND/OR logic in ways not possible with flat rules.

**Query Syntax:**
```
(condition AND condition) OR (condition AND condition)
```

**Example: Energetic Electronic OR Mellow Acoustic**

Matches tracks that are EITHER (energetic AND electronic) OR (mellow AND acoustic):

```
(tag:energetic > 0.7 AND tag:electronic > 0.7) OR (tag:mellow > 0.7 AND tag:acoustic > 0.7)
```

Without nesting, you could only express "all must match" or "any can match" — nesting gives you full boolean control.

**More Examples:**

```
# Happy dance music OR calm acoustic
(tag:happy > 0.6 AND tag:danceable > 0.6) OR (tag:calm > 0.7 AND tag:acoustic > 0.6)

# Rock or metal, but must be energetic
(tag:rock > 0.7 OR tag:metal > 0.7) AND tag:energetic > 0.6

# Complex three-level nesting
((tag:electronic > 0.7 AND tag:danceable > 0.7) OR tag:pop > 0.8) AND tag:happy > 0.5
```

**Max Nesting Depth:** 5 levels

The backend enforces a maximum nesting depth of 5 to prevent overly complex queries. This limit is more than sufficient for practical playlist rules.

**Invalid (too deep):**
```
(((((tag:a > 0.5)))))
```

**UI Support:**

The Web UI rule builder supports nested groups:
1. Click "Add Group" to create a nested group
2. Set the group's logic (AND/OR) independently
3. Add rules or more nested groups within
4. The UI prevents exceeding max depth

### Tier-Based Filtering

**Only Strong Matches:**
```yaml
playlists:
  - name: "Definitely Electronic"
    comment: "Strong electronic tag only"
    rules:
      - tag: "electronic"
        tier: "strong"  # Exclude moderate/weak matches
```

**Include Moderate:**
```yaml
playlists:
  - name: "Probably Electronic"
    comment: "Strong or moderate electronic tag"
    rules:
      - tag: "electronic"
        tier: ["strong", "moderate"]
```

---

## Using Playlists in Navidrome

### 1. Reload Navidrome

After exporting playlists, Navidrome needs to scan for new files:

**Automatic:**
- Navidrome scans playlists on startup
- Periodic scans (if configured)

**Manual:**
```bash
# Trigger Navidrome rescan
# (Method depends on your Navidrome setup)

# Docker
docker exec navidrome /app/navidrome --scan

# Native
navidrome --scan
```

### 2. View Playlists

In Navidrome web UI:
1. Navigate to "Playlists"
2. Find Nomarr-generated playlists
3. Click playlist to view tracks

**Nomarr playlists are prefixed** (optional):
```yaml
# Add prefix to distinguish from manual playlists
navidrome:
  playlist_prefix: "[Auto] "
```

Result: `[Auto] Energetic`, `[Auto] Mellow`, etc.

### 3. Playlist Updates

**How updates work:**
- Nomarr regenerates TOML files on export
- Navidrome reads updated files on next scan
- Playlists reflect current tag data

**Update frequency:**
- Depends on `export_interval` setting
- Manual exports via the Navidrome page in Web UI

---

## Advanced Configuration

### Custom Tag Queries

**Query by score range:**
```yaml
playlists:
  - name: "Very Electronic"
    comment: "Electronic score > 0.8"
    rules:
      - tag: "electronic"
        score_min: 0.8  # Raw model output score
```

**Query by calibrated threshold:**
```yaml
playlists:
  - name: "Electronic (Calibrated)"
    comment: "Above calibrated threshold"
    rules:
      - tag: "electronic"
        use_calibration: true  # Use calibrated thresholds
```

### Exclude Rules

**Exclude specific tags:**
```yaml
playlists:
  - name: "Electronic (No Ambient)"
    comment: "Electronic but not ambient"
    rules:
      - tag: "electronic"
        tier: "strong"
    exclude:
      - tag: "ambient"
      - tag: "drone"
```

### Minimum Track Count

**Only create playlist if enough tracks:**
```yaml
playlists:
  - name: "Energetic"
    comment: "High-energy tracks"
    min_tracks: 50  # Don't create if < 50 tracks
    rules:
      - tag: "energetic"
        tier: "strong"
```

### Custom TOML Templates

**Override default template:**
```yaml
navidrome:
  template: |
    name = "{{ playlist.name }}"
    comment = "{{ playlist.comment }}"
    
    # Custom metadata
    owner = "Nomarr Auto-Generated"
    public = false
    
    {% for rule in playlist.rules %}
    [[rules]]
    field = "tag"
    operator = "{{ rule.operator }}"
    value = "{{ rule.tag }}"
    {% endfor %}
```

---

## Tag Vocabulary Reference

**Common tags extracted by Nomarr:**

**Mood:**
- `energetic`, `mellow`, `happy`, `sad`, `aggressive`, `peaceful`

**Genre:**
- `rock`, `pop`, `electronic`, `jazz`, `classical`, `hip hop`, `metal`

**Instrumentation:**
- `acoustic`, `electric`, `vocal`, `instrumental`

**Rhythm:**
- `danceable`, `fast`, `slow`

**Production:**
- `live`, `studio`, `lo-fi`, `hi-fi`

See full vocabulary in Nomarr web UI under "Tags" page.

**Tag tiers:**
- **Strong:** High confidence (> calibrated threshold or score > 0.7)
- **Moderate:** Medium confidence (score 0.4-0.7)
- **Weak:** Low confidence (score 0.2-0.4)

---

## Troubleshooting

### Playlists Not Appearing in Navidrome

**Check export directory:**
```bash
# List exported playlists
docker exec -it nomarr ls -l /data/playlists/

# Should see .nsp files
```

**Verify Navidrome can read files:**
```bash
docker exec navidrome ls -l /data/playlists/
```

**Check Navidrome logs:**
```bash
docker logs navidrome | grep -i playlist
```

**Trigger manual scan:**
```bash
docker exec navidrome /app/navidrome --scan
```

### Empty Playlists

**Check if tracks processed:**
Navigate to the **Dashboard** page in Nomarr - should show completed tracks.

**Check tag coverage:**
Navigate to the **Analytics** page to see tag distribution and verify tags are being extracted.

**Verify calibration applied:**
Navigate to the **Calibration** page to see which tags have calibration thresholds.

**Lower tier requirements:**
```yaml
# If "strong" yields no results, try "moderate"
playlists:
  - name: "Electronic"
    rules:
      - tag: "electronic"
        tier: "moderate"  # Lower bar
```

### Playlists Too Large

**Reduce matches:**
```yaml
# Increase tier requirement
playlists:
  - name: "Electronic"
    rules:
      - tag: "electronic"
        tier: "strong"  # Only high-confidence

# Or increase score threshold
playlists:
  - name: "Very Electronic"
    rules:
      - tag: "electronic"
        score_min: 0.8  # Higher threshold
```

### Playlists Not Updating

**Check auto-export enabled:**
```yaml
navidrome:
  auto_export: true
```

**Verify export interval:**
```yaml
navidrome:
  export_interval: 3600  # 1 hour
```

**Trigger manual export:**
Navigate to the **Navidrome** page in the Web UI and generate playlists manually.

**Check Navidrome scan schedule:**
Navidrome must rescan to see updated playlists.

---

## Example Workflow

### 1. Process Music Library

1. Navigate to the **Libraries** page in Nomarr Web UI
2. Click **Scan** on your library
3. Monitor progress on the **Dashboard** page
4. Wait for processing to complete (workers run automatically)

### 2. Apply Calibration

1. Navigate to the **Calibration** page
2. Review calibration statistics
3. Trigger recalibration if needed (after adding significant new music)

### 3. Generate Playlists

1. Navigate to the **Navidrome** page
2. Preview available tags and their distribution
3. Choose a template or create a custom query
4. Preview matching tracks
5. Generate the playlist file

### 4. Configure Navidrome Access

Ensure Navidrome can read the exported playlists:

```bash
# Verify files created
docker exec -it nomarr ls -l /data/playlists/

# Check Navidrome has access
docker exec navidrome ls -l /data/playlists/
```

### 5. Load in Navidrome

```bash
# Trigger Navidrome scan
docker exec navidrome /app/navidrome --scan

# Or wait for scheduled scan
# Then check Navidrome UI → Playlists
```

### 6. Ongoing Sync

With `auto_export: true` in config, new tracks are automatically included in playlists as they're processed.

---

## API Integration

### Generate Playlist via HTTP API

```bash
# Generate playlist
curl -X POST http://localhost:8888/api/web/navidrome/playlists/generate \
  -H "Cookie: session=YOUR_SESSION" \
  -H "Content-Type: application/json" \
  -d '{"query": "energetic:strong", "playlist_name": "Energetic"}'
```

### Preview Playlist Query

```bash
curl -X POST http://localhost:8888/api/web/navidrome/playlists/preview \
  -H "Cookie: session=YOUR_SESSION" \
  -H "Content-Type: application/json" \
  -d '{"query": "electronic:strong AND danceable:moderate", "preview_limit": 50}'
```

### Get Tag Statistics Preview

```bash
curl http://localhost:8888/api/web/navidrome/preview \
  -H "Cookie: session=YOUR_SESSION"
```

Response includes tag distribution, track counts, and available templates.

See [api_reference.md](api_reference.md) for full API documentation.

---

## Advanced Use Cases

### Dynamic Genre Playlists

Create playlists for every genre tag:

```yaml
navidrome:
  auto_genre_playlists: true
  genre_tags:
    - rock
    - pop
    - electronic
    - jazz
    - classical
    - hip hop
    - metal
```

Generates: `Rock.toml`, `Pop.toml`, `Electronic.toml`, etc.

### Mood-Based Radio Stations

Combine multiple moods:

```yaml
playlists:
  - name: "Morning Energy"
    rules:
      - tag: "happy"
        tier: "strong"
      - tag: "energetic"
        tier: "moderate"
  
  - name: "Evening Chill"
    rules:
      - tag: "mellow"
        tier: "strong"
      - tag: "peaceful"
        tier: "moderate"
```

### Decade-Based Smart Playlists

If your library has year metadata:

```yaml
playlists:
  - name: "Energetic 80s"
    rules:
      - tag: "energetic"
        tier: "strong"
    filters:
      year_min: 1980
      year_max: 1989
```

### Workout Playlists

High-energy, fast tempo:

```yaml
playlists:
  - name: "Workout"
    rules:
      - tag: "energetic"
        tier: "strong"
      - tag: "fast"
        tier: "moderate"
      - tag: "danceable"
        tier: "moderate"
    exclude:
      - tag: "mellow"
```

---

## Next Steps

**Learn more:**
- [Getting Started](getting_started.md) - Basic setup
- [API Reference](api_reference.md) - HTTP API for automation
- [Calibration Guide](../dev/calibration.md) - Tune tag thresholds

**Navidrome resources:**
- [Navidrome Documentation](https://www.navidrome.org/docs/)
- [Smart Playlists](https://www.navidrome.org/docs/usage/playlists/)

---

## FAQ

**Q: Can I edit generated playlists manually?**

A: Not recommended. Nomarr will overwrite changes on next export. For custom playlists, create separate files with different names.

**Q: How often should I export?**

A: Depends on processing frequency:
- Active processing: Every 1-2 hours
- Occasional rescans: Daily or weekly
- Static library: Once after processing completes

**Q: Can I use Nomarr tags in Navidrome's query language?**

A: Yes, if tags are written to file metadata. Currently Nomarr stores tags in its database only. File tagging is planned for future release.

**Q: Do playlists update when calibration changes?**

A: Yes, recalibration affects tag tiers, which affects playlist membership. Export after calibration to update playlists.

**Q: Can I share playlists with other Navidrome users?**

A: Yes, copy `.toml` files to other Navidrome instances. Tags are based on file paths, so music libraries must match.
