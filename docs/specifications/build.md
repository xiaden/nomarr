# Build, release and tests

[All specifications](README.md)

<a id="20261225-080632-a-password-a-person-chooses-has-at-least-8-characters-and-is-not-one-of-"></a>

## A password a person chooses has at least 8 characters and is not one of the 10,000 most used

Specification `20261225-080632-a-password-a-person-chooses-has-at-least-8-characters-and-is-not-one-of-`, version 1

The check is on the server, so it holds for the web interface, the command line and the config file alike, and a refusal says what is wrong. There are no rules about capitals, digits or symbols: they make a password harder to remember, not harder to guess.

Serves:

- [Sign-in secrets are stored only as verifiers](requirements.md#20261222-231257-sign-in-secrets-are-stored-only-as-verifiers)

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261225-080632-a-person-can-change-the-password-and-sign-out-in-the-web-interface"></a>

## A person can change the password in the web interface

Intent `20261225-080632-a-person-can-change-the-password-and-sign-out-in-the-web-interface`, version 2

Changing the password takes the current one and ends every session from before.

Proven by:

- `tests/unit/services/infrastructure/test_keys_svc.py`

<a id="20261225-230612-a-regression-strengthens-the-existing-test-and-tests-change-with-their-r"></a>

## A regression strengthens the existing test, and tests change with their record

Intent `20261225-230612-a-regression-strengthens-the-existing-test-and-tests-change-with-their-r`, version 1

A regression does not get a new test: the existing test of that spec is strengthened to cover the missed case. When a record changes, the tests that evidence it change with it.

<a id="20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record"></a>

## A test names its record and quotes the sentence it proves

Specification `20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record`, version 4

The run fails before any test starts when a test names no approved record or quotes a sentence the record does not contain, so a changed record stops the tests that quoted its old text. It works offline, in a checkout and in the image, and holds for the UI tests too.

Serves:

- [Every Nomarr test proves a recorded spec or requirement](build.md#20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement)

Proven by:

- `tests/unit/test_spec_check.py`

<a id="20261225-230612-a-test-proves-both-sides-of-its-spec"></a>

## A test proves both sides of its spec

Intent `20261225-230612-a-test-proves-both-sides-of-its-spec`, version 1

A test proves both sides of its spec: the inputs it must accept, and every way it must refuse (look-alike and wrong-type inputs, boundaries, hostile or destructive input).

<a id="20261225-230750-dead-code-is-found-by-vulture-as-a-ci-check"></a>

## Dead code is found by vulture as a CI check

Specification `20261225-230750-dead-code-is-found-by-vulture-as-a-ci-check`, version 1

Vulture runs as a CI check with the settings in pyproject.toml and must report nothing. Names only a framework reaches (route decorators, serialised fields, library callbacks) are covered by patterns, or listed in vulture_allowlist.py with one line saying who uses them. Modules that are only lists of fields (API types, database models, data transfer objects, settings) are left out of the check, because frameworks read those fields.

Serves:

- [Nomarr ships only code that something runs](requirements.md#20261222-063127-nomarr-ships-only-code-that-something-runs-checked-by-vulture-in-ci)

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement"></a>

## Every Nomarr test proves a recorded spec or requirement

Intent `20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement`, version 4

Every Nomarr test exists to evidence a governance record in Large Luigi (a SPEC, ASR or CSR), or it does not exist.

- A test without a spec where there should be one: the spec is discussed with the maintainer and settled first, then the test evidences it.
- A test that only proves how the code happens to work (defined behaviour with no spec) has no reason to exist and is deleted.
- Temporary tests are allowed while they serve: refactor-safety tests are removed after the refactor; TDD tests stay only if they prove a spec.

Served by:

- [A test names its record and quotes the sentence it proves](build.md#20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record)

<a id="20261225-230653-notice-lists-every-third-party-licence-in-the-image"></a>

## NOTICE lists every third-party licence in the image

Intent `20261225-230653-notice-lists-every-third-party-licence-in-the-image`, version 1

NOTICE lists every third-party licence in the image.

Serves:

- [Nomarr is free software under AGPL-3.0-or-later, so whoever runs it as a service must share its source](requirements.md#20261223-034941-nomarr-is-free-software-under-agpl-3-0-or-later-so-whoever-runs-it-as-a-)

<a id="20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi"></a>

## Outbound TLS offers ML-KEM-1024 first, then hybrid ML-KEM-768, then classical groups

Specification `20261223-011011-outbound-tls-offers-ml-kem-1024-first-then-hybrid-ml-kem-768-then-classi`, version 1

The image sets OPENSSL_CONF to build_resources/openssl/nomarr-openssl.cnf, which every outbound connection (Python ssl, requests, spotipy) reads. Its key-exchange groups, in order: SecP384r1MLKEM1024 and MLKEM1024, then X25519MLKEM768, then X25519, secp384r1 and secp256r1 for servers without ML-KEM. TLS 1.2 is the minimum and TLS_AES_256_GCM_SHA384 the first TLS 1.3 suite. Checked 2026-12-23: Cloudflare, Google, Spotify and MusicBrainz negotiate X25519MLKEM768, none yet ML-KEM-1024.

Serves:

- [Cryptography in Nomarr follows NSA's CNSA 2.0 suite](requirements.md#20261222-235345-cryptography-in-nomarr-follows-nsa-s-cnsa-2-0-suite)

Proven by:

- `tests/unit/test_tls_policy.py`

<a id="20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na"></a>

## Test fixtures that delete data refuse to run against any database not named *_test

Intent `20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na`, version 2

The connection guard used by every database-backed test fixture refuses a database URL whose name does not end in _test (nomarr, nomarr_research, postgres, test_nomarr and empty names are refused with a 'refusing' error) and accepts nomarr_test, so a test cannot delete libraries or songs from a live database.

Proven by:

- `tests/characterization/test_db_guard.py`

<a id="20261229-071426-the-training-export-counts-the-songs-it-leaves-out"></a>

## The training export counts the songs it leaves out

Specification `20261229-071426-the-training-export-counts-the-songs-it-leaves-out`, version 1

A song without a vector from one of the three backbones is left out of the training export and counted in the reply to its first page.

Serves:

- [The training export gives every fully analysed song exactly once](build.md#20261229-071426-the-training-export-gives-every-fully-analysed-song-exactly-once)

Proven by:

- `tests/integration/test_training_export_pg.py`

<a id="20261229-071426-the-training-export-gives-every-fully-analysed-song-exactly-once"></a>

## The training export gives every fully analysed song exactly once

Intent `20261229-071426-the-training-export-gives-every-fully-analysed-song-exactly-once`, version 1

Paged through to the end, the training export gives every song that has a whole-song vector from each of the three backbones exactly once.

Served by:

- [The training export counts the songs it leaves out](build.md#20261229-071426-the-training-export-counts-the-songs-it-leaves-out)
- [The training export's version follows what it holds](build.md#20261229-071426-the-training-export-s-version-follows-what-it-holds)

Proven by:

- `tests/integration/test_training_export_pg.py`

<a id="20261229-071426-the-training-export-gives-vectors-exactly-as-stored"></a>

## The training export gives vectors exactly as stored

Intent `20261229-071426-the-training-export-gives-vectors-exactly-as-stored`, version 1

The training export gives each vector with the same values Nomarr has stored for the song, not rounded, rescaled or recomputed.

Proven by:

- `tests/integration/test_training_export_pg.py`

<a id="20261229-071426-the-training-export-s-version-follows-what-it-holds"></a>

## The training export's version follows what it holds

Specification `20261229-071426-the-training-export-s-version-follows-what-it-holds`, version 1

The training export's version changes whenever a song, tag or vector it holds changes, and stays the same while they do.

Serves:

- [The training export gives every fully analysed song exactly once](build.md#20261229-071426-the-training-export-gives-every-fully-analysed-song-exactly-once)

Proven by:

- `tests/integration/test_training_export_pg.py`
