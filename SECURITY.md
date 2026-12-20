# Mandatory pre-push security policy

This policy applies to every Git push by humans and agents, across sessions and projects that adopt it. Review the exact outgoing refs, commits and destination before each push.

- Consult the current applicable NIST, IETF, CISA and OWASP publications and advisories. Start with [NIST cryptography publications](https://csrc.nist.gov/publications), [NIST IR 8547](https://csrc.nist.gov/pubs/ir/8547/final), [IETF BCP 195 and its updates](https://www.rfc-editor.org/info/bcp195), [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog), [CISA quantum readiness guidance](https://content.govdelivery.com/accounts/USDHSCISA/bulletins/4284027) and [OWASP key management](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html). Record the versions and dates consulted, applicable vendor advisories and any coverage gaps.
- Verify the algorithms, key sizes, protocols, effective runtime settings, direct and transitive dependencies, and key generation, custody, rotation, revocation and disposal. Identify weak and deprecated uses. Record the evidence for any item judged inapplicable.
- Require post-quantum readiness and crypto agility. Inventory vulnerable public-key uses, identify long-lived secrets and signed artifacts, establish migration priorities and verify replaceable algorithms and compatible providers. Review applicable NIST standards and IETF protocol profiles before adoption. Use maintained cryptographic libraries and avoid custom primitives and unnecessary rewrites.
- Use SHA-256 or another currently recommended hash for integrity and digital signatures when authenticity is required. Use a trusted verification key and verify signatures before trusting the artifact.
- Review every outgoing commit and its metadata for credentials, personal information, private infrastructure and other material outside the destination's publication scope. Treat logs and review evidence as publication surfaces.
- Block unresolved critical or high findings unless the owner explicitly approves a scoped exception. Bind the approval to the finding, exact revisions, destination, expiry and compensating controls. The automated gate has no automatic exception switch.
- Report the exact scope, standards, checks, fixes, remaining findings and final pass or block. Keep detailed and sensitive evidence private. Update the policy and tools when standards, advisories or relevant deployment conditions change.

## Local and CI enforcement

Install Python 3.12+, maintained Git, Gitleaks 8.30.1 and uv 0.13.14. Review tool advisories before use. From a clean checkout, run `sh scripts/install-pre-push.sh` for each clone. Use Git Bash or the Git-provided hook shell on Windows. The installer preserves an existing hook and stops for deliberate integration if the repository already has a custom hook or an alternate hooks directory.

For each outgoing branch, place a public-safe review summary in the tip commit message using these trailers, one nonempty value each:

- `Security-Standards`
- `Security-Checks`
- `Security-Fixes`
- `Security-Remaining`
- `Security-Gate: pass`

Run the review again for every push and update the trailers when scope or results change. These trailers assert that a review occurred. Their presence is mechanical evidence only. Where identity must be independently authenticated, require verified signatures and an independent review through repository protections.

## Automated checks

The installed hook supports one branch at the checked-out tip and a single push URL on origin. Use a feature branch based on the current remote default branch for a new ref. An existing branch must advance from its advertised base. Direct updates to main, deletion, tags, shallow history, a dirty tree and empty ranges are blocked. Confirm the intended repository and branch independently before every push. Comparing a URL to local Git configuration does not authenticate the remote owner.

Both the hook and the required GitHub Actions `Security gate` call `scripts/security_gate.py`. For pull requests the base must be an ancestor of the exact event head. For protected main, use a two-parent merge whose first parent was the previous main and whose tree matches the reviewed second parent. The merged check still validates the second parent's review trailers.

- Check each outgoing commit's paths, file modes, UTF-8 blobs, identity fields and message, including deleted intermediate files and merge results. Scan the final checkout separately. Use GitHub no-reply email addresses. Check the merge author's [commit email settings](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) before merging. A hosted merge can add new metadata after PR checks. A post-merge alert cannot retract published information.
- Run Gitleaks on the outgoing history, including merge diffs, and separately on names and commit messages. Run Bandit on all Python sources in `src` and `scripts`. High findings, scan errors and missing coverage block the gate. Review lower-severity findings separately. Run zizmor on the permitted workflow offline with a medium severity threshold.
- Resolve all declared Python extras against the universal lock. Audit pins for every platform plus the pinned build backend. Reject findings, resolution drift, missing or skipped results and tool errors. Only pybars3 and pymeta3 currently require source distributions for resolution. Dependency versions alone do not verify artifact hashes or cover the entire toolchain.
- Run the [security evaluation](docs/SECURITY_EVAL.md). An empty group, failed test, skipped case or expected failure blocks the check.

## Enforcement limits

Keep the default branch protected with pull requests and the up-to-date `Security gate` required from GitHub Actions. Enable secret push protection and dependency alerts where supported. Review changes to workflow files, hooks, tests, approval rules and scanner versions independently. Both the local hook and the workflow execute code from the checkout. Use trusted local checkouts and disposable, least-privilege runners for untrusted revisions. Python environment isolation does not restrict operating-system access.

A local process can bypass a Git hook. Hosted checks start after upload and can protect merges when required. Never rely on them to prevent the first disclosure. Use manual review for destination, metadata, runtime cryptography, key management, migration readiness, deployment settings and risks beyond the scanners' coverage.

When onboarding other projects, adapt the publication rules, dependency inventory, tests and protected refs. Install and verify both failing and passing behavior in each clone and CI.
