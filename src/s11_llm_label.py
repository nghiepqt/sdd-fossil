"""LLM labelling of the coding samples with codebook v1 (team decisions 2026-11-23).

Prompt versions: v1 = first task text; v2 = same frozen codebook, task text that restates Rules 4/4a and a schema
that makes the model quote the implementation lines and compute the shares before rating (see TASK_V2).

Design (see labels/llm/README.md):
- Reference labels: coder "tran" (T), chosen by the team after double coding showed low inter-coder agreement
  on the extents (results/numbers.json, section "double"). This choice is reported.
- Dev set: the 20 pilot items T coded with v1 (recheck 1 + recheck 2). The prompt is tuned on these only.
- Test set: the 200 double-coding items. Never tune on them. Agreement LLM-T, LLM-N and N-T is reported.
- Rest: the 517 llm_only items, labelled only with the frozen prompt after the test evaluation.

Input to the model: the spec text without the item header, without the Purpose section (Rule 1; also keeps
the model blind to the group) and with HTML comments replaced by a marker (Rule 4b). The system prompt is the
frozen codebook v1 text, read verbatim from labels/README.md, plus task instructions.

Providers:
- gemini (default; Google AI Studio API, key in GEMINI_API_KEY or GOOGLE_API_KEY, from the environment or
  from the git-ignored file .env at the project root): temperature 0, fixed
  seed, JSON output constrained by a JSON schema. Requests are sent one at a time under a requests-per-minute
  cap, with back-off on 429; an interrupted run (e.g. daily quota) is continued with --resume.
- anthropic (credentials from the environment): adaptive thinking, fixed effort, JSON schema output.
Every raw response is stored. A blocked or refused item is recorded as missing; no fallback to another model.

Usage:
  python s11_llm_label.py models                                   # Gemini models usable for generateContent
  python s11_llm_label.py run --split dev --model <gemini-model> [--rpm 5] [--dry-run]
  python s11_llm_label.py run --resume <run_id>                    # continue an interrupted run
  python s11_llm_label.py evaluate --run <run_id>                  # agreement with the human labels
  python s11_llm_label.py export --prompt v2 --splits dev          # inputs for the Colab notebook
  python s11_llm_label.py import --file labels/llm/colab/<outputs>.jsonl
Outputs: labels/llm/prompts/<prompt>.txt, labels/llm/runs/<run_id>/{manifest.json, raw/*.json, labels.csv}.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

from common import DERIVED, ROOT, connect, update_numbers

LABELS = ROOT / "labels"
LLM = LABELS / "llm"
SEED = 20261123
MAX_OUTPUT_TOKENS = 16000
REQUEST_TIMEOUT_S = 180
REFERENCE_CODER = "tran"
EXTENT = ["none", "incidental", "substantial", "dominant"]
COMPLETENESS = ["complete", "skeletal", "near_empty"]
RE_PURPOSE = re.compile(r"^##\s+Purpose\s*$.*?(?=^##\s|\Z)", re.M | re.S | re.I)
RE_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)

SCHEMA = {
    "type": "object",
    "properties": {
        "is_spec": {"type": "boolean"},
        "body_lines_estimate": {"type": "integer"},
        "requirement_lines_estimate": {"type": "integer"},
        "implementation_lines_estimate": {"type": "integer"},
        "implementation_dedicated_section": {"type": "boolean"},
        "requirements_extent": {"type": "string", "enum": EXTENT},
        "implementation_extent": {"type": "string", "enum": EXTENT},
        "body_completeness": {"type": "string", "enum": COMPLETENESS},
        "rationale": {"type": "string"},
    },
    "required": ["is_spec", "body_lines_estimate", "requirement_lines_estimate", "implementation_lines_estimate",
                 "implementation_dedicated_section", "requirements_extent", "implementation_extent",
                 "body_completeness", "rationale"],
    "additionalProperties": False,
}

TASK_V1 = """You are a careful annotator for an empirical software engineering study. You will label one OpenSpec
specification file at a time, following the codebook below exactly. The codebook is the only source of rules:
do not add rules of your own. Apply Rule 1 (ignore Purpose): the Purpose section has already been removed from
the text you see. HTML comments have been replaced by a marker line (Rule 4b): do not count them.

Procedure for each spec:
1. Decide is_spec.
2. Count (or estimate, for long specs) the body lines with content, as defined in Rule 3.
3. Classify each body line as requirement, implementation or neither (Rule 4, including Rules 4a and 4b),
   and estimate the number of requirement lines and implementation lines.
4. Note whether there is a dedicated implementation section (Rule 3).
5. Rate requirements_extent and implementation_extent with the Rule 3 thresholds, applying the floor rule.
6. Rate body_completeness with Rule 2.
7. In rationale, give 1-3 sentences naming the lines or sections that decided the two extents.

Return only the JSON object described by the output schema.

=== CODEBOOK V1 (frozen 2026-11-20) ===
"""

# v2 (2026-11-23): same frozen codebook, new task text and schema. On the dev set, v1 with Gemma 4 12B rated almost
# every spec implementation_extent = none, with the rationale "the body consists of SHALL statements and scenarios":
# the model classified lines by their form, not with Rule 4 / 4a. v2 restates those rules (no new rules) and makes
# the model quote the implementation lines and compute the shares before it rates the extents.
SCHEMA_V2 = {
    "type": "object",
    "properties": {
        "is_spec": {"type": "boolean"},
        "implementation_lines": {"type": "array", "items": {"type": "string"}},
        "body_lines_estimate": {"type": "integer"},
        "implementation_lines_estimate": {"type": "integer"},
        "requirement_lines_estimate": {"type": "integer"},
        "implementation_share_percent": {"type": "integer"},
        "requirement_share_percent": {"type": "integer"},
        "implementation_dedicated_section": {"type": "boolean"},
        "requirements_extent": {"type": "string", "enum": EXTENT},
        "implementation_extent": {"type": "string", "enum": EXTENT},
        "body_completeness": {"type": "string", "enum": COMPLETENESS},
        "rationale": {"type": "string"},
    },
    "required": ["is_spec", "implementation_lines", "body_lines_estimate", "implementation_lines_estimate",
                 "requirement_lines_estimate", "implementation_share_percent", "requirement_share_percent",
                 "implementation_dedicated_section", "requirements_extent", "implementation_extent",
                 "body_completeness", "rationale"],
    "additionalProperties": False,
}

TASK_V2 = """You are a careful annotator for an empirical software engineering study. You will label one OpenSpec
specification file at a time, following the codebook below exactly. The codebook is the only source of rules:
do not add rules of your own. Apply Rule 1 (ignore Purpose): the Purpose section has already been removed from
the text you see. HTML comments have been replaced by a marker line (Rule 4b): do not count them.

Classify every line by what it says, never by its form. A line is not a requirement because it uses SHALL or
MUST, because it is a WHEN, THEN or AND line of a scenario, or because it sits under a "### Requirement:" or
"#### Scenario:" heading. Almost every OpenSpec spec is written as SHALL statements and scenarios, so "the body
consists of SHALL statements and scenarios" is never, on its own, a reason to rate implementation_extent = none.
Each line, including SHALL and THEN lines, gets the Rule 4 table and the Rule 4a black-box test: could a tester
check this line without reading the code?

Reminders of what the codebook already says (Rule 4 and Rule 4a; these are not new rules). A line is usually
implementation when it:
- says what the code does with an internal class, function, method, hook, module, interface or service (calls
  it, registers it, injects it, stores something in its fields), rather than what a user or another system can
  observe;
- names source files, paths or directories, including test files;
- names database tables or columns, internal fields, or describes how or where data is stored;
- names a technology or library with no outside reason for it;
- belongs to a code block that is not example input or output;
- describes architecture, internal steps, wiring between components, plans, or coding conventions.
A line stays a requirement when a tester could check it from outside, even if it names a class (Rule 4a).
Endpoints, routes, CLI commands and flags, event names, UI text, request and response formats, and the public API
that a library offers to its users are requirements.

Procedure for each spec:
1. Decide is_spec.
2. Read the body line by line. In implementation_lines, quote every implementation line, shortened to at most
   12 words. If there are more than 40, quote 40 representative ones. Leave the list empty only if no line of
   the body is implementation.
3. Count (or estimate, for long specs) the body lines with content, as defined in Rule 3. Then count the
   implementation lines and the requirement lines. implementation_lines_estimate is at least the number of lines
   you quoted, and a quoted code block counts with all its lines.
4. implementation_share_percent = implementation lines / body lines x 100, rounded; the same for
   requirement_share_percent.
5. Note whether there is a dedicated implementation section (Rule 3).
6. Rate requirements_extent and implementation_extent from the shares with the Rule 3 thresholds, then apply the
   dedicated-section rule and the floor rule. The ratings must agree with your counts: none only if the count is
   0; incidental if the share is under 10% (or there is a single line) and there is no dedicated section;
   substantial if the share is 10-50% or there is a dedicated section; dominant if the share is over 50%.
7. Rate body_completeness with Rule 2.
8. In rationale, give 1-3 sentences naming the lines or sections that decided the two extents.

Return only the JSON object described by the output schema.

=== CODEBOOK V1 (frozen 2026-11-20) ===
"""

TASKS = {"v1": TASK_V1, "v2": TASK_V2}
SCHEMAS = {"v1": SCHEMA, "v2": SCHEMA_V2}


def schema_for(version):
    if version not in SCHEMAS:
        raise SystemExit(f"unknown prompt version {version}")
    return SCHEMAS[version]


# ----------------------------------------------------------------------------------------------- inputs

def codebook_text():
    """Codebook v1 verbatim from labels/README.md: from '## Codebook v1' up to '### Sheet format'."""
    text = (LABELS / "README.md").read_text(encoding="utf-8")
    start, end = text.index("## Codebook v1"), text.index("### Sheet format")
    return text[start:end].strip()


def system_prompt(version):
    if version not in TASKS:
        raise SystemExit(f"unknown prompt version {version}")
    prompt = TASKS[version] + codebook_text() + "\n"
    out = LLM / "prompts" / f"{version}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.read_text(encoding="utf-8") != prompt:
        raise SystemExit(f"{out} exists with different text: the codebook or task changed; use a new version")
    out.write_text(prompt, encoding="utf-8")
    return prompt


def prepare(text):
    """Strip the item header, remove the Purpose section, replace HTML comments by a marker."""
    if text.startswith("<!-- item "):
        text = text.split("\n", 1)[1]
    text = RE_PURPOSE.sub("[Purpose section removed (Rule 1)]\n\n", text)

    def marker(m):
        return f"[HTML comment removed: {m.group(0).count(chr(10)) + 1} line(s) (Rule 4b)]"
    return RE_HTML_COMMENT.sub(marker, text).strip()


def items(split):
    frame = pd.read_csv(LABELS / "sample_frame.csv", dtype=str).set_index("item_id")
    if split == "dev":
        ids = []
        for folder in ("recheck", "recheck2"):
            ids += pd.read_csv(LABELS / "pilot" / folder / "coding_sheet_TEMPLATE.csv", dtype=str).item_id.tolist()
        texts = {i: (LABELS / "pilot" / "specs" / f"{i}.md").read_text(encoding="utf-8") for i in sorted(ids)}
    elif split == "test":
        ids = frame.index[frame.split == "double"].tolist()
        texts = {i: (LABELS / "double" / "specs" / f"{i}.md").read_text(encoding="utf-8") for i in sorted(ids)}
    elif split == "rest":
        sub = frame[frame.split == "llm_only"]
        con = connect()
        content = dict(con.sql(f"""SELECT file_url_sha16, content FROM read_parquet('{DERIVED / "living_content.parquet"}')
            WHERE file_url_sha16 IN (SELECT unnest(?::VARCHAR[]))""", params=[sorted(sub.file_url_sha16)]).fetchall())
        texts = {i: content[sub.at[i, "file_url_sha16"]] for i in sorted(sub.index)}
    else:
        raise SystemExit(f"unknown split {split}")
    return {i: prepare(t) for i, t in texts.items()}


def user_message(text):
    return f"Label this spec.\n\n<spec>\n{text}\n</spec>"


# -------------------------------------------------------------------------------------------- providers

class Gemini:
    name = "gemini"

    def __init__(self, model):
        load_dotenv()
        from google import genai
        from google.genai import errors, types
        self.genai, self.types, self.errors = genai, types, errors
        # GEMINI_API_KEY or GOOGLE_API_KEY. A request that hangs (seen on overloaded free-tier models) is cut
        # after REQUEST_TIMEOUT_S and retried as a transient error instead of blocking the run for hours.
        self.client = genai.Client(http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_S * 1000))
        self.model = model

    def settings(self):
        return {"temperature": 0, "seed": SEED, "max_output_tokens": MAX_OUTPUT_TOKENS,
                "response_mime_type": "application/json", "response_json_schema": "SCHEMA (see s11)",
                "thinking": "model default"}

    def call(self, system, text, schema):
        """Normalized record, or raises RateLimited / TransientError."""
        cfg = self.types.GenerateContentConfig(
            system_instruction=system, temperature=0, seed=SEED, max_output_tokens=MAX_OUTPUT_TOKENS,
            response_mime_type="application/json", response_json_schema=schema)
        try:
            resp = self.client.models.generate_content(model=self.model, contents=user_message(text), config=cfg)
        except self.errors.ClientError as e:
            if e.code == 429:
                raise RateLimited(str(e))
            if e.code in (401, 402, 403):   # bad key, no credit, no access: stop the whole run
                raise FatalError(str(e))
            return {"status": f"client_error_{e.code}", "error": str(e)}
        except self.errors.ServerError as e:
            raise TransientError(str(e))
        except Exception as e:   # transport timeouts / dropped connections (httpx2, aiohttp, ...)
            if any(k in type(e).__name__ for k in ("Timeout", "Connect", "Network", "Disconnect", "Protocol")):
                raise TransientError(f"{type(e).__name__}: {e}")
            raise
        raw = resp.model_dump(mode="json", exclude={"sdk_http_response"}, exclude_none=True)
        finish = resp.candidates[0].finish_reason.name if resp.candidates and resp.candidates[0].finish_reason else None
        rec = {"model_version": resp.model_version, "finish_reason": finish, "raw": raw,
               "usage": raw.get("usage_metadata")}
        if not resp.candidates:
            rec["status"] = "blocked_prompt"
        elif finish == "MAX_TOKENS":
            rec["status"] = "max_tokens"
        elif finish not in ("STOP", None):
            rec["status"] = f"finish_{finish.lower()}"
        else:
            rec["text"] = resp.text
            rec["status"] = "ok"
        return rec

    def list_models(self):
        for m in self.client.models.list():
            if "generateContent" in (m.supported_actions or []):
                print(f"{m.name:<45} in {m.input_token_limit}  out {m.output_token_limit}  {m.display_name}")


class Anthropic:
    name = "anthropic"

    def __init__(self, model, effort="high"):
        import anthropic
        self.anthropic, self.client, self.model, self.effort = anthropic, anthropic.Anthropic(), model, effort

    def settings(self):
        return {"effort": self.effort, "thinking": "adaptive (model default)", "max_tokens": MAX_OUTPUT_TOKENS,
                "temperature": "not settable", "fallbacks": "none"}

    def call(self, system, text, schema):
        try:
            msg = self.client.messages.create(
                model=self.model, max_tokens=MAX_OUTPUT_TOKENS,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
                messages=[{"role": "user", "content": user_message(text)}])
        except self.anthropic.RateLimitError as e:
            raise RateLimited(str(e))
        except self.anthropic.APIStatusError as e:
            if e.status_code >= 500:
                raise TransientError(str(e))
            return {"status": f"client_error_{e.status_code}", "error": str(e)}
        except self.anthropic.APIConnectionError as e:
            raise TransientError(str(e))
        raw = msg.to_dict()
        rec = {"model_version": msg.model, "finish_reason": msg.stop_reason, "raw": raw, "usage": raw.get("usage"),
               "request_id": msg._request_id}
        if msg.stop_reason in ("refusal", "max_tokens"):
            rec["status"] = msg.stop_reason
        else:
            rec["text"] = next((b.text for b in msg.content if b.type == "text"), None)
            rec["status"] = "ok"
        return rec


class RateLimited(Exception):
    pass


class TransientError(Exception):
    pass


class FatalError(Exception):
    pass


def load_dotenv():
    """Read KEY=VALUE lines from the project's .env (git-ignored) into os.environ, without overriding."""
    import os
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip().removeprefix("export ").strip(), value.strip().strip('"').strip("'"))


def make_provider(provider, model, effort):
    return Gemini(model) if provider == "gemini" else Anthropic(model, effort)


# -------------------------------------------------------------------------------------------------- run

def parse(rec):
    if rec.get("status") != "ok":
        return None, rec.get("status", "error")
    try:
        return json.loads(rec["text"]), "ok"
    except (TypeError, json.JSONDecodeError):
        return None, "invalid_json"


def write_labels(run_dir):
    rows = []
    for p in sorted((run_dir / "raw").glob("*.json")):
        rec = json.loads(p.read_text())
        lab, status = parse(rec)
        lab = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in (lab or {}).items()}
        rows.append({"item_id": p.stem, "status": status, "model_version": rec.get("model_version"), **lab})
    df = pd.DataFrame(rows)
    df.to_csv(run_dir / "labels.csv", index=False)
    return df


def run(args):
    if args.resume:
        run_dir = LLM / "runs" / args.resume
        manifest = json.loads((run_dir / "manifest.json").read_text())
        args.split, args.prompt, args.provider = manifest["split"], manifest["prompt"], manifest["provider"]
        args.model, args.effort = manifest["model"], manifest.get("settings", {}).get("effort", args.effort)
    if not args.model:
        raise SystemExit("--model is required (see: python s11_llm_label.py models)")
    system = system_prompt(args.prompt)
    texts = items(args.split)
    if not args.resume:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_id = f"{args.split}_{args.prompt}_{args.provider}_{re.sub(r'[^A-Za-z0-9.-]', '-', args.model)}_{stamp}"
        run_dir = LLM / "runs" / run_id
        manifest = {"run_id": run_id, "split": args.split, "prompt": args.prompt,
                    "prompt_sha256": hashlib.sha256(system.encode()).hexdigest(), "provider": args.provider,
                    "model": args.model, "started_utc": stamp, "n_items": len(texts), "items": sorted(texts),
                    "approx_input_tokens": int(sum(len(t) for t in texts.values()) / 3.5
                                               + len(texts) * len(system) / 3.5)}
    if args.dry_run:
        print(json.dumps({k: v for k, v in manifest.items() if k != "items"}, indent=1))
        first = sorted(texts)[0]
        print(f"\n--- user message for {first} (first 1200 chars) ---\n{user_message(texts[first])[:1200]}")
        return
    prov = make_provider(args.provider, args.model, args.effort)
    manifest["settings"] = prov.settings()
    if prov.name == "gemini":
        manifest["sdk"] = f"google-genai {prov.genai.__version__}"
    else:
        manifest["sdk"] = f"anthropic {prov.anthropic.__version__}"
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))

    done = {p.stem for p in (run_dir / "raw").glob("*.json") if json.loads(p.read_text()).get("status") == "ok"}
    todo = [i for i in sorted(texts) if i not in done]
    print(f"run {run_dir.name}: {len(done)} done, {len(todo)} to do, max {args.rpm} requests/min", file=sys.stderr)
    gap = 60.0 / args.rpm
    last = 0.0
    for n, item in enumerate(todo, 1):
        for attempt in range(6):
            time.sleep(max(0.0, last + gap - time.time()))
            last = time.time()
            try:
                rec = prov.call(system, texts[item], schema_for(args.prompt))
                break
            except FatalError as e:
                write_labels(run_dir)
                raise SystemExit(f"\nstopped at {item}: {str(e)[:400]}")
            except (RateLimited, TransientError) as e:
                if isinstance(e, RateLimited) and "PerDay" in str(e):   # daily quota: no point waiting
                    write_labels(run_dir)
                    raise SystemExit(f"\nstopped at {item}: daily quota exhausted ({str(e)[:600]}). "
                                     f"Continue later with: python s11_llm_label.py run --resume {run_dir.name}")
                wait = min(60 * 2 ** attempt, 900)
                print(f"\n{item}: {type(e).__name__}, waiting {wait}s ({e.__str__()[:400]})", file=sys.stderr)
                time.sleep(wait)
        else:
            write_labels(run_dir)
            raise SystemExit(f"\nstopped at {item} after repeated rate limits (daily quota?). "
                             f"Continue later with: python s11_llm_label.py run --resume {run_dir.name}")
        rec["item_id"] = item
        rec["called_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (run_dir / "raw" / f"{item}.json").write_text(json.dumps(rec, indent=1, default=str))
        print(f"\r{n}/{len(todo)} {item} {rec['status']:<12}", end="", file=sys.stderr)
    df = write_labels(run_dir)
    print(f"\nrun {run_dir.name}: {df.status.value_counts().to_dict()}")


# ------------------------------------------------------------------------------- offline (Colab) runs

COLAB = LLM / "colab"
SPLIT_ORDER = ("dev", "test", "rest")


def export(args):
    """Write every item of the given splits, plus the system prompt and schema, to one JSONL file that the
    Colab notebook (labels/llm/colab/label_ollama.ipynb) labels with an open-weight model."""
    system = system_prompt(args.prompt)
    out = COLAB / f"inputs_{args.prompt}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("w", encoding="utf-8") as f:
        f.write(json.dumps({"kind": "header", "prompt": args.prompt,
                            "prompt_sha256": hashlib.sha256(system.encode()).hexdigest(), "system": system,
                            "schema": schema_for(args.prompt), "seed": SEED, "max_output_tokens": MAX_OUTPUT_TOKENS,
                            "exported_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}) + "\n")
        for split in args.splits:
            for item, text in sorted(items(split).items()):
                f.write(json.dumps({"kind": "item", "split": split, "item_id": item,
                                    "user": user_message(text)}, ensure_ascii=False) + "\n")
                n += 1
    print(f"{out.relative_to(ROOT)}: {n} items ({', '.join(args.splits)}), "
          f"{out.stat().st_size / 1e6:.1f} MB, prompt sha256 {hashlib.sha256(system.encode()).hexdigest()[:12]}")


def import_outputs(args):
    """Turn the notebook's outputs JSONL into one run folder per split (same layout as `run`), so that
    `evaluate` works unchanged. Items without an ok output are kept with their status."""
    path = Path(args.file)
    lines = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    headers = [l for l in lines if l.get("kind") == "header"]
    outs = {}
    for l in lines:
        if l.get("kind") == "output":
            # a later output for the same item (a retry) replaces an earlier failed one
            if l["item_id"] not in outs or outs[l["item_id"]]["status"] != "ok":
                outs[l["item_id"]] = l
    if not headers:
        raise SystemExit(f"{path}: no header line")
    h = headers[0]
    if any(x.get("model_digest") != h.get("model_digest") or x.get("prompt_sha256") != h.get("prompt_sha256")
           for x in headers[1:]):
        raise SystemExit(f"{path}: sessions used different models or prompts; split the file first")
    system = system_prompt(h["prompt"])
    if hashlib.sha256(system.encode()).hexdigest() != h["prompt_sha256"]:
        raise SystemExit("prompt in the outputs differs from the local prompt file: re-export and re-run")
    model = h["model"]
    think = (h.get("options") or {}).get("think", False)
    think_tag = "" if think is False else ("_think" if think is True else f"_think-{think}")
    stamp = h["started_utc"].replace("-", "").replace(":", "").split("+")[0].split(".")[0] + "Z"
    for split in SPLIT_ORDER:
        recs = {i: r for i, r in outs.items() if r["split"] == split}
        if not recs:
            continue
        run_id = f"{split}_{h['prompt']}_{h['runtime']}_{re.sub(r'[^A-Za-z0-9.-]', '-', model)}{think_tag}_{stamp}"
        run_dir = LLM / "runs" / run_id
        (run_dir / "raw").mkdir(parents=True, exist_ok=True)
        expected = sorted(items(split)) if split != "rest" or args.check_rest else sorted(recs)
        manifest = {"run_id": run_id, "split": split, "prompt": h["prompt"], "prompt_sha256": h["prompt_sha256"],
                    "provider": h["runtime"], "model": model, "model_digest": h.get("model_digest"),
                    "started_utc": h["started_utc"], "n_items": len(expected), "items": expected,
                    "settings": h.get("options"), "sdk": h.get("runtime_version"), "hardware": h.get("gpu"),
                    "imported_from": path.name, "sessions": len(headers)}
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
        for i, r in recs.items():
            rec = {k: r.get(k) for k in ("status", "text", "thinking", "finish_reason", "usage", "called_utc",
                                         "error", "raw")}
            rec.update({"item_id": i, "model_version": f"{model}@{(h.get('model_digest') or '')[:12]}"})
            (run_dir / "raw" / f"{i}.json").write_text(json.dumps(rec, indent=1))
        df = write_labels(run_dir)
        missing = sorted(set(expected) - set(recs))
        print(f"{run_id}: {df.status.value_counts().to_dict()}" + (f", {len(missing)} not labelled" if missing else ""))


# --------------------------------------------------------------------------------------------- evaluate

def evaluate(args):
    from s10_double_agreement import gwet_ac1, kappa
    run_dir = LLM / "runs" / args.run
    manifest = json.loads((run_dir / "manifest.json").read_text())
    llm = pd.read_csv(run_dir / "labels.csv", dtype=str).set_index("item_id")
    llm = llm[llm.status == "ok"]
    if manifest["split"] == "dev":
        names = {"T": "tran", "tran": "tran", "nghiep": "nghiep", "N": "nghiep"}
        refs = {}
        for folder in ("recheck", "recheck2"):
            for p in (LABELS / "pilot" / folder).glob("coding_sheet_*.csv"):
                coder = names.get(p.stem.replace("coding_sheet_", ""))
                if coder:
                    d = pd.read_csv(p, dtype=str).set_index("item_id")
                    refs[coder] = pd.concat([refs[coder], d]) if coder in refs else d
    elif manifest["split"] == "test":
        refs = {c: pd.read_csv(LABELS / "double" / f"coding_sheet_{c}.csv", dtype=str).set_index("item_id")
                for c in ("tran", "nghiep")}
    else:
        raise SystemExit("the rest split has no human labels to evaluate against")
    cats = {"requirements_extent": EXTENT, "implementation_extent": EXTENT, "body_completeness": COMPLETENESS}
    pairs = {"llm_vs_tran": (llm, refs["tran"]), "llm_vs_nghiep": (llm, refs["nghiep"]),
             "nghiep_vs_tran": (refs["nghiep"], refs["tran"])}
    out = {"run": args.run, "split": manifest["split"], "prompt": manifest["prompt"],
           "provider": manifest["provider"], "model": manifest["model"], "reference_coder": REFERENCE_CODER,
           "n_ok": int(len(llm)), "n_items": manifest["n_items"], "pairs": {}}
    for name, (x, y) in pairs.items():
        common = sorted(set(x.index) & set(y.index))
        out["pairs"][name] = {"n": len(common)}
        for f, c in cats.items():
            a, b = x.loc[common, f].str.lower(), y.loc[common, f].str.lower()
            rec = {"agreement": float((a == b).mean()), "kappa": kappa(a, b, c), "ac1": gwet_ac1(a, b, c)}
            if c is EXTENT:
                rec["kappa_linear"] = kappa(a, b, c, weighted=True)
            if name == "llm_vs_tran":
                rec["per_class"] = {k: {"precision": float(((a == k) & (b == k)).sum() / max((a == k).sum(), 1)),
                                        "recall": float(((a == k) & (b == k)).sum() / max((b == k).sum(), 1)),
                                        "support_reference": int((b == k).sum())} for k in c}
            out["pairs"][name][f] = rec
    update_numbers(f"llm_{manifest['split']}", out)
    fmt = lambda v: "  n/a" if v is None else f"{v:5.2f}"
    print(f"run {args.run} ({out['n_ok']}/{out['n_items']} ok)")
    for name, p in out["pairs"].items():
        for f in cats:
            r = p[f]
            print(f"{name:<15}{f:<23} n={p['n']:<4} agree {r['agreement']:4.0%}  kappa {fmt(r['kappa'])}"
                  f"  k_lin {fmt(r.get('kappa_linear'))}  AC1 {fmt(r['ac1'])}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("models")
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["dev", "test", "rest"])
    r.add_argument("--prompt", default="v1")
    r.add_argument("--provider", choices=["gemini", "anthropic"], default="gemini")
    r.add_argument("--model")
    r.add_argument("--effort", default="high", help="anthropic only")
    r.add_argument("--rpm", type=float, default=5, help="max requests per minute")
    r.add_argument("--resume", help="run_id of an interrupted run")
    r.add_argument("--dry-run", action="store_true")
    e = sub.add_parser("evaluate")
    e.add_argument("--run", required=True)
    x = sub.add_parser("export", help="write inputs for the Colab notebook")
    x.add_argument("--prompt", default="v1")
    x.add_argument("--splits", nargs="+", choices=SPLIT_ORDER, default=list(SPLIT_ORDER))
    m = sub.add_parser("import", help="read the Colab notebook's outputs into run folders")
    m.add_argument("--file", required=True)
    m.add_argument("--check-rest", action="store_true", help="also list unlabelled rest items (slow)")
    args = ap.parse_args()
    if args.cmd == "models":
        Gemini(None).list_models()
    elif args.cmd == "export":
        export(args)
    elif args.cmd == "import":
        import_outputs(args)
    elif args.cmd == "run":
        if not args.resume and not args.split:
            ap.error("--split is required unless --resume is given")
        run(args)
    else:
        evaluate(args)


if __name__ == "__main__":
    main()
