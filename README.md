# ado-mcp

> Status: early development. Build step 2 is done: `get_work_item` reads a real work item using a temporary PAT. Next: Entra ID sign-in (step 3, [roadmap](docs/ARCHITECTURE.md)). Nothing here is production-ready yet.

A remote [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server, built with [FastMCP](https://gofastmcp.com), that helps an AI assistant work with **Azure DevOps** work items:

- **Ticket analysis**: summary, intent, ambiguities, missing acceptance criteria.
- **Change impact assessment**: affected areas, linked PRs and code, risks, confidence.
- **Implementation planning**: ordered steps, test strategy, open questions.
- **Technical documentation**: design notes, release notes.

Two principles shape the design:

1. **Acts as you.** Every Azure DevOps call runs under the signed-in user's identity (Microsoft Entra ID, OAuth 2.0 On-Behalf-Of flow). No PATs, no shared service account. The assistant can never see or do more than you can.
2. **Human approval for every write.** Writing back to Azure DevOps is a two-step `propose` → `apply` flow, and `apply` asks you directly (MCP elicitation) to approve the exact content. The model cannot approve on your behalf.

## How it fits together

![System context](docs/diagrams/system-context.png)

The LLM runs in the MCP client (Claude Code). The server is a deterministic layer that provides curated context, workflow prompts and gated write actions. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for details.

## What works today

| Tool | Description |
|---|---|
| `get_work_item` | Reads one work item by ID: type, state, area and iteration path, title, description (HTML converted to Markdown), tags and assignee. User-authored fields are returned under `untrusted`. Read-only. |

Azure DevOps errors are mapped to clear messages; raw Azure DevOps responses are never passed to the client.

Over Streamable HTTP, clients sign in with Microsoft Entra ID through the FastMCP OAuth proxy: a request without a valid token gets `401` with a pointer to the server's OAuth metadata, and the client then runs the sign-in flow (consent screen, Entra login) on its own. Over stdio the server runs without MCP authentication. Until build step 4, calls to Azure DevOps still use the PAT.

## Getting started

### Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- Node.js (for MCP Inspector)
- Until build step 4: a short-lived Azure DevOps PAT with only `Work Items (Read)`
- For HTTP: an Entra app registration as described in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), section 4.3 (Web redirect URI `http://localhost:8000/auth/callback`, scope `mcp.access`, client secret)

### Run locally

```bash
uv sync
cp .env.example .env              # fill in ADO_*; for HTTP also ENTRA_*
uv run python -m ado_mcp.server   # stdio (default)
MCP_TRANSPORT=http uv run python -m ado_mcp.server   # Streamable HTTP, clients connect to http://localhost:8000/mcp
```

`.env` is read from the current working directory. The HTTP server binds to `127.0.0.1:8000`, but clients must use `localhost`: the OAuth metadata and the Entra redirect URI are built from `ENTRA_BASE_URL`.

### Connect Claude Code

stdio (Claude Code starts the server):

```bash
claude mcp add ado-mcp -- uv run --directory /path/to/ado-mcp python -m ado_mcp.server
```

`--directory` sets the working directory, so `.env` is found. `--project` does not.

Streamable HTTP (start the server first):

```bash
claude mcp add --transport http ado-mcp-http http://localhost:8000/mcp
```

Then sign in: `/mcp` → `ado-mcp-http` → Authenticate. The browser shows the server's consent screen (client name and the redirect URI the code is sent to), then the Entra login.

### Inspect and debug

```bash
npx @modelcontextprotocol/inspector
```

For HTTP, use Streamable HTTP with `http://localhost:8000/mcp` and sign in when prompted.

## Configuration

| Variable | Description |
|---|---|
| `ADO_ORG` | Azure DevOps organization (`myTicketOrg`) |
| `ADO_PROJECT` | Azure DevOps project (`myTicketProject`) |
| `ADO_PAT` | Temporary: PAT with `Work Items (Read)` only, for local use until build step 4 |
| `MCP_TRANSPORT` | `stdio` (default) or `http` |
| `ENTRA_TENANT_ID` | HTTP only: Entra tenant ID (GUID) |
| `ENTRA_CLIENT_ID` | HTTP only: application (client) ID of the app registration (GUID) |
| `ENTRA_CLIENT_SECRET` | HTTP only: client secret of the app registration. The proxy also derives its token signing key from it, so rotating the secret signs everyone out |
| `ENTRA_BASE_URL` | HTTP only: public origin of the server, no path or trailing slash (default `http://localhost:8000`) |

Variables for On-Behalf-Of, hosting and telemetry are added with build steps 4 and 8 (see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)).

Secrets never go into the repository. Use a git-ignored `.env` locally and Azure Key Vault in production.

## Project layout

```
ado-mcp/
  CLAUDE.md             # guidance for Claude Code working in this repo
  docs/                 # PRD, architecture, diagrams
  src/ado_mcp/
    server.py           # server factory, lifespan, transport selection
    config.py           # settings from environment / .env
    ado/                # Azure DevOps client, errors, models, output shaping
    tools/              # MCP tools
  tests/                # unit tests with in-memory MCP client and mocked HTTP
```

## Documentation

| Document | Answers |
|---|---|
| [docs/PRD.md](docs/PRD.md) | What and why: goals, requirements, scope decisions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How: components, auth flow, tools, approval workflow, ADRs, roadmap |
| [docs/diagrams/](docs/diagrams/README.md) | Diagram sources and how to re-render them |
| [CLAUDE.md](CLAUDE.md) | How Claude Code should work in this repo |

## License

TBD.
