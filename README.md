# SIOS Core

SIOS is a self-hosted Python service that helps you and your AI assistants
pick up work across sessions. Look up a past decision, check the original
record, and see what still needs doing.

[Quickstart](#try-it-locally) · [AI clients](#connect-an-assistant) · [Guides](#find-a-guide) · [Validation](docs/VALIDATION.md)

## Where does a decision go?

Suppose a venue changes the entrance for a workshop. Each part of SIOS
answers a different question.

| Question | Where to look | Example |
| --- | --- | --- |
| What changed? | **Memory** · dated evidence | On 6 May the venue confirmed the south entrance. |
| What's next? | **Missions** · current work | Update the map before sending invitations. |
| Which rule applies? | **Brain** · owner-approved guidance | Check venue details before publishing. |

The original records live in Markdown. SQLite tracks operations and receipts.
A fresh instance starts empty. You choose what to record and which clients
can access it. [How records and approvals work](docs/DOMAIN_BOUNDARIES.md)

## Try it locally

Use **Python 3.12 or newer** and a **macOS or Linux shell**. You'll create a
temporary instance, write one fictional note, then find it again. You don't
need an API key, a running server, or a search index.

For Windows or a permanent installation, see the [clean start guide](docs/CLEAN_START.md).
Standalone mode gives the local user administrative access. Use it only in
a trusted environment.

### 1. Install from source

Clone the repository or extract the ZIP from **Code → Download ZIP**.
In the folder containing `pyproject.toml`, run all three steps in the same
terminal. Check that `python3 --version` reports 3.12 or newer.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
sios --help
```

### 2. Start an empty instance

```sh
demo=$(mktemp -d)
cfg="$demo/instance.json"
sios --config "$cfg" setup \
  --mode standalone \
  --data-root "$demo/data" \
  --cache-root "$demo/cache"
sios --config "$cfg" health
```

Look for `"ok": true` and `"database": "ok"`. The configuration, data, and
cache all live under `$demo`, outside the source folder.

### 3. Write a note and find it again

```sh
note="$demo/venue.md"
printf '%s\n' \
  'South entrance, 6 May' > "$note"
request_id=$(sios new-request-id)
sios --config "$cfg" memory-write \
  --name venue --create \
  --file "$note" \
  --request-id "$request_id"

sios --config "$cfg" search \
  memory entrance
sios --config "$cfg" read \
  Memory/notes/venue.md
```

Search should find **`Memory/notes/venue.md`**. The last command
returns `South entrance, 6 May` and the same SHA-256 revision as the write.

> **Seeing `refresh_unavailable`?** This is expected in the demo. No optional
> index is configured. The `search` command reads the Markdown files directly.

To try again, repeat steps 2 and 3 for a fresh demo. To keep real records,
[create a permanent instance](docs/CLEAN_START.md#local-first-start) outside
the checkout. Your operating system may clear the temporary directory.

## Connect an assistant

For remote access, [set up a server and client](docs/FIRST_SLICE_DEPLOYMENT.md)
with TLS, a verified server identity, and only the permissions the client needs.

1. In the client environment, run `python -m pip install -e '.[agent]'` from the source folder.
2. In your assistant's Model Context Protocol (MCP) settings, choose **stdio**
   and launch `sios --config /path/to/client.json mcp`. Replace the example
   path with your private client configuration. The server's `/v1/rpc` URL
   is not an HTTP MCP endpoint.
3. Test with a fictional note before granting access to private records.

For a smaller tool set, see the [restricted Memory profile](docs/memory-client-profile.md).
The [skill templates](templates/skills/) describe workflows. They grant no
permissions and create no schedules.

## Find a guide

| I want to… | Start here |
| --- | --- |
| Resume a task or run a review | [Handoffs and routines](docs/ROUTINE_WORKFLOWS.md) · [Selective capture](docs/CONVERSATION_CAPTURE.md) |
| Search and check a source | [Local search screen](docs/EVIDENCE_SEARCH.md) · [Verified Memory search](docs/VERIFIED_MEMORY_SEARCH.md) |
| Add an optional index | [Basic Memory on macOS](docs/BASIC_MEMORY_100.md) · [Index diagnostics](docs/MEMORY_INDEX_DIAGNOSTICS.md) |
| Connect a Windows client | [Satellite setup](docs/SATELLITE_CLIENTS.md) · [Windows-to-Mac access](docs/WINDOWS_MAC_ACCESS.md) |
| Use Hindsight | [Check original sources](docs/HINDSIGHT_SOURCE_VERIFICATION.md) · [Experimental gateway and relay](docs/HINDSIGHT_GATEWAY_DRAFT.md) · [Administrator recovery](docs/HINDSIGHT_ADMIN_RECOVERY.md) |
| Enable an opt-in workflow | [Agent threads](docs/AGENT_THREADS_L0.md) · [Protected Mission completion](docs/PROTECTED_COMPLETION.md) |
| Check deployment assumptions | [QA report coverage](docs/QA_REPORT_COVERAGE.md) · [SQLite backup behavior](docs/BACKUP_WAL.md) |

The experimental Hindsight gateway shares one trust domain. Project tags
filter searches and provide no access control between users.

## Common questions

**Did my write fail if search returns nothing?** An optional index can lag.
Read the original note and check the receipt first. For a retry of the same
operation, keep the request ID and payload unchanged. For an edit, read the
current revision and use `--expected-revision` with a new request ID.

**Does SIOS save entire chats?** The selective capture tool receives one
reviewed claim at a time. It does not collect transcripts or screen the
text for secrets. Remove sensitive details before submitting a claim.

**Why does the source say `aios`?** The Python module retains that name for
compatibility. The package is `sios-core` and the command is `sios`. A new
installation requires no earlier AIOS instance.

## Project status and contributions

This is alpha software. The [validation report](docs/VALIDATION.md) lists
tested platforms and known failures in the retired [Factory suite](docs/FACTORY_USAGE.md).
Check the results for your intended setup before deploying.

Keep personal data, configuration, credentials, logs, backups, and review
artifacts outside the repository. Use fictional data in tests. Before pushing,
follow the [security policy](SECURITY.md), run `python3 scripts/check_public_repo.py`,
and scan the proposed files and full Git history for secrets.

[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
