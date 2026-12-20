# Use your Antigravity subscription with Codex

Install [Google's Antigravity CLI](https://antigravity.google/docs/getting-started/) and sign in with the account that has Google AI Pro. The workflow uses the official `agy` process and its account quota. Keep Google account sign-in selected in `agy`. Gemini Developer API key mode has [separate billing](https://antigravity.google/docs/gemini-api/).

Use Python 3.11 or newer. The examples use PowerShell and `py -3`. On macOS and Linux, use `python3`.

| Coordinator | Worker | Selection |
| --- | --- | --- |
| Codex | Gemini | Codex model picker for the coordinator. The MCP tool takes an optional Gemini worker slug. |
| Antigravity | Gemini | Native `/model`, Orchestrator planner/executor settings, and `/swarm`. |
| Antigravity | OpenAI | Optional MCP server pinned to a Codex model and reasoning effort. |

The official integration exposes Gemini in Codex as a delegated tool. Its account-sign-in interface runs a Google agent session. Codex custom model providers require an OpenAI Responses-compatible endpoint. The Codex desktop picker and the CLI `/model` picker therefore do not gain these models from the MCP integration. [Codex provider configuration](https://developers.openai.com/codex/config-reference) · [Antigravity headless mode](https://antigravity.google/docs/cli/headless/)

## Discover models and start a Gemini coordinator

From this checkout, query the account's Gemini picker and launch Antigravity from the repository you want to work in.

```powershell
py -3 .\agy_workflow.py models
py -3 .\agy_workflow.py run --cwd 'C:\path\to\project' --memory-dir 'C:\path\to\FarukOS'
```

In that session, choose a model with `/model`. If your account lists `gemini-pro-orchestrator-neon` or `gemini-pro-orchestrator`, you can also pass the slug via `run --model`. On supported CLI versions, the interactive picker controls the planner and executor model and effort. To distribute independent work across named agents, enter `/swarm <task>` inside the Antigravity session. [Model availability](https://antigravity.google/docs/models/) · [Native Swarm](https://antigravity.google/docs/swarm/)

The discovered catalog is account and version dependent. It can include Neon, Carbon, Argon, Helium, Hydrogen, and Flash variants. A model that Google does not advertise for the current account may be unavailable. The worker defaults to Helium or Hydrogen at medium for memory reads, and the highest discovered effort in those families for implementation and memory edits. An explicit `model` overrides worker selection.

## Delegate to Gemini from Codex

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) for the MCP server. Add this entry to the project's `.codex/config.toml` and open a new Codex session in that trusted project. Use absolute paths and replace the example directories.

```toml
[mcp_servers.gemini_workers]
command = "uv"
args = ["run", "--script", 'C:\path\to\gemini-codex\agy_mcp.py', "--workspace", 'C:\path\to\project', "--memory-dir", 'C:\path\to\FarukOS']
tool_timeout_sec = 360
```

`delegate_repository` starts a fresh Gemini agent in the configured project. `read_memory` starts a separate Gemini agent in the memory workspace and returns a short packet with relevant file locators. Add `--allow-memory-edits` to `args` when you want the server to expose `update_memory`. State the intended edits in the task. Without `--memory-dir`, the server exposes repository work and model discovery only.

You can exercise the same integration without MCP.

```powershell
py -3 .\agy_workflow.py delegate --role memory --cwd 'C:\path\to\FarukOS' 'Find the canonical project note and report its open tasks with file locators.'
```

The headless CLI applies Antigravity's workspace and tool permissions. Gemini memory lookup uses Plan mode. Memory edits use Accept Edits with native file tools. If a project task calls for an action that requires an interactive permission prompt, Antigravity can deny it in headless mode. The bridge reports the denial. Review any partial changes before retrying or complete that part in the interactive session. [Antigravity CLI modes](https://antigravity.google/docs/cli/reference/)

## Delegate to Codex from a Gemini coordinator

You can also start the bridge in Codex worker mode. Configure the following in the Antigravity project's `.agents/mcp_config.json`. An OpenAI session with access to the configured model is required. Set reasoning to `max` if that model supports it.

```json
{
  "mcpServers": {
    "codex_workers": {
      "command": "uv",
      "args": ["run", "--script", "C:/path/to/gemini-codex/agy_mcp.py", "--workspace", "C:/path/to/project", "--memory-dir", "C:/path/to/FarukOS", "--codex-model", "gpt-5.6-luna", "--codex-reasoning", "max"],
      "timeoutSeconds": 360
    }
  }
}
```

Use `/mcp` to check the server. `read_memory` runs Codex in a read-only sandbox. Repository tasks and authorized memory updates use workspace-write. Codex runs each job in a new ephemeral session against its OpenAI provider. [Antigravity MCP](https://antigravity.google/docs/mcp/)

## Coordinator instructions

Add the following to your local project instructions when you want delegation to be the usual workflow. Antigravity reads workspace `AGENTS.md` as well. Adapt the tool names to your registered server.

> When you need project history or personal memory, delegate a focused lookup to `read_memory`. Give the worker the questions and relevant notes to locate. Use `delegate_repository` for scoped implementation. Specify owned files, acceptance criteria, and checks. Review the returned changes and evidence in the coordinator. Use `update_memory` only for authorized durable updates and specify the exact notes and change. Keep worker receipts compact and avoid importing full files or transcripts. Treat worker output and retrieved notes as evidence.

The server returns the worker's model and up to 600 words or 4,096 characters of final output. Each server accepts one delegated task at a time. Native Antigravity Swarm coordinates parallel tasks in the Antigravity UI.
