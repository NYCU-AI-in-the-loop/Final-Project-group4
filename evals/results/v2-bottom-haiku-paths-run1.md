# Prompt test suite — v2-bottom-haiku-paths-run1

- Date: 2026-12-01 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/ClementTsang/bottom at `each case's merge commit` · no code check
- Tokens: 101,186 in, 6,857 out (10 calls)
- **Passed 4/10**
- Replay cases (10): mean recall **0.58**, mean precision **0.23** (pass = recall ≥ 0.6); lenient precision 0.25; recall incl. 'check' files 0.58; files marked edit 10.6

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| B1 | replay (1 files, issue) | Occasional unhelpful truncation with ellipsis in narrow widgets

In certain situations when a widget has an internal column with numbers containing a variable amounts of digits, when the widget is configured to be narrow enough the usage values get truncated in an unhelpful manner.
For example in the CPU Use widget, if an use percentage hits 100% and the widget is too narrow, the value gets truncated as `10…` instead of moving one column left (even though there would be space for it) or dropping the percent sign.
This is such a minor thing that i feel a bit bad even writing a report about it, but i don't have time to look at fixing this myself right now. | **FAIL** | recall 0.0, precision 0.0 | `src/canvas/components/data_table/draw.rs`, `src/canvas/components/data_table/column.rs`, `src/canvas/components/data_table/styling.rs`, `src/canvas/components/data_table/state.rs`, `src/canvas/widgets/cpu_basic.rs` |
| B2 | replay (1 files, issue) | Release a Windows ARM64 GNU-family (gnullvm) build

### Describe the issue
Windows x86_64 releases ship both the GNU and MSVC builds, while Windows ARM64 ships only MSVC (added in #1795), no GNU.
Rust has no aarch64-pc-windows-gnu target. aarch64-pc-windows-gnullvm is the GNU-family equivalent for ARM64.
It builds natively on the windows-11-arm runner, using the MSYS2 clang toolchain as the linker. It's linked with +crt-static, so the zip doesn't need MSYS2's libunwind.dll and runs on a plain Windows machine. It sits next to the existing Windows ARM64 MSVC build in the unsupported targets section, and goes through the same signing step.
I have a branch with this change: https://github.com/meop/bottom/tree/ci/windows-arm64-gnullvm. It passes the release build in my fork, plus a check that the binary runs with MSYS2 off the PATH: https://github.com/meop/bottom/actions/runs/40633481558. I'll open a PR with it.
I used an AI assistant to help prepare and test this.
### What operating system and version are you using?
Windows 11
### What architecture are you using?
arm64
### What version of bottom are you running?
0.14.9 | PASS | recall 1.0, precision 0.08 | `.github/workflows/build_releases.yml`, `.github/workflows/nightly.yml`, `.github/actions/test-bsd-target/action.yml`, `.github/workflows/ci.yml`, `.github/workflows/deployment.yml` |
| B3 | replay (2 files, issue) | Grouped mode shows the wrong columns when a hidden column isn't last

0.15.0 on mac. if i have [processes] columns = pid cpu% state command --  and hit tab, grouped mode hides state like its suppose to, but the table still shows a State colunm and just drops Command at the end.
Happens with the defualt columns too since user and state are before time and priorty.
Pretty sure its cause calculate_column_widths skips the hidden columns, while draw.rs, build_header and the header click stuff (get_range > set_sort_index) just pairs all the columns with those widths so everything after a hidden col gets shifted over by one.
Filtering out hidden cols before paring them fixes it, then you just gotta map the click index back to the real column index. | PASS | recall 1.0, precision 0.2 | `src/canvas/components/data_table/draw.rs`, `src/canvas/components/data_table/state.rs`, `src/canvas/components/data_table/props.rs`, `src/canvas/components/data_table/sortable.rs`, `src/canvas/components/data_table/column.rs` |
| B4 | replay (2 files, issue) | Consider testing alternate allocator with musl builds

### Describe the feature request
**NOTE**: The first step is to _explore_ testing whether alternative allocators help _first_ - if the answer is "no" then I'm not going to switch!
Should be easy enough to use something like [jemalloc](https://github.com/tikv/jemallocator) or [mimalloc](https://github.com/purpleprotocol/mimalloc_rust) by default for musl builds. As for why, musl's default allocator is (infamously) intentionally very simple, and we may see some benefits from switching (see something like https://nickb.dev/blog/default-musl-allocator-considered-harmful-to-performance/) - though of course, this is something we need to test!
Note that one thing to be careful about is platform support - e.g. see https://github.com/tikv/jemallocator#platform-support. | PASS | recall 1.0, precision 0.25 | `Cargo.toml`, `src/bin/main.rs`, `src/lib.rs`, `.github/workflows/build_releases.yml`, `.github/workflows/ci.yml` |
| B5 | replay (3 files, issue) | [Windows 8.1] SetUnderlineColor not supported by winapi

> download from [github release](https://github.com/ClementTsang/bottom/releases/download/nightly-fdc61caf-1793148153/bottom_x86_64-pc-windows-msvc.zip)
> https://github.com/Alex313031/codium | **FAIL** | recall 0.33, precision 0.17 | `src/canvas.rs`, `Cargo.toml`, `src/canvas/drawing_utils.rs`, `src/canvas/components/data_table/styling.rs`, `src/bin/main.rs` |
| B6 | replay (4 files, issue) | Explore sysinfo's new GPU API when it releases

With https://github.com/GuillaumeGomez/sysinfo/pull/1678, it looks like I can drop a bunch of manual GPU work/dependencies, and a lot more things will work cross-platform. | **FAIL** | recall 0.5, precision 0.17 | `src/collection/gpu.rs`, `src/collection/gpu/amd.rs`, `src/collection/gpu/amd/amd_gpu_marketing.rs`, `src/collection/gpu/intel.rs`, `src/collection/gpu/nvidia.rs` |
| B7 | replay (5 files, issue) | feature request: Add a wrapped view to show the process’s full command

### Describe the feature request
In the process widget, I can press P to show command lines instead of process names, but long commands are still cut off at the edge of the table. This makes it difficult to inspect processes with many arguments.
`htop` handles this by letting me press w on a process to open its complete command in a wrapped, scrollable view. I would like similar behavior in bottom.
This has been my biggest gripe with bottom since switching to it because I regularly need to inspect commands that are much wider than my terminal. | PASS | recall 0.8, precision 0.31 | `src/canvas/widgets/process_table.rs`, `src/canvas/dialogs/help_dialog.rs`, `src/canvas/dialogs/mod.rs`, `src/canvas/dialogs/process_kill_dialog.rs`, `src/canvas.rs` |
| B8 | replay (5 files, issue) | Fix schema `$id` missing `v` prefix

### What operating system and version are you using?
Arch Linux 6.18.33.2-microsoft-standard-WSL2
### What architecture are you using?
x86_64/AMD64
### What terminal(s) are you running bottom on that are experiencing the problem?
Windows Terminal v1.24.11911.0
### (Optional) What filesystem(s) are you using?
_No response_
### What version of bottom are you running?
0.14.7
### How did you install bottom?
I installed bottom through the mise-en-place developer tool manager.
### Describe the issue
The schema generator produces an incorrect `"$id"` URL: the version path is missing the leading `v` prefix (e.g., generated `/schema/0.14.7/...` instead of `/schema/v0.14.7/...`), causing the `$id` link to 404 when accessed. This is reflected in SchemaStore, where the published schema metadata points to a broken link. Fixing `"$id"` is necessary so SchemaStore serves the correct, resolvable schema and you can validate `bottom.toml` against the intended schema version.
### What is the expected behaviour?
The generated JSON schema should include a valid `"$id"` URL whose version segment uses the `v` prefix (e.g., `/schema/v0.14.7/bottom.json`), so the link is resolvable and returns the schema JSON successfully.
### What is the actual behaviour?
The schema `"$id"` URL is generated with a missing `v` in the version path, so the link returns 404 Not Found.
### How can we reproduce this?
1. Run the schema generator for a released version (e.g. `0.14.7`)
2. Open the generated schema JSON and check the `"$id"` field
3. Try to access that `"$id"` URL in a browser
4. Observe that it returns **404 Not Found** because the version path is missing the `v` prefix.
### Additional information
- Updating SchemaStore depends on the catalog’s `url`/`versions`, not on `"$id"`.
- Fixing `"$id"` ensures the served schema has a resolvable identifier for validators/tools that use it.
- Where to fix: `scripts/schema_gen/src/main.rs` (~lines 63–68), in the `"$id"` URL construction (the `v{version}` part).
- What to do after: regenerate the stable schema for `0.14.7` (output `schema/v0.14.7/bottom.json`) and update the SchemaStore/catalog entry to point to the regenerated file. | **FAIL** | recall 0.4, precision 0.4 | `scripts/schema_gen/src/main.rs`, `schema/v0.14.7/bottom.json`, `scripts/schema/generate.sh`, `schema/README.md`, `scripts/schema_gen/README.md` |
| B9 | replay (13 files, issue) | Thread support and highlighting

## Describe the feature request
_Why should we consider this feature request? Describe why, and/or how you think this feature will solve the issue, or overall improve the application:_
htop has the ability to show/hide threads and kernel threads, as well as thread highlighting.
I don't see any reason to not add this in the future.
## Additional context/details
_Provide any additional context or details here. What needs to be done, why, etc:_ | **FAIL** | recall 0.31, precision 0.27 | `src/collection/processes.rs`, `src/collection/processes/linux/process.rs`, `src/collection/processes/unix/process_ext.rs`, `src/app/data/process.rs`, `src/widgets/process_table/process_data.rs` |
| B10 | replay (14 files, issue) | Add natural sorting option for string entries

### Describe the feature request
Inspired by #1146. It might make more intuitive sense for some users to use natural sorting as opposed to the default lexicographic sorting. | **FAIL** | recall 0.43, precision 0.4 | `src/widgets/process_table/sort_table.rs`, `src/canvas/components/data_table/sortable.rs`, `src/canvas/components/data_table/data_type.rs`, `src/widgets/process_table/process_data.rs`, `src/options/config/process.rs` |

B1 missed: `src/widgets/cpu_graph.rs`

B5 missed: `src/canvas/components/pipe_gauge.rs`, `src/lib.rs`

B6 missed: `src/collection/processes/unix.rs`, `src/collection/processes/unix/process_ext.rs`

B7 missed: `src/constants.rs`

B8 missed: `schema/v0.12.0/bottom.json`, `schema/v0.13.0/bottom.json`, `schema/v0.14.0/bottom.json`

B9 missed: `Cargo.toml`, `src/collection/processes/linux/mod.rs`, `src/collection/processes/macos/sysctl_bindings.rs`, `src/widgets/process_table/process_columns.rs`, `src/widgets/process_table/query.rs`, `src/widgets/process_table/query/attribute.rs`, `tests/integration/main.rs`, `tests/integration/util.rs`, `tests/integration/valid_config_tests.rs`

B10 missed: `src/app.rs`, `src/constants.rs`, `src/lib.rs`, `src/options.rs`, `src/widgets/disk_table.rs`, `src/widgets/process_table.rs`, `src/widgets/process_table/process_columns.rs`, `src/widgets/temperature_table.rs`
