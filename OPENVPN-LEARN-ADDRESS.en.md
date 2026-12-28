# OpenVPN — Four ways to reduce the cost of `learn-address`

[Français](OPENVPN-LEARN-ADDRESS.md) · **English**

Common baseline [OPNsense Core `c53193c6a`](https://github.com/opnsense/core/commit/c53193c6a) · Historical FreeBSD measurements and synthetic WSL tests

## Historical measurements on OPNsense 25.1.5_5

**On the OpenVPN VM, 19 of 640 pings took at least 100 ms with the hook active, compared with 0 of 640 after its removal.** Both runs skipped group table refreshes. Median round-trip times changed by at most 0.02 ms.

These observations come from OpenVPN 2.6.14 and Python 3.11 on FreeBSD, before the batching change in [PR #9843](https://github.com/opnsense/core/pull/9843). They explain the motivation for the prototypes. Their performance on current OPNsense still needs testing.

### Comparison on the same instance

No `authgroup` aliases were configured. In the first condition, OpenVPN still launched `ovpn_event.py`, but a temporary script change already skipped table refreshes for this instance. In the second, the configuration omitted `learn-address` entirely and the original Python script had been restored.

Each run sent 320 pings per target at 250 ms intervals, testing both targets in parallel. Round-trip times are in milliseconds.

| Metric | Hook active, refresh skipped | Hook removed |
|---|---:|---:|
| Median, target 1 | 12.88 ms | 12.87 ms |
| Maximum, target 1 | 371.81 ms | 62.12 ms |
| Median, target 2 | 11.11 ms | 11.09 ms |
| Maximum, target 2 | 371.37 ms | 65.15 ms |
| Pings ≥ 40 ms | 39 / 640 | 5 / 640 |
| Pings ≥ 100 ms | 19 / 640 | 0 / 640 |
| Process creation events observed for the instance | 67 | 0 |

FreeBSD `kqueue` recorded timestamps for `NOTE_FORK` events on the OpenVPN process. Before removing the hook, each of the 39 pings taking at least 40 ms coincided with at least one process creation event. The matching window began 80 ms before the estimated ping transmission time and ended when the reply was read. Multiple pings could overlap the same burst.

Before hook removal, only 7 of the 601 pings below 40 ms overlapped a process creation event, compared with 39 of 39 at or above 40 ms. Longer round trips also have longer matching windows, which increases the chance of overlap.

The three largest spikes on each target occurred at the same times. The table shows when replies were read relative to the start of the capture and the rounded round-trip times.

| Elapsed time | Target 1 | Target 2 |
|---:|---:|---:|
| ≈ 6.93 s | 372 ms | 371 ms |
| ≈ 23.54 s | 199 ms | 185 ms |
| ≈ 77.94 s | 235 ms | 235 ms |

### What does 73.5 ms measure?

During one burst, five process creation events occurred 6.551 s, 6.626 s, 6.699 s, 6.772 s and 6.845 s into the capture. The four intervals of 75, 73, 73 and 73 ms give **a mean of 73.5 ms between consecutive process creation events**. Both replies were read at 6.930 s, with rounded round-trip times of 372 and 371 ms.

A separate capture that identified commands recorded 59 calls to `ovpn_event.py`, including 18 `add`, 16 `update` and 25 `delete` operations. In one sequence of eight launches, intervals ranged from 71 to 77 ms. Peak latency on the first target reached 492 ms.

**Limitations.** The measurement cannot separate interpreter startup, imports, script execution and time spent in OpenVPN between calls. The runs were short, under light load, without identical traffic replay. A `keepalive` setting also changed on another instance during the intervention. The timing correlation alone cannot attribute the entire improvement to Python. The WSL measurements below time a different operation and cannot be compared directly.

## Which variant to test first?

**Test D first for a potential OPNsense contribution.** It eliminates per-route callbacks and changes only two files. Before adopting it, verify that the client list reflects each connection and disconnection by the time the firewall tables are refreshed.

**A is the most conservative choice for installations without OpenVPN group aliases.** Administrators can disable the hook per server. If session events alone prove insufficient, B and C retain per-route notifications.

## Comparing the changes

Each branch contains one independent commit. Change counts come from `git diff --shortstat` against the common baseline. Maintenance scores estimate ongoing effort from 1 (very low) to 5 (high), based on the components involved, their lifecycles, build requirements and troubleshooting.

| Variant | Files changed | Lines added / removed | Work per learned route | New persistent service | Maintenance |
|---|---:|---:|---|---|---:|
| Upstream | — | — | Python and a fork | No | Baseline |
| A · Per-server option | 3 | +20 / −1 | None when disabled, otherwise unchanged | No | 1/5 |
| B · Marker file | 5 | +54 / −1 | One shell and a file write | Yes, Python | 3/5 |
| C · Unix socket | 6 | +85 / −1 | One C executable and a datagram | Yes, Python | 5/5 |
| D · Session events | 2 | +12 / −7 | None | No | 2/5 |

All four variants change configuration generation for MVC OpenVPN instances using user authentication. The legacy generator retains its hook. D also changes the shared Python handler so that updates wait for the table lock to become available, including on legacy instances.

## Why reconsider the trigger?

In the upstream version examined here, every `learn-address` invocation starts `ovpn_event.py`, which forks a child. Since [PR #9843](https://github.com/opnsense/core/pull/9843), each child waits two seconds. Only the most recent event should trigger a refresh. A continuous stream of events can postpone that refresh. Every invocation still starts Python and forks.

The `authgroup` alias calculation matches group members against connected clients using their common names and virtual IPv4 and IPv6 addresses. Host routes learned behind a VPN router do not directly enter that calculation.

## Upstream issues and work on `learn-address`

Status checked on 28 December 2026 in [OPNsense Core issues and pull requests](https://github.com/opnsense/core/issues?q=repo%3Aopnsense%2Fcore+%22learn-address%22+in%3Atitle%2Cbody%2Ccomments). The search covered titles, descriptions and comments, including discussions of `ovpn_event.py`, `authgroup` and `update_tables.py`. Incidental mentions in configuration snippets were excluded.

### Open work

**The search found no open PR directly addressing the cost of starting Python for every learned route.** Two open discussions are worth tracking.

| Reference | Discussion | Implications for the variants |
|---|---|---|
| [Issue #8922](https://github.com/opnsense/core/issues/8922) · open | The original report concerns blocking in `tls-verify`. A [comment on 19 February 2026](https://github.com/opnsense/core/issues/8922#issuecomment-3926105890) describes a possible burst of `learn-address` calls after one client reconnects and suggests making group updates optional. [The cause remains under discussion](https://github.com/opnsense/core/issues/8922#issuecomment-3926175110). | Direct precedent for A. Reconnect one client while several others remain connected and count TLS callbacks and route events separately. |
| [PR #10229](https://github.com/opnsense/core/pull/10229) · open | The proposed DNS registration feature [changes the hooks](https://github.com/opnsense/core/pull/10229/files) `learn-address`, `client-connect` and `client-disconnect`. The [related issue #10228](https://github.com/opnsense/core/issues/10228#issuecomment-4346025646) was closed as not planned. A maintainer noted how fragile `learn-address` can be and referenced PR #9843. | If the DNS changes land, verify that all four variants preserve DNS notifications even when alias updates are disabled. |

### Closed reports and merged fixes

| References | Status and contribution | Test implications |
|---|---|---|
| [Issue #6312](https://github.com/opnsense/core/issues/6312) and [PR #6367](https://github.com/opnsense/core/pull/6367) | Implemented in March 2023. Introduced OpenVPN group aliases and event-driven updates. | Check virtual addresses per group across multiple servers. |
| [Issue #6976](https://github.com/opnsense/core/issues/6976) | Closed as not planned. CPU spikes and packet loss were reported in 2023. A maintainer already considered [an opt-out](https://github.com/opnsense/core/issues/6976#issuecomment-1794936737). | This report predates event batching. Compare both Python versions to isolate the effect of batching. |
| [Targeted alias optimization](https://github.com/opnsense/core/commit/df17f3ce819c498bec819e1d8d9ed63e2cb84f60) and [PR #9843](https://github.com/opnsense/core/pull/9843) | The first change reduces work per targeted refresh. The PR merged on 24 February 2026 batches requests [in the child process](https://github.com/opnsense/core/pull/9843#issuecomment-3953889218). | Count Python starts, forks and actual refreshes separately. B and C batch events before launching the refresh. |
| [Issue #10950](https://github.com/opnsense/core/issues/10950) and [PR #11454](https://github.com/opnsense/core/pull/11454) | Merged on 15 December 2026 and included in the baseline. A targeted update must empty the PF table when its last member leaves. | Inspect the live table after the last disconnect, then reassign the address to a user outside the group. |

### Other uses to preserve

- [#4885, closed](https://github.com/opnsense/core/issues/4885#issuecomment-813587903) discussed using `learn-address` to track users for firewall aliases as early as 2021 in a DNS discussion.
- [#6293, implemented](https://github.com/opnsense/core/issues/6293) covers deferred authentication. For D, check that client profiles and exit codes remain unchanged.
- [#7302, closed](https://github.com/opnsense/core/issues/7302#issuecomment-1981766224) reported several missing directives during a TAP test. Compare generated TUN and TAP configurations.
- [#10376, closed as not planned](https://github.com/opnsense/core/issues/10376#issuecomment-5757403040) describes a custom hook for routing across legacy instances. All four variants target MVC configuration generation.

## A — Per-server opt-out

[Branch `openvpn-learn-address-opt-out`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-opt-out) · [Diff `bf91e74ae`](https://github.com/patphobos/opnsense-core/commit/bf91e74ae)

The advanced **Disable group alias updates** checkbox lets administrators omit `learn-address` on a server. It is unchecked by default. Periodic refreshes still include all servers.

- **Benefits.** Removes per-route overhead on selected servers. Other installations retain existing behaviour. No new service or package.
- **Limitations.** No improvement while the hook remains active. Administrators must restore notifications before using group aliases. Applying the change may restart the instance.
- **Maintenance.** Three existing files must stay in sync, the XML model, form and PHP generator. The main operational risk is forgetting the setting when adding the first alias later.

Checking for aliases only during PHP configuration generation would miss changes made while OpenVPN is running. Applying aliases reloads the filter and its templates without regenerating the OpenVPN configuration. The first alias added that way could therefore receive no event notifications.

## B — Batching with a marker file

[Branch `openvpn-learn-address-file-marker`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-file-marker) · [Diff `fd1fbce2e`](https://github.com/patphobos/opnsense-core/commit/fd1fbce2e)

A short shell script creates a fixed marker in `/var/run`. A single Python process shared by all servers checks for it once a second. It removes the marker, waits two seconds and reads the alias configuration again. Events arriving during processing create a new marker for the next pass.

- **Benefits.** Batching continues under sustained traffic. No compilation is required. The watcher detects live alias changes and skips the refresh when it finds no active groups.
- **Limitations.** Each event still starts a shell and writes a file. The watcher wakes up even when idle. Under light load, expect roughly two to three seconds before the refresh starts, excluding lock contention and processing time.
- **Maintenance.** Two new scripts, their installation and process supervision through existing OPNsense facilities. Troubleshooting includes marker permissions and watcher failures.

## C — Native notification over a Unix socket

[Branch `openvpn-learn-address-native-unix-socket`](https://github.com/patphobos/opnsense-core/tree/openvpn-learn-address-native-unix-socket) · [Diff `a9857ce48`](https://github.com/patphobos/opnsense-core/commit/a9857ce48)

A small C program sends a non-blocking datagram to a private Unix socket. A Python worker waits for a notification, drains up to 128 additional messages already in the queue, then waits two seconds before refreshing.

- **Benefits.** Fastest measured variant retaining the hook. The synchronous path uses no interpreter. The worker avoids filesystem polling and detects live alias changes.
- **Limitations.** Each route still launches a program. A full queue or an unavailable worker can lose a notification. The helper deliberately returns success so OpenVPN can accept the route.
- **Maintenance.** Highest of the four variants. Requires building and distributing the binary, maintaining the Python service, managing socket permissions and testing recovery on FreeBSD.

B and C refresh active groups when the worker starts. The existing PF job also attempts a refresh every minute. Neither mechanism guarantees a maximum recovery time if the worker fails or the lock remains held.

## D — Refresh on connect and disconnect

[Branch `openvpn-group-aliases-on-connect-disconnect`](https://github.com/patphobos/opnsense-core/tree/openvpn-group-aliases-on-connect-disconnect) · [Diff `07b62d5c0`](https://github.com/patphobos/opnsense-core/commit/07b62d5c0)

Affected instances trigger refreshes from `client-connect` and `client-disconnect`. The existing Python script still waits for two seconds of silence. Profiles for clients without user authentication and PF state cleanup on disconnect keep their dedicated handlers.

- **Benefits.** No process launch per learned route, new files, new settings, persistent services or package build changes.
- **Limitations.** Correctness depends on when sessions appear in and disappear from `status 3`. A continuous stream of connections can postpone refreshes. Failure of the new `client-connect` hook could affect client admission.
- **Maintenance.** Two existing files. Most of the work lies in regression testing after OpenVPN changes, particularly client profiles, deferred authentication, abrupt disconnects and rapid address reuse.

## Supplementary synthetic measurements under WSL

One series of 60 consecutive calls per measured implementation, alternating `add`, `update` and `delete`. Timing covers the wall-clock duration of the synchronous process. The PF refresh was simulated. The C program was compiled for Linux with an isolated test socket.

| Implementation | Median | P95 | Maximum | Median reduction |
|---|---:|---:|---:|---:|
| Upstream Python with batching | 59.493 ms | 90.919 ms | 144.407 ms | Baseline |
| B · Shell | 3.198 ms | 3.909 ms | 4.201 ms | 94.6% |
| C · C program | 0.477 ms | 0.782 ms | 0.913 ms | 99.2% |

**With the hook disabled in A, and by design in D, there is no per-route callback to time.** These results do not quantify tunnel latency, total CPU load or how quickly live PF tables converge.

Local tests covered 48 PHP configuration combinations with simulated fields. Group calculations used two simulated servers, IPv4, IPv6, a repeated common name, last-member departure and address reassignment. With 36 events spaced 100 ms apart and an active group, B triggered three simulated refreshes and C triggered four. Both began processing before the event stream ended.

## Next steps in an isolated FreeBSD lab

Compare six configurations under the same conditions, repeating each scenario several times. Use two Python baselines, before and after [PR #9843](https://github.com/opnsense/core/pull/9843), then test A, B, C and D. For A, keep the hook enabled when group aliases are required.

| Scenario | Primary checks |
|---|---|
| No aliases, then all aliases disabled | Process count, CPU and memory at idle and under load |
| Add the first alias and disable the last while running | Existing and future sessions are reflected without forced reconnections |
| Routed traffic via `iroute` with periodic relearning | Actual hook calls, forks, throughput, packet loss and p50/p95/p99/max latency |
| Reconnection bursts, sustained traffic and concurrent PF locking | Time to convergence and processing of the final event |
| Two servers, multiple sessions, abrupt disconnect and address reuse | Match IPv4 and IPv6 addresses in `status 3` against `pfctl -t NOM_ALIAS -T show` |
| Client profiles, certificates only, local authentication, LDAP and RADIUS | Client admission, configuration and PF state cleanup |
| Worker failure and restart for B or C | Tunnel continuity and PF table recovery time |

**Decision criteria.** Adopt D only if tests confirm that the correct addresses enter and leave the tables without stale access, including when the last member disconnects. If per-route notifications remain necessary, evaluate B before taking on the build complexity of C. A remains the simplest choice for installations without group aliases.

---

This is an independent working document. Codex (OpenAI GPT-6) assisted with the prototypes, synthetic tests and drafting of this comparison. The prototypes still require validation on FreeBSD.
