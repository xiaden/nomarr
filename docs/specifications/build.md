# Build, release and tests

[All specifications](README.md)

<a id="20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag"></a>

## A password is at most 72 bytes, and a longer one is refused with a message that says so

Specification `20261223-194624-a-password-is-at-most-72-bytes-and-a-longer-one-is-refused-with-a-messag`, version 1

The limit is bcrypt's: it reads no further. It is checked in the web UI's password change, at first start and in the command line tool, and the message says that accented and other non-ASCII characters take several bytes.

Serves:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock"></a>

## A per-file tag write reads the scan state without taking a lock

Specification `20261222-030522-a-per-file-tag-write-reads-the-scan-state-without-taking-a-lock`, version 2

Before writing one file, a tag write checks that its library is not scanning with a plain read that ends its own transaction; it holds no lock on the library or its pipeline-state rows while the file is written. The admitted tag-write job keeps scans out for its whole run (scan admission is refused while a tag write is in progress), so the per-file check needs no lock, and the job's concurrent writers do not queue on the library row.

Serves:

- [Slow work never holds a database transaction open](requirements.md#20261222-030520-slow-work-never-holds-a-database-transaction-open)
- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/characterization/test_write_guard_takes_no_lock_pg.py`

<a id="20261221-073412-a-trace-starts-at-an-http-request-and-sql-outside-any-request-is-dropped"></a>

## A trace starts at an HTTP request and SQL outside any request is dropped

Specification `20261221-073412-a-trace-starts-at-an-http-request-and-sql-outside-any-request-is-dropped`, version 2

A trace starts at an HTTP request and holds the SQL it ran; SQL outside any request (worker polls) is dropped so it cannot flood the trace store.

Serves:

- [Telemetry and logs stay low-volume and free of credentials](requirements.md#20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials)

Proven by:

- `tests/unit/helpers/test_telemetry.py`

<a id="20261222-023510-changing-a-library-s-file-write-mode-is-refused-during-a-tag-write-other"></a>

## Changing a library's file-write mode is refused during a tag write, otherwise atomic and counted

Specification `20261222-023510-changing-a-library-s-file-write-mode-is-refused-during-a-tag-write-other`, version 2

Changing a library's file-write mode is refused with a lifecycle conflict while a tag write is admitted; otherwise the new mode and the move of every song in the library from tags-current to tags-not-fresh commit together (a failure in either commits nothing) and the call reports how many songs were marked for reconciliation.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [A library runs one lifecycle operation at a time: scan, hydration, tag write or destructive maintenance](library.md#20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ)

Proven by:

- `tests/characterization/test_issue_192_write_mode_transition.py`

<a id="20261223-194624-choosing-whose-tags-win-names-the-winner-and-asks-before-files-are-writt"></a>

## Choosing whose tags win names the winner and asks before files are written over

Specification `20261223-194624-choosing-whose-tags-win-names-the-winner-and-asks-before-files-are-writt`, version 1

When files were changed by another app, the 'files' write authority means Nomarr's tags are written over the files, and 'database' means the files' tags are read into Nomarr. The UI labels say which side wins, and the user confirms before files are overwritten.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)

<a id="20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement"></a>

## Every Nomarr test proves a recorded spec or requirement

Intent `20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement`, version 3

Every Nomarr test exists to evidence a governance record in Large Luigi (a SPEC, ASR or CSR), or it does not exist.

- A test without a spec where there should be one: the spec is discussed with the maintainer and settled first, then the test evidences it.
- A test that only proves how the code happens to work (defined behaviour with no spec) has no reason to exist and is deleted.
- A test proves both sides of its spec: the inputs it must accept, and every way it must refuse (look-alike and wrong-type inputs, boundaries, hostile or destructive input).
- A regression does not get a new test: the existing test of that spec is strengthened to cover the missed case.
- Temporary tests are allowed while they serve: refactor-safety tests are removed after the refactor; TDD tests stay only if they prove a spec.
- When a record changes, the tests that evidence it change with it.

Served by:

- [The test run fails when a test evidences no approved record or quotes none of its text](build.md#20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record)

<a id="20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit"></a>

## Free RAM is the smaller of what the host and the container have left, with reclaimable file cache counted as free

Specification `20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit`, version 1

The container's figure is its memory limit minus its use, without the inactive file cache the kernel gives back on demand. A container that has read many songs is otherwise always 'full'.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261222-023511-new-songs-are-inserted-in-bounded-transactions"></a>

## New songs are inserted in bounded transactions

Specification `20261222-023511-new-songs-are-inserted-in-bounded-transactions`, version 1

New songs are inserted in transactions of at most SONG_INSERT_BATCH (a constant in nomarr/helpers/constants/db_batches.py), so a scan of a large library holds no row lock longer than the database load limit.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [No database operation overloads the database: 1 s per statement, 1 s per row lock](requirements.md#20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r)

<a id="20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi"></a>

## Outbound TLS offers ML-KEM-1024 first, then hybrid ML-KEM-768, then classical groups

Specification `20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi`, version 1

The image sets OPENSSL_CONF to build_resources/openssl/nomarr-openssl.cnf, which every outbound connection (Python ssl, requests, spotipy) reads. Its key-exchange groups, in order: SecP384r1MLKEM1024 and MLKEM1024, then X25519MLKEM768, then X25519, secp384r1 and secp256r1 for servers without ML-KEM. TLS 1.2 is the minimum and TLS_AES_256_GCM_SHA384 the first TLS 1.3 suite. Checked 2026-12-23: Cloudflare, Google, Spotify and MusicBrainz negotiate X25519MLKEM768, none yet ML-KEM-1024.

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)

Proven by:

- `tests/unit/test_tls_policy.py`

<a id="20261223-194624-stopping-the-application-cancels-running-pipeline-jobs-before-it-stops-t"></a>

## Stopping the application cancels running pipeline jobs before it stops the workers

Specification `20261223-194624-stopping-the-application-cancels-running-pipeline-jobs-before-it-stops-t`, version 1

Conversion, tag write and calibration jobs are told to stop and waited for with a limit. The web server's wait for open event streams is limited too, so the teardown starts inside the container's stop time.

Serves:

- [Shutdown finishes local teardown whether or not the database is reachable](storage.md#20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl)

Proven by:

- `tests/unit/test_app.py`

<a id="20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na"></a>

## Test fixtures that delete data refuse to run against any database not named *_test

Intent `20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na`, version 1

The connection guard used by every database-backed test fixture refuses a database URL whose name does not end in _test (nomarr, nomarr_research, postgres, test_nomarr and empty names are refused with a 'refusing' error) and accepts nomarr_test, so a test cannot delete libraries or songs from a live database.

Proven by:

- `tests/characterization/test_db_guard.py`

<a id="20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record"></a>

## The test run fails when a test evidences no approved record or quotes none of its text

Specification `20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record`, version 3

Every run of the Python test suite, in a checkout and in the image's test stage, fails before any test runs if a collected test names no approved Large Luigi record, or names one that is not an approved, active record. It also fails if a test does not quote the sentence of that record it proves, or quotes one the record does not contain, so a changed record stops the tests that quoted its old text. The UI tests are held to the same rule wherever the UI source is present. It works offline. Tests from before each part of the check are tolerated on lists that only shrink: a listed test that now meets the rule must be taken off.

Serves:

- [Every Nomarr test proves a recorded spec or requirement](build.md#20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement)

Proven by:

- `tests/unit/test_spec_check.py`

<a id="20261222-023510-ui-code-is-formatted-by-prettier-and-linted-by-eslint-both-dev-only"></a>

## UI code is formatted by Prettier and linted by ESLint, both dev-only

Specification `20261222-023510-ui-code-is-formatted-by-prettier-and-linted-by-eslint-both-dev-only`, version 1

The ui/ code is formatted by Prettier and linted by ESLint with the recommended rules for JavaScript, TypeScript and React hooks; ESLint has no style rules, so the two never disagree. Generated files (the API types, openapi.json, the build output and the lockfile) are not formatted. Both are development dependencies and never reach the production image.

Serves:

- [The production image holds only what runs and is built from pinned sources](requirements.md#20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc)
