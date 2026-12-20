# Nomarr Navidrome plugin

A Navidrome WASM plugin that connects Navidrome to Nomarr's audio embeddings:

- **Instant Mix**: Nomarr's nearest-neighbour search over audio embeddings
  supplies the tracks.
- **Personal playlists**: on a schedule, each configured user's play history
  goes to Nomarr, and the playlists it returns are written to that user's
  account, along with one mood mix per mood.

Tracks cross between the two as title/artist/album/duration descriptors, so
Nomarr and Navidrome only need to hold the same songs. They can run on
different machines, and Navidrome can be a hosted instance outside the LAN.

## Requirements

- Navidrome **0.64.2 or newer**: the plugin uses the matcher and
  scrobble-history host services. It is built against the 0.64.2 PDK and tested
  on 0.64.2 and 0.65.0. Scrobble history (`EnableScrobbleHistory`, on by
  default) is required for personal playlists.
- A one-time enrolment code from Nomarr (see [Enrolment](#enrolment)).
- For building: Go 1.25 (the Makefile pins `GOTOOLCHAIN=go1.25.5`), `make`,
  `jq`, `zip`.

## Build

The hosts the plugin may call are fixed in its manifest when you package it.
Navidrome refuses every other host, so each deployment gets its own build:

```bash
make test
# Nomarr reached by a public hostname (Navidrome outside the LAN):
make package NOMARR_HOSTS="nomarr.example.org" NAME=public
# Nomarr on the same Docker network as Navidrome:
make package NOMARR_HOSTS="nomarr 172.18.0.0/16" NAME=lan
```

`NOMARR_HOSTS` is a space-separated list of hostnames (`*.example.org` wildcards
work), IPs or CIDRs. Navidrome refuses private and loopback addresses unless an IP
or CIDR covering them is listed, so a LAN build also lists the Docker network's
subnet (`docker network inspect <net> --format '{{range .IPAM.Config}}{{.Subnet}}{{end}}'`).
`*` is rejected. The output is `dist/nomarr-NAME.ndp`, and `dist/` is not committed.

## Install

1. Copy the `.ndp` into Navidrome's plugins folder (`<DataFolder>/plugins`
   by default, `/data/plugins` in the Docker image). On PikaPods, enable SFTP for
   the pod and upload the file to `data/plugins/`.
2. Plugins are enabled by default (`Plugins.Enabled`). In the Navidrome web UI,
   open **Plugins** and click **Rescan**, or restart Navidrome.
3. Open the nomarr plugin, then:
   - grant it **library** access (the matcher needs it),
   - grant it the **users** whose playlists it writes,
   - fill in the configuration below, then enable it.
4. To use Nomarr for Instant Mix, add `nomarr` to Navidrome's `Agents` list
   (`ND_AGENTS`), ahead of the agents it should be tried before.

The same steps from the command line: `navidrome plugin edit nomarr --config '<json>' --users alice --all-libraries`,
then `navidrome plugin enable nomarr`. `navidrome plugin validate file.ndp` checks a package.

## Configuration

| Setting | Required | Meaning |
| --- | --- | --- |
| `nomarr_url` | yes | Base URL of Nomarr, e.g. `http://nomarr:8356` or `https://nomarr.example.org`. Its host must be in the build's `NOMARR_HOSTS`. |
| `enrolment_code` | first start | One-time code from Nomarr. Spent once; see below. |
| `backbone_id` | no | Embedding backbone for Instant Mix (default `effnet`). |
| `pp_enabled` | no | Turn scheduled personal playlists on. |
| `pp_schedule_cron` | no | When to generate them (default `0 3 * * *`). |
| `users` | for playlists | Users to generate playlists for (see below). |

The settings hold no secret: Navidrome returns plugin settings verbatim to
every admin (`GET /api/plugin`), so a key stored there is readable by anyone
with admin rights.

### Enrolment

1. In Nomarr, create a code (valid 15 minutes, single use). The web UI has no
   button for it; use the web API with a session token (log in with the admin
   password, then ask for a code):

   ```bash
   TOKEN=$(curl -s -X POST http://nomarr:8356/api/web/authentication/login \
     -H 'Content-Type: application/json' -d '{"password":"<admin password>"}' | jq -r .session_token)
   curl -s -X POST http://nomarr:8356/api/web/api-key/navidrome-enrolment-code \
     -H "Authorization: Bearer $TOKEN"
   ```

   The response holds the `code` and its `expires_at`. A session token lasts 24 hours.
2. Put it in `enrolment_code` and save (or enable) the plugin.
3. On start the plugin trades the code at `POST /api/v1/navidrome/enroll` for
   its own client credential and, if Nomarr has one configured
   (`NOMARR_NAVIDROME_CF_ACCESS_FILE`), a Cloudflare Access service token. It
   keeps both in its KV store, which no Navidrome API exposes, and logs
   `enrolled with Nomarr as client …`.
4. The spent code may stay in the settings: it is only traded again if it
   changes. A refused code leaves earlier credentials in use.

Nomarr lists clients at `GET /api/web/api-key/navidrome-clients` and revokes
one with `DELETE /api/web/api-key/navidrome-clients/{id}`. After a revoke, enter
a new code. Nomarr's own API key still works on the plugin endpoints but is no
longer needed by the plugin.

### Reaching Nomarr from outside the LAN

The plugin never follows redirects, so a Cloudflare Access login redirect is
reported as one ("redirected, most likely to a Cloudflare Access login") and
not mistaken for an answer. Behind Access, `/api/v1/navidrome/enroll` needs a
bypass (it is called before the plugin has the service token); every other
path stays behind the token, and Nomarr still checks the credential. Use
`https://` for any URL that leaves the LAN.

## Instant Mix

1. Navidrome asks the plugin for tracks similar to a seed track.
2. The plugin looks the seed up through the matcher (by id) to get its album,
   duration and track number, falling back to the title and artist Navidrome sent.
3. It POSTs the seed descriptor to `POST /api/v1/navidrome/similar-track`
   (one attempt, 30 s timeout to cover Nomarr's first search after a restart;
   on error Navidrome falls back to its other agents).
4. Nomarr's descriptors go back to Navidrome as song references. Navidrome's own
   matcher resolves them: fuzzy title + artist, ranked by album and duration.
   Tracks not in this library are dropped.

## Personal playlists

Navidrome stops any plugin call after 30 seconds, so the scheduled run only
queues work. A task queue (one job at a time, two retries a minute apart)
then runs one small job per step for each user in `users`:

1. **plays**: count the user's scrobbles from the last 365 days (at most
   50,000); keep the 200 most played and every track played in the last 28
   days.
2. **describe**: describe those tracks through the matcher.
3. **generate**: one job per enabled playlist type, so each Nomarr call stays
   short. Each sends the top 200 as `top_plays` to
   `POST /api/v1/navidrome/playlist/generate` with that single type (25 s
   timeout). Nomarr resolves each descriptor to its own track and drops the
   ones it cannot place. Each returned playlist gets a **write** job; after the
   genre call, a **cleanup** job runs. **describe** also queues one **mood** job
   per mood.
4. **write**: match the playlist against the library as that user, so only
   tracks they can see are used; then **commit** writes it with Subsonic
   `createPlaylist` as that user. A playlist the user already owns with the same
   name has its tracks replaced; another user's playlist with that name is never
   touched.

Matching is the slow step on a busy server. **describe** and **write** match
10 tracks at a time and stop after 12 s, queueing themselves again with the
rest, so no job comes near the 30 s limit.

One user's failure is logged and does not stop the others. A user without
scrobbles in the window is skipped.

```json
[
  { "username": "alice", "enabled_types": ["familiar", "discovery", "genre"], "max_songs": 30 },
  { "username": "bob" }
]
```

| Field | Default | Meaning |
| --- | --- | --- |
| `username` | required | Navidrome username. The plugin must be granted this user. |
| `enabled_types` | Nomarr's config | Any of `familiar`, `discovery`, `hidden_gems`, `universal`, `genre`. |
| `max_songs` | Nomarr's config (50) | Most tracks per playlist. |
| `min_songs` | Nomarr's config (10) | Nomarr skips playlists with fewer tracks. |
| `max_genre_playlists` | Nomarr's config (5) | 1-25. |
| `moods` | all six | Mood mixes to write: any of `happy`, `sad`, `aggressive`, `relaxed`, `party`, `danceable`. `[]` turns them off. |

Playlist names come from Nomarr (e.g. "Discover Weekly", "Your Rock Mix").

Genre mixes come and go with what the user plays. The **cleanup** job deletes
the user's genre mixes that Nomarr no longer returns, and only ones the plugin
wrote: names it recorded as genre mixes on an earlier run (in its KV store).
The first time, before any record exists, it removes owned "Your … Mix"
playlists created since 2026-12-17 that are not in this run's answer. That was
added for the switch from one mix per genre tag to one per genre family. Mood
mixes and every playlist in the current answer are never deleted.

### Mood mixes

After a user's playlists, each mood in `moods` (all six when unset) becomes
the user's playlist "Happy Mix", "Sad Mix", "Aggressive Mix", "Relaxed Mix",
"Party Mix" or "Danceable Mix". Navidrome gives plugins no UI of their own, so
playlists are how mood mixes reach the player.

1. The **plays** job also collects the user's play history for mood seeding:
   the time of every play in the last 28 days, and the year's play count for
   each of their 200 most played tracks.
2. Each mood is its own queued job. It sends that history to
   `POST /api/v1/navidrome/mood-mix` (20 s timeout), and Nomarr picks the seed:
   - only plays of songs that carry the mood count;
   - the window starts at 7 days and widens a week at a time until it holds
     at least 3 such plays, up to 4 weeks; past that, the year's play counts
     are used;
   - each play's weight halves for every week of age;
   - the seed is the weighted medoid of those songs in the mood's own subspace.
   Nomarr returns songs carrying the mood, ranked by how close their kind of
   it is to the seed's. When nothing played carries the mood, Nomarr answers
   404 and the existing playlist is left as it was.
3. The songs are matched and written like the other playlists. `max_songs`
   sets the length (default 50, at most 100).

## Troubleshooting

All plugin log lines start with `nomarr:`. Raise `Plugins.LogLevel` to `debug`
for more detail.

| Log says | Cause |
| --- | --- |
| `host "…" is not allowed` / `dial to private/loopback address … blocked` | `nomarr_url`'s host is not in the build's `NOMARR_HOSTS`, or the LAN build lacks the network's CIDR. Rebuild. |
| `redirected, most likely to a Cloudflare Access login` | Nomarr is behind Access and the service token is missing or wrong; on enrolment, `/enroll` has no Access bypass. |
| `enrolment refused` | The code is unknown, used or expired. Create a new one. |
| `not enrolled` | No credentials stored yet: enter an enrolment code. |
| `Nomarr rejected the credential` | The client was revoked in Nomarr. Enter a new code. |
| `matcher: no libraries configured for this plugin` | Grant the plugin library access. |
| `user … is not authorized for this plugin` | Grant the plugin that user. |
| `no play history in the last year` | No scrobbles for that user, or scrobble history is off. |

## Development

The source is `src/`: `config.go` (settings), `client.go` (HTTP to Nomarr),
`enrol.go` (enrolment), `instantmix.go`, `playlists.go`, `jobs.go` (the task
queue), `moodmix.go`, `genrecleanup.go`, `descriptors.go` (descriptor ↔
Navidrome types) and `main.go` (registration and schedule). Host calls go through package
variables (`sendFunc`, `matchFunc`, `scrobblesFunc`, `subsonicFunc`,
`configFunc`), so `main_test.go` runs on the host without Navidrome. The API
contract is `nomarr/interfaces/api/v1/navidrome_v1_if.py`. Change both sides
together.

## License

Same as Nomarr.
