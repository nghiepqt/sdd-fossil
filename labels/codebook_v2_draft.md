# Codebook v2 (DRAFT, not in use)

Draft for team review. Codebook v1 in `labels/README.md` stays the codebook in force until the team decides otherwise.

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
- an element of the interface that the spec offers to its users: a UI element or UI text, an endpoint or route, a CLI command or flag, an event name, a request, response or file format, a configuration file or setting that users edit, a file the system produces for users, a function or type that the spec presents to its users, or the content of a prompt the system sends to an LLM or agent.

**Users** are whoever uses what the spec describes: end users, operators, client programs, or developers who call a library. Do not guess who they are from outside knowledge. Rely on what the spec says.

- **Developer tooling.** If the spec is about the project's own developer tooling, the developers are its users: config files, docs and commands they edit or run are Q1 and not Q2. Conventions about how source code is written (naming, class strings, layout of source files) stay Q2.
- **Endpoints.** An endpoint or route is Q1 and not Q2, unless the spec itself says it is internal or private.
- **Libraries.** If a scenario's WHEN line has a caller use a class or function directly ("WHEN `Client().get(url)` is called"), and the spec describes a library, package, SDK or client for callers, that class or function is interface: Q1 and not Q2, even without the word "export". A call made inside the system ("THEN the module SHALL call `f()`") stays Q2.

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

**Exception: the spec presents it to users.** A named element is **not** Q2 when the spec itself presents it as part of the interface: "the library SHALL export `parse()`", "the `deploy` command", "the `config.yaml` file that users edit", "exposes a REST API", "runs as an MCP server". Only what the spec says counts. If the spec does not present the element as offered to users, treat it as internal (Q2 yes).

**Exception: a technology with an outside reason.** A technology required by something outside the system ("MUST use X because the host only supports X", "the runtime supported by the platform") is a constraint: Q1 yes, Q2 no.

### When a line is both

Answer yes to both. Do not choose. A THEN line that states a visible result and also names the internal function that produces it is Q1 yes and Q2 yes.

## Rule 4: extent scale

- `requirements_extent` = share of body lines with **Q1 yes**.
- `implementation_extent` = share of body lines with **Q2 yes**.

Both shares use the same denominator: all body lines. A line that is yes to both counts in both extents. The two extents do not add up to 100%.

Decide by **share, not absolute count**, so that short and long specs are rated alike. An estimate is enough ("under a tenth, up to half, or more than half of the body?"). **Count the lines if your estimate is 5–15% or 40–60%.** For very long specs, estimate per section.

| Level | Rule |
|---|---|
| `none` | 0 lines |
| `incidental` | more than 0 and under 10% of the body, **and** no dedicated section |
| `substantial` | 10–50% of the body, **or** a dedicated section (below) even if under 10% |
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
| `See contracts-api spec for current contract endpoints.` | no | no | A reference to another spec. |

## Decision steps for one spec

1. Decide `is_spec`. If false, stop.
2. Find the body (Rule 1).
3. For each body line, answer Q1 and Q2 (Rule 3).
4. Estimate the two shares and note any dedicated section. Rate both extents with Rule 4, then apply the floor rule.
5. Rate `body_completeness` (Rule 2).
6. Write every hesitation in `note`.
