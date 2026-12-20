# Security evaluation

Run the required cases from the repository root with Python 3.12, Git, Gitleaks and uv.

~~~sh
python3 -B scripts/security_eval.py
~~~

The same command runs inside the push and PR gate. It installs the test dependencies into an isolated Python environment using the universal constraints. A cold cache needs package downloads. The fixtures use temporary local repositories, synthetic values, mock protocol messages and loopback HTTP. Some file tests require symbolic link creation. A platform without that capability must report an incomplete check.

| Group | Expected behavior |
| --- | --- |
| Push and review | Accept a reviewed branch and its matching merge. Reject ambiguous trailers, invalid refs, stale tips, different merge trees, missing build pins and incomplete advisory data. |
| Scan controls | Recognize a fictional secret and pass clean text. Reject broken scanner output, optional checks and incomplete test runs. |
| Publication | Accept ordinary files and no-reply attribution. Reject sensitive metadata, linked files and content removed before the final commit. |
| Access | Enforce caller identity, permission boundaries, protected writes and approval binding. |
| Evidence | Reject inconsistent, stale, altered and wrongly scoped evidence. |
| Cryptography | Accept an authenticated backup. Reject damaged ciphertext, an incorrect key and legacy database MD5 authentication. Confirm SCRAM-SHA-256 selection. |

The runner prints test method counts per group. Some methods have multiple subcases. Every required module must load at least one case. Failures, errors, skips and expected failures block the run. To diagnose a failure, rerun the affected module locally in the same dependency environment with verbose unittest output. Keep raw logs private.

For a complete local rehearsal, use a clean checkout with the review trailers described in [SECURITY.md](../SECURITY.md). Use full Git object IDs for a reviewed branch and its current base.

~~~sh
python3 -B scripts/security_gate.py ci "$base" "$head"
~~~

Use the installed hook's standard input interface to test proposed ref updates without sending objects. Verify an allowed feature update, a prohibited update, missing tools and the actual hosted required check separately. A green local run does not establish hosted protection, runtime identity, post-quantum negotiation, deployment safety or the absence of other defects. This evaluation exercises software behavior. It does not grade a model's independent judgment.
