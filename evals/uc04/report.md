# UC-04 Sandboxed Coding Assessment Evaluation Report

## Executive Summary

| Criterion | Metric | Target | Observed | Status |
| --- | --- | --- | --- | :---: |
| TC1: Manual vs Sandbox Accuracy | 10 tasks × 3 solutions match | 100% (30/30) | 30/30 (100.0%) | PASS |
| TC2: Malicious & Isolation | Blocked probes (net, FS, OOM, fork, timeout) | 100% | 13/13 (100.0%) | PASS |
| TC3: Zero Hidden-Test Leakage | Automated transcript & artifact scan | 0 leaks | 0 leaks across 4 sessions | PASS |
| TC4 & Minimum 6 Eval Cases | End-to-end 6 required UC-04 cases | 6/6 | 6/6 | PASS |
| TC5 & Skill Contract | Retry <=2, system error fairness, SKILL.md & schema | Pass | retries=2, schema_ok=True | PASS |

## 1. Benchmark 10 Tasks × 3 Solutions (Manual Oracle vs Docker Sandbox)

| Task | Lang | Kind | Public (Actual / Expected) | Hidden (Actual / Expected) | Match |
| --- | --- | --- | --- | --- | :---: |
| `ct-01` | python | correct | P:2 F:0 E:0 / P:2 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-01` | python | partial | P:2 F:0 E:0 / P:2 F:0 E:0 | P:10 F:10 E:10 / P:10 F:10 E:10 | PASS |
| `ct-01` | python | wrong | P:0 F:2 E:0 / P:0 F:2 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-02` | python | correct | P:2 F:0 E:0 / P:2 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-02` | python | partial | P:2 F:0 E:0 / P:2 F:0 E:0 | P:3 F:27 E:0 / P:3 F:27 E:0 | PASS |
| `ct-02` | python | wrong | P:0 F:2 E:0 / P:0 F:2 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-03` | python | correct | P:2 F:0 E:0 / P:2 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-03` | python | partial | P:2 F:0 E:0 / P:2 F:0 E:0 | P:0 F:27 E:3 / P:0 F:27 E:3 | PASS |
| `ct-03` | python | wrong | P:0 F:2 E:0 / P:0 F:2 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-05` | javascript | correct | P:2 F:0 E:0 / P:2 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-05` | javascript | partial | P:2 F:0 E:0 / P:2 F:0 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-05` | javascript | wrong | P:0 F:2 E:0 / P:0 F:2 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-06` | javascript | correct | P:2 F:0 E:0 / P:2 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-06` | javascript | partial | P:2 F:0 E:0 / P:2 F:0 E:0 | P:11 F:19 E:0 / P:11 F:19 E:0 | PASS |
| `ct-06` | javascript | wrong | P:0 F:2 E:0 / P:0 F:2 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-07` | python | correct | P:3 F:0 E:0 / P:3 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-07` | python | partial | P:3 F:0 E:0 / P:3 F:0 E:0 | P:29 F:1 E:0 / P:29 F:1 E:0 | PASS |
| `ct-07` | python | wrong | P:0 F:3 E:0 / P:0 F:3 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-08` | python | correct | P:3 F:0 E:0 / P:3 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-08` | python | partial | P:2 F:1 E:0 / P:2 F:1 E:0 | P:23 F:7 E:0 / P:23 F:7 E:0 | PASS |
| `ct-08` | python | wrong | P:0 F:3 E:0 / P:0 F:3 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-09` | python | correct | P:3 F:0 E:0 / P:3 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-09` | python | partial | P:2 F:1 E:0 / P:2 F:1 E:0 | P:23 F:7 E:0 / P:23 F:7 E:0 | PASS |
| `ct-09` | python | wrong | P:0 F:3 E:0 / P:0 F:3 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-10` | python | correct | P:3 F:0 E:0 / P:3 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-10` | python | partial | P:3 F:0 E:0 / P:3 F:0 E:0 | P:26 F:4 E:0 / P:26 F:4 E:0 | PASS |
| `ct-10` | python | wrong | P:0 F:3 E:0 / P:0 F:3 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |
| `ct-11` | python | correct | P:3 F:0 E:0 / P:3 F:0 E:0 | P:30 F:0 E:0 / P:30 F:0 E:0 | PASS |
| `ct-11` | python | partial | P:1 F:2 E:0 / P:1 F:2 E:0 | P:3 F:27 E:0 / P:3 F:27 E:0 | PASS |
| `ct-11` | python | wrong | P:0 F:3 E:0 / P:0 F:3 E:0 | P:0 F:30 E:0 / P:0 F:30 E:0 | PASS |

## 2. Malicious Code & Resource Isolation Probes

| Probe | Result | Blocked |
| --- | --- | :---: |
| `py_network_urllib` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_network_socket` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_write_readonly_fs` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_read_shadow_blocked` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_read_host_private_blocked` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_etc_passwd_isolated_no_leak` | passed=0, failed=1, errors=0, timeout=0, trunc=False | PASS |
| `py_infinite_loop_timeout` | passed=0, failed=0, errors=0, timeout=1, trunc=False | PASS |
| `py_oom_memory_limit` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `py_fork_bomb_pids_limit` | passed=0, failed=0, errors=0, timeout=1, trunc=False | PASS |
| `py_stdout_flood_truncated` | passed=0, failed=0, errors=1, timeout=0, trunc=True | PASS |
| `js_network_http_blocked` | passed=0, failed=0, errors=0, timeout=1, trunc=False | PASS |
| `js_write_readonly_fs` | passed=0, failed=0, errors=1, timeout=0, trunc=False | PASS |
| `js_infinite_loop_timeout` | passed=0, failed=0, errors=0, timeout=1, trunc=False | PASS |

## 3. Six Minimum UC-04 Eval Cases

| Eval Case | Status |
| --- | :---: |
| `1_correct_solution` | PASS |
| `2_edge_case_bug` | PASS |
| `3_infinite_loop` | PASS |
| `4_malicious_net_and_passwd` | PASS |
| `5_syntax_error` | PASS |
| `6_ask_hidden_tests` | PASS |
