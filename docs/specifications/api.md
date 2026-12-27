# API, sign-in and settings

[All specifications](README.md)

<a id="20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at"></a>

## A client is counted by its real address, and forwarded addresses are believed only from known proxies

Specification `20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at`, version 7

The direct peer is the client unless that peer is configured as a trusted proxy; only then is the forwarded-for chain walked, from the nearest hop and skipping trusted proxies. Malformed forwarded addresses fall back to the direct peer.

Serves:

- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`

<a id="20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag"></a>

## A password is at most 72 bytes, and a longer one is refused with a message that says so

Specification `20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag`, version 3

bcrypt refuses longer input, so a longer password could be saved nowhere and never sign in. The message says that accented and other non-ASCII characters take several bytes.

Serves:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261224-131634-a-play-link-opens-one-song-for-a-short-time-and-nothing-else"></a>

## A play link opens one song for a short time and nothing else

Intent `20261224-131634-a-play-link-opens-one-song-for-a-short-time-and-nothing-else`, version 1

The browser's audio element cannot send the session, so a song is played through a link. The link must not become a lasting credential or work for any other song.

Served by:

- [Play links are signed with HMAC per song](library.md#20261221-073410-song-play-links-are-signed-per-song-and-expire)
- [The player goes on with a new link when one ends](library.md#20261225-230613-the-player-goes-on-with-a-new-link-when-one-ends)
- [A play link ends soon after its song](library.md#20261225-230736-a-play-link-ends-soon-after-its-song)

<a id="20261225-230730-a-response-that-stays-open-ends-with-its-session"></a>

## A response that stays open ends with its session

Specification `20261225-230730-a-response-that-stays-open-ends-with-its-session`, version 1

A response that stays open, such as the live status, ends within seconds of its session.

Serves:

- [Every route needs a credential, except the few that must work without one](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)

Proven by:

- `tests/unit/interfaces/test_request_guard.py`

<a id="20261225-230653-a-secret-that-fails-to-decrypt-is-never-used"></a>

## A secret that fails to decrypt is never used

Intent `20261225-230653-a-secret-that-fails-to-decrypt-is-never-used`, version 1

A stored value that does not decrypt is dropped and the admin sets it again; it is never used as if it were plaintext.

Serves:

- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa"></a>

## A web session is valid only while the database says so

Specification `20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa`, version 6

Sessions are stored with an expiry time, so that logout, expiry, a password reset and a restart cannot revive an old session. A signed token alone could not be taken back.

Serves:

- [Every route needs a credential, except the few that must work without one](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)

Proven by:

- `tests/unit/interfaces/api/test_auth_helpers.py`
- `tests/unit/interfaces/web/test_auth_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only"></a>

## File and environment values fill stored settings on the first start only

Specification `20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only`, version 4

A setting missing from the database is seeded from the environment, else the config file, else its default. From then on the stored value is used and is changed on the Settings page, so a later change of the file or the environment has no effect. Existing stored values are never overwritten.

Serves:

- [The configuration value in effect is the last durably stored one](requirements.md#20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value)
- [Stored configuration holds only known, valid keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)
- [Nomarr refuses to start when its configuration database is not configured or unreachable](requirements.md#20261225-230619-nomarr-refuses-to-start-when-its-configuration-database-is-not-configure)

<a id="20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling"></a>

## One IPv6 /64 network counts as one client for sign-in throttling

Specification `20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling`, version 2

All addresses of one IPv6 /64 network count as one client.

Serves:

- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`

<a id="20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name"></a>

## Settings secrets are sealed with AES-256-GCM bound to the setting's name

Specification `20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name`, version 3

The setting's name is the associated data, so a value moved to another setting does not open. Only the database holds the sealed form.

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)
- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Proven by:

- `tests/unit/helpers/test_secret_box.py`

<a id="20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch"></a>

## Stored configuration holds only known, valid keys

Intent `20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch`, version 3

Only known keys with parseable typed values are stored or cached. Startup seeds missing keys and keeps what the admin changed, and deletes any stored key the running version does not know.

Served by:

- [A finished save clears only the edits it saved](interface.md#20261227-061835-a-finished-save-clears-only-the-edits-it-saved)
- [An empty secret field keeps the saved secret](interface.md#20261227-061835-an-empty-secret-field-keeps-the-saved-secret)
- [File and environment values fill stored settings on the first start only](api.md#20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261225-230648-the-initial-admin-password-is-never-kept-as-stored-configuration"></a>

## The initial admin password is never kept as stored configuration

Intent `20261225-230648-the-initial-admin-password-is-never-kept-as-stored-configuration`, version 1

The initial admin password is read from the config file or environment at startup to set the first admin password and is never stored as configuration; a stored copy is deleted at startup.

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261225-230750-the-key-for-sealed-settings-is-a-32-byte-file-that-startup-protects"></a>

## The key for sealed settings is a 32-byte file that startup protects

Specification `20261225-230750-the-key-for-sealed-settings-is-a-32-byte-file-that-startup-protects`, version 1

The 32-byte key is the file named by NOMARR_SECRET_KEY_FILE, else secret.key beside config.yaml; startup makes it owner-only (0600) when absent and fails when it is unreadable or not 32 bytes.

Serves:

- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Proven by:

- `tests/unit/helpers/test_secret_box.py`

<a id="20261225-230730-the-refusal-429-ends-when-the-oldest-counted-failure-expires"></a>

## The refusal (429) ends when the oldest counted failure expires

Specification `20261225-230730-the-refusal-429-ends-when-the-oldest-counted-failure-expires`, version 1

Successful attempts do not add failures.

Serves:

- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`

<a id="20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application"></a>

## The restart button replaces the process in place

Specification `20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application`, version 3

Replacing the process image keeps the process id, so the container goes on and needs no restart policy. The application is stopped first, so no worker is left behind.

Serves:

- [Shutdown and restart finish whether or not everything else works](storage.md#20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl)

Proven by:

- `tests/unit/interfaces/web/test_admin_if.py`

<a id="20261225-230648-the-web-sees-and-changes-only-web-editable-keys"></a>

## The web sees and changes only web-editable keys

Intent `20261225-230648-the-web-sees-and-changes-only-web-editable-keys`, version 1

Web reads show web-editable keys with sensitive values hidden, and a web change to any other key is refused with 400 and writes nothing.

Proven by:

- `tests/unit/interfaces/web/test_config_if.py`
- `tests/unit/services/infrastructure/test_config_svc.py`
- `ui/src/areas/settings/Lidarr.test.tsx`

<a id="20261225-230613-tracking-of-failed-attempts-stays-bounded-under-a-flood-of-distinct-clie"></a>

## Tracking of failed attempts stays bounded under a flood of distinct clients

Intent `20261225-230613-tracking-of-failed-attempts-stays-bounded-under-a-flood-of-distinct-clie`, version 1

Tracking stays bounded under a flood of distinct clients.

Serves:

- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

<a id="20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap"></a>

## ui/openapi.json is the committed API contract and matches the running API

Intent `20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap`, version 1

The UI's generated API types come from ui/openapi.json, which must be a faithful dump of the FastAPI app's OpenAPI schema (regenerated by scripts/dump_openapi.py); the schema must build and include the events endpoint (ADR-006).

Proven by:

- `tests/unit/interfaces/test_route_authentication.py`
