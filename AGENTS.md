# SIOS repository instructions

Before every Git push, read [SECURITY.md](SECURITY.md), complete its mandatory review for the exact outgoing commits and destination, and use the enrolled pre-push hook. Stop when the review or any required check blocks the push. Report the checks, sources, fixes, remaining findings and decision.

When asked to prevent a mistake from recurring, or when the same mistake happens twice, prefer making it impossible by design or catching it with a type, lint rule, or test. Run the new check against the original failure input and show that it fails. Document decisions that require judgment, and report which safeguard you chose.
