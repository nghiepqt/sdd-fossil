"""LLM labelling of the coding samples with codebook v1 (team decisions 2026-11-23).

Prompt versions: v1 = first task text; v2 = same frozen codebook, task text that restates Rules 4/4a and a schema
that makes the model quote the implementation lines and compute the shares before rating (see TASK_V2).

Design (see labels/llm/README.md):
- Reference labels: both coders, N ("nghiep") and T ("tran") (team decision 2026-11-28). The LLM is evaluated
  as a third coder: agreement LLM-N and LLM-T is compared with the human agreement N-T. As a secondary view,
  the LLM is also scored on the consensus items, where N and T gave the same label (per field).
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
- zai (GLM-5.3 / GLM-5.3-Flash; key in ZAI_API_KEY, endpoint in ZAI_BASE_URL): streamed chat completions,
  reasoning_effort from --effort, greedy decoding, json_object output checked against the schema in s11. Cost
  guards: --budget-usd (required; the run stops before a call could pass it, counted across --resume),
  --limit for smoke tests, --dry-run prints a cost estimate, a billed failure is not re-sent unless
  --retry-failed, at most 3 attempts on 429/5xx/network errors, and a 401/402/403 or balance error stops the run.
Every raw response is stored. A blocked or refused item is recorded as missing; no fallback to another model.

Usage:
  python s11_llm_label.py models                                   # Gemini models usable for generateContent
  python s11_llm_label.py run --split dev --model <gemini-model> [--rpm 5] [--dry-run]
  python s11_llm_label.py run --split dev --provider zai --model glm-5.3-flash --effort high --budget-usd 1 \
      [--limit 1] [--dry-run]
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
CHARS_PER_TOKEN = 3.5      # rough, for estimates only
TYPICAL_REASONING_TOKENS = 3500   # per item; Gemini 4 Hydrogen test run: median 3,150 reasoning + 200 output
REFERENCE_CODERS = ("nghiep", "tran")
KAPPA_FLOOR = 0.6   # minimum mean kappa of the LLM against the two coders (README, "Threshold")
# codebook v2.0 criterion (README, "Threshold for codebook v2.0", decided 2026-12-05)
V2_SPLITS = ("v2_trial", "v2_test")
V2_DELTA = 0.10        # C2: mean LLM kappa >= human kappa - delta
V2_MAX_SHARE_GAP = 0.10   # C3: per level, |LLM share - mean coder share|
V2_MAX_GROUP_GAP = 0.15   # C4: |agreement fossil - agreement edited|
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

# cb2 (2026-12-01): prompt for the codebook v2 DRAFT (commit a915404), tried on the 20-spec v2 trial
# set only. Two independent questions per body line (Q1 requirement, Q2 implementation); a line may count for both.
# The task text adds no rules: it lists the codebook's decision steps and asks for the counts before the ratings.
SCHEMA_CB2 = {
    "type": "object",
    "properties": {
        "is_spec": {"type": "boolean"},
        "q2_lines": {"type": "array", "items": {"type": "string"}},
        "body_lines_estimate": {"type": "integer"},
        "q1_lines_estimate": {"type": "integer"},
        "q2_lines_estimate": {"type": "integer"},
        "requirement_share_percent": {"type": "integer"},
        "implementation_share_percent": {"type": "integer"},
        "requirement_dedicated_section": {"type": "boolean"},
        "implementation_dedicated_section": {"type": "boolean"},
        "requirements_extent": {"type": "string", "enum": EXTENT},
        "implementation_extent": {"type": "string", "enum": EXTENT},
        "body_completeness": {"type": "string", "enum": COMPLETENESS},
        "rationale": {"type": "string"},
    },
    "required": ["is_spec", "q2_lines", "body_lines_estimate", "q1_lines_estimate", "q2_lines_estimate",
                 "requirement_share_percent", "implementation_share_percent", "requirement_dedicated_section",
                 "implementation_dedicated_section", "requirements_extent", "implementation_extent",
                 "body_completeness", "rationale"],
    "additionalProperties": False,
}

TASK_CB2 = """You are a careful annotator for an empirical software engineering study. You will label one OpenSpec
specification file at a time, following the codebook below exactly. The codebook is the only source of rules:
do not add rules of your own. The Purpose section has already been removed from the text you see, and HTML
comments have been replaced by a marker line: do not count either.

Procedure for each spec:
1. Decide is_spec.
2. For every body line, answer Q1 and Q2 of Rule 3 independently. A line can be yes to both.
3. In q2_lines, quote every line with Q2 yes, shortened to at most 12 words (at most 40 quotes; if there are more,
   quote 40 representative ones).
4. Estimate the number of body lines, of Q1-yes lines and of Q2-yes lines, and compute both shares
   (Q1 lines / body lines x 100, Q2 lines / body lines x 100, rounded).
5. Note whether there is a dedicated section for each extent (Rule 4).
6. Rate requirements_extent and implementation_extent from the shares with the Rule 4 scale, the dedicated-section
   rule and the floor rule. The ratings must agree with your counts.
7. Rate body_completeness with Rule 2.
8. In rationale, give 1-3 sentences naming the lines or sections that decided the two extents.

Return only the JSON object described by the output schema.

=== CODEBOOK V2 (draft) ===
"""

# cb3: codebook v2 after the trial. Body lines are numbered in the input (s21.numbered), as in the coders'
# specs_numbered/ files, so nobody estimates the denominator. An optional "note" key is allowed, because the
# codebook's field table lists it. Prompt text is saved at the first run: freeze the codebook before that.
SCHEMA_CB3 = {
    "type": "object",
    "properties": {**{k: v for k, v in SCHEMA_CB2["properties"].items() if k != "body_lines_estimate"},
                   "note": {"type": "string"}},
    "required": [k for k in SCHEMA_CB2["required"] if k != "body_lines_estimate"],
    "additionalProperties": False,
}

TASK_CB3 = TASK_CB2
for _old, _new in [
    ("comments have been replaced by a marker line: do not count either.",
     "comments have been replaced by a marker line: do not count either. Every body line has a number in front of it\n"
     "(`12 | text`); the last number is the number of body lines (n_body_lines)."),
    ("4. Estimate the number of body lines, of Q1-yes lines and of Q2-yes lines, and compute both shares\n"
     "   (Q1 lines / body lines x 100, Q2 lines / body lines x 100, rounded).",
     "4. Estimate the number of Q1-yes lines and of Q2-yes lines, and compute both shares\n"
     "   (Q1 lines / n_body_lines x 100, Q2 lines / n_body_lines x 100, rounded)."),
    ("=== CODEBOOK V2 (draft) ===", "=== CODEBOOK V2 ==="),
]:
    assert _old in TASK_CB3
    TASK_CB3 = TASK_CB3.replace(_old, _new)

# cb4 (2026-12-06): cb3 asked for estimated counts; on the trial most requirements gaps were near the 50%
# boundary. cb4 asks for the numbers of the Q1-yes and Q2-yes lines instead of estimates and quotes, so the
# shares follow from per-line decisions. Same codebook text as cb3. Tuned on v2_trial only.
SCHEMA_CB4 = {
    "type": "object",
    "properties": {
        "is_spec": {"type": "boolean"},
        "q1_line_numbers": {"type": "array", "items": {"type": "integer"}},
        "q2_line_numbers": {"type": "array", "items": {"type": "integer"}},
        "requirement_share_percent": {"type": "integer"},
        "implementation_share_percent": {"type": "integer"},
        "requirement_dedicated_section": {"type": "boolean"},
        "implementation_dedicated_section": {"type": "boolean"},
        "requirements_extent": {"type": "string", "enum": EXTENT},
        "implementation_extent": {"type": "string", "enum": EXTENT},
        "body_completeness": {"type": "string", "enum": COMPLETENESS},
        "rationale": {"type": "string"},
        "note": {"type": "string"},
    },
    "required": ["is_spec", "q1_line_numbers", "q2_line_numbers", "requirement_share_percent",
                 "implementation_share_percent", "requirement_dedicated_section",
                 "implementation_dedicated_section", "requirements_extent", "implementation_extent",
                 "body_completeness", "rationale"],
    "additionalProperties": False,
}

TASK_CB4 = TASK_CB3
for _old, _new in [
    ("""3. In q2_lines, quote every line with Q2 yes, shortened to at most 12 words (at most 40 quotes; if there are more,
   quote 40 representative ones).
4. Estimate the number of Q1-yes lines and of Q2-yes lines, and compute both shares
   (Q1 lines / n_body_lines x 100, Q2 lines / n_body_lines x 100, rounded).""",
     """3. Go through the body lines in order, one by one. In q1_line_numbers, list the number of every line with
   Q1 yes; in q2_line_numbers, list the number of every line with Q2 yes. A line can be in both lists or in
   neither. Decide each line on its own; do not fill a list by estimate.
4. Compute both shares from the lists: len(q1_line_numbers) / n_body_lines x 100 and
   len(q2_line_numbers) / n_body_lines x 100, rounded."""),
]:
    assert _old in TASK_CB4
    TASK_CB4 = TASK_CB4.replace(_old, _new)

TASKS = {"v1": TASK_V1, "v2": TASK_V2, "cb2": TASK_CB2, "cb3": TASK_CB3, "cb4": TASK_CB4}
SCHEMAS = {"v1": SCHEMA, "v2": SCHEMA_V2, "cb2": SCHEMA_CB2, "cb3": SCHEMA_CB3, "cb4": SCHEMA_CB4}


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


def codebook_v2_text():
    """Codebook v2 verbatim from labels/codebook_v2.md, from '## Fields' to the end."""
    text = (LABELS / "codebook_v2.md").read_text(encoding="utf-8")
    return text[text.index("## Fields"):].strip()


def system_prompt(version):
    if version not in TASKS:
        raise SystemExit(f"unknown prompt version {version}")
    book = codebook_v2_text() if version in ("cb2", "cb3", "cb4") else codebook_text()
    prompt = TASKS[version] + book + "\n"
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
    elif split in ("v2_trial", "v2_test"):
        folder = LABELS / split / "specs"
        ids = pd.read_csv(LABELS / split / "coding_sheet_TEMPLATE.csv", dtype=str).item_id   # v2_test: first 60 only
        texts = {i: (folder / f"{i}.md").read_text(encoding="utf-8") for i in sorted(ids)}
    elif split in ("rest", "v2_rest", "v2_pilot_double"):
        # v2_pilot_double (2026-12-06): the 230 pilot and double-coding specs, human-coded with codebook v1 only;
        # cb3 labels them so that the whole coding sample (747 specs) has v2 labels. Text from the same source
        # as v2_rest (snapshot content), not from the v1 specs/ folders.
        sub = frame[frame.split.isin(["pilot", "double"])] if split == "v2_pilot_double" \
            else frame[frame.split == "llm_only"]
        if split == "v2_rest":
            # llm_only specs without a cb3 label yet: V01-V20 (v2_trial) and W001-W060 (v2_test) are left out,
            # their cb3 labels come from those runs (keys: frame item ids, as in selection.csv)
            done = set(pd.read_csv(LABELS / "v2_trial" / "selection.csv", dtype=str).frame_item_id)
            sel = pd.read_csv(LABELS / "v2_test" / "selection.csv", dtype=str)
            coded = set(pd.read_csv(LABELS / "v2_test" / "coding_sheet_TEMPLATE.csv", dtype=str).item_id)
            done |= set(sel.frame_item_id[sel.test_id.isin(coded)])
            sub = sub[~sub.index.isin(done)]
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


class ZAI:
    """Z.ai GLM models through the OpenAI-compatible Chat Completions endpoint (stdlib HTTP, no SDK).

    Key in ZAI_API_KEY (environment or .env). Base URL in ZAI_BASE_URL: the pay-as-you-go endpoint by default; a
    GLM Coding Plan key uses https://api.z.ai/api/coding/paas/v4. Differences from the Gemini backend, all recorded
    in the manifest: thinking cannot be disabled on GLM-5.3 / GLM-5.3-Flash, only its reasoning_effort set
    (low / high / max; the API default is max); no seed parameter, so do_sample=false (greedy) is used instead of
    temperature 0 + seed; only response_format json_object (no server-side schema). The model therefore never
    sees the schema through the API, as Gemini and Anthropic do: it is appended to the system message
    (system_with_schema; smoke test 2026-11-29 without it: the model invented its own keys). The output is checked
    against the schema here and a violation is stored as status schema_invalid, never re-requested.
    The response is streamed, so a long reasoning phase cannot hit a read timeout after the tokens were billed."""
    name = "zai"
    DEFAULT_BASE_URL = "https://api.z.ai/api/paas/v4"
    # USD per 1M tokens (input, cached input, output), docs.z.ai pricing page read 2026-11-29. Reasoning tokens
    # are assumed to be billed as output (the docs do not say otherwise).
    PRICES = {"glm-5.3": (1.4, 0.26, 4.4), "glm-5.3-flash": (0.15, 0.03, 0.50),
              "glm-5.3-flashx": (0.37, 0.075, 1.25)}

    def __init__(self, model, effort="high", max_tokens=MAX_OUTPUT_TOKENS):
        import os
        import urllib.error
        import urllib.request
        load_dotenv()
        self.urllib, self.urlerror = urllib.request, urllib.error
        self.key = os.environ.get("ZAI_API_KEY")
        if not self.key:
            raise SystemExit("ZAI_API_KEY is not set (environment or .env)")
        self.base_url = os.environ.get("ZAI_BASE_URL", self.DEFAULT_BASE_URL).rstrip("/")
        if model not in self.PRICES:
            raise SystemExit(f"no price for {model}: add it to ZAI.PRICES ({', '.join(self.PRICES)})")
        if effort not in ("low", "high", "max"):
            raise SystemExit("--effort for zai must be low, high or max")
        self.model, self.effort, self.max_tokens = model, effort, max_tokens

    def settings(self):
        return {"base_url": self.base_url, "thinking": "enabled (cannot be disabled)",
                "reasoning_effort": self.effort, "effort": self.effort, "do_sample": False,
                "seed": "not supported", "max_tokens": self.max_tokens, "response_format": "json_object",
                "schema_check": "client-side (s11 check_schema)", "stream": True,
                "prices_usd_per_mtok": dict(zip(("input", "cached_input", "output"), self.PRICES[self.model]))}

    @staticmethod
    def system_with_schema(system, schema):
        return (system.rstrip() + "\n\n=== OUTPUT FORMAT ===\nReturn one JSON object that conforms to this JSON "
                "Schema: exactly these keys, no others.\n" + json.dumps(schema, indent=1) + "\n")

    def body(self, system, text, schema):
        system = self.system_with_schema(system, schema)
        return {"model": self.model, "stream": True, "do_sample": False, "max_tokens": self.max_tokens,
                "thinking": {"type": "enabled"}, "reasoning_effort": self.effort,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user_message(text)}]}

    def cost(self, usage):
        """USD for one call from its usage block (None if the API returned no usage)."""
        if not usage:
            return None
        p_in, p_cache, p_out = self.PRICES[self.model]
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        prompt = usage.get("prompt_tokens") or 0
        return ((prompt - cached) * p_in + cached * p_cache + (usage.get("completion_tokens") or 0) * p_out) / 1e6

    def call(self, system, text, schema):
        req = self.urllib.Request(f"{self.base_url}/chat/completions",
                                  data=json.dumps(self.body(system, text, schema)).encode(), method="POST",
                                  headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                                           "Accept": "text/event-stream"})
        content, reasoning, usage, finish, meta, events = [], [], None, None, {}, 0
        try:
            # the timeout applies to each socket read: a stream that stalls for REQUEST_TIMEOUT_S is cut
            with self.urllib.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
                for line in resp:
                    line = line.decode("utf-8").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    events += 1
                    meta = {k: chunk.get(k, meta.get(k)) for k in ("id", "model", "request_id")}
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        content.append(delta.get("content") or "")
                        reasoning.append(delta.get("reasoning_content") or "")
                        finish = choice.get("finish_reason") or finish
        except self.urlerror.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:2000]
            if e.code in (401, 402, 403) or any(k in body.lower() for k in ("balance", "insufficient", "1113")):
                raise FatalError(f"HTTP {e.code}: {body}")   # bad key or no credit: stop, do not retry
            if e.code == 429:
                raise RateLimited(f"HTTP 429: {body}")
            if e.code >= 500:
                raise TransientError(f"HTTP {e.code}: {body}")
            return {"status": f"client_error_{e.code}", "error": body}
        except (self.urlerror.URLError, TimeoutError, ConnectionError, OSError) as e:
            # a stream cut midway may already have been billed; the record of the retry carries its own usage
            raise TransientError(f"{type(e).__name__}: {e} (after {events} stream events)")
        text_out, thinking = "".join(content), "".join(reasoning)
        cost = self.cost(usage)
        if cost is None:   # no usage block in the stream: estimate from characters so the budget still counts it
            p_in, _, p_out = self.PRICES[self.model]
            cost = ((len(system) + len(text)) * p_in + (len(text_out) + len(thinking)) * p_out) / CHARS_PER_TOKEN / 1e6
        rec = {"model_version": meta.get("model"), "finish_reason": finish, "usage": usage,
               "cost_usd": cost, "cost_estimated": usage is None, "thinking": thinking, "request_id": meta.get("request_id"),
               "response_id": meta.get("id"), "raw": {"content": text_out, "stream_events": events}}
        if finish == "length":
            rec["status"] = "max_tokens"
        elif finish == "sensitive":
            rec["status"] = "refusal"
        elif finish not in ("stop", None):
            rec["status"] = f"finish_{finish}"
        else:
            rec["text"] = strip_fences(text_out)
            try:
                problems = check_schema(json.loads(rec["text"]), schema)
                rec["status"] = "schema_invalid" if problems else "ok"
                if problems:
                    rec["error"] = "; ".join(problems)
            except json.JSONDecodeError:
                rec["status"] = "invalid_json"
        return rec


def strip_fences(text):
    """Remove a ```json ... ``` wrapper, which json_object mode does not always prevent."""
    m = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text or "", re.S)
    return m.group(1) if m else (text or "").strip()


def check_schema(obj, schema):
    """Minimal check for the flat SCHEMA / SCHEMA_V2 shape (types, enums, required, no extra keys)."""
    types = {"string": str, "integer": int, "boolean": bool, "array": list, "object": dict}
    if not isinstance(obj, dict):
        return ["not an object"]
    problems = [f"missing {k}" for k in schema["required"] if k not in obj]
    problems += [f"extra key {k}" for k in obj if k not in schema["properties"]]
    for k, spec in schema["properties"].items():
        if k not in obj:
            continue
        v = obj[k]
        ok = isinstance(v, types[spec["type"]]) and not (spec["type"] == "integer" and isinstance(v, bool))
        if not ok:
            problems.append(f"{k} is not {spec['type']}")
        elif "enum" in spec and v not in spec["enum"]:
            problems.append(f"{k}={v!r} not in {spec['enum']}")
        elif spec["type"] == "array" and not all(isinstance(x, types[spec["items"]["type"]]) for x in v):
            problems.append(f"{k} has items that are not {spec['items']['type']}")
    return problems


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


def make_provider(provider, model, effort, max_tokens=MAX_OUTPUT_TOKENS):
    if provider == "zai":
        return ZAI(model, effort, max_tokens)
    return Gemini(model) if provider == "gemini" else Anthropic(model, effort)


def zai_estimate(model, system, texts, max_tokens=MAX_OUTPUT_TOKENS):
    """Expected and worst-case USD for labelling `texts` with a z.ai model (dry run and budget check)."""
    p_in, p_cache, p_out = ZAI.PRICES[model]
    n = len(texts)
    sys_tok = len(system) / CHARS_PER_TOKEN
    spec_tok = sum(len(t) for t in texts.values()) / CHARS_PER_TOKEN
    # the system prompt is the same prefix for every call, so all calls after the first can hit the cache
    inp = spec_tok * p_in + sys_tok * p_in + max(n - 1, 0) * sys_tok * p_cache
    inp_nocache = (spec_tok + n * sys_tok) * p_in
    return {"items": n, "input_tokens_est": int(spec_tok + n * sys_tok),
            "expected_usd": round((inp + n * TYPICAL_REASONING_TOKENS * p_out) / 1e6, 3),
            "worst_usd": round((inp_nocache + n * max_tokens * p_out) / 1e6, 3),
            "assumes": f"{TYPICAL_REASONING_TOKENS} reasoning+output tokens per item expected, "
                       f"{max_tokens} (max_tokens) worst case; {CHARS_PER_TOKEN} chars per token"}


def max_call_cost(model, system, text, max_tokens=MAX_OUTPUT_TOKENS):
    p_in, _, p_out = ZAI.PRICES[model]
    return ((len(system) + len(text)) / CHARS_PER_TOKEN * p_in + max_tokens * p_out) / 1e6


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
        if args.budget_usd is None:
            args.budget_usd = manifest.get("budget_usd")
        if args.max_tokens is None:   # an explicit --max-tokens on resume applies to the items sent from now on
            args.max_tokens = manifest.get("settings", {}).get("max_tokens")
    if args.max_tokens is None:
        args.max_tokens = MAX_OUTPUT_TOKENS
    if not args.model:
        raise SystemExit("--model is required (see: python s11_llm_label.py models)")
    system = system_prompt(args.prompt)
    texts = items(args.split)
    if args.prompt in ("cb3", "cb4"):
        from s21_codebook_v2_test import numbered
        texts = {i: numbered(t) for i, t in texts.items()}
    if args.provider == "zai" and args.budget_usd is None and not args.dry_run:
        raise SystemExit("--budget-usd is required for zai: the run stops before a call could exceed it")
    if not args.resume:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        tag = f"_effort-{args.effort}" if args.provider == "zai" else ""
        if args.provider == "zai" and args.max_tokens != MAX_OUTPUT_TOKENS:
            tag += f"_max-{args.max_tokens // 1000}k"
        run_id = (f"{args.split}_{args.prompt}_{args.provider}_{re.sub(r'[^A-Za-z0-9.-]', '-', args.model)}{tag}"
                  f"_{stamp}")
        run_dir = LLM / "runs" / run_id
        manifest = {"run_id": run_id, "split": args.split, "prompt": args.prompt,
                    "prompt_sha256": hashlib.sha256(system.encode()).hexdigest(), "provider": args.provider,
                    "model": args.model, "started_utc": stamp, "n_items": len(texts), "items": sorted(texts),
                    "approx_input_tokens": int(sum(len(t) for t in texts.values()) / 3.5
                                               + len(texts) * len(system) / 3.5)}
    if args.provider == "zai" and args.model not in ZAI.PRICES:
        raise SystemExit(f"no price for {args.model}: add it to ZAI.PRICES ({', '.join(ZAI.PRICES)})")
    if args.dry_run:
        print(json.dumps({k: v for k, v in manifest.items() if k != "items"}, indent=1))
        if args.provider == "zai":
            sub = dict(sorted(texts.items())[:args.limit]) if args.limit else texts
            print("cost estimate:", json.dumps(zai_estimate(args.model, system, sub, args.max_tokens), indent=1))
        first = sorted(texts)[0]
        print(f"\n--- user message for {first} (first 1200 chars) ---\n{user_message(texts[first])[:1200]}")
        return
    prov = make_provider(args.provider, args.model, args.effort, args.max_tokens)
    old = manifest.get("settings")
    manifest["settings"] = prov.settings()
    if old and old != manifest["settings"]:   # e.g. failed items re-sent with a larger max_tokens
        manifest.setdefault("settings_history", []).append(
            {"settings": old, "replaced_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    if prov.name == "gemini":
        manifest["sdk"] = f"google-genai {prov.genai.__version__}"
    elif prov.name == "zai":
        manifest["sdk"] = f"urllib (Python {sys.version.split()[0]}), OpenAI-compatible chat/completions"
        manifest["budget_usd"] = args.budget_usd
        manifest["system_sent_sha256"] = hashlib.sha256(
            ZAI.system_with_schema(system, schema_for(args.prompt)).encode()).hexdigest()
        manifest["system_sent"] = "prompts/<prompt>.txt + OUTPUT FORMAT block with the JSON schema (ZAI.system_with_schema)"
    else:
        manifest["sdk"] = f"anthropic {prov.anthropic.__version__}"
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))

    stored = {p.stem: json.loads(p.read_text()) for p in (run_dir / "raw").glob("*.json")}
    if prov.name == "zai" and not args.retry_failed:
        # a stored failure (max_tokens, schema_invalid, ...) was billed; re-sending it at temperature-free greedy
        # decoding would most likely fail the same way, so it is only re-sent with --retry-failed
        done = set(stored)
    else:
        done = {i for i, r in stored.items() if r.get("status") == "ok"}
    # failed attempts replaced by --retry-failed are kept in raw_failed/ and still count as spent
    failed_dir = run_dir / "raw_failed"
    spent = sum(r.get("cost_usd") or 0 for r in stored.values())
    spent += sum(json.loads(p.read_text()).get("cost_usd") or 0 for p in failed_dir.glob("*.json"))
    todo = [i for i in sorted(texts) if i not in done]
    if args.limit:
        todo = todo[:args.limit]
    print(f"run {run_dir.name}: {len(done)} done, {len(todo)} to do, max {args.rpm} requests/min"
          + (f", spent {spent:.4f} of {args.budget_usd} USD" if prov.name == "zai" else ""), file=sys.stderr)
    gap = 60.0 / args.rpm
    last = 0.0
    attempts = 3 if prov.name == "zai" else 6
    for n, item in enumerate(todo, 1):
        if prov.name == "zai" and spent + max_call_cost(args.model, system, texts[item], args.max_tokens) > args.budget_usd:
            write_labels(run_dir)
            raise SystemExit(f"\nstopped before {item}: spent {spent:.4f} USD; the next call could exceed the budget "
                             f"of {args.budget_usd} USD. Raise it with: python s11_llm_label.py run --resume "
                             f"{run_dir.name} --budget-usd <usd>")
        for attempt in range(attempts):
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
        spent += rec.get("cost_usd") or 0
        rec["item_id"] = item
        if prov.name == "zai":
            rec["max_tokens"] = args.max_tokens
        if item in stored and stored[item].get("status") != "ok":
            failed_dir.mkdir(exist_ok=True)
            k = len(list(failed_dir.glob(f"{item}_*.json"))) + 1
            (failed_dir / f"{item}_{k}.json").write_text(json.dumps(stored[item], indent=1, default=str))
        rec["called_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (run_dir / "raw" / f"{item}.json").write_text(json.dumps(rec, indent=1, default=str))
        extra = f" {spent:.4f} USD" if prov.name == "zai" else ""
        print(f"\r{n}/{len(todo)} {item} {rec['status']:<14}{extra}", end="", file=sys.stderr)
    df = write_labels(run_dir)
    print(f"\nrun {run_dir.name}: {df.status.value_counts().to_dict()}"
          + (f", spent {spent:.4f} USD" if prov.name == "zai" else ""))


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
    elif manifest["split"] in ("v2_trial", "v2_test"):
        refs = {c: pd.read_csv(LABELS / manifest["split"] / f"coding_sheet_{k}.csv", dtype=str).set_index("item_id")
                for c, k in (("nghiep", "N"), ("tran", "T"))}
    elif manifest["split"] == "test":
        refs = {c: pd.read_csv(LABELS / "double" / f"coding_sheet_{c}.csv", dtype=str).set_index("item_id")
                for c in ("tran", "nghiep")}
    else:
        raise SystemExit("the rest split has no human labels to evaluate against")
    cats = {"requirements_extent": EXTENT, "implementation_extent": EXTENT, "body_completeness": COMPLETENESS}
    n_ref, t_ref = (refs[c] for c in REFERENCE_CODERS)
    # consensus reference: per field, the label N and T share; items where they differ are left out
    both = sorted(set(n_ref.index) & set(t_ref.index))
    consensus = pd.DataFrame(index=both)
    for f in cats:
        a, b = n_ref.loc[both, f].str.lower(), t_ref.loc[both, f].str.lower()
        consensus[f] = a.where(a == b)
    pairs = {"llm_vs_nghiep": (llm, n_ref), "llm_vs_tran": (llm, t_ref), "nghiep_vs_tran": (n_ref, t_ref),
             "llm_vs_consensus": (llm, consensus)}
    out = {"run": args.run, "split": manifest["split"], "prompt": manifest["prompt"],
           "provider": manifest["provider"], "model": manifest["model"],
           "reference_coders": list(REFERENCE_CODERS), "n_ok": int(len(llm)), "n_items": manifest["n_items"],
           "pairs": {}}
    for name, (x, y) in pairs.items():
        common = sorted(set(x.index) & set(y.index))
        out["pairs"][name] = {"n": len(common)}
        for f, c in cats.items():
            ids = [i for i in common if isinstance(y.at[i, f], str) and y.at[i, f]]
            a, b = x.loc[ids, f].str.lower(), y.loc[ids, f].str.lower()
            rec = {"n": len(ids), "agreement": float((a == b).mean()), "kappa": kappa(a, b, c),
                   "ac1": gwet_ac1(a, b, c)}
            if c is EXTENT:
                rec["kappa_linear"] = kappa(a, b, c, weighted=True)
            if name.startswith("llm_vs_"):
                rec["per_class"] = {k: {"precision": float(((a == k) & (b == k)).sum() / max((a == k).sum(), 1)),
                                        "recall": float(((a == k) & (b == k)).sum() / max((b == k).sum(), 1)),
                                        "support_reference": int((b == k).sum())} for k in c}
            out["pairs"][name][f] = rec
    # criterion (README): per extent, the mean of kappa LLM-N and LLM-T must not be below the human kappa N-T
    # (the LLM can stand in for one of the two coders) and must be at least KAPPA_FLOOR
    out["criterion"] = {}
    v2 = manifest["split"] in V2_SPLITS
    if v2:
        sel = pd.read_csv(LABELS / manifest["split"] / "selection.csv", dtype=str)
        group = sel.set_index(sel.columns[0])["group"]
    for f in ("requirements_extent", "implementation_extent"):
        ks = [out["pairs"][p][f]["kappa"] for p in ("llm_vs_nghiep", "llm_vs_tran")]
        human = out["pairs"]["nghiep_vs_tran"][f]["kappa"]
        mean = None if None in ks else sum(ks) / 2
        out["criterion"][f] = {"kappa_llm_vs_nghiep": ks[0], "kappa_llm_vs_tran": ks[1], "mean_kappa_llm": mean,
                               "kappa_human": human,
                               "floor": KAPPA_FLOOR,
                               "met": mean is not None and human is not None and mean >= max(human, KAPPA_FLOOR)}
        if not v2:
            continue
        rec = out["criterion"][f]
        common = sorted(set(llm.index) & set(n_ref.index) & set(t_ref.index))
        x = llm.loc[common, f].str.lower()
        a, b = n_ref.loc[common, f].str.lower(), t_ref.loc[common, f].str.lower()
        share_gap = {k: float((x == k).mean() - ((a == k).mean() + (b == k).mean()) / 2) for k in EXTENT}
        agree = ((x == a).astype(float) + (x == b).astype(float)) / 2
        g = group.loc[common]
        by_group = {k: float(agree[g.values == k].mean()) for k in ("fossil", "edited")}
        rec.update({
            "delta": V2_DELTA,
            "c1_floor": mean is not None and mean >= KAPPA_FLOOR,
            "c2_near_human": mean is not None and human is not None and mean >= human - V2_DELTA,
            "share_gap_by_level": share_gap,
            "c3_no_level_bias": max(abs(v) for v in share_gap.values()) <= V2_MAX_SHARE_GAP + 1e-9,
            "agreement_by_group": by_group,
            "c4_no_group_gap": abs(by_group["fossil"] - by_group["edited"]) <= V2_MAX_GROUP_GAP + 1e-9,
        })
        rec["met"] = all(rec[c] for c in ("c1_floor", "c2_near_human", "c3_no_level_bias", "c4_no_group_gap"))
    if manifest["split"] != "v2_trial":   # the codebook v2 trial is exploratory: kept out of numbers.json
        update_numbers(f"llm_{manifest['split']}", out)
    else:
        (run_dir / "evaluation.json").write_text(json.dumps(out, indent=1))
    fmt = lambda v: "  n/a" if v is None else f"{v:5.2f}"
    print(f"run {args.run} ({out['n_ok']}/{out['n_items']} ok)")
    for name, p in out["pairs"].items():
        for f in cats:
            r = p[f]
            print(f"{name:<17}{f:<23} n={r['n']:<4} agree {r['agreement']:4.0%}  kappa {fmt(r['kappa'])}"
                  f"  k_lin {fmt(r.get('kappa_linear'))}  AC1 {fmt(r['ac1'])}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("models")
    r = sub.add_parser("run")
    r.add_argument("--split", choices=["dev", "test", "rest", "v2_trial", "v2_test", "v2_rest",
                                             "v2_pilot_double"])
    r.add_argument("--prompt", default="v1")
    r.add_argument("--provider", choices=["gemini", "anthropic", "zai"], default="gemini")
    r.add_argument("--model")
    r.add_argument("--effort", default="high", help="anthropic effort, or zai reasoning_effort (low/high/max)")
    r.add_argument("--budget-usd", type=float, help="zai: cumulative cost cap of the run (required)")
    r.add_argument("--max-tokens", type=int, default=None,
                   help=f"zai: max_tokens per call, reasoning included (default {MAX_OUTPUT_TOKENS}; on --resume, "
                        "the run's value unless given)")
    r.add_argument("--limit", type=int, help="label at most this many of the remaining items (smoke tests)")
    r.add_argument("--retry-failed", action="store_true", help="zai: re-send items stored with a failed status")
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
