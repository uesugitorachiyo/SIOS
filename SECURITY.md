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

Install Python 3.12+, Git, Gitleaks and uv. From a clean checkout, run `sh scripts/install-pre-push.sh` for each clone. Use Git Bash or the Git-provided hook shell on Windows. The installer preserves an existing hook and stops for deliberate integration if the repository already has a custom hook or an alternate hooks directory.

For each outgoing branch, place a public-safe review summary in the tip commit message using these trailers, one nonempty value each:

- `Security-Standards`
- `Security-Checks`
- `Security-Fixes`
- `Security-Remaining`
- `Security-Gate: pass`

Run the review again for every push and update the trailers when scope or results change. These trailers assert that a review occurred. Their presence is mechanical evidence only. Where identity must be independently authenticated, require verified signatures and an independent review through repository protections.

The hook checks a clean checkout at the outgoing branch tip, the existing public-file allowlist, Gitleaks over the outgoing commit range, the review trailers, and dependency advisories. Its supported route is a single branch update to the configured origin, based on the current remote branch tip or, for a new branch, the current remote default branch. Other ref operations require an approved equivalent gate. CI reruns the scans for pull requests and pushes. Configure a protected default branch with a required pull request and the `Security gate` status check. Use Git hosting secret push protection where available. Local hooks can be bypassed by the process running Git. CI runs after the server accepts objects and protects merging when required, so private data must be blocked before upload.

When onboarding other projects, install the hook, adapt the public-file check to the project's publication rules, inventory all dependency profiles and configure protected refs. Verify both failing and passing behavior in the installed hook and CI.
