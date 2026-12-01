# Prompt test suite — v2-litestream-haiku-codecheck-run2

- Date: 2026-12-01 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/benbjohnson/litestream at `each case's merge commit` · code check
- Tokens: 294,232 in, 11,601 out (20 calls)
- **Passed 4/10**
- Replay cases (10): mean recall **0.54**, mean precision **0.64** (pass = recall ≥ 0.6); lenient precision 0.69; recall incl. 'check' files 0.68; files marked edit 2.7

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| L1 | replay (1 files, issue) | POST /sync keeps queued work after the client cancels the request

## Problem
On upstream `main` (`3b91159`), `handleSync` derives its work context from the server lifetime alone (`ctx := s.ctx`). If a client cancels its request while the handler waits for the database executor, the HTTP client returns but the sync remains queued. After the executor becomes available, that abandoned request can perform disk or replica work and delay later requests.
The problem also applies when the client deadline is shorter than the request's explicit server-side timeout. A request with `wait: false` still performs local database sync; it is not a detached background-job API.
## Reproduction
A deterministic test uses a real Unix control socket and one SQLite database:
1. Acquire the database executor semaphore in the test harness.
2. Send `POST /sync` for the registered database with a cancelable HTTP request context.
3. Wait until `SyncDiagnostic().ExecutorWaiterCount` reports one queued caller.
4. Cancel the HTTP request and verify that the client returns `context.Canceled`.
5. Assert that the executor waiter count returns to zero while the test still holds the semaphore.
6. Release the semaphore and verify that a later sync succeeds. A staging-file hook detects if the abandoned request starts disk work instead.
With the server-context behavior restored through a Go overlay, the test fails at step 5: `executor waiters = 1, want 0`. With the request-context fix, the waiter is removed and the later sync completes.
## Proposed change
Derive the handler context from `r.Context()`, then connect server shutdown to its cancel function with `context.AfterFunc`. Apply the request's timeout to this combined context. Stop the callback and release the derived contexts when the handler exits.
This preserves all three cancellation sources: client cancellation, server shutdown, and the request timeout. Waiting requests still receive the existing 30-second default when no timeout is specified. The database and replica code continue to use their existing context checks.
[Reference implementation](https://github.com/plori-ai/litestream/commit/44d2262421f52eac6f0d36281303fc9ac5d6047e)
## Scope and limitations
Cancellation is cooperative. This change removes queued work and lets context-aware operations stop. It does not forcibly interrupt a filesystem call already blocked in the kernel or roll back an LTX file already committed. Background replication remains independent of the request.
The fork includes separate sync-observability changes. Those can be reviewed independently; they are not required for the context propagation fix.
## Relation to #927
[Issue #927](https://github.com/benbjohnson/litestream/issues/927) concerns disk growth. This change may avoid unnecessary work from abandoned callers, but it does not change WAL-reset snapshot policy, compaction, or retention, and does not claim to fix that issue. The proposed opt-in WAL-reset behavior should be discussed separatel | PASS | recall 1.0, precision 0.5 | `server.go`, `server_test.go`, `db.go`, `db_test.go` |
| L2 | replay (1 files, issue) | Snapshot after a failed last-page check drops WAL frames before the stale offset

## Bug
When `lastPageMatch` returns false, `verifyWithExecutor` requests a full snapshot but leaves `info.offset` at the last LTX's `WALOffset + WALSize`. The other snapshot paths start from the WAL header, either directly or through `sync()`'s `PrevFrameMismatchError` fallback, which fires only when the previous frame is missing or has another salt. Here it has the same salt, so `sync()` reads from the stale offset: the snapshot is the database file plus only the frames after it, and every uncheckpointed frame before it is lost.
## Trigger
Under `synchronous=NORMAL`, a power loss can roll back the WAL tail that Litestream already shipped. After recovery SQLite appends new commits over it with the same salt. If the app writes up to the old offset before Litestream's first sync (e.g. Litestream embedded and opened after the app starts writing), verify takes this branch.
## Result
- **Silent loss:** the restore lacks every frame before the offset, including commits that survived the power loss; in the test it still passes `integrity_check`. Incremental syncs continue on that base until Litestream's next TRUNCATE checkpoint or scheduled snapshot.
- **Database grew before the offset, with frames after it:** every sync fails with `write ltx from db: read database page N: EOF`. Litestream checkpoints only after a successful sync and holds a read transaction, so the WAL grows without bound.
Failing test in #1547 (`TestDB_SnapshotAfterWALRewind`); it simulates the power loss by truncating a copied WAL so real SQLite recovery runs. To see it fail, on the PR branch: `git show origin/main:db.go > db.go && go test -count=1 -run TestDB_SnapshotAfterWALRewind .` On `main` (3b91159) and v0.5.17:
```text
--- FAIL: TestDB_SnapshotAfterWALRewind/SilentLoss
    restored row "0:v0-0", want "0:v1-0"
--- FAIL: TestDB_SnapshotAfterWALRewind/GrowthBeforeOffset
    sync after restart: sync: write ltx from db: read database page 72: EOF
```
## Fix
Set `info.offset = WALHeaderSize` in that branch (#1547). Alternatively, `sync()` could read from the header whenever `info.snapshotting` is set.
Related: #1540 covers the truncation and salt-reset branches; #1546 is the detection gap this doesn't fix.
Environment: embedded Go library, modernc `sqlite`, file replica, Linux, Go 1.26. | PASS | recall 1.0, precision 0.5 | `db.go`, `db_test.go`, `db_internal_test.go`, `replica.go`, `wal_reader.go` |
| L3 | replay (2 files, issue) | Log debug message when intermediate level retention is clamped by next-level compaction progress

Follow-up to #1626 / #1627.
### Context
In `Store.EnforceSnapshotRetention` (`store.go`), intermediate level cleanup now clamps `minTXID` to `info.MaxTXID + 1` when `nextLevel` has not yet compacted up to `minSnapshotTXID`.
If a higher compaction level (e.g., L4) is persistently failing to compact or lagging behind `SnapshotRetention`, `L(k-1)` files will accumulate until `nextLevel` catches up. Currently this clamping happens silently, making it harder to diagnose why files older than `SnapshotRetention` are still present at `L(k-1)`.
### Proposal
Emit a `db.Logger.Debug(...)` message in `Store.EnforceSnapshotRetention` when `info.MaxTXID < minTXID` clamps the retention cutoff, including `level`, `next_level`, `min_snapshot_txid`, `next_level_max_txid`, and effective `min_txid`.
### Acceptance Criteria | **FAIL** | recall 0.5, precision 1.0 | `store.go`, `store_test.go`, `store_compaction_remote_test.go`, `compaction_level.go`, `db.go` |
| L4 | replay (3 files, issue) | Warn on startup when snapshot retention is shorter than a compaction level interval

Follow-up to #1626 / #1627.
### Context
`Config.warnSnapshotRetention()` in `cmd/litestream/main.go` currently warns when `snapshot.retention` is shorter than `snapshot.interval`, but does not warn when `snapshot.retention` is shorter than a configured compaction level's interval.
With #1627, snapshot retention safely clamps intermediate level cleanup to what the next level has compacted (`info.MaxTXID + 1`), preventing TXID gaps. However, when `snapshot.retention` is shorter than `L(k).Interval`, `L(k-1)` will retain LTX files for up to `L(k).Interval` rather than `snapshot.retention`, which can surprise operators monitoring storage usage.
### Proposal
Extend `Config.warnSnapshotRetention()` in `cmd/litestream/main.go` to also log a warning when `snapshot.retention` (global or per-DB) is shorter than any configured compaction level's `interval`.
### Acceptance Criteria | PASS | recall 0.67, precision 1.0 | `cmd/litestream/main.go`, `cmd/litestream/main_test.go`, `cmd/litestream/main_cli_test.go`, `store.go`, `compaction_level.go` |
| L5 | replay (2 files, issue) | Snapshot retention shorter than level intervals can gap L4/L5 compaction

## Bug Description
When snapshot retention is shorter than the higher compaction-level intervals, L4/L5 compaction can fail with `non-contiguous transaction ids in input files`. Once that happens, the level keeps failing on every attempt.
Seen in two 2-hour nightly soak jobs (MinIO Soak and Comprehensive Soak) while testing #1623 with this full-mode config:
```yaml
snapshot:
  interval: 1m
  retention: 1m
l0-retention: 30s
levels:
  - interval: 30s
  - interval: 1m
  - interval: 5m
  - interval: 15m
  - interval: 30m
```
```text
level=ERROR msg="compaction failed" db=minio-soak.db level=4 error="write ltx file: extract timestamp from LTX header: non-contiguous transaction ids in input files: (00000000000020b1,0000000000002199) -> (000000000000226e,000000000000230c)"
level=ERROR msg="compaction failed" db=minio-soak.db level=5 error="write ltx file: extract timestamp from LTX header: non-contiguous transaction ids in input files: (0000000000001a43,0000000000001afb) -> (000000000000270b,000000000000273f)"
level=ERROR msg="compaction failed" db=comprehensive-soak.db level=4 error="write ltx file: extract timestamp from LTX header: non-contiguous transaction ids in input files: (00000000000026e5,000000000000275c) -> (00000000000028b4,0000000000002948)"
level=ERROR msg="compaction failed" db=comprehensive-soak.db level=5 error="write ltx file: extract timestamp from LTX header: non-contiguous transaction ids in input files: (0000000000002cb9,0000000000002d29) -> (0000000000003315,000000000000339a)"
```
Restores and `PRAGMA integrity_check` passed in both jobs. The same tests passed in the previous 2-hour run with 10m snapshots, 20m retention and the default L0 retention. It is intermittent: the high-volume job ran on the same 1m/1m config in the same run and completed every L4/L5 compaction.
Run: https://github.com/benbjohnson/litestream/actions/runs/43112191471
## Suspected mechanism
Snapshot retention derives a cleanup TXID from the previous snapshot boundary (`db.go:3110`). `Store.EnforceSnapshotRetention` applies that TXID to every nonzero level (`store.go:853`, `store.go:869`), and `Compactor.EnforceRetentionByTXID` deletes every file whose MaxTXID is below it, keeping only the last file (`compactor.go:293`, `compactor.go:308`). Nothing checks how far the next level has already compacted.
`Compactor.Compact` resumes from the destination level's MaxTXID + 1 and lists source files from there (`compactor.go:104`, `compactor.go:111`). If retention removed source files that a slower level had not consumed yet, the remaining inputs are disjoint and `ltx.NewCompactor` rejects them (`compactor.go:160`). The first source file is also not checked against the seek TXID, so a missing prefix could be written into the output level before a later compaction trips over it.
The exact deletion-to-gap sequence has not been reconstructed from the logs yet.
## Expected behavior
Retention should | PASS | recall 1.0, precision 0.4 | `store.go`, `compactor.go`, `db.go`, `compactor_test.go`, `store_test.go` |
| L6 | replay (4 files, issue) | s3: let embedders pass a TLS configuration (private CA) to ReplicaClient

### Problem
`s3.ReplicaClient.Init` builds its own `http.Transport`, and the only TLS knob is `SkipVerify`. An application that embeds Litestream and replicates to an S3-compatible store with a private CA (self-hosted SeaweedFS or MinIO, for example) has two options today:
1. `SkipVerify`, which turns off certificate verification.
2. Add the CA to the whole process's trust: `SSL_CERT_FILE`/`SSL_CERT_DIR`, or the system store. Every other TLS client in the process then trusts that CA too, including the HTTP client that talks to third-party APIs.
We hit this embedding Litestream in a multi-tenant service, where the replica store's CA should be trusted for the replica only.
### Proposal
Add an optional `TLSConfig *tls.Config` field to `s3.ReplicaClient`. `Init` clones it into the transport, and `SkipVerify` still applies on top of it. The field is library-only, with no config file or URL change, so existing behaviour is unchanged when it's nil.
The patch is about 15 lines plus a test: https://github.com/zati-run/litestream/compare/benbjohnson:litestream:main...zati-run:litestream:s3-tls-config-upstream
The test uses an `httptest` TLS server with its own CA. It checks that the client refuses the server without `TLSConfig`, and accepts it with `TLSConfig.RootCAs` set to that CA:
```
go test -v -run TLS ./s3/
```
Is this something you'd accept as a PR? If you'd rather expose it in the YAML config (`ca-file:` per replica), we can do that as well. | **FAIL** | recall 0.5, precision 1.0 | `s3/replica_client.go`, `s3/replica_client_test.go`, `s3/write_timeout.go`, `docs/PROVIDER_COMPATIBILITY.md`, `docs/REPLICA_CLIENT_GUIDE.md` |
| L7 | replay (5 files, issue) | Investigate VFS fuzz seed failures with # in SQLite paths

All three FuzzVFSReplicaReadPatterns seeds fail on untouched main at a8e0472. This reproduced independently of the fixture teardown changes for #1449, on Linux arm64 with Go 1.26.11, CGO enabled, and an unprivileged user.
```sh
CGO_ENABLED=1 go test -tags vfs -race -count=1 -v -run '^FuzzVFSReplicaReadPatterns$' ./cmd/litestream-vfs
```
Each seed times out at the assertion that the replica row count catches up to the primary. Go includes the seed name (for example, seed#0) in the temporary directory. The VFS open log shows the filename ending just before the first `#`. SQLite treats that character as a fragment delimiter in a file URI. The reproduction establishes the failure on this revision. The first affected revision is still unknown.
#1643 escapes the replica URI and moves the primary fixture to a path without the seed name. Its author reports that the full tagged suite passes. Verify all three seeds against that change, then exercise a real primary whose filesystem path contains a literal `#`. That check should establish whether the fixture exposed a user-facing path bug in DB initialization. If it does, identify the affected revisions and cover replication from that path with a regression test. | **FAIL** | recall 0.0, precision 0.0 | `vfs.go`, `cmd/litestream-vfs/fuzz_test.go`, `replica_url.go`, `cmd/litestream-vfs/main_test.go`, `db.go` |
| L8 | replay (5 files, issue) | Restoring a large database OOMs at the very end — ltx.Decoder.Close() builds a full-DB page-index map that the restore never uses

## Bug Description
Restoring a large database uses memory proportional to the **whole database page count** in a
burst at the very end of the restore — after all pages are already written to disk. A restore
that stays steady at ~8 GB RSS while streaming ~124 GB to disk jumps past 20 GB the instant the
on-disk file stops growing, and gets OOM-killed at the finish line.
The cost is in `github.com/superfly/ltx`, in `Decoder.Close()` (called at the end of
`Decoder.DecodeDatabaseTo`), and it is entirely wasted work for the restore path:
1. `io.ReadAll(dec.r)` reads the entire trailing page-index block into a single `[]byte`.
2. `DecodePageIndex(...)` builds a `map[uint32]PageIndexElem` with one entry per page
   (~2.5 GB for a ~30M-page database).
`DecodeDatabaseTo` produces a raw SQLite file by copying pages and **never reads
`dec.PageIndex()`**, so neither the buffer nor the map is needed on this path. Because
`Replica.Restore` pipes an `ltx.Compactor` into the decoder, at `Close()` this decoder map is
also live at the same time as the compactor/encoder's own full-DB page-index map on the other
side of the pipe — two per-database index structures alive at peak, for a restore that reads no
index at all.
## Environment
**Litestream version:**
```text
v0.5.16
```
**Operating system & version:**
Linux (x86-64), running in a container / Kubernetes pod
**Installation method:**
Built from source
**Storage backend:**
S3
## Steps to Reproduce
1. Have a large SQLite database replicated to S3 (here: ~124 GB, 4 KB pages, ~30M pages).
2. Restore it to local disk with litestream v0.5 (`litestream restore ...`, or the programmatic
   `Replica.Restore` path), on a host with a memory limit modestly above the streaming-phase
   footprint (e.g. ~24 GB).
3. Watch RSS while the restore runs.
**Expected behavior:**
Memory stays roughly flat for the whole restore — `DecodeDatabaseTo` streams pages to disk and
should be O(1) in memory with respect to database size.
**Actual behavior:**
Memory is flat (~8 GB) while the on-disk file grows to the full DB size, then spikes by
~`pages × (map entry + index bytes)` (well over 10 GB for ~30M pages) at `Decoder.Close()` —
after the on-disk file has already plateaued — and the process is OOM-killed. The spike scales
with `db_size / page_size` and is invisible in "database size on disk," which makes it easy to
misdiagnose.
## Configuration
<details><summary>litestream.yml</summary>
```yaml
# Representative; the trigger is DB size, not config.
dbs:
  - path: /data/replica.db
    replicas:
      - type: s3
        bucket: REDACTED
        path: REDACTED
        region: us-west-1
```
</details>
## Logs
<details><summary>Log output</summary>
```text
INFO  ... "starting litestream restore" restoreParallelism=48 ...
DEBUG ... "opening ltx file for restore" ...
# (pages stream; on-disk DB grows to ~124 GB, RSS s | **FAIL** | recall 0.2, precision 0.5 | `go.mod`, `go.sum`, `replica.go`, `cmd/litestream/restore.go`, `db.go` |
| L9 | replay (11 files, issue) | Duplicate `level` key in log output (json and text)

## Bug Description
Litestream writes two `level` keys in the same log record: log severity, plus an attribute that is also called `level` (the compaction level, or the configured log level on the startup lines). Refer to logs.
Duplicated keys are parsed differently: vector's `parse_json` uses the last one so compaction level would win and produce invalid severity for the most rows.
## Environment
**Litestream version:**
```text
v0.5.18
```
**Operating system & version:**
Containers with hosts on Nix 26.05, Alpine 3.24.
**Installation method:**
Containers.
**Storage backend:**
Garage S3.
## Steps to Reproduce
Nothing specific - just run litestream with `info` logging and any format.
**Expected behavior:**
I expect keys in JSON log should be unique.
**Actual behavior:**
Both log formats would produce duplicated `level` keys in most lines (sometimes duplicate key will have a duplicate log severity, however mostly - compaction level)
## Configuration
<details><summary>litestream.yml</summary>
```yaml
logging:
  level: info
  type: json
```
</details>
## Logs
<details><summary>Log output</summary>
``` json
{"time":"...","level":"INFO","msg":"litestream","version":"v0.5.18","level":"info"}
{"time":"...","level":"INFO","msg":"starting compaction monitor","system":"store","level":1,"interval":600000000000}
{"time":"...","level":"INFO","msg":"compaction complete","system":"store","db":"wg-easy.db","level":1,"txid":{...},"size":11528}
{"time":"...","level":"INFO","msg":"starting compaction monitor","system":"store","level":9,"interval":86400000000000}
```
``` text
time=... level=INFO msg=litestream version=v0.5.18 level=info
time=... level=INFO msg="starting compaction monitor" system=store level=2 interval=1h0m0s
```
</details> | **FAIL** | recall 0.18, precision 0.5 | `compactor.go`, `store.go`, `cmd/litestream/main.go`, `log.go`, `internal/log.go` |
| L10 | replay (9 files, issue) | Add ability to pass in configuration via STDIN

## Feature Description
First off hello and thanks for this great piece of tech! I brought up this feature idea a little while ago but never got a definitive yes/no on adding an additional flag so that configurations can be passed into Litestream via STDIN (https://github.com/benbjohnson/litestream/issues/356#issuecomment-1292855333).
I have already put together a proof-of-concept and have it working in my fork. All things considered it is not a very intrusive change and doesn't change a lot outside of `main.go`.
## Use Cases
I maintain the https://github.com/akoutmos/litestream library which allows you to easily run Litestream inside of your Elixir application. For most of the Object Storage backup destinations a configuration file is required and having the library create/cleanup temp files for configs feels a little messy. Being able to just pass in a dynamically generated config via STDIN definitely cleans up the integration.
## Attempted Solutions
Workaround for now is creating temp config files and then deleting them as part of app tear down. Not the cleanest experience as cleanup may not happen and then config files with credentials can linger.
## Proposal
The main change here would be to add an additional function in `main.go`:
```go
func ReadConfig(configPath string, fromStdin, expandEnv bool) (Config, error) {
	if fromStdin {
		if configPath != "" {
			return DefaultConfig(), fmt.Errorf("cannot specify both -config and -stdin flags")
		}
		return ParseConfig(os.Stdin, expandEnv)
	}
	if configPath == "" {
		configPath = DefaultConfigPath()
	}
	return ReadConfigFile(configPath, expandEnv)
}
```
This function would delegate to the existing `ReadConfigFile` function so things work as they already do when a config file is available. But then if the `-stdin` flag is passed then `os.Stdin` is passed to `ParseConfig` instead.
Appreciate you taking the time to read through my idea! | **FAIL** | recall 0.33, precision 1.0 | `cmd/litestream/main.go`, `cmd/litestream/replicate.go`, `cmd/litestream/main_test.go`, `cmd/litestream/main_cli_test.go`, `cmd/litestream/start.go` |

L6 missed: `cmd/litestream/main.go`, `cmd/litestream/main_test.go`

L7 missed: `db_test.go`, `replica.go`, `replica_internal_test.go`, `replica_test.go`

L8 missed: `vfs.go`, `vfs_test.go`

L9 missed: `cmd/litestream/main_cli_test.go`, `cmd/litestream/replicate.go`, `db.go`, `internal/resumable_reader.go`, `replica.go`, `tests/integration/ltx_assertions.go`, `tests/integration/ltx_assertions_test.go`, `tests/integration/soak_helpers.go`, `vfs.go`

L10 missed: `cmd/litestream/databases.go`, `cmd/litestream/databases_test.go`, `cmd/litestream/ltx.go`, `cmd/litestream/reset.go`, `cmd/litestream/restore.go`, `cmd/litestream/status.go`
