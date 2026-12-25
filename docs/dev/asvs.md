# Nomarr against OWASP ASVS 5.0.0

Where Nomarr stands on each level 1 requirement of the
[OWASP Application Security Verification Standard 5.0.0](https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en), plus eight
of level 2 that matter for a self-hosted media application. It is our own review, not a certificate. The standard's
text decides what a number means; the topics here are only reminders.

Reviewed 2026-12-25 on 1.0.0-rc.3, with the changes for rc.4 made because of it. Check it again when sign-in, sessions, file
handling or outside connections change.

| Verdict | Meaning |
| ------- | ------- |
| Met | Nomarr does it, and the evidence is named |
| Proxy | The reverse proxy in front of Nomarr has to do it ([deployment guide](../user/deployment.md)) |
| Exception | Not met, with the reason and what limits the harm |
| N/A | Nomarr has nothing the requirement speaks about |

Level 1: 54 met, 4 for the proxy, 1 exception, 11 not applicable. Tests are under `tests/unit/` unless a path says otherwise.

## Exception

**14.2.1 No secrets in addresses.** A play link carries its signature in the address, because the browser's audio
player cannot send a header. What limits the harm:

- the signature (HMAC-SHA-384, with a random key held only in memory) opens the audio of one song, and nothing else;
- it works for the length of the song and 15 minutes more. The player asks for a new link when it needs one, so long
  recordings, seeking and pauses are not affected;
- signing out, changing the password and a restart end every link;
- it is removed from traces, and Nomarr writes no access log. The nginx example in the
  [deployment guide](../user/deployment.md) keeps it out of the proxy's log too.

A cookie would avoid the address, but the browser would send it with every request to that path by itself, and it could
not be marked Secure where Nomarr is used over plain HTTP at home. Accepted on 2026-12-25.

## Level 1

| ASVS | Topic | Verdict | Evidence |
| ---- | ----- | ------- | -------- |
| 1.2.1 | Output encoded for its context | Met | JSON is written by the framework; pages are built by React |
| 1.2.2 | Addresses built safely | Met | Links go to fixed https sites with encoded parts (`ui/src/lib/musicbrainz.ts`, `genre_wiki_comp.py`) |
| 1.2.3 | JavaScript and JSON output | Met | No script is ever built from data; JSON as in 1.2.1 |
| 1.2.4 | Database queries | Met | Values are bound; the few names put into SQL text are constants or checked (`vector_repo.py`) |
| 1.2.5 | Operating system calls | Met | Argument lists, never a shell: `test_architecture_qc.py` (in `tests/`) |
| 1.3.1 | HTML typed by users | N/A | No HTML input |
| 1.3.2 | No dynamic code | Met | No `eval` or `exec`; cached arrays are loaded with pickles refused |
| 1.5.1 | XML parsers | N/A | Nomarr parses no XML |
| 2.1.1 | Input rules documented | Met | The API reference (`/docs`) and [docs/specifications](../specifications/README.md) |
| 2.2.1 | Input checked against what is expected | Met | Typed request models with ranges; settings are checked per key |
| 2.2.2 | Checked on the server | Met | As 2.2.1; the UI's checks are extra |
| 2.3.1 | Steps in order | Met | Enrolment codes work once: `test_navidrome_enrolment.py`. The first sign-in cannot skip choosing a password: `test_auth_if.py` |
| 3.2.1 | Responses not shown as something else | Met | `test_request_guard.py` |
| 3.2.2 | Text shown as text | Met | React only; no `innerHTML` in `ui/src` |
| 3.3.1 | Cookies | N/A | Nomarr sets no cookies |
| 3.4.1 | HSTS | Proxy | Nomarr speaks plain HTTP, where browsers ignore the header |
| 3.4.2 | CORS | Met | No CORS headers are sent, so no other site may read an answer |
| 3.5.1 | Requests from other sites | Met | The credential is a header that only Nomarr's own page adds; nothing is sent by itself, as a cookie would be |
| 3.5.2 | Preflight cannot be avoided | Met | As 3.5.1: without the `Authorization` header every such route answers 401 |
| 3.5.3 | Methods for changes | Met | Changes are POST, PUT, PATCH or DELETE; a GET needs the header too |
| 4.1.1 | Content type and charset | Met | Checked on the running image: HTML is UTF-8 by header, JSON by definition |
| 4.4.1 | WebSockets | N/A | None; live status is server-sent events |
| 5.2.1 | Size of accepted files | Met | Nothing can be uploaded; a request is limited to 16 MB: `test_request_guard.py` |
| 5.2.2 | Files are what their name says | Met | A library file is listed by its extension and used only if it decodes; a converted file is probed and decoded before it replaces anything |
| 5.3.1 | Uploaded files are not run | N/A | No uploads; only the built web interface is served from a folder |
| 5.3.2 | File paths | Met | Every path is made canonical and must lie inside a library root (`path_comp.py`) |
| 6.1.1 | Guessing controls documented | Met | [SECURITY.md](../../SECURITY.md#password-guessing) |
| 6.2.1 | Password length | Met | `test_keys_svc.py` |
| 6.2.2 | Password can be changed | Met | Settings → App: `test_keys_svc.py` |
| 6.2.3 | Change takes the current password | Met | `test_keys_svc.py`. The command line does not ask: it needs access to the container |
| 6.2.4 | Common passwords refused | Met | The 10,000 most used of 8 characters or more: `test_keys_svc.py` |
| 6.2.5 | No composition rules | Met | `test_keys_svc.py` |
| 6.2.6 | Password fields masked | Met | `Login.tsx`, `NewPassword.tsx` |
| 6.2.7 | Paste and password managers | Met | Nothing blocks them; the fields say which password they want |
| 6.2.8 | Password checked as typed | Met | No trimming or case change; over 72 bytes is refused, not cut: `test_keys_svc.py` |
| 6.3.1 | Guessing controls work as documented | Met | `test_route_authentication.py`, `test_request_throttle.py` |
| 6.3.2 | No default accounts | Met | One admin, without a default password |
| 6.4.1 | Generated first password | Met | Random (128 bits) and only good for choosing another: `test_keys_svc.py`, `test_auth_if.py` |
| 6.4.2 | No hints or secret questions | Met | None |
| 7.2.1 | Sessions checked on the server | Met | `test_keys_svc.py` |
| 7.2.2 | Session tokens made per sign-in | Met | `KeyFacade.create_session` |
| 7.2.3 | Token randomness | Met | 256 bits from the system's secure generator |
| 7.2.4 | New token on signing in | Met | Every sign-in makes one; a password change also ends all earlier ones. The browser drops its old token before it can sign in again |
| 7.4.1 | Ended sessions stay ended | Met | Sign-out, expiry, password change and restart: `test_keys_svc.py`; an open live stream: `test_request_guard.py` |
| 7.4.2 | Sessions of a removed account | N/A | There is one account, and it cannot be removed |
| 8.1.1 | Who may do what, documented | Met | [SECURITY.md](../../SECURITY.md#who-may-do-what) |
| 8.2.1 | Functions restricted | Met | Every route with no, a wrong and each valid credential: `test_route_authentication.py` |
| 8.2.2 | Objects restricted | Met | One account sees all songs. The credential for a single one, the play link: `interfaces/test_song_playback.py` |
| 8.3.1 | Enforced on the server | Met | As 8.2.1 |
| 9.1.1 | Signed tokens verified | Met | Play links, the only ones: `interfaces/test_song_playback.py` |
| 9.1.2 | Allowed algorithms | Met | One, HMAC-SHA-384, fixed in code; the link does not name it |
| 9.1.3 | Trusted keys | Met | The key is made by the running process; the link cannot name one |
| 9.2.1 | Validity in time | Met | `interfaces/test_song_playback.py` |
| 10.4.1 to 10.4.5 | OAuth server | N/A | Nomarr is not one |
| 11.3.1 | No weak cipher modes | Met | AES-256-GCM only (`secret_box.py`) |
| 11.3.2 | Approved ciphers | Met | As 11.3.1 |
| 11.4.1 | Approved hashes | Met | What protects a secret is SHA-384, HMAC-SHA-384 or bcrypt. Navidrome is signed in to with an API key, not with the older MD5 token: `test_subsonic_client_comp.py`. MD5, SHA-1 and SHA-256 elsewhere only name files and rows |
| 12.1.1 | TLS versions | Proxy | |
| 12.2.1 | TLS for outside clients | Proxy | |
| 12.2.2 | Trusted certificates | Proxy | |
| 13.4.1 | No source control data | Met | Checked on the running image: no `.git` folder |
| 14.2.1 | No secrets in addresses | Exception | See above |
| 14.3.1 | Client data cleared at the end | Met | Signing out loads the sign-in page afresh and drops the token, also without the server: `ui/src/app/Login.test.tsx` |
| 15.1.1 | Time to fix dependencies | Met | [SECURITY.md](../../SECURITY.md#dependencies) |
| 15.2.1 | Dependencies within that time | Met | Trivy on rc.3: none critical or high. One medium with a fix, `rsa` 0.9.10 (CVE-2023-49092), is compiled into the `uv` tool and waits for its maker; the other medium ones have no fix yet |
| 15.3.1 | Only the fields needed | Met | Response models per route; stored secrets are shown as set or not set: `test_config_svc.py` |

## Level 2, selected

| ASVS | Topic | Verdict | Evidence |
| ---- | ----- | ------- | -------- |
| 5.1.1 | File types and sizes documented | N/A | No upload feature |
| 13.3.2 | Least access to secrets | Met | Settings secrets are encrypted, with the key in a file only the application's user reads; the API never returns them |
| 15.1.2 | List of components | Met | An SBOM in every published image (`docker-publish.yml`) |
| 15.1.3 | Heavy work documented | Met | [SECURITY.md](../../SECURITY.md#work-that-takes-long) |
| 15.2.2 | Heavy work contained | Met | Background jobs, workers admitted by free memory |
| 15.3.4 | Client address through proxies | Met | `test_request_throttle.py`; the admin names the proxies in `NOMARR_TRUSTED_PROXIES` |
| 16.2.5 | Secrets kept out of logs | Met | `test_telemetry.py`, `test_subsonic_client_comp.py`. The generated first password is logged once, by design: see 6.4.1 |
| 16.5.1 | Generic error messages | Met | An unforeseen error is logged and answered with a fixed sentence, whatever its type: `test_request_guard.py`. Jobs do the same: `test_background_task_svc.py` |

ASVS is by the OWASP Foundation, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
