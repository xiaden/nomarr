# API, sign-in and settings

[All specifications](README.md)

<a id="20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at"></a>

## Failed credential attempts are counted per client in a rolling window and refused with 429, with trusted-proxy attribution

Specification `20261221-061019-unauthenticated-credential-attempts-are-throttled-using-trusted-proxy-at`, version 4

Failed attempts against unauthenticated credential endpoints must be counted per client and refused with HTTP 429 after the configured number within the rolling time window; the refusal ends when the oldest counted failure expires. Successful attempts do not add failures. Client attribution uses the direct peer unless that peer is configured as a trusted proxy; only then may the forwarded-for chain be considered, walking from the nearest hop and skipping trusted proxies. Invalid proxy configuration entries are ignored with a warning, and malformed forwarded addresses fall back to the direct peer. Tracking must remain bounded under a flood of distinct clients.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)
- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`
- `tests/unit/interfaces/test_route_authentication.py`

<a id="20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only"></a>

## File and environment values fill stored settings on the first start only

Specification `20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only`, version 1

At the first start each setting comes from the environment, else the config file, else its default, is converted to its declared type and stored; a value that does not fit is not stored. From then on the stored value is used and is changed on the Settings page.

Serves:

- [The configuration in effect is the last durably stored value](requirements.md#20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261221-073411-filesystem-failures-map-to-a-client-safe-status-per-kind-with-a-generic-"></a>

## Filesystem failures map to a client-safe status per kind with a generic body

Specification `20261221-073411-filesystem-failures-map-to-a-client-safe-status-per-kind-with-a-generic-`, version 3

Filesystem failures are mapped centrally to a client-safe status per kind (missing resource 404; unconfirmed missing, storage unavailable and transient I/O 503; permission denied and read-only 403; storage full 507; invalid path and wrong resource type 400; unknown 500) with a generic body that never contains the exception message, path, errno or fact detail.

Serves:

- [Errors shown to users or clients are replaced by a generic message and the details are logged](requirements.md#20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t)
- [Only a scan that proves a file absent removes its library record](requirements.md#20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record)

Proven by:

- `tests/unit/helpers/test_fs_contract.py`
- `tests/unit/interfaces/api/test_api_app_filesystem_error_handler.py`
- `tests/unit/interfaces/web/test_fs_if.py`
- `tests/unit/workflows/library/test_remove_duplicate_songs_wf.py`

<a id="20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa"></a>

## Library names travel in URLs as percent-encoded UTF-8 and round-trip exactly

Specification `20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa`, version 4

The library_id on the web API is the library's natural name, percent-encoded as UTF-8 with no reserved character left raw (space, slash, ampersand, plus, equals, question mark, hash, colon, quotes, brackets, comma), a literal percent sign encoded as %25; decoding returns the original name exactly.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [A library name is unique](library.md#20261222-034755-a-library-name-is-unique)

Proven by:

- `tests/unit/interfaces/api/test_library_id_codec.py`

<a id="20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling"></a>

## One IPv6 /64 network counts as one client for sign-in throttling

Specification `20261224-111124-one-ipv6-64-network-counts-as-one-client-for-sign-in-throttling`, version 1

All addresses of one IPv6 /64 network count as one client.

Serves:

- [Unauthenticated credential endpoints throttle a client after repeated failures](requirements.md#20261222-231257-unauthenticated-credential-endpoints-throttle-a-client-after-repeated-fa)

Proven by:

- `tests/unit/helpers/test_request_throttle.py`

<a id="20261221-102010-reading-configuration-for-the-web-returns-only-web-editable-keys-and-nev"></a>

## Reading configuration for the web returns only web-editable keys and never secret values

Specification `20261221-102010-reading-configuration-for-the-web-returns-only-web-editable-keys-and-nev`, version 2

Reading configuration for the web returns only the web-editable keys, and the values of sensitive keys (passwords, client secrets) are returned as none, which the UI treats as 'unchanged'.

Serves:

- [Stored configuration holds only known, valid keys, and the web sees and changes only web-editable keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val"></a>

## Setting a configuration value rejects unknown keys and coerces typed values

Specification `20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val`, version 3

Setting a configuration value rejects keys outside the allowed list; web-form strings are coerced to the setting's type (booleans from true/yes/1/on and false/no/0/off; ints and floats) and an unparseable value for a typed key raises ValueError and is never cached.

Serves:

- [Stored configuration holds only known, valid keys, and the web sees and changes only web-editable keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name"></a>

## Settings secrets are sealed with AES-256-GCM bound to the setting's name

Specification `20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name`, version 1

Each secret setting is stored as `enc:v1:` followed by base64 of a 12-byte random nonce, the ciphertext and the GCM tag: AES-256-GCM with the setting's name as associated data, so a value moved to another setting does not open. An empty value is stored empty. The 32-byte key is the file named by NOMARR_SECRET_KEY_FILE, else secret.key beside config.yaml; startup makes it owner-only (0600) when absent and fails, naming the variable, when it is unreadable or not 32 bytes. The cache holds plaintext; only the database holds the sealed form.

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)
- [Settings secrets Nomarr must use are stored encrypted, with the key outside the database](requirements.md#20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi)

Proven by:

- `tests/unit/helpers/test_secret_box.py`

<a id="20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value"></a>

## Startup seeds absent configuration keys without overwriting stored values

Specification `20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value`, version 4

At startup keys absent from the database are seeded from defaults, YAML or environment, existing stored values are never overwritten (preserving web UI changes), and the live cache is loaded from the database. If the database cannot be reached, startup fails with that error; file and environment values are never used as a stand-in.

Serves:

- [Stored configuration holds only known, valid keys, and the web sees and changes only web-editable keys](api.md#20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch"></a>

## Stored configuration holds only known, valid keys, and the web sees and changes only web-editable keys

Intent `20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch`, version 2

Only known keys with parseable typed values are stored or cached. Startup seeds missing keys and keeps what the admin changed, and deletes any stored key the running version does not know. The initial admin password is read from the config file or environment at startup to set the first admin password and is never stored as configuration; a stored copy is deleted at startup. Web reads show web-editable keys with sensitive values hidden, and a web change to any other key is refused with 400 and writes nothing.

Served by:

- [Setting a configuration value rejects unknown keys and coerces typed values](api.md#20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val)
- [Startup seeds absent configuration keys without overwriting stored values](api.md#20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value)
- [Reading configuration for the web returns only web-editable keys and never secret values](api.md#20261221-102010-reading-configuration-for-the-web-returns-only-web-editable-keys-and-nev)

Proven by:

- `tests/unit/interfaces/web/test_config_if.py`
- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application"></a>

## The admin restart endpoint stops the application before re-executing the process

Specification `20261221-073411-the-admin-restart-endpoint-needs-a-web-session-and-stops-the-application`, version 2

POST /api/web/admin/restart answers success immediately, and after a short delay calls application.stop() (workers and background tasks shut down) and only then replaces the process image with a fresh interpreter, keeping the PID.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)

Proven by:

- `tests/unit/interfaces/web/test_admin_if.py`

<a id="20261221-073412-tracing-starts-only-when-an-otlp-endpoint-is-configured-and-otel-is-not-"></a>

## Tracing starts only when an OTLP endpoint is configured and OTEL is not disabled

Specification `20261221-073412-tracing-starts-only-when-an-otlp-endpoint-is-configured-and-otel-is-not-`, version 2

Tracing starts only when an OTLP endpoint is configured and OTEL is not disabled; otherwise nothing is patched.

Serves:

- [Telemetry and logs stay low-volume and free of credentials](requirements.md#20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials)

Proven by:

- `tests/unit/helpers/test_telemetry.py`

<a id="20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values"></a>

## UI preferences start Simple, update partially and refuse malformed values

Specification `20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values`, version 2

A new install's UI mode is "simple"; an update changes only the supplied fields (mode simple or expert, the list of seen intros, the list of open layers) and a stored list keeps first-occurrence order with duplicates removed. A mode other than simple or expert, a non-list open_layers or seen_intros, or a list with non-string items is refused with ValueError and nothing is stored.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)

Proven by:

- `tests/unit/facades/test_preferences.py`

<a id="20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap"></a>

## ui/openapi.json is the committed API contract and matches the running API

Intent `20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap`, version 1

The UI's generated API types come from ui/openapi.json, which must be a faithful dump of the FastAPI app's OpenAPI schema (regenerated by scripts/dump_openapi.py); the schema must build and include the events endpoint (ADR-006).

Served by:

- [The histogram API returns one flat item per calibration state](analysis.md#20261221-073411-the-histogram-api-returns-one-flat-item-per-calibration-state-without-st)

Proven by:

- `tests/unit/interfaces/test_route_authentication.py`

<a id="20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa"></a>

## Web UI sessions are persisted with an expiry and revoked by logout or password reset

Specification `20261221-061019-web-ui-sessions-are-persisted-with-an-expiry-and-revoked-by-logout-or-pa`, version 3

Web sessions are stored with an expiry time. A session is valid only while unexpired and active in the database, so logout, expiry, a password reset, and a restart cannot revive an old session. An invalid session returns 401. Login with a wrong password answers 403 "Invalid password", and login when no admin password hash exists answers 500 "Admin authentication not configured"; neither issues a session.

Serves:

- [Every session-facing web route rejects unauthenticated requests with 401](requirements.md#20261221-073411-every-session-facing-web-route-rejects-unauthenticated-requests-with-401)

Proven by:

- `tests/unit/interfaces/api/test_auth_helpers.py`
- `tests/unit/interfaces/web/test_auth_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_keys_svc.py`
