# Codebook v2.0

**Frozen 2026-12-03.** The rules do not change after this date.

## Fields

| Field | Values |
|---|---|
| `is_spec` | `true` / `false`. False if the file is not a spec (empty template, unrelated file). If false, leave the other fields empty and give the reason in `note`. |
| `requirements_extent` | `none` / `incidental` / `substantial` / `dominant` |
| `implementation_extent` | same scale |
| `body_completeness` | `complete` / `skeletal` / `near_empty` |
| `note` | Free text: every hesitation. |

## Rule 1: what you read

- **Decide from the spec text only.** Do not open the repository, its README or other files. Everything you need is in the spec.
- **Skip the `## Purpose` section.** Do not count it in any extent and do not judge it for completeness.
- **Skip HTML comments** (`<!-- … -->`). They are not body lines.
- The **body** is everything else. A **body line** is a line with content: a paragraph line, a list item, a table row, or a line of a code block. A wrapped line belongs to the line before it. Headings, blank lines, horizontal rules (`---`), code fences, and table header and separator rows are not body lines.
- The number of body lines is given as `n_body_lines` in the sheet. Use it as the denominator of both shares.
- In the numbered version of a spec (`specs_numbered/`), every body line has a number. A line without a number is not a body line: it is skipped, or it continues the numbered line before it. Count with these numbers, and judge a numbered line together with its continuation lines.
- Specs may be written in any language. Apply the same rules.

## Rule 2: body completeness

| Value | Rule |
|---|---|
| `complete` | **Every** requirement has a body (at least one SHALL/MUST sentence or a description) **and** at least one scenario. |
| `skeletal` | At least one requirement has a body, but **at least one** requirement is title-only or has no scenario. |
| `near_empty` | No requirement has a body (only headings or titles). |

- A scenario counts if it has a `#### Scenario:` heading and at least one WHEN/THEN (or GIVEN/WHEN/THEN) line. A scenario heading with nothing under it does not count.
- If the spec uses another structure (no `### Requirement:` headings), apply the rule to its equivalent units (numbered requirements, user stories) and say so in `note`.

## Rule 3: two questions for every body line

Ask both questions for every body line. **They are independent.** A line can be yes to both, to one, or to neither.

**The form of a line never decides the answer.** SHALL, MUST, WHEN, THEN, or a position under a `### Requirement:` or `#### Scenario:` heading says nothing about either question. Judge only what the line says.

### Q1. Does the line state what the system must do or guarantee for its users?

Yes if the line states at least one of:
- a behaviour or result the system must produce ("SHALL display…", "SHALL return an error…");
- a constraint or quality the system must meet (security, performance, compatibility, a limit);
- an element of the interface that the spec offers to its users: a UI element or UI text, an endpoint or route, a CLI command or flag, an event name, a request, response or file format, a configuration file or setting that users edit, a file the system produces for users, a function or type that the spec presents to its users, or the content of a prompt the system sends to an LLM or agent;
- in a WHEN or GIVEN line, a user action, an interface element, or a situation that the line itself ties to users (see **WHEN and GIVEN lines**).

**Users** are whoever uses what the spec describes: end users, operators, client programs, or developers who call a library. Do not guess who they are from outside knowledge. Rely on what the spec says.

The next three rules say which elements are **interface elements**. An interface element makes the line Q1 yes and does not by itself make the line Q2 yes. Other elements on the same line are judged as usual, so the line can still be Q2 yes.

- **Developer tooling.** If the spec is about the project's own developer tooling, the developers are its users. The files, docs and commands that they edit or run are interface elements. Two things stay Q2: conventions about how source code is written (naming, class strings, layout of source files), and technologies chosen to build or run the system (Docker, nginx, EC2, Terraform, a CI service).
- **Endpoints.** An endpoint or route is an interface element, unless the spec itself says it is internal or private.
- **Libraries.** If the spec describes a library, package, SDK or client for callers, and shows a caller using a class or function directly, then that class or function, its arguments, and the types it returns to the caller are interface elements on every line of the spec. The word "export" is not needed. A caller is code outside the thing the spec describes. A call that the system makes to its own code, or to another library ("THEN the module SHALL call `f()`"), stays Q2. If the spec does not say it describes a library, package, SDK or client, this rule does not apply.

**WHEN and GIVEN lines.** Judge what the line describes:
- Q1 yes if it describes a user action, names an interface element, or describes a situation that the line itself ties to users: it names a user, the UI, a response, an output, or a caller.
- Q1 no if it only describes an internal state or event.

Judge Q2 as usual. A WHEN or GIVEN line that only describes an internal state and names no internal detail is neither.

No if the line only says how the system is built (Q2), or is neither (a reference, a link, a glossary entry, background prose with no obligation, an instruction about tests).

### Q2. Does the line contain detail about how the system is built inside?

Yes if the line contains at least one of:
- a named code element: function, method, class, module, internal service, hook, variable, or a field of an internal object;
- a source file or a source directory;
- a database table, a column, or where and how data is stored;
- a library, framework or runtime chosen for the implementation;
- architecture, wiring between components, internal steps, algorithms, or migration steps;
- a coding convention (naming, file layout, which class strings to use);
- a code block, unless it shows example input or output (a sample request, a CLI call, sample JSON).

Instructions about tests (what to test, test files, fakes or mocks) are **not** Q2. They are not Q1 either: such a line is neither.

**Exception: the spec presents it to users.** A named element is **not** Q2 when the spec itself presents it as part of the interface: "the library SHALL export `parse()`", "the `deploy` command", "the `config.yaml` file that users edit", "exposes a REST API", "runs as an MCP server". This includes the interface elements defined in Q1 under Developer tooling, Endpoints and Libraries. Only what the spec says counts. If neither this exception nor those rules apply and the spec does not present the element as offered to users, treat it as internal (Q2 yes).

**Exception: a technology with an outside reason.** A technology required by something outside the system ("MUST use X because the host only supports X", "the runtime supported by the platform") is a constraint: Q1 yes, Q2 no.

### When a line is both

Answer yes to both. Do not choose. A THEN line that states a visible result and also names the internal function that produces it is Q1 yes and Q2 yes.

## Rule 4: extent scale

- `requirements_extent` = share of body lines with **Q1 yes**.
- `implementation_extent` = share of body lines with **Q2 yes**.

Both shares use the same denominator: all body lines. A line that is yes to both counts in both extents. The two extents do not add up to 100%.

Decide by **share, not absolute count**, so that short and long specs are rated alike. An estimate is enough ("under a tenth, up to half, or more than half of the body?"). **Count the lines if your estimate is 5–15% or 40–60%**, using the line numbers. For very long specs, estimate per section.

| Level | Rule |
|---|---|
| `none` | 0 lines |
| `incidental` | more than 0 and under 10% of the body, **and** no dedicated section |
| `substantial` | 10–50% of the body (exactly 10% and exactly 50% included), **or** a dedicated section (below) even if under 10% |
| `dominant` | more than 50% of the body |

**Floor rule:** a single line is never more than `incidental`, whatever its share.

**Dedicated section.** It counts for an extent only if all three hold:
1. It is a real heading (`##`, `###`, …) chosen by the author.
2. It is **outside** the standard OpenSpec structure. `### Requirement:` and `#### Scenario:` headings never count.
3. It has **2 or more** body lines, and most of them are yes to that extent's question.

Examples that usually count for implementation: `## Data Model` listing tables and columns, `## Architecture`, `## Technical Design`, `## Implementation Notes`, `## File Structure` with a directory tree, `### Database Schema` with an SQL block. A `## Notes` section with the single line "uses Redis" does not count (one line).

## Examples

| Body line | Q1 | Q2 | Why |
|---|---|---|---|
| `- **AND** every Drive tool SHALL return a descriptive not-configured error directing the user to connect the account via the dashboard OAuth flow until the account is authorized` | yes | no | Visible result (an error message, a flow the user follows). No internal detail. |
| `- **AND** credentials MUST NOT be stored in plain text files` | yes | no | A security constraint. It forbids a storage choice without naming one. |
| `Agent detail pages SHALL expose runtime configuration through the Config tab's config.yaml editor and SHALL NOT provide a separate MCP-only editing tab.` | yes | no | UI behaviour. `config.yaml` is a file that users edit through the UI. |
| `- Export a default Plugin function conforming to OpenCode's Plugin type` | yes | no | The spec presents the function as exported: an interface element. |
| `- **AND** the plugin SHALL use the Bun-compatible SQLite runtime supported by OpenCode` | yes | no | The technology is required by the host platform (outside reason). |
| `- **THEN** localized "Project" and "Export" buttons SHALL be visible in the toolbar, rendered via t()` | yes | yes | Visible buttons and text (Q1). `t()` is an internal function (Q2). |
| `- **THEN** the module SHALL call resolve_google_credentials(store, caller="google_drive", account="work@gmail.com")` | no | yes | Only says which internal function is called. No visible result is stated. |
| `- **THEN** SHALL call useLink from react-aria with elementType: "a"` | no | yes | Names a library and the internal call. |
| `- **AND** playback handle SHALL be stored in this.activePlayback` | no | yes | Where an internal object stores its state. |
| `Jeder Button in web/src/ SHALL exakt einen der drei definierten Klassen-Strings verwenden.` | no | yes | A coding convention about source files ("every button in `web/src/` SHALL use exactly one of the three defined class strings"). |
| `**Migration**: Remove the isinstance(result, Followup) branch from src/shell/handlers/guest_request.py.` | no | yes | A code change step in a source file. |
| `The project SHALL maintain MCP server registrations in four config files: opencode.json, .agents/mcp.json, .claude/.mcp.json, and .codex/config.toml.` | yes | no | Developer tooling: files that developers edit. |
| `- **AND** Docker, nginx and PostgreSQL containers SHALL run on a single EC2 instance` | no | yes | Technologies chosen to run the system. |
| `- **THEN** the client SHALL call POST /api/git/worktree/init for the new checkout without user interaction` | yes | no | The endpoint is an interface element. No other internal detail. |
| `POST /api/orders SHALL be handled by OrderController` | yes | yes | The endpoint is an interface element (Q1). The controller is an internal class (Q2). |
| `- **WHEN** RequestsBackend().request(RequestConfig(url="https://httpbin.org/get", method="GET")) is called` | yes | no | In a spec that says it describes an HTTP client library. A caller uses the class and its argument type. Without such a statement: no / yes. |
| `- **THEN** NormalizedResponse is returned with status_code 200` | yes | no | Same spec: the type returned to the caller. Without such a statement: yes / yes (the status code is a visible result, the type is internal). |
| `- **WHEN** the user enables "Initialize on worktree" in Settings and saves from the Save Bar` | yes | no | WHEN line: a user action on the UI. |
| `- **WHEN** the GameCanvas component unmounts` | no | yes | WHEN line: an internal event (Q1 no) that names an internal component (Q2 yes). |
| `- **WHEN** the workspace creation DB write fails` | no | no | WHEN line: an internal event only. No named table, class or other internal detail. |
| `- **WHEN** a tool execution produces an error` | no | no | WHEN line: an internal event. The line does not say that users see the error. |
| `- **WHEN** the user submits a form with an invalid email` | yes | no | WHEN line: names a user and a user action. |
| `See contracts-api spec for current contract endpoints.` | no | no | A reference to another spec. |

## Decision steps for one spec

1. Decide `is_spec`. If false, stop.
2. Find the body (Rule 1).
3. For each body line, answer Q1 and Q2 (Rule 3).
4. Estimate the two shares and note any dedicated section. Rate both extents with Rule 4, then apply the floor rule.
5. Rate `body_completeness` (Rule 2).
6. Write every hesitation in `note`.
