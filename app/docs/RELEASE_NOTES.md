# Release Notes

## v1.1.5 (2026-12-28)

### Container security maintenance

- Updated the OpenSSH client and matching common files to the signed Debian Trixie backports package version 1:10.6p2-1~bpo13+1 for CVE-2026-60002. Other dependencies remain on the supported Trixie suite.
- Retained AMD64, ARM64 and ARMv7, and paired the optional mirror HTTP image with nginx-v1.1.5.
- No application behavior or schema changes.

## v1.1.4 (2026-12-21)

### Container security maintenance

- Updated Debian shadow packages in the application image for CVE-2026-150246.
- Updated BusyBox in the optional Nginx image for CVE-2026-124747 and other Alpine security fixes.
- Both images still support AMD64, ARM64 and ARMv7. For the optional mirror HTTP service, use the refreshed Nginx pin from this release. Updating the app tag alone does not update a pinned Nginx image.
- No application behavior or schema changes.

## v1.1.3 (2026-12-19)

- The job list and dashboard show the actual start of scheduled and manual jobs. Runtime starts with the first execution.
- Job details show queue time and wait duration separately. Start and runtime update while the job runs.
- Jobs cancelled before starting have no runtime. Retries preserve the first start time.

A schedule can queue several jobs at once. With a concurrency limit of one, each subsequent job starts when the previous one finishes. For example, a job queued at 02:00 and running from 02:10 to 02:13 shows ten minutes of waiting and three minutes of runtime.

The API reports the enqueue time in `queued_at`. The `started_at` field stays empty until execution begins. The upgrade migrates pending jobs. Completed jobs keep their previous timestamps because older databases did not store their actual start separately.

## v1.1.2 (2026-12-19)

- The final check accepts OpenPGP cleartext formatting differences in line endings, trailing spaces and tabs. This fixes false alarms on Docker and SCPCom mirrors.
- A checksum entry for the top-level `Release` file in its own manifest no longer fails Webmin jobs. Nested `Release` files still undergo index verification.
- Profiles with GPG verification still check signatures against the original files. Different content and unrepaired checksum mismatches still fail the job.
- A successful manual size refresh immediately clears the completed pending entry and updates the queue count. Newer requests remain pending.
- Refreshing a script target's size keeps you on the dashboard or the scripts page and shows the result there.

## v1.1.1 (2026-12-18)

- The final check honors each profile's GPG settings. With `--no-check-gpg`, the manager checks sizes and hashes from `Release` without verifying signatures.
- `--ignore-release-gpg` permits missing signatures. Any signatures present must still be valid.
- If the release file is unavailable during the download, `--ignore-missing-release` logs a warning and skips index checks only for the affected distribution.
- Repairs via `by-hash` remain active when hashes are available. Unresolved inconsistencies and failed package rechecks still fail the job.

## v1.1.0 (2026-12-18)

- The manager verifies the size and all available SHA256 and SHA512 hashes of mirrored indexes, including files reused from earlier runs.
- Missing or inconsistent downloads are fetched through `by-hash`. Replacement files must pass verification before installation.
- Invalid signatures, unresolved inconsistencies and failed package rechecks mark the job as `error`, even when `debmirror` exits with code 0.

## v1.0.10 (2026-12-18)

- Timestamp sync uses the same HTTP and HTTPS URLs for `:deb/` and `deb`. Existing profiles need no changes.
- Both automatic and manual timestamp sync skip `project/trace/`. Local trace files stay in place.
- With `--checksums` enabled, logs distinguish local checksum mismatches from size mismatches for existing package files. They show planned downloads, reported transfers and retries separately. A separate check reports whether the replacement downloaded over HTTP or HTTPS matches the package index. Failed jobs with checksum errors get a dedicated diagnosis.

## v1.0.9 (2026-12-12)

- Schedules remember targets already queued for a slot. Stopping a queued job prevents a late start. The storage guard allows eligible jobs through.
- The dashboard loads job data, schedules and sizes in batches. English pages reuse repeated translations within each response.
- Health checks run independently of the scheduler. Configure consecutive results for alerts and recovery and review the last 20 results for each target.
- Live logs stay connected during startup and resume from the last event after a disconnect. The browser keeps up to 200,000 characters while the log file stays intact.
- Job diagnostics identify explicit rsync dry-run refusals. A regular sync never starts automatically in response.
- Concurrent settings changes are protected. A failed restore rolls back the database and changed files.

## v1.0.8 (2026-12-10)

- Rebuild the app for AMD64, ARM64 and ARMv7 with Debian's glibc fix for CVE-2026-136270.
- Update the optional mirror web server to nginx 1.30.9 Alpine Slim with the December security fixes.

## v1.0.7 (2026-12-06)

- Published the application and optional mirror web server for Linux AMD64, ARM64 and ARMv7 (armhf). Compose selects the matching image from the same tag.
- Rebuilt all platforms from a refreshed Python 3.13.18 base with current Debian 13 packages. Updated cryptography to 51.0.1, CFFI to 2.1.1 and MarkupSafe to 3.0.4.
- The ARMv7 CFFI build uses a verified source archive in a separate build stage. The optional nginx 1.30.8 image now includes current Alpine packages.

## v1.0.6 (2026-11-27)

- Updated the pinned Debian 13 container base to Python 3.13.18 and rebuilt with current Trixie packages. The optional mirror server uses nginx 1.30.8 Alpine Slim.
- Use pip to install locked dependencies at build time and remove it from the runtime filesystem.
- Updated Gunicorn to 27.0.1 for upstream HTTP parsing and connection handling improvements.
- Outbound HTTP(S) requests and FTP file lookups connect to a validated address. HTTP host headers and HTTPS certificate checks still use the original host. These requests connect directly and do not read proxy environment variables.
- Redirects keep authorization and cookies within the original origin, including its port. Browser return paths and invalid CSRF tokens now receive stricter validation.

## v1.0.5 (2026-10-10)

- Updated Werkzeug to 3.1.9 with verified PyPI hashes, resolving the dependency audit finding CVE-2026-102598 (Windows/NTFS `safe_join`; the Linux deployment is not affected by that specific path).
- The login page now uses the existing SVG favicon, including before authentication.
- Health checks confirm temporary network errors, timeouts, lost ping packets and HTTP 502/503/504 responses with up to three attempts and short pauses. Intermediate failures no longer trigger failure/recovery alerts; persistent failures remain visible. TLS and target validation remain active, and the per-attempt timeout and API attempt count are documented.

## v1.0.4

- SQLite connections are reliably closed after commit or rollback; WebUI, scheduler and job access retain their existing transaction behavior.
- Concurrent settings writes use independent temporary files and replace `settings.json` atomically, preventing collisions on a shared staging filename.
- Full backup filenames include a random suffix so backups with the same label created within one second do not overwrite each other.
- Failed backup/restore operations remove temporary database snapshots, decrypted ZIP files and extraction directories.
- Full restore database tables are imported in one transaction. Invalid tables, missing required columns, or invalid rows leave the existing data and encryption key unchanged. Backups without a database or configuration are rejected.
- Merging a backup with a different encryption key is rejected when existing encrypted credentials would become unreadable.
- The one-time ZIP upgrade from v1.0.3 documents checksum validation and extraction of the new updater first, so new documentation paths are included.
- The ZIP updater and update backups include German policy files and `docs/`. Embedded documentation copies are synchronized, and the log cleanup UI test now includes a completed job.
- Updated `cryptography` to `50.0.2` with official package hashes. Regression tests cover the Fernet/AES-GCM backup paths used by the application.
- English/German documentation, version display and built-in help are aligned with release 1.0.4. No database schema change or automated GitHub pipeline.

## v1.0.3

- Added a standalone no-nginx image installation: `docker-compose/compose.no-nginx.yaml` uses only the published GHCR image and contains neither an nginx service nor a local build context.
- Added `docker-compose/.env.no-nginx.example` and aligned its pinned-tag example with the current `v1.0.3` release.
- Added local `docker-compose/README.md` and `docker-compose/README.de.md` documentation. Both files explain variant selection, initial setup, migration, permissions, start/stop/update/log commands, and all 54/51 ENV variables with defaults and purposes.
- `.gitignore` and `.dockerignore`, including their internal repository copies, now explicitly allow `.env.no-nginx.example` while continuing to exclude real `.env` and `.env.no-nginx` files.
- Starting with v1.0.3, `update.sh` backs up and preserves both `docker-compose/.env` and `docker-compose/.env.no-nginx`; Compose files, templates, and local README files are updated.
- German and English main READMEs now separate the optional-nginx installation from the dedicated no-nginx variant and use unambiguous `--env-file` and `-f` commands.
- Repository audit and regression tests validate both Compose files, both ENV templates, both local README files, documented variables, ignore exceptions, and updater protection for both real ENV files.
- Rechecked and refined the mobile layout so topbar actions, definition lists, documentation code blocks, cards, and horizontally scrollable tables remain usable within narrow viewports.
- Synchronized German/English main documentation, internal WebUI copies, built-in release-notes fallback, release date, and all active version references with v1.0.3.
- VERSION set to 1.0.3.

## v1.0.2

- Added the standalone `docker-compose/` directory for installations using the published GHCR image.
- `docker-compose/compose.yaml` uses `ghcr.io/the-ab/debmirror-manager:${DMM_IMAGE_TAG:-latest}` and requires no local build context, Dockerfile, or project source files.
- `docker-compose/.env.example` provides separate settings for image tag, WebUI, optional nginx mirror serving, persistent host paths, security controls, scheduler, retention, size calculation, and storage guard.
- The image installation supports both `ghcr.io/the-ab/debmirror-manager:latest` and the pinned release tag `ghcr.io/the-ab/debmirror-manager:v1.0.2`.
- Fresh installations generate a secure persistent `APP_SECRET_KEY` under `data/app-secret.key`; the first administrator is still created through `/setup`.
- Added migration guidance for existing `DATA_PATH`, `MIRROR_PATH`, the previous `APP_SECRET_KEY`, and stopping the previous stack before switching installation modes.
- German and English READMEs now clearly separate the local release-ZIP build from the image installation and document their different update procedures.
- The project updater carries the new directory into future releases and preserves an existing `docker-compose/.env` while replacing the templates.
- Documented the one-time pre-extraction needed for a direct v1.0.1 upgrade because the older v1.0.1 updater could not copy newly introduced top-level directories.
- Repository audit and regression tests validate the standalone Compose bundle, GHCR references, and absence of a local `build:` section.
- VERSION set to 1.0.2.

## v1.0.1

- Corrected protocol deletion: deleting a completed protocol now removes both its physical log file and the corresponding row in `jobs`.
- Deleted protocols therefore no longer remain as placeholder rows marked “deleted” under **Jobs / Logs**.
- Automatic log retention uses the same complete-removal semantics.
- On first startup after upgrading, legacy v1.0.0 rows marked through `log_deleted_at` are removed automatically.
- Queued, starting, running, and stopping jobs remain protected from deletion.
- The **Failed runs** counter is calculated from the remaining `jobs` rows and therefore decreases correctly when a failed protocol is deleted.
- Sequential job IDs remain monotonic through SQLite `AUTOINCREMENT`; deleted rows do not need to be retained for numbering.
- Settings now expose one unambiguous protocol-retention period. The previous job-retention value is synchronized internally for compatibility only.
- Updated German/English documentation and regression tests.
- VERSION set to 1.0.1.

## v1.0.0

- Added targeted log cleanup under **Jobs / Logs**: administrators can select and delete one or multiple existing log files without removing the associated job record from run history.
- Queued, starting, running, or stopping jobs cannot have their logs deleted manually.
- Job history and log files now use separate retention periods, each configurable from 1 to 3660 days.
- Automatic cleanup removes log files after log retention expires while keeping job records visible until the independent job-history retention expires.
- When a job record is finally removed, any remaining associated log file is deleted as well to avoid orphaned job logs.
- Job list and detail view clearly mark deleted or missing logs. Direct log access returns an explicit status instead of an empty response.
- The **Apply retention now** action is now available directly under **Jobs / Logs**; the schedules page links to this central cleanup location.
- New installations receive separate `JOB_RETENTION_DAYS` and `LOG_RETENTION_DAYS` defaults; existing installations initially inherit the previous job-retention value for the new log-retention setting.
- Added log retention to configuration export and import.
- Updated German/English documentation and regression tests.
- VERSION set to 1.0.0.

## v0.1.93

- Adjusted the **Profiles / user scripts** dashboard tile: mirror profiles and user scripts are now shown vertically instead of side by side inside the compact tile.
- The half-width tile layout introduced in v0.1.92 remains unchanged; both entries and their links are preserved.
- Updated German/English documentation.
- VERSION set to 0.1.93.

## v0.1.92

- Dry-run jobs no longer trigger job notifications regardless of their result. Failed dry-runs remain fully visible in **Jobs / Logs** and the failed-run view, but send no email, Telegram, or Discord notification.
- Added a **Failed runs** dashboard tile. It counts jobs with status `error` and opens **Jobs / Logs** with the **Failed** filter already active. Stopped jobs are deliberately not counted as failures.
- The dashboard summary now uses the exact default split **25% storage / 25% queue / 12.5% profiles & user scripts / 12.5% health checks / 25% failed runs**, with the new failed-run tile directly after health checks. Older saved default widths are migrated automatically, while deliberate custom widths are proportionally carried into the finer grid.
- Separated `BADSIG` from missing/invalid GPG-key diagnosis. A bad signature now indicates that the key exists but the downloaded repository metadata does not match its signature.
- Added automatic, security-preserving retries for mirror jobs that fail only with `BADSIG`: first after 60 seconds, then once more after 180 seconds. Signature verification stays fully enabled.
- `NO_PUBKEY`, `ERRSIG`, `EXPKEYSIG`, and `REVKEYSIG` continue to block the BADSIG retry path and are handled as genuine key-related errors.
- Manual job stop is honored during a BADSIG retry delay; no additional attempt is started after a stop request.
- Successful retries no longer leave a stale BADSIG diagnosis. If a later retry fails for a different reason, diagnosis uses the latest attempt instead of an earlier BADSIG.
- Updated German/English documentation and regression tests for the new GPG behavior.
- VERSION set to 0.1.92.

## v0.1.91

- Changed the FTP health check to service reachability only: it no longer performs anonymous login or directory access checks.
- Any syntactically valid FTP server reply confirms that the FTP service is reachable; the FTP reply code and latency are still stored.
- FTP health-check inputs without a scheme, such as `192.168.178.20` or `ftp.example.org:21`, are normalized by automatically adding `ftp://`. Normalization is applied both in the WebUI and server-side during save and configuration import.
- Corrected stale current-version references to `0.1.87` in the German/English READMEs, their internal WebUI documentation copies, and repository tests, plus the stale built-in release-notes fallback `v0.1.79`.
- Extended the repository audit with consistency checks for `VERSION`, current README versions, installation examples, internal documentation copies, and the top release-notes entry so mismatched release versions are caught automatically.
- Replaced the stale `v0.1.79` package example in `update.sh --help` with the version-neutral `vX.Y.Z` scheme.
- Changed footer/version tests to use the actual value from `VERSION` instead of a hard-coded release number.
- VERSION set to 0.1.91.

## v0.1.90

- Added **FTP** as a health-check method.
- FTP targets use `ftp://HOST[:PORT]/PATH` and are checked with anonymous login; when a path is supplied the check also verifies that the directory can be opened.
- FTP reply code, latency, and concrete errors are stored like the existing check types and included in failure and recovery notifications.
- Private and local FTP targets use the same explicit opt-in protection as HTTP/HTTPS health checks.
- Credentials embedded in an FTP health-check URL are rejected so passwords are not stored unencrypted in health-check configuration or normal configuration exports.
- Updated the health-check form, dashboard, German/English text, and documentation for FTP.
- VERSION set to 0.1.90.

## v0.1.89

- Added a manual **“Check now”** button under **System → Settings → Update check**.
- The manual action immediately checks the fixed GitHub repository `the-ab/DebMirror-Manager` and refreshes the stored release status.
- Manual checks also work while automatic update checks are disabled.
- Clicking **“Check now”** does not save or modify other unsaved system settings.
- The result is reported as **“Update available”**, **“Version Current”**, or a concrete check error.
- VERSION set to 0.1.89.

## v0.1.88

- Added an automatic GitHub release check for `the-ab/DebMirror-Manager`. It is enabled by default and runs at most once within the configured interval.
- The default interval is 24 hours; under **System → Settings** the check can be disabled or changed between 1 and 720 hours.
- A newer release is shown beside the installed version as **“Update available”**. Clicking it opens the exact matching GitHub release in a new tab.
- When no newer release exists, the header shows **“Version Current”**. Disabled, pending and failed checks use separate neutral states.
- GitHub outages never block the WebUI; the last known release information is retained while the check error is recorded separately.
- Release links are built only from the fixed repository and a validated version tag. No update is downloaded or installed automatically.
- VERSION set to 0.1.88.

## v0.1.87

- Added health-check recovery notifications: a previously failing target now sends one notification when it becomes reachable again.
- Recovery messages are sent only on the `error -> OK` state transition; continuously healthy checks remain silent and continuously failing checks still emit only the initial failure notification.
- Added the separate **“Send when a failed health check is reachable again”** notification option. It defaults to enabled for existing installations and can be disabled independently of failure notifications.
- Recovery messages include the target, timestamp and latency and, for HTTP/HTTPS checks, the returned HTTP status. Ping and HTTP/HTTPS health checks use the same transition logic.
- Added regression tests for one-time recovery notifications and for disabling recovery messages.
- Set VERSION to 0.1.87.

## v0.1.86

- Fixed the dashboard health-check list so every configured health check is rendered inside the existing scroll area.
- Removed the fixed display limit of eight health checks.
- The dashboard summary count and detail table now use the same complete data set.
- Added a regression test with more than eight health checks.
- Set VERSION to 0.1.86.

## v0.1.85

- Changed the application container base from Debian Bookworm to Debian 13 (Trixie).
- Pinned the Docker Official Image `python:3.13.14-slim-trixie` to its current multi-platform index digest.
- Updated the runtime from Python 3.12 to Python 3.13 and marked the hash-locked dependency set for Python 3.13.
- Added an `apt-get upgrade` step so current Trixie package and security updates are applied during image builds before the required runtime packages are installed.
- Kept the optional nginx mirror container on its separate Alpine image; only the DebMirror Manager application container uses Trixie.
- Updated English and German documentation, third-party notices and regression checks.
- Set VERSION to 0.1.85.

## v0.1.84

- Added **Ping (ICMP)** health checks for host names and IP addresses.
- Ping checks use the same intervals, manual execution, notifications, and API permissions as HTTP/HTTPS checks.
- Ping targets are validated without invoking a shell; private or local addresses still require explicit permission.
- Added `iputils-ping` and the narrowly scoped `NET_RAW` container capability required for ICMP.
- Updated health-check forms and summaries to distinguish URL and ping targets and hide irrelevant HTTP fields for ping checks.
- Added the installed version and release date to the footer on every Web UI, login, and setup page.
- Set VERSION to 0.1.84.

## v0.1.83

- Added automatic preservation of HTTP/HTTPS `Last-Modified` timestamps for files created or changed during a successful non-dry-run mirror job.
- Added `HEAD` checks with a safe fallback to a minimal `GET` request using `Range: bytes=0-0`. Missing or invalid headers, HTTP errors, and individual network failures are logged and skipped and do not fail the timestamp pass or the original mirror job.
- Directory timestamps are taken from the directory URL when available. Otherwise a directory may inherit the newest timestamp of a successfully synchronized direct child; with no usable value its existing timestamp is retained.
- Added the **Mirror timestamp sync** profile action for a complete one-time pass over existing HTTP/HTTPS mirrors. It runs as a separate global-queue job with live log and stop support.
- Timestamp synchronization changes only local modification times and leaves content, signatures, ownership, and permissions unchanged.
- Concurrency and request timeout can be configured through `MIRROR_TIME_SYNC_WORKERS` and `MIRROR_TIME_SYNC_TIMEOUT_SECONDS`.
- Updated English and German documentation and added regression tests.
- Set VERSION to 0.1.83.

## v0.1.82

- Fixed repository files being created with permissions such as `0600` and directories with `0700` after the security hardening introduced a global `umask 077`.
- Kept the restrictive `umask 077` for application data, SQLite, logs, credentials, SSH keys and backups.
- Run debmirror and user scripts with a configured target below `MIRROR_BASE` using a dedicated `umask 022`; new repository files are normally `0644` and directories `0755`. Other user scripts retain `umask 077`.
- Explicitly make the mirror base and each debmirror target directory traversable/readable for the optional nginx container.
- Added a one-time background migration for the complete existing `MIRROR_BASE` tree; it adds only the required read/traverse bits, preserves ownership and existing executable/special bits, does not follow symbolic links, and leaves paths outside the mirror root untouched.
- Targets of user scripts outside `MIRROR_BASE` are deliberately excluded from automatic permission changes.
- Added regression tests for job-process umask, mirror directory creation, permission migration and continued restrictive management-file creation.
- Set VERSION to 0.1.82.

## v0.1.81

- Changed the project license to the Apache License 2.0 (`Apache-2.0`) and updated project-owned SPDX identifiers.
- Removed the public `/source` route, the source-download links, and all local source-archive generation from the Docker image.
- Removed the obsolete source-download configuration from the default environment file.
- Removed repository-host automation files; maintenance and validation remain manual local tasks.
- Retained the local pytest suite, repository audit, Bandit, `pip-audit`, shell, Compose, and Docker checks for manual execution.
- Updated English and German documentation, contribution guidance, third-party notices, tests, and update compatibility files.
- Set VERSION to 0.1.81.

## v0.1.80

- Added the initial project license, policy files, and SPDX identifiers for project-owned source files.
- Added `.gitignore` and `.dockerignore` rules covering secrets, local configuration, databases, logs, backups, update packages, virtual environments, caches, and generated data.
- Added `SECURITY.md`, `CONTRIBUTING.md`, and `THIRD-PARTY-NOTICES.md`.
- Added a clear independent-project notice and an AI-assistance disclosure to the English and German documentation.
- Added an automated pytest suite for templates, critical authentication/session behavior, CSRF, user preferences, redirect protection, SSRF protection, API scopes, and security headers.
- Added a local repository audit for private keys, common token formats, and forbidden runtime artifacts.
- Added `requirements.lock` with exact transitive versions and package hashes; Docker now installs with `--require-hashes`.
- Pinned the Python and nginx base images to explicit versions and multi-platform digests.
- Extended the update process to preserve and deploy repository, test, license, and policy files.
- Set VERSION to 0.1.80.
## v0.1.79

- Added per-user language selection for German and English.
- Language is stored on each SQLite user record; existing users are migrated safely with German as their default language.
- Added per-user appearance settings for light, dark, and automatic browser/system mode.
- Removed the global appearance preference from system settings. Existing users inherit the previously configured appearance during migration.
- Added a **Personal settings** page available to every authenticated user.
- Enabled the top-bar theme toggle for administrators and read-only users; it changes only the current account.
- Extended user management with individual language and appearance fields when creating or editing users.
- Added language selection to the login page and initial setup. Initial setup stores language and appearance on the first administrator account.
- Localized WebUI navigation, forms, status labels, and flash messages for English. Technical API values, paths, commands, and job logs remain unchanged.
- Documentation pages automatically select the file matching the user's language.
- `README.md` and `RELEASE_NOTES.md` are now the default English files.
- Added `README.de.md` and `RELEASE_NOTES.de.md` for the German versions.
- Extended Docker builds, update validation, and update backups to include both German documentation files.
- Set VERSION to 0.1.79.

## v0.1.78

- Closed the critical initial-setup issue: `/setup` cannot be reopened after the first account is created, regardless of URL parameters.
- Closed the critical session fallback issue. Sessions are bound to the exact user ID, enabled state, user name, and server-side session version; deleted or disabled users never fall back to an administrator.
- Account, role, password, and enabled-state changes revoke existing sessions immediately. The final active administrator is protected against deletion, disabling, and demotion.
- Added CSRF protection to all state-changing WebUI forms and internal JavaScript POST requests.
- Added login rate limiting by account and source IP, temporary lockouts, security events, and a twelve-character minimum password length.
- Blocked open redirects after login and setup.
- Added API token scopes, expiration, last-use time, and source IP. New tokens start with minimum permissions; older tokens remain as clearly marked legacy tokens.
- Added encrypted `.dmmbackup` full backups using AES-256-GCM and Scrypt-derived keys. Backup passwords are never stored.
- Hardened restore against path traversal, ZIP bombs, symbolic links, special files, and excessive entry or extracted sizes. API-token restore is opt-in.
- Added SSRF protection to profile scans, key URL imports, Discord webhooks, and health checks. Private targets require explicit permission where supported.
- Added secure cookies, session expiry, HTTP security headers, optional trusted proxy/host configuration, and HTTPS-only operation.
- Hardened permissions for `.env`, SQLite, settings, keys, logs, backups, and script directories.
- Added mandatory SHA-256 verification and safe extraction limits to the update process.
- Required full 40-character OpenPGP fingerprints for trust assignments and added safe migration of older short IDs.
- Disabled automatic acceptance of new SSH host keys for new profiles by default.
- Hardened the container with `no-new-privileges`, reduced capabilities, an init process, a PID limit, and Gunicorn request-header limits.
- Updated Flask, Werkzeug, and cryptography dependencies.
- Set VERSION to 0.1.78.

## v0.1.77

- Fixed the v0.1.76 update compatibility issue by moving `gunicorn.conf.py` into `app/`, which older update scripts already copy.
- Updated the Dockerfile to load `/app/app/gunicorn.conf.py`.
- Supported updates directly from v0.1.75 and recovery from the partially updated v0.1.76 state.
- Set the explicit image name `debmirror-manager:latest`, preventing the duplicated Compose image name.
- Added cleanup guidance and maintenance handling for the former duplicate image.
- Set VERSION to 0.1.77.

## v0.1.76

- Replaced the Flask/Werkzeug development server with the production Gunicorn WSGI server.
- Configured one worker with multiple threads so the scheduler, queue, and process registry are not duplicated.
- Added SSE heartbeats and long-running live-log support without worker timeouts.
- Disabled HTTP access logging by default; it can be enabled with `WSGI_ACCESS_LOG=1`.
- Fixed the live-log `NameError` at job completion by using the central duration calculation.
- Suppressed normal client disconnect tracebacks and disabled proxy buffering for SSE.
- Set VERSION to 0.1.76.

## v0.1.75

- Fixed the refresh-button hover effect that could create a temporary horizontal scrollbar.
- Added consistent size refresh buttons to the dashboard, profile list, and mirror details.
- Added **Refresh all sizes** to the dashboard, with duplicate-path removal and missing-directory handling.
- Added ascending and descending sorting for dashboard columns Name, Status, Type, and Size.
- Added sorting for mirror profile columns Name, Status, Mirror size, and Repository.
- Size sorting uses raw byte values rather than formatted text.
- Set VERSION to 0.1.75.

## v0.1.74

- Corrected size freshness logic: `stale` is shown only when a real non-dry-run job finishes after the last size check.
- Cache age alone no longer marks a size stale.
- Renamed “last known value” to “last check”.
- Standardized green `current` and yellow `stale` badges across all size displays.
- Added dashboard refresh actions for user-script target sizes.
- Made generator default search paths permanently visible as text.
- Set VERSION to 0.1.74.

## v0.1.73

- Added a refresh button next to every dashboard mirror size.
- Standardized human-readable size states and separated the state from the check timestamp.
- Made the complete last-job entry clickable for profiles and user scripts.
- Compacted the master-keyring summary and moved detailed paths and fingerprints into expandable areas.
- Split generator settings into responsive Search path variables and Generator configuration cards.
- Reviewed routes, templates, role views, documentation, and release-note formatting.
- Set VERSION to 0.1.73.

## v0.1.72

- Removed misleading rsync username/password authentication from profiles and the profile generator.
- Added SSH-key authentication for appropriately configured rsync modules, including user, private key, port, and host-key verification.
- Validated uploaded private keys and rejected passphrase-protected keys for unattended jobs.
- Added persistent `known_hosts` handling and safe file permissions.
- Extended `rsync://` scans to inspect `dists/`, `InRelease`, and `Release` metadata and prepare profiles automatically.
- Added central conflict validation for transfer methods, credentials, GPG, diff, cleanup, paths, ports, and schedules.
- Included managed SSH files in full backups and restores without exposing private-key contents through APIs or normal exports.
- Set VERSION to 0.1.72.

## v0.1.71

- Initially added rsync daemon username/password support using temporary password files.
- Made generator credentials visible by default and documented HTTP, FTP, and rsync cases.
- Added password-safe job execution, temporary file cleanup, and clear process/log redaction.
- This approach was superseded by the SSH-key design in v0.1.72.
- Set VERSION to 0.1.71.

## v0.1.70

- Added optional remote user and password fields to mirror profiles.
- Stored remote passwords encrypted in SQLite and never returned them to edit forms.
- Passed credentials through temporary protected debmirror configuration files rather than process arguments or logs.
- Added HTTP Basic Auth and FTP credentials to the profile generator.
- Added a validated expert field for additional debmirror options.
- Excluded remote passwords from normal configuration exports and API output.
- Included encrypted profile credentials and their persistent encryption key in full-backup validation and restore order.
- Set VERSION to 0.1.70.

## v0.1.69

- Replaced free-form Rsync Extra values with the valid selections `doc`, `indices`, `tools`, `trace`, and `none`; expanded validated debmirror option selection and mobile layouts.

## v0.1.68

- Packaged releases with a top-level `debmirror-manager/` directory and preserved executable permissions in full backups and restores.

## v0.1.67

- Moved notification secrets to a dedicated persistent encryption key and included that key in full backups; added dashboard health-check latency and a more compact master-key list.

## v0.1.66

- Added suite and architecture selection to client export and generated matching Deb822 and classic source files.

## v0.1.65

- Made detected repository bases selectable in the profile generator and persisted key-server imports as rebuildable source files.

## v0.1.64

- Fixed saving prepared generator profiles through the normal `/mirrors/new` workflow.

## v0.1.63

- Reviewed documentation and release-note structure, removed duplicate headings, and normalized version formatting.

## v0.1.62

- Improved missing-key diagnosis and fingerprint/subkey matching across master and archive keyrings.

## v0.1.61

- Added archive-keyring matching through the corresponding master primary key when a subkey is detected.

## v0.1.60

- Made archive-keyring detection more robust by using multiple GPG reading paths.

## v0.1.59

- Added direct GnuPG checks against the master keyring when resolving missing key IDs.

## v0.1.58

- Separated missing-GPG-key diagnosis into clearer master, archive, and import actions.

## v0.1.57

- Extended missing-key analysis and guided key import and profile assignment.

## v0.1.56

- Expanded master-keyring status and source-file information.

## v0.1.55

- Simplified the profile-keyring generation action and related wording.

## v0.1.54

- Fixed removal of master-fingerprint assignments from profile keyrings.

## v0.1.53

- Corrected missing-key diagnosis and matching behavior.

## v0.1.52

- Expanded master-keyring management and key-source controls.

## v0.1.51

- Corrected master-keyring status reporting.

## v0.1.50

- Introduced the central master-keyring workflow.

## v0.1.49

- Expanded assigning keyrings and fingerprints to mirror profiles.

## v0.1.48

- Extended keyring import capabilities.

## v0.1.47

- Corrected the keyrings page and its actions.

## v0.1.46

- Expanded keyring administration.

## v0.1.45

- Made dashboard job-state badges such as `active #ID` and `queue #ID` open the corresponding job.

## v0.1.44

- Standardized dashboard status display for mirror profiles and user scripts.

## v0.1.43

- Improved dashboard editing with a finer twelve-column width grid.

## v0.1.42

- Added mouse-based drag-and-drop dashboard block positioning.

## v0.1.41

- Moved User scripts into the Mirror navigation section.

## v0.1.40

- Added repository-scan validation for search-path variables ending directly in `dists/`.

## v0.1.39

- Corrected protocol fallback for profile-generator input without a URL scheme.

## v0.1.38

- Made search-path variables visible and editable directly in repository scans.

## v0.1.37

- Added configurable repository search-path variables and built-in defaults.

## v0.1.36

- Added continuously updating live status to background profile-generator scans.

## v0.1.35

- Added a visible detailed status window to profile-generator checks.

## v0.1.34

- Introduced the general repository scan in the profile generator.

## v0.1.33

- Reworked post-job size calculation so manually started jobs do not automatically trigger a scan.

## v0.1.32

- Moved the user-script size refresh action next to the last calculation state.

## v0.1.31

- Added enable/disable controls for individual saved schedule entries.

## v0.1.30

- Standardized dashboard column widths and row alignment for profiles and user scripts.

## v0.1.29

- Aligned the user-script dashboard block with the mirror-profile block.

## v0.1.28

- Fixed the “Unknown action” error when saving a user-script target directory.

## v0.1.27

- Cleaned up the login page.

## v0.1.26

- Added separate scheduler handling for mirror and user-script jobs.

## v0.1.25

- Added `lftp` to the application image.

## v0.1.24

- Made the left navigation collapsible.

## v0.1.23

- Fixed user-script upload and display failures caused by a missing size formatter.

## v0.1.22

- Introduced the left sidebar and a more compact dashboard.

## v0.1.21

- Reloaded job diagnosis after completion without requiring a full page refresh.

## v0.1.20

- Restored GPG key assistance above the log after job completion.

## v0.1.19

- Prevented live-log scrolling jumps when a job finishes.

## v0.1.18

- Prevented HTTP 500 errors on mirror details when keyring fingerprints do not match.

## v0.1.17

- Added job runtime to lists and detail views.

## v0.1.16

- Fixed the `size_calc_max_parallel` setting.

## v0.1.15

- Hardened the dashboard and size cache against WebUI errors.

## v0.1.14

- Added keyring selection to script import.

## v0.1.13

- Made `install.sh` reuse existing `.env` values as defaults.

## v0.1.12

- Added the optional nginx mirror HTTP container.

## v0.1.11

- Added configurable parallel job execution.

## v0.1.10

- Introduced the global job queue.

## v0.1.9

- Improved navigation and the profile overview.

## v0.1.8

- Improved SQLite locking behavior.

## v0.1.7

- Added required container dependencies including `gpgv`, `patch`, `ed`, and `dirmngr`.

## v0.1.6

- Added configuration export/import, notifications, user management, API access, and health checks.

## v0.1.5

- Improved importing existing `DEB_*` scripts.

## v0.1.4

- Added import of existing debmirror scripts.

## v0.1.3

- Introduced the `updates/` directory and automated update workflow.

## v0.1.2

- Made ZIP extraction consistently create the `debmirror-manager/` directory.

## v0.1.1

- Fixed login/setup behavior and standardized ports 8111 and 8110.

## v0.1.0

- First functional Docker WebUI with mirror profiles, jobs, logs, keyrings, documentation, and release notes.
