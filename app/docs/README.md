# DebMirror Manager

DebMirror Manager is a Docker-based web interface for managing local APT repository mirrors. It focuses on `debmirror`, while custom `lftp`, `rsync`, vendor synchronization, and maintenance scripts can also be uploaded, scheduled, executed, and monitored as controlled jobs.

Current version: **1.1.3**

- The job list and dashboard show the actual start of scheduled and manual jobs. Runtime starts with the first execution.
- Job details show queue time and wait duration separately. Start and runtime update while the job runs.
- Jobs cancelled before starting have no runtime. Retries preserve the first start time.

## Project status, affiliation, and licensing

DebMirror Manager is an **independent third-party community project**. It is not affiliated with, endorsed by, or maintained by the Debian Project or the maintainers of `debmirror`. Debian and other product names are trademarks of their respective owners.

The project source is licensed under the **Apache License 2.0** (`Apache-2.0`). See `LICENSE`. Third-party components retain their own licenses; see `THIRD-PARTY-NOTICES.md`.

Portions of this project were developed with assistance from OpenAI ChatGPT. All generated code was reviewed, adapted, and tested by the project maintainer, who assumes responsibility for the published software.

Repository policies and development information are available in `SECURITY.md` and `CONTRIBUTING.md`. The WebUI does not create or publish a local source archive and does not expose project or runtime files through a source-download route.

## Core concept

- Mirror profiles generate validated `debmirror` commands.
- User scripts can only be started from a dedicated managed directory.
- Mirror and script jobs share one queue, log system, live output, and history.
- Configuration is stored in SQLite and `settings.json`.
- Large directories are measured asynchronously and cached instead of being scanned during every page request.
- GPG keys are managed centrally in a master keyring; cleaned profile keyrings are generated for individual mirror profiles.
- Every user has independent language and appearance preferences.

## Default paths

```text
updates/                                      update ZIP files in the project directory
backup/                                       backups created by update.sh
docker-compose/                               standalone image installations with/without nginx plus ENV documentation
/docker_data/debmirror-manager/data           SQLite database, settings.json, encryption key, SSH data
/docker_data/debmirror-manager/logs           WebUI and job logs
/docker_data/debmirror-manager/keyrings       master, archive, key-server, and profile keyrings
/docker_data/debmirror-manager/import-scripts scripts available to the import assistant
/docker_data/debmirror-manager/user-scripts   managed custom scripts
/docker_data/debmirror-manager/backup         encrypted WebUI full backups
/srv/mirror or /mnt/linux-mirror              local repository and mirror data
```

The selected host mirror directory is mounted as `/mirror` inside the application container. Profile targets and script size targets must therefore be below `/mirror`, for example `/mirror/debian` or `/mirror/ubuntu`.

## Installation

DebMirror Manager can either be built locally from the release ZIP or started directly from the published container image.

### Option A: Local build from the release ZIP

```bash
unzip debmirror-manager-v1.1.3.zip
cd debmirror-manager
chmod +x install.sh update.sh set-admin-password.sh
./install.sh
```

`install.sh` asks for the persistent data directory, local mirror directory, WebUI port, optional nginx mirror HTTP service, update and backup directories, job queue settings, retention, dashboard limits, size calculation, storage guard, time zone, and initial administrator credentials. On later runs it reads the existing `.env` file and proposes the current values as defaults.

### Option B: Published GHCR image without project files

Docker selects the correct image for Linux AMD64, ARM64 or ARMv7 (armhf).

The published image is available as:

```text
ghcr.io/the-ab/debmirror-manager:latest
ghcr.io/the-ab/debmirror-manager:v1.1.3
```

`latest` follows the most recently published image. Use a concrete tag such as `v1.1.3` for controlled installations and reproducible updates.

The `docker-compose/` directory provides two standalone variants and full documentation for every ENV variable:

The exact template paths are `docker-compose/compose.yaml`, `docker-compose/.env.example`, `docker-compose/compose.no-nginx.yaml`, and `docker-compose/.env.no-nginx.example`; local documentation is available in `docker-compose/README.md` and `docker-compose/README.de.md`.

```text
docker-compose/
├── compose.yaml
├── .env.example
├── compose.no-nginx.yaml
├── .env.no-nginx.example
├── README.md
└── README.de.md
```

**With optional nginx mirror server:**

```bash
cd debmirror-manager/docker-compose
cp .env.example .env
chmod 600 .env
nano .env
docker compose --env-file .env -f compose.yaml pull
docker compose --env-file .env -f compose.yaml up -d
```

`COMPOSE_PROFILES=mirror-http` enables nginx. Set `COMPOSE_PROFILES=` to run only the WebUI with the same Compose file.

**Dedicated no-nginx variant:**

```bash
cd debmirror-manager/docker-compose
cp .env.no-nginx.example .env.no-nginx
chmod 600 .env.no-nginx
nano .env.no-nginx
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml pull
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml up -d
```

Before first start, review at least `DATA_PATH`, `MIRROR_PATH`, WebUI bind address/port, `DMM_IMAGE_TAG`, and `APP_TIMEZONE`. `docker-compose/README.md` explains every variable, default, security implication, and operational command. Real `.env` files must use mode `0600` and must never be added to Git.

For a fresh installation, leave `APP_SECRET_KEY` empty. The container creates a secure persistent key under `DATA_PATH/data/app-secret.key`; then create the first administrator at `http://SERVER-IP:8111/setup`. During migration, copy the previous `APP_SECRET_KEY` before the first image start.

Both Compose files use the same project and container names and must not run simultaneously. Switch variants after `docker compose ... down`; data remains available when both variants use the same `DATA_PATH` and `MIRROR_PATH`.

### Container operating system

The application image uses the Docker Official Image `python:3.13.18-slim-trixie` and therefore Debian 13 (Trixie) as its operating-system base. The image is pinned to a multi-platform digest. During each image build, available Trixie package updates are installed before `debmirror`, GnuPG, Rsync, OpenSSH, ping and the other runtime packages are added. The optional mirror web server remains a separate nginx Alpine container.

### Web server and container logs

The WebUI runs through **Gunicorn**, not the Flask/Werkzeug development server. DebMirror Manager deliberately uses exactly **one Gunicorn worker** with multiple threads because the scheduler, queue, and active process registry live inside the application process. Do not configure multiple workers.

Common WSGI settings:

```text
WSGI_THREADS=8
WSGI_ACCESS_LOG=0
WSGI_LOG_LEVEL=info
```

HTTP access lines are disabled by default so frequent live-log requests do not flood the container log. Set `WSGI_ACCESS_LOG=1` when access logging is needed.

Live logs use Server-Sent Events. Heartbeats keep quiet, long-running jobs connected. Leaving or reloading a job page is treated as a normal client disconnect and does not create a traceback.

The locally built image has the fixed name `debmirror-manager:latest`. The published image variant uses `ghcr.io/the-ab/debmirror-manager:latest` or a version tag such as `ghcr.io/the-ab/debmirror-manager:v1.1.3`. The former Compose-generated image name `debmirror-manager-debmirror-manager:latest` is no longer created and is removed by maintenance scripts when it is unused.

## Updating

### Locally built installation

Copy updates into `updates/`:

```bash
cd debmirror-manager
cp /path/to/debmirror-manager-vNEW.zip updates/
cp /path/to/debmirror-manager-vNEW.zip.sha256 updates/
./update.sh
```

`update.sh` validates the ZIP version and SHA-256 checksum, creates backups, replaces project files, and rebuilds/restarts the local containers. Starting with v1.0.3, both an existing `docker-compose/.env` and `.env.no-nginx` are backed up and restored unchanged. Templates, Compose files, and local README files are updated to the new release.

**ZIP update from v1.1.2 to v1.1.3:** Copy the ZIP and checksum into `updates/`, verify the checksum, and run the existing updater. Existing data and all three ENV files are preserved.

```sh
(cd updates && sha256sum -c debmirror-manager-v1.1.3.zip.sha256)
bash ./update.sh --file updates/debmirror-manager-v1.1.3.zip
```

**One-time ZIP upgrade from v1.0.3 to v1.0.4:** The old updater does not know the new German policy files or `docs/`. Copy the ZIP and checksum file into `updates/`, verify the checksum, and use the new updater from the verified package. All three existing ENV files are preserved.

```bash
cd /path/to/debmirror-manager
(cd updates && sha256sum -c debmirror-manager-v1.0.4.zip.sha256)
unzip -p updates/debmirror-manager-v1.0.4.zip debmirror-manager/update.sh > update-1.0.4.sh
chmod 700 update-1.0.4.sh
bash ./update-1.0.4.sh --file updates/debmirror-manager-v1.0.4.zip
rm update-1.0.4.sh
```

**One-time note for v1.0.2 → v1.0.3:** `.env.no-nginx` was not yet an officially managed filename and the old v1.0.2 updater does not preserve it. If it already exists manually, save and restore it around the update:

```bash
cd /path/to/debmirror-manager
[ ! -f docker-compose/.env.no-nginx ] || cp -a docker-compose/.env.no-nginx /tmp/debmirror-manager.env.no-nginx
./update.sh
[ ! -f /tmp/debmirror-manager.env.no-nginx ] || mv /tmp/debmirror-manager.env.no-nginx docker-compose/.env.no-nginx
[ ! -f docker-compose/.env.no-nginx ] || chmod 600 docker-compose/.env.no-nginx
```

With no new ZIP, `./update.sh --rebuild` only creates a backup and rebuilds the local installation.

### GHCR image installation

The image installation uses neither a release ZIP nor `update.sh`.

With optional nginx:

```bash
cd /path/to/docker-compose
docker compose --env-file .env -f compose.yaml pull
docker compose --env-file .env -f compose.yaml up -d
```

Without nginx:

```bash
cd /path/to/docker-compose
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml pull
docker compose --env-file .env.no-nginx -f compose.no-nginx.yaml up -d
```

For a pinned image, first set `DMM_IMAGE_TAG=v1.1.3` or the desired newer version in the selected ENV file. Persistent data under `DATA_PATH` and mirror content under `MIRROR_PATH` remain intact during container updates.

## Language and appearance

The WebUI supports **German** and **English**. Language and appearance are stored on the individual user account and do not change settings for other users.

Open the user name in the top bar to access **Personal settings**. Each user can select:

- German or English
- light mode
- dark mode
- automatic mode based on the browser or operating system

The theme toggle in the top bar updates only the current user's account. Administrators can also choose initial language and appearance when creating or editing another user.

The documentation follows the selected language:

```text
README.md              English documentation and default project file
README.de.md           German documentation
RELEASE_NOTES.md       English release notes and default project file
RELEASE_NOTES.de.md    German release notes
```

## Navigation

The main navigation is divided into these areas:

- **Overview**: dashboard, storage, queue, status, recent jobs, events, and health checks.
- **Mirror**: profiles, profile generator, user scripts, script import, and keyrings.
- **Operations**: jobs/logs, schedules, health checks, and notifications.
- **System**: system settings, generator settings, backup/restore, configuration export/import, user management, and API tokens.
- **Help**: documentation and release notes in the current user's language.

## Dashboard

The dashboard shows storage usage, queue state, failed runs, mirror profiles, user scripts, recent jobs, events, and health checks.
The default widths of the top summary tiles are **25% storage**, **25% queue**, **12.5% profiles / user scripts**, **12.5% health checks**, and **25% failed runs**.

Important behavior:

- The **Failed runs** tile counts retained jobs with status `error`. Clicking the tile opens **Jobs / Logs** with the **Failed** filter already active; stopped jobs are not counted as failures.
- The **Profiles / user scripts** tile keeps its compact width, but shows mirror profiles and user scripts vertically instead of side by side; both entries remain directly clickable.
- Profile and script rows show type, state, size, schedule, last job, and available actions.
- The complete last-job entry is clickable and opens the matching job and log page.
- Name, status, type, and size columns can be sorted in either direction.
- Size sorting uses raw byte values rather than formatted KiB/GiB/TiB text.
- Administrators see a refresh button next to every configured mirror or script target size.
- Refreshing a script target's size keeps you on the page where you requested it and leaves the script itself idle.
- A manual refresh clears the matching pending entry after the measured size is saved. Waiting or failed attempts and newer requests leave work pending.
- **Refresh all** processes every existing configured target directory, removes duplicate paths, skips missing paths, and uses the background size queue.
- Dashboard blocks can be repositioned and resized. The saved layout applies across browsers.

Size states are shown consistently:

```text
current                     no real job has finished for the target since the last check
stale                       a real job finished after the last completed size check
updating                    a new calculation is running; the previous value remains visible
queued / scheduled          waiting for calculation capacity or the configured idle window
not calculated              no completed size check exists
error / timeout             the latest calculation failed
last check                  timestamp of the last completed size calculation
```

A cache entry does not become stale merely because it is old. `stale` is set only when a non-dry-run mirror or user-script job actually started and finished after the last size check.

Common dashboard status values:

```text
idle       no active or queued job
active #ID a job is running; the ID opens its details
queue #ID  a job is waiting; the ID opens its details
no key     a mirror profile has no generated or assigned profile keyring
inactive   profile or script is disabled
error      start is blocked by invalid or missing requirements
```

## Mirror profiles

Mirror profiles contain the validated values required for a `debmirror` run:

- method: `rsync`, `http`, `https`, or `ftp`
- host and repository root path
- distributions/suites
- sections/components
- architectures
- target directory below `/mirror`
- optional source packages
- controlled additional debmirror options
- validated expert field for unsupported additional options
- optional HTTP/HTTPS Basic Auth or FTP credentials
- optional SSH-key transport for appropriately configured rsync modules
- rsync extras: `doc`, `indices`, `tools`, `trace`, or `none`
- include and exclude patterns
- GPG and keyring assignment
- optional profile schedule
- enabled state

Disabled profiles cannot be started normally through the WebUI, schedules, or API. Dry runs remain available for diagnostics.

### Option validation

The form prevents contradictory or unsafe combinations. Examples include:

- FTP passive mode only with FTP
- TLS verification exceptions only with HTTPS
- rsync package options only with rsync as the main method
- gzip options only with diff processing enabled
- `--slow-cpu` only with the compatible diff mode
- mutually exclusive cleanup and GPG modes
- duplicate options rejected
- shell metacharacters rejected from manual options
- credentials and SSH settings restricted to matching transfer methods
- host, port, module path, and schedule fields validated independently

Passwords are encrypted in SQLite, never returned to forms or APIs, and are not written to job command displays or logs.

### HTTP/HTTPS timestamps and mirror timestamp sync

Older profiles may have a root such as `:deb/`. Timestamp sync now handles the leading colon like `debmirror` and requests `/deb/`. Both automatic and full sync skip the entire `project/trace/` directory at the mirror root, including files left by previous containers. Trace creation and mirroring are unchanged.

After a successful non-dry-run HTTP or HTTPS mirror job, DebMirror Manager attempts to apply the upstream `Last-Modified` timestamp to files created or changed during that specific run. The automatic pass only scans files whose local modification time changed since the job started, so it does not perform a complete additional traversal of an existing mirror.

Each file is checked with HTTP `HEAD` first. If the upstream server does not support or blocks `HEAD`, or if the header is absent, one minimal `GET` request with `Range: bytes=0-0` is attempted. A valid `Last-Modified` value changes only the local modification time. File contents, signatures, ownership, and permissions are not changed. Missing or invalid headers, HTTP errors, and individual network failures are logged and skipped and never turn an otherwise successful mirror job into an error.

Directories are included as well. If the directory URL ending in `/` exposes a valid `Last-Modified` header, that timestamp is used directly. Otherwise the directory may inherit the newest timestamp of a directly contained file or directory that was successfully synchronized. If neither source is available, the existing directory timestamp remains unchanged.

A full one-time pass for existing content is available under **Profiles → Actions → Mirror timestamp sync** and on the profile detail page. It runs as a separate queued job with a live log and stop support and is available only for HTTP and HTTPS profiles. A full pass over a large mirror can generate many HTTP requests; concurrency and request timeout can be limited with `MIRROR_TIME_SYNC_WORKERS` and `MIRROR_TIME_SYNC_TIMEOUT_SECONDS`.

### Final metadata verification

By default, each distribution requires a valid `InRelease` or a signed `Release` with `Release.gpg`. The manager uses `gpgv` with the profile's keyring. If both signature forms are present, both must be valid and confirm the same content.

Signed content comparison allows LF or CRLF, an optional final line ending, and spaces or tabs at the end of a line. Blank lines and indentation still matter. If the manifest lists its own top-level `Release` file, the manager skips that entry alone and never replaces the manifest via `by-hash`.

- **Disable GPG verification** (`--no-check-gpg`) uses the hashes in `Release` without verifying signatures. The manager also tells `debmirror` to tolerate missing signature files for this run. The saved profile stays unchanged.
- **Allow a missing release signature** (`--ignore-release-gpg`) permits an unsigned `Release`. Any invalid signature still fails the check.
- **Allow a missing release file** (`--ignore-missing-release`) permits a release file to be unavailable during download. The manager logs a warning and skips index checks and repairs only for that distribution. This option alone does not permit an unsigned `Release`. Errors returned by `debmirror` still fail the job.

Without a verified signature, hashes can only confirm consistency with the supplied release file. The source remains unauthenticated. The manager logs a warning. Even unsigned release files must contain usable SHA256 or SHA512 hashes.

This check runs independently of the package option `--checksums`. It reads locally present indexes listed in the release file under `dists/` and tracks the actual metadata transfers of the current attempt. This includes package and source indexes, translations, Contents and DEP-11. For PDiff patches the manager checks the download hashes from the verified diff index. Unselected architectures and formats stay excluded. Large mirrors will see additional disk reads.

For a mismatch the manager tries `by-hash/SHA512/…` or `by-hash/SHA256/…` in the same directory unless the source explicitly disables this. It checks the length and all listed strong hashes before atomically replacing each file. If `debmirror` fails during transfer, the manager can repair affected staged indexes and repeat the job once. The existing `BADSIG` retry policy remains separate.

On failure the job log explains the problem and automatic timestamp synchronization is skipped. A failed job does not roll back earlier changes across the mirror. Dry runs, user scripts and timestamp-only jobs skip this check and repair step.

### Checksums and repeat downloads

Enable **Verify checksums** (`--checksums`) in the profile to check the contents of local packages even when their size matches. This can add disk reads on large mirrors. Existing settings are preserved. The manager reports the result of the check performed by `debmirror` on existing files under `pool/`. The debmirror state cache can skip checks for known files.

- A local checksum or size mismatch identifies the path and the reason for selecting it again. A dry run only reports the need for another download.
- Enable progress or verbose output to correlate `Getting` and `ok` for the same path. `Retrying` indicates another transfer attempt. Each job attempt has a summary of the observed events. The manager tracks up to 1024 pending paths at once and reports when it reaches the limit.
- For HTTP and HTTPS the manager rechecks up to 1024 pending replacements selected because of a local mismatch. Only these files are read again after download. The native `debmirror` check compares the replacement size and checksum with the package index. A mismatch or read error fails the job even when `debmirror` reports a completed transfer.
- Transfer completion alone does not confirm a new checksum comparison. Quiet output and rsync batches can omit individual transfer confirmations. `Cleanup mirror` removes obsolete files.
- The `by-hash` repair applies to metadata. Files under `pool/` continue to use the download rules of `debmirror`.

## Profile generator

The profile generator can analyze HTTP, HTTPS, FTP, and `rsync://` repositories, detect repository bases, suites, components, and architectures, and prepare a normal mirror profile.

The credentials section is collapsed by default. HTTP/HTTPS and FTP credentials are kept separate from rsync SSH-key settings. Conflicting combinations are disabled in the form and rejected again by the backend.

For rsync repositories the generator reads `dists/` plus `InRelease` or `Release` metadata and also recognizes suite aliases such as `stable`.

The search path variables and generator JSON are configured under **System → Generator settings**. Built-in search paths are always visible as plain text.

## User scripts

Administrators can upload executable scripts into the managed user-script directory. Scripts can be enabled or disabled, started manually, assigned to schedules, and monitored with the same queue and log system as mirror jobs.

An optional target directory can be assigned for size tracking. The script list and dashboard then show the cached size, current/stale state, last check, and a refresh button.

The WebUI executes only files from the configured user-script directory. Uploaded scripts are still trusted administrator code and run inside the application container; review them before execution.

## Script import

The import assistant analyzes existing debmirror shell scripts, extracts supported values, shows a preview, and prepares a normal mirror profile. Host mirror paths can be mapped to the container path `/mirror` through `IMPORT_HOST_MIRROR_PATHS`.

Unsafe or ambiguous values are not silently accepted. Review the generated profile before saving it.

## Keyring management

### Master keyring

The master keyring combines archived upload sources and key-server sources. The compact summary shows primary keys, subkeys, fingerprints, source files, file size, exclusions, and warnings. Detailed paths and fingerprints are available in expandable sections.

### Import

Keys can be added from an uploaded file, a validated public URL, or a key server. Trust assignments require full 40-character OpenPGP fingerprints. Short key IDs are not accepted as trust anchors.

Verify a fingerprint against the repository owner's official documentation before assigning it.

### Profile keyrings

A profile keyring is generated from only the fingerprints assigned to a mirror profile. Rebuilding the master keyring does not silently broaden profile trust.

### GPG error diagnosis and BADSIG retries

Missing/invalid key conditions such as `NO_PUBKEY`, `ERRSIG`, `EXPKEYSIG`, and `REVKEYSIG` remain key-related errors. Matching master and archive keys can be selected and applied together before the profile keyring is rebuilt.

`BADSIG` is handled separately because the public key is already available but the downloaded metadata does not match the signature. This can occur temporarily while an upstream mirror or CDN is being synchronized. DebMirror Manager keeps signature verification enabled and automatically retries a mirror job after 60 seconds and, if needed, once more after 180 seconds. A persistent `BADSIG` is reported as an upstream/metadata-signature inconsistency instead of recommending that the same key be imported again.

## Client export

A mirror profile can generate a client ZIP containing:

- a profile-specific keyring
- a Deb822 `.sources` file
- a classic `.list` file
- client installation instructions

Suites and architectures can be selected before export. The client base URL must point to the published local mirror rather than the upstream repository.

## Jobs and logs

A schedule can queue several jobs at once. With a concurrency limit of one, each subsequent job starts when the previous one finishes. For example, a job queued at 02:00 and running from 02:10 to 02:13 shows ten minutes of waiting and three minutes of runtime.

The API reports the enqueue time in `queued_at`. The `started_at` field stays empty until execution begins. The upgrade migrates pending jobs. Completed jobs keep their previous timestamps because older databases did not store their actual start separately.

Jobs show source, status, start/end time, runtime, exit code, command summary, diagnostics, and complete logs. Active jobs provide live output through SSE.

Stopping a job sends a controlled termination signal and releases queue state and repository locks after completion. Jobs ending with warnings retain their exit code and expose relevant diagnostics instead of being presented as unexplained failures.

## Schedules

Schedules can start mirror profiles, individual user scripts, multiple scripts, or configured selections. They can be enabled or disabled independently and support daily times, weekdays, intervals, and dry runs.

Profile schedules are visible in the central schedule list. Removing a profile schedule returns that profile to manual operation.

## Size calculation

Size calculation runs independently from page rendering. Configurable values include:

```text
SIZE_CACHE_TTL_SECONDS=21600
SIZE_CALC_TIMEOUT_SECONDS=1800
SIZE_CALC_MAX_PARALLEL=2
AUTO_SIZE_RECALC_ENABLED=1
AUTO_SIZE_IDLE_MINUTES=120
```

The TTL controls when automatic recalculation may be useful. It does not by itself mark a value stale.

## Storage guard

The storage guard blocks real mirror jobs when the mirror base exceeds the configured threshold:

```text
STORAGE_GUARD_ENABLED=1
STORAGE_GUARD_THRESHOLD_PERCENT=95
```

Dry runs and user scripts are not blocked. Queued mirror jobs resume only after storage usage falls below the threshold.

## Health checks

Scheduled checks run independently of mirror jobs, with up to four automatic checks at a time. Requesting another API run for the same check while it is active returns HTTP 409.

Under **Health checks**, choose how many consecutive failures trigger an alert and how many successes trigger recovery. Each threshold accepts 1 to 10 and defaults to 1 for both new and existing installations. All attempts within one check count as a single result. Manual checks count too. With a five-minute interval and a threshold of two, an alert requires two consecutive failed checks. Each history shows up to 20 results with timestamps, latency, attempts and any errors. Changing the target, method or expected status resets its history.

Health checks support HTTP/HTTPS GET or HEAD requests, FTP checks, and ICMP ping checks. HTTP checks record the expected status and latency. FTP checks only verify that an FTP service answers with a syntactically valid FTP reply; no login and no directory access are attempted. A plain hostname, IPv4 address, or host with port is normalized to an `ftp://` target automatically. A path may be present in the stored URL but is intentionally not tested. Credentials embedded in FTP health-check URLs are rejected. The FTP reply code and latency are recorded. Ping checks accept a hostname or IP address and record reachability and round-trip latency. A failing check can send an alert once, followed by one recovery notification when the target becomes reachable again. Repeated healthy or repeated failing checks do not create duplicate transition notifications. Private or local targets must be explicitly allowed per health check. Ping uses the container-installed `iputils-ping` utility with only the `NET_RAW` Linux capability. Scheduling, manual execution, notifications, and API execution work for all check types. Other outbound import and webhook functions block local, private, link-local, reserved, and metadata-network destinations unless narrowly allowlisted.

Temporary network errors (including “Network is unreachable”), timeouts, lost ping packets, and HTTP 502/503/504 responses are confirmed with at most three attempts in total. The pauses between attempts are 1 and 2 seconds; a successful attempt ends the check immediately. No error status or failure/recovery notification is stored or sent for intermediate attempts. The configured timeout applies to each attempt, so complete confirmation can take longer; ping also has up to two seconds of process grace per attempt. Persistent certificate, target-validation, or HTTP-status failures are never considered successful. If confirmation fails, the existing one-time failure/recovery notifications remain active. The API response also includes the actual number of `attempts`. “Network is unreachable” describes an unavailable network path from the DebMirror process to the target; it does not prove that the target server is down.

## Notifications

SMTP email, Telegram, and Discord can be configured under **Operations → Notifications**. **Dry-run jobs are diagnostic test runs and never send job notifications**, regardless of whether they succeed or fail. Health-check failure alerts and one-time recovery notifications can be enabled independently. Secret values are never returned to the form. Empty secret fields retain the stored value; a new value replaces it.

Secrets and mirror-profile passwords are encrypted with the persistent key `/app/data/notification-secrets.key`, which is included in encrypted full backups and restored together with the database and settings.

## System settings

System settings control queue concurrency, protocol retention, list limits, time zone, size calculation, automatic size refresh, storage guard, and dependency checks. Under **Jobs / Logs**, administrators can select completed protocols for complete deletion or apply the retention period immediately. Both the physical log file and the corresponding database row are removed together.

Language and appearance are not global system settings. They are stored per user under **Personal settings**.

## Generator settings

The page has two separate responsive cards:

- **Search path variables**: one validated relative path per line, with built-in defaults always visible.
- **Generator configuration**: validated JSON for predefined distribution groups using `label`, `method`, `host`, `root_path`, `releases`, `components`, and `archs`.

A validation error in one card does not alter the other card.

## Backup and restore

New full backups use the `.dmmbackup` format with AES-256-GCM encryption. The backup password must contain at least twelve characters, is never stored, and is required again during restore.

A full backup includes:

- SQLite database
- `settings.json`
- persistent secret encryption key
- keyrings and key sources
- import and user scripts
- managed SSH private keys and `known_hosts`
- saved permissions metadata

Mirror content below `/mirror` is intentionally excluded.

Legacy unencrypted ZIP backups remain readable for migration and are clearly marked. Restore limits the number of entries, individual and total extracted size, and compression ratio; path traversal, symbolic links, and special files are rejected. Restoring users or API tokens ends the current session for security reasons.

## Configuration export and import

The normal JSON export includes mirror profiles, health checks, schedules, generator configuration, and non-sensitive settings. It excludes users, password hashes, API token values, notification secrets, remote passwords, and private-key contents.

A full encrypted backup should be used for complete server migration.

## User management

Roles:

```text
admin  full administration and job control
user   read-only access
```

Administrators can create and edit users, choose each user's language and appearance, change roles, enable or disable accounts, and reset their own credentials. The final active administrator cannot be deleted, disabled, or demoted.

Sessions are bound to the exact user ID, user name, enabled state, and server-side session version. Password, role, state, and user-name changes revoke existing sessions immediately.

When merging a full backup into an existing installation, encryption keys must match while existing encrypted credentials are retained. An incompatible merge is rejected before changes starting with v1.0.4. Finish running and queued jobs and checks before restoring. New requests receive HTTP 503 during the restore. Allow extra space in the data directory for a private copy of settings, keys and scripts. On a handled failure the application rolls back the SQLite transaction and restores changed files from that copy. If file recovery also fails, the local copy remains under `restore-recovery-*` for manual recovery. A power loss or process termination can interrupt recovery. Keep an independent full backup.

## API

API tokens are displayed only once and stored as hashes. New tokens support an expiration date and independent scopes:

- read
- start mirror jobs
- start user scripts
- stop jobs
- run health checks

Existing pre-0.1.78 tokens remain available as clearly marked broad-permission legacy tokens and should be replaced with minimum-scope tokens.

Endpoints:

```text
GET  /api/v1/status
GET  /api/v1/mirrors
GET  /api/v1/mirrors/<id>
POST /api/v1/mirrors/<id>/run
GET  /api/v1/jobs
GET  /api/v1/jobs/<id>
POST /api/v1/jobs/<id>/stop
GET  /api/v1/user-scripts
POST /api/v1/user-scripts/<name>/run
GET  /api/v1/schedules
GET  /api/v1/healthchecks
POST /api/v1/healthchecks/<id>/run
```

Write operations enforce the same enabled-state, storage, conflict, and start restrictions as the WebUI. Encrypted passwords and private SSH-key contents are never returned.

## Security model

- Initial setup closes permanently after the first user is created.
- All state-changing WebUI requests use CSRF tokens.
- Login attempts are limited by user and source IP.
- Sessions expire and are revocable through account changes.
- Passwords use modern hashes; API tokens are stored only as hashes.
- Secrets and remote passwords are encrypted at rest.
- New full backups are password-encrypted.
- Update packages require a trusted SHA-256 checksum.
- Full OpenPGP fingerprints are required for trust assignments.
- New SSH host keys are not accepted automatically by default.
- Management files and directories use restrictive owner permissions and `umask 077`.
- Mirror jobs and user scripts whose configured target is below `MIRROR_BASE` use a separate `umask 022`, so repository files are created readable by the optional nginx service (`0644` files, `0755` directories). Other user scripts retain `umask 077`. The complete existing `MIRROR_BASE` tree is repaired once after upgrading to v0.1.82; paths outside it are not changed.
- The container uses `no-new-privileges`, reduced Linux capabilities, an init process, and a PID limit.
- The Docker socket is not mounted and privileged mode is not used.

Direct HTTP operation is technically possible in an isolated management network but sends credentials and cookies without transport encryption. Production deployments should use an HTTPS reverse proxy and restrict the WebUI port with a firewall. Configure `APP_HTTPS_ONLY`, `TRUST_PROXY_HEADERS`, and `TRUSTED_HOSTS` consistently with the proxy setup.

## Emergency administrator password reset

```bash
cd debmirror-manager
./set-admin-password.sh
```

The script updates the administrator account directly in the SQLite user database.

## Documentation files

The WebUI opens `README.md` and `RELEASE_NOTES.md` for English users and `README.de.md` and `RELEASE_NOTES.de.md` for German users. If a localized file is missing, the English default file is used.

## Public repository and pinned dependencies

The repository contains `.gitignore` and `.dockerignore` rules that exclude local configuration, databases, logs, backups, update archives, virtual environments, and other generated data. Do not initialize or publish a repository from a production installation directory.

Production Python dependencies are resolved in `requirements.lock` with exact versions and package hashes. The Docker build installs this lock file with `--require-hashes`. Base images are pinned by version and digest. Debian packages inside the image continue to come from the signed distribution repositories and are therefore not claimed to be bit-for-bit reproducible.

Tests, repository audits, dependency checks, shell validation, Compose validation, and Docker builds are run manually using the local commands documented in `CONTRIBUTING.md`.


Every Web UI page footer displays the installed version, release date, and project license.


### GitHub release check

The WebUI can automatically check the public `the-ab/DebMirror-Manager` repository for a newer GitHub release. The default interval is 24 hours and can be changed or disabled under **System → Settings**. **Update available** opens the matching release in a new browser tab; when no newer release exists the header shows **Version Current**. The feature never installs updates automatically. **Check now** can be used at any time for an immediate manual check, including while automatic checks are disabled.
