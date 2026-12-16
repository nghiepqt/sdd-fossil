#!/usr/bin/env python3
"""Local web UI for adjudicating double-coding disagreements (Codebook v1).

Reads a disagreements CSV (default: labels/double/disagreements.csv) and its sibling
`specs/` folder, shows the spec on the left alongside both coders' labels and notes
on the right, and saves ONLY the four resolution columns atomically back to the CSV.
Never reads sample_frame.csv or auto_features.csv so group blinding is preserved.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_ui import (  # noqa: E402
    EXTENT_VALUES,
    V1_COMPLETENESS_VALUES,
    extract_objective_summary,
    load_csv,
    write_csv_atomic,
)

ITEM_URL_COMMENT_RE = re.compile(r"^<!--\s*item\s+\S+\s*\|\s*(https?://\S+?)\s*-->")
RESOLUTION_COLS = (
    "resolved_requirements_extent",
    "resolved_implementation_extent",
    "resolved_body_completeness",
    "resolution_note",
)


def detect_coders(fieldnames: list[str]) -> list[str]:
    prefix = "requirements_extent_"
    coders = [col[len(prefix) :] for col in fieldnames if col.startswith(prefix)]
    if len(coders) != 2:
        raise ValueError(
            f"Expected exactly 2 coders via {prefix}<coder> columns, found {coders!r}"
        )
    return coders


def extract_file_url(raw_text: str) -> str:
    first_line = raw_text.splitlines()[0].strip() if raw_text else ""
    m = ITEM_URL_COMMENT_RE.match(first_line)
    return m.group(1) if m else ""


def validate_resolution_payload(payload: dict) -> dict[str, str]:
    req_ext = str(payload.get("resolved_requirements_extent", "")).strip()
    impl_ext = str(payload.get("resolved_implementation_extent", "")).strip()
    comp = str(payload.get("resolved_body_completeness", "")).strip()
    note = str(payload.get("resolution_note", "")).replace("\r", " ").replace("\n", " ").strip()

    if req_ext not in EXTENT_VALUES:
        raise ValueError(f"Invalid resolved_requirements_extent: {req_ext!r}")
    if impl_ext not in EXTENT_VALUES:
        raise ValueError(f"Invalid resolved_implementation_extent: {impl_ext!r}")
    if comp not in V1_COMPLETENESS_VALUES:
        raise ValueError(f"Invalid resolved_body_completeness: {comp!r}")

    return {
        "resolved_requirements_extent": req_ext,
        "resolved_implementation_extent": impl_ext,
        "resolved_body_completeness": comp,
        "resolution_note": note,
    }


class AdjudicateAppContext:
    def __init__(self, csv_path: Path, specs_dir: Path) -> None:
        self.csv_path = csv_path
        self.specs_dir = specs_dir
        self.fieldnames, self.rows = load_csv(csv_path)
        for col in RESOLUTION_COLS:
            if col not in self.fieldnames:
                raise ValueError(f"Missing required column {col!r} in {csv_path}")
        self.coders = detect_coders(self.fieldnames)
        self.index_by_id = {row["item_id"]: idx for idx, row in enumerate(self.rows)}


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>OpenSpec Adjudicator</title>
<style>
  :root {
    --bg: #0f172a;
    --panel: #111827;
    --card: #1e293b;
    --border: #334155;
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --accent-bg: rgba(56, 189, 248, 0.16);
    --green: #22c55e;
    --green-bg: rgba(34, 197, 94, 0.16);
    --amber: #f59e0b;
    --amber-bg: rgba(245, 158, 11, 0.16);
    --red: #ef4444;
    --red-bg: rgba(239, 68, 68, 0.16);
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; background: var(--bg); color: var(--text); font-family: var(--sans); font-size: 14px; }
  body { display: flex; flex-direction: column; overflow: hidden; }

  header {
    display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
    padding: 8px 14px; background: var(--panel); border-bottom: 1px solid var(--border);
  }
  .title { font-weight: 700; font-size: 14px; color: #f8fafc; }
  .pill-stat {
    background: var(--card); border: 1px solid var(--border); border-radius: 999px;
    padding: 3px 9px; font-size: 12px; color: var(--muted);
  }
  .pill-stat strong { color: var(--green); }
  .pill-v1 { border-color: var(--accent); color: #bae6fd; background: var(--accent-bg); }
  .nav-group { display: flex; align-items: center; gap: 6px; margin-left: auto; flex-wrap: wrap; }
  select, button, textarea {
    background: var(--card); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 5px 9px; font-size: 13px; font-family: inherit;
  }
  button { cursor: pointer; transition: 0.1s background, 0.1s border-color; }
  button:hover { border-color: var(--accent); }
  button.primary { background: #0284c7; border-color: #0ea5e9; color: #fff; font-weight: 600; }
  button.primary:hover { background: #0369a1; }
  a.gh-link {
    color: var(--accent); text-decoration: none; font-size: 12px; padding: 3px 8px;
    border: 1px solid var(--border); border-radius: 6px; background: var(--card);
  }
  a.gh-link:hover { border-color: var(--accent); }

  main {
    display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(420px, 1fr);
    flex: 1; min-height: 0;
  }

  /* Left Pane */
  .left-pane {
    display: flex; flex-direction: column; min-height: 0;
    border-right: 1px solid var(--border); background: var(--bg);
  }
  .digest {
    padding: 10px 14px; background: var(--panel); border-bottom: 1px solid var(--border);
    display: flex; flex-direction: column; gap: 7px;
  }
  .badges { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .badge {
    font-size: 12px; padding: 2px 8px; border-radius: 6px;
    background: var(--card); border: 1px solid var(--border); color: var(--muted);
  }
  .badge strong { color: var(--text); }
  .badge.warn { border-color: var(--amber); background: var(--amber-bg); color: #fde68a; }
  .badge.info { border-color: var(--accent); background: var(--accent-bg); color: #bae6fd; }
  .badge.good { border-color: var(--green); background: var(--green-bg); color: #bbf7d0; }

  .threshold-bar {
    font-size: 12px; color: #cbd5e1; background: #0f172a; border: 1px solid var(--border);
    border-radius: 6px; padding: 6px 9px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  }
  .threshold-bar b { color: var(--accent); }

  .spec-scroll {
    flex: 1; overflow-y: auto; padding: 12px 14px; font-family: var(--mono);
    font-size: 12.5px; line-height: 1.5;
  }
  .spec-line { display: grid; grid-template-columns: 42px minmax(0, 1fr); gap: 10px; padding: 1px 4px; border-radius: 3px; }
  .spec-line:hover { background: rgba(148, 163, 184, 0.08); }
  .spec-line.dimmed { opacity: 0.35; }
  .spec-line.hidden-line { display: none; }
  .purpose-banner {
    margin: 4px 0; padding: 6px 10px; border-radius: 6px;
    background: #1e293b; border: 1px dashed #475569; color: var(--muted);
    font-family: var(--sans); font-size: 12px; display: flex; align-items: center; gap: 10px;
  }
  .ln { color: #475569; text-align: right; user-select: none; font-size: 11px; padding-top: 1px; }
  .lc { white-space: pre-wrap; word-break: break-word; }
  .lc.h1, .lc.h2 { color: #38bdf8; font-weight: 700; }
  .lc.h3 { color: #a5b4fc; font-weight: 700; }
  .lc.h4 { color: #86efac; font-weight: 600; }
  .lc.code { color: #fcd34d; }
  .lc.comment { color: #64748b; font-style: italic; }
  .tok-code { background: rgba(245, 158, 11, 0.16); color: #fde68a; padding: 0 3px; border-radius: 3px; }
  .tok-kw { color: #f472b6; font-weight: 700; }

  /* Right Pane */
  .right-pane {
    display: flex; flex-direction: column; min-height: 0; overflow-y: auto;
    padding: 12px 14px; background: var(--panel); gap: 10px;
  }
  .field-card {
    background: var(--card); border: 1px solid var(--border); border-radius: 8px;
    padding: 9px 11px; display: flex; flex-direction: column; gap: 7px;
  }
  .field-card.missing { border-color: var(--red); box-shadow: 0 0 0 1px var(--red); }
  .field-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
  .field-title { font-weight: 600; font-size: 13px; color: #f8fafc; }
  .field-hint { font-size: 11px; color: var(--muted); }
  .hint-agreed { color: #86efac; font-weight: 600; }
  .hint-disagreed { color: #fde68a; font-weight: 600; }

  /* Comparison table */
  .cmp-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  .cmp-table th, .cmp-table td {
    padding: 5px 8px; border-bottom: 1px solid var(--border); text-align: left;
  }
  .cmp-table th { color: var(--muted); font-weight: 600; font-size: 11.5px; text-transform: uppercase; letter-spacing: .03em; }
  .cmp-table tr.row-agree td.val { color: #bbf7d0; background: rgba(34, 197, 94, 0.08); }
  .cmp-table tr.row-disagree td.val { color: #fde68a; background: rgba(245, 158, 11, 0.12); font-weight: 600; }
  .cmp-table tr:last-child td { border-bottom: none; }

  .notes-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .note-box {
    background: #0f172a; border: 1px solid var(--border); border-radius: 6px;
    padding: 7px 9px; display: flex; flex-direction: column; gap: 4px;
  }
  .note-box .coder-lbl { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--accent); }
  .note-box .note-body {
    font-size: 12px; line-height: 1.45; color: #e2e8f0; white-space: pre-wrap;
    word-break: break-word; max-height: 150px; overflow-y: auto;
  }
  .note-box .note-empty { color: #64748b; font-style: italic; }

  .copy-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .copy-btn {
    font-size: 12px; padding: 4px 10px; background: #0f172a; border: 1px solid var(--border);
    color: #bae6fd; border-radius: 6px;
  }
  .copy-btn:hover { border-color: var(--accent); background: var(--accent-bg); }

  .btn-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .btn-row.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .opt-btn {
    display: flex; align-items: center; justify-content: space-between; gap: 6px; text-align: left;
    padding: 6px 8px; border-radius: 6px; background: #0f172a; border: 1px solid var(--border);
    color: #cbd5e1; font-size: 12.5px;
  }
  .opt-btn:hover { border-color: var(--accent); color: #fff; }
  .opt-btn.active { background: var(--accent-bg); border-color: var(--accent); color: #fff; font-weight: 600; }
  .coder-tags { display: flex; gap: 3px; }
  .coder-tag {
    font-size: 10px; padding: 1px 5px; border-radius: 999px;
    background: #1e293b; border: 1px solid #475569; color: #cbd5e1;
  }

  textarea.res-note {
    width: 100%; min-height: 60px; resize: vertical; background: #0f172a;
    line-height: 1.4; font-size: 12.5px;
  }

  .codebook-card {
    background: #0f172a; border: 1px solid var(--border); border-radius: 8px;
    padding: 9px 11px; font-size: 12px; line-height: 1.45; color: #cbd5e1;
  }
  .codebook-card summary {
    cursor: pointer; font-weight: 600; color: var(--accent); user-select: none;
  }
  .cb-grid { display: grid; grid-template-columns: 1fr; gap: 8px; margin-top: 8px; }
  .cb-sec { background: #111827; border: 1px solid #1e293b; border-radius: 6px; padding: 7px 9px; }
  .cb-sec h4 { margin: 0 0 4px 0; font-size: 12px; color: #f8fafc; }
  .cb-sec ul { margin: 0; padding-left: 16px; }
  .cb-sec li { margin: 2px 0; }

  .save-bar {
    position: sticky; bottom: 0; background: var(--panel); padding: 8px 0 2px;
    display: flex; align-items: center; gap: 8px; border-top: 1px solid var(--border);
  }
  .status-msg { font-size: 12px; color: var(--muted); margin-left: auto; }
  .status-msg.ok { color: var(--green); }
  .status-msg.err { color: var(--red); }
  .kbd {
    display: inline-block; padding: 1px 5px; font-family: var(--mono); font-size: 11px;
    border-radius: 4px; background: #1e293b; border: 1px solid #475569; color: #94a3b8;
  }
</style>
</head>
<body>
<header>
  <span class="title" id="sheetTitle">Adjudicator</span>
  <span class="pill-stat pill-v1">codebook v1</span>
  <span class="pill-stat"><strong id="resolvedCount">0</strong> / <span id="totalCount">0</span> resolved</span>
  <div class="nav-group">
    <select id="batchFilter" title="Filter by batch">
      <option value="all">Batch: All</option>
      <option value="1">Batch 1</option>
      <option value="2">Batch 2</option>
    </select>
    <select id="statusFilter" title="Filter by resolution status">
      <option value="all">Status: All</option>
      <option value="unresolved">Unresolved</option>
      <option value="resolved">Resolved</option>
    </select>
    <select id="fieldFilter" title="Filter by disagreed field">
      <option value="all">Field: All</option>
      <option value="requirements_extent">requirements_extent</option>
      <option value="implementation_extent">implementation_extent</option>
      <option value="body_completeness">body_completeness</option>
      <option value="is_spec">is_spec</option>
    </select>
    <select id="itemSelect" title="Jump to item"></select>
    <button id="prevBtn" title="Shortcut: [">Prev</button>
    <button id="nextBtn" title="Shortcut: ]">Next</button>
    <button id="nextUnresBtn">Next Unresolved</button>
  </div>
</header>

<main>
  <section class="left-pane">
    <div class="digest">
      <div class="badges" id="headerBadges"></div>
      <div class="threshold-bar" id="statsBar"></div>
    </div>
    <div class="spec-scroll" id="specScroll"></div>
  </section>

  <section class="right-pane">
    <div class="field-card">
      <div class="field-head">
        <span class="field-title">Coder Comparison</span>
        <span class="field-hint" id="disagreeSummary"></span>
      </div>
      <table class="cmp-table">
        <thead>
          <tr>
            <th>Field</th>
            <th id="thCoder1">Coder 1</th>
            <th id="thCoder2">Coder 2</th>
          </tr>
        </thead>
        <tbody id="cmpBody"></tbody>
      </table>
      <div class="notes-grid" id="notesGrid"></div>
      <div class="copy-row">
        <span class="field-hint">Quick fill:</span>
        <button type="button" class="copy-btn" id="copyCoder1Btn"></button>
        <button type="button" class="copy-btn" id="copyCoder2Btn"></button>
      </div>
    </div>

    <div class="field-card" id="cardReq">
      <div class="field-head">
        <span class="field-title">resolved_requirements_extent</span>
        <span class="field-hint" id="hintReq"></span>
      </div>
      <div class="btn-row" id="btnsReq"></div>
    </div>

    <div class="field-card" id="cardImpl">
      <div class="field-head">
        <span class="field-title">resolved_implementation_extent</span>
        <span class="field-hint" id="hintImpl"></span>
      </div>
      <div class="btn-row" id="btnsImpl"></div>
    </div>

    <div class="field-card" id="cardComp">
      <div class="field-head">
        <span class="field-title">resolved_body_completeness</span>
        <span class="field-hint" id="hintComp"></span>
      </div>
      <div class="btn-row three" id="btnsComp"></div>
    </div>

    <div class="field-card">
      <div class="field-head">
        <span class="field-title">resolution_note</span>
        <span class="field-hint">Reason for final decision</span>
      </div>
      <textarea class="res-note" id="resNoteInput" placeholder="Explain why this resolution was chosen..."></textarea>
    </div>

    <details class="codebook-card">
      <summary>Codebook v1 Cheat Sheet (Rules 1–4b)</summary>
      <div class="cb-grid">
        <div class="cb-sec">
          <h4>Rule 1 &amp; 4b: Ignore Purpose &amp; HTML Comments</h4>
          <ul>
            <li>Skip <code>## Purpose</code> entirely (do not count in extent or completeness).</li>
            <li>Skip lines inside <code>&lt;!-- ... --&gt;</code> (not body lines).</li>
          </ul>
        </div>
        <div class="cb-sec">
          <h4>Rule 2: Body Completeness</h4>
          <ul>
            <li><b>complete</b>: Every requirement has a body (SHALL/MUST or description) AND &ge;1 scenario (heading + WHEN/THEN or GIVEN/WHEN/THEN).</li>
            <li><b>skeletal</b>: &ge;1 requirement has a body, but &ge;1 is title-only or lacks a valid scenario.</li>
            <li><b>near_empty</b>: No requirement has a body.</li>
          </ul>
        </div>
        <div class="cb-sec">
          <h4>Rule 3: Extent Scale (share of body lines)</h4>
          <ul>
            <li><b>none</b>: 0 lines</li>
            <li><b>incidental</b>: &gt;0 and &lt;10% AND no dedicated section (1 line is always &le; incidental)</li>
            <li><b>substantial</b>: 10–50% OR a dedicated section (&ge;2 content lines outside standard headings)</li>
            <li><b>dominant</b>: &gt;50% of body lines</li>
          </ul>
        </div>
        <div class="cb-sec">
          <h4>Rule 4 &amp; 4a: Requirement vs Implementation</h4>
          <ul>
            <li><b>Requirement</b>: observable from outside (SHALL/MUST, WHEN/THEN, endpoints, CLI flags, UI text, LLM prompt content, black-box testable lines).</li>
            <li><b>Implementation</b>: internal build details (files/paths, classes/functions, DB schema/tables, internal tech choices without external constraint, code blocks unless sample I/O).</li>
            <li><b>Rule 4a (Black-box test)</b>: Could a tester check the line without reading code? Yes &rarr; requirement; No &rarr; implementation.</li>
          </ul>
        </div>
      </div>
    </details>

    <div class="save-bar">
      <button type="button" id="saveBtn">Save</button>
      <button type="button" class="primary" id="saveNextBtn" title="Shortcut: Ctrl+Enter">Save &amp; Next Unresolved</button>
      <span class="field-hint"><span class="kbd">[</span> Prev &nbsp;<span class="kbd">]</span> Next &nbsp;<span class="kbd">Ctrl+Enter</span> Save</span>
      <span class="status-msg" id="statusMsg"></span>
    </div>
  </section>
</main>

<script>
const EXTENTS = ["none", "incidental", "substantial", "dominant"];
const COMPLETENESS = ["complete", "skeletal", "near_empty"];
const COMPARE_FIELDS = ["is_spec", "requirements_extent", "implementation_extent", "body_completeness"];

const state = {
  csvName: "",
  coders: [],
  rows: [],
  filteredIndices: [],
  currentIdx: 0,
  showPurpose: false,
  form: {
    resolved_requirements_extent: "",
    resolved_implementation_extent: "",
    resolved_body_completeness: "",
    resolution_note: "",
  },
};

function isResolved(row) {
  return Boolean(
    (row.resolved_requirements_extent || "").trim() &&
    (row.resolved_implementation_extent || "").trim() &&
    (row.resolved_body_completeness || "").trim()
  );
}

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setStatus(msg, cls = "") {
  const el = document.getElementById("statusMsg");
  el.textContent = msg;
  el.className = "status-msg" + (cls ? " " + cls : "");
}

function updateCounts() {
  const resolved = state.rows.filter(isResolved).length;
  document.getElementById("resolvedCount").textContent = String(resolved);
  document.getElementById("totalCount").textContent = String(state.rows.length);
}

function applyFilters(preserveCurrent = true) {
  const batchVal = document.getElementById("batchFilter").value;
  const statusVal = document.getElementById("statusFilter").value;
  const fieldVal = document.getElementById("fieldFilter").value;

  const prevId = state.rows[state.currentIdx]?.item_id;
  state.filteredIndices = [];
  state.rows.forEach((row, idx) => {
    if (batchVal !== "all" && String(row.batch || "").trim() !== batchVal) return;
    const res = isResolved(row);
    if (statusVal === "resolved" && !res) return;
    if (statusVal === "unresolved" && res) return;
    if (fieldVal !== "all") {
      const disagreed = String(row.fields_in_disagreement || "").split(";").map(s => s.trim());
      if (!disagreed.includes(fieldVal)) return;
    }
    state.filteredIndices.push(idx);
  });

  const sel = document.getElementById("itemSelect");
  sel.innerHTML = "";
  state.filteredIndices.forEach(idx => {
    const r = state.rows[idx];
    const opt = document.createElement("option");
    opt.value = String(idx);
    const mark = isResolved(r) ? "✓" : "•";
    opt.textContent = `${mark} ${r.item_id} (B${r.batch}) [${r.fields_in_disagreement}]`;
    sel.appendChild(opt);
  });

  if (state.filteredIndices.length === 0) {
    sel.innerHTML = `<option value="">(No matching items)</option>`;
    return;
  }

  let nextIdx = state.filteredIndices[0];
  if (preserveCurrent && prevId) {
    const match = state.filteredIndices.find(i => state.rows[i].item_id === prevId);
    if (match !== undefined) nextIdx = match;
  }
  showItem(nextIdx);
}

function renderStatsBar(summary) {
  const bar = document.getElementById("statsBar");
  const c = summary.counts || {};
  const parts = [
    `<span>Body lines: <b>${summary.n_body_lines}</b></span>`,
    `<span>Reqs: <b>${c.requirements ?? 0}</b></span>`,
    `<span>Scenarios: <b>${c.scenarios ?? 0}</b></span>`,
    `<span>Reqs w/o scenario: <b>${c.reqs_without_scenario ?? 0}</b></span>`,
    `<span>Dedicated sect: <b>${(summary.dedicated_candidates || []).length}</b></span>`,
    `<span>Code blocks: <b>${c.code_blocks ?? 0}</b></span>`,
    `<span>File tokens: <b>${c.file_tokens ?? 0}</b></span>`,
  ];
  bar.innerHTML = parts.join("");
}

function formatLineContent(line, inCode) {
  let cls = "lc";
  const trimmed = line.trim();
  if (trimmed.startsWith("<!--")) cls += " comment";
  else if (inCode) cls += " code";
  else if (/^#\s+/.test(line)) cls += " h1";
  else if (/^##\s+/.test(line)) cls += " h2";
  else if (/^###\s+/.test(line)) cls += " h3";
  else if (/^####\s+/.test(line)) cls += " h4";

  let html = escapeHtml(line);
  if (!inCode && !trimmed.startsWith("<!--")) {
    html = html.replace(/`([^`]+)`/g, '<span class="tok-code">`$1`</span>');
    html = html.replace(/\b(SHALL|MUST|WHEN|THEN|GIVEN|AND)\b/g, '<span class="tok-kw">$1</span>');
  }
  return { cls, html };
}

function renderSpecText(rawText, summary) {
  const container = document.getElementById("specScroll");
  const lines = rawText.split(/\r?\n/);
  const purposeRange = summary.purpose_range;
  const pStart = purposeRange ? purposeRange[0] : null;
  const pEnd = purposeRange ? purposeRange[1] : null;

  let html = "";
  let inCode = false;
  let inComment = false;
  let purposeBannerAdded = false;

  lines.forEach((line, idx) => {
    const ln = idx + 1;
    const isPurpose = pStart !== null && ln >= pStart && ln <= pEnd;

    if (isPurpose && !purposeBannerAdded) {
      purposeBannerAdded = true;
      const btnText = state.showPurpose ? "Hide Purpose (Rule 1: ignore)" : "Show Purpose (Rule 1: ignored)";
      html += `<div class="purpose-banner"><span>Rule 1: Purpose section ignored in coding/adjudication.</span><button type="button" id="togglePurposeBtn">${btnText}</button></div>`;
    }

    if (/^\s*```/.test(line)) inCode = !inCode;
    const startsComment = !inCode && line.includes("<!--");
    const isCommentLine = inComment || startsComment;
    if (startsComment && !line.includes("-->")) inComment = true;
    else if (inComment && line.includes("-->")) inComment = false;

    const formatted = formatLineContent(line, inCode);
    const hidePurpose = isPurpose && !state.showPurpose;
    const classes = ["spec-line"];
    if (isPurpose || isCommentLine) classes.push("dimmed");
    if (hidePurpose) classes.push("hidden-line");

    html += `<div class="${classes.join(" ")}"><span class="ln">${ln}</span><span class="${formatted.cls}">${formatted.html || "&nbsp;"}</span></div>`;
  });

  container.innerHTML = html;
  container.scrollTop = 0;
  const toggleBtn = document.getElementById("togglePurposeBtn");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      state.showPurpose = !state.showPurpose;
      renderSpecText(rawText, summary);
    });
  }
}

function renderComparison(row) {
  const [c1, c2] = state.coders;
  document.getElementById("thCoder1").textContent = c1;
  document.getElementById("thCoder2").textContent = c2;
  document.getElementById("copyCoder1Btn").textContent = `Use ${c1}`;
  document.getElementById("copyCoder2Btn").textContent = `Use ${c2}`;
  document.getElementById("disagreeSummary").textContent = `Disagreed: ${row.fields_in_disagreement || "none"}`;

  const tbody = document.getElementById("cmpBody");
  tbody.innerHTML = COMPARE_FIELDS.map(f => {
    const v1 = row[`${f}_${c1}`] || "";
    const v2 = row[`${f}_${c2}`] || "";
    const same = v1 === v2;
    return `<tr class="${same ? "row-agree" : "row-disagree"}">
      <td>${escapeHtml(f)}</td>
      <td class="val">${escapeHtml(v1 || "—")}</td>
      <td class="val">${escapeHtml(v2 || "—")}</td>
    </tr>`;
  }).join("");

  const notesGrid = document.getElementById("notesGrid");
  notesGrid.innerHTML = [c1, c2].map(c => {
    const note = (row[`note_${c}`] || "").trim();
    const bodyHtml = note ? escapeHtml(note) : '<span class="note-empty">(no note)</span>';
    return `<div class="note-box">
      <div class="coder-lbl">note_${escapeHtml(c)}</div>
      <div class="note-body">${bodyHtml}</div>
    </div>`;
  }).join("");
}

function renderPillGroup(containerId, values, formKey, coderField, row) {
  const [c1, c2] = state.coders;
  const v1 = (row[`${coderField}_${c1}`] || "").trim();
  const v2 = (row[`${coderField}_${c2}`] || "").trim();

  const container = document.getElementById(containerId);
  container.innerHTML = "";
  values.forEach(val => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "opt-btn" + (state.form[formKey] === val ? " active" : "");

    const labelSpan = document.createElement("span");
    labelSpan.textContent = val;
    btn.appendChild(labelSpan);

    const tags = document.createElement("span");
    tags.className = "coder-tags";
    if (v1 === val) {
      const t = document.createElement("span");
      t.className = "coder-tag";
      t.textContent = c1;
      tags.appendChild(t);
    }
    if (v2 === val) {
      const t = document.createElement("span");
      t.className = "coder-tag";
      t.textContent = c2;
      tags.appendChild(t);
    }
    btn.appendChild(tags);

    btn.addEventListener("click", () => {
      state.form[formKey] = val;
      syncFormUI(row);
    });
    container.appendChild(btn);
  });
}

function setFieldHint(hintId, cardId, coderField, formKey, row) {
  const [c1, c2] = state.coders;
  const v1 = (row[`${coderField}_${c1}`] || "").trim();
  const v2 = (row[`${coderField}_${c2}`] || "").trim();
  const hint = document.getElementById(hintId);
  const card = document.getElementById(cardId);

  if (v1 && v1 === v2) {
    hint.textContent = `agreed (${v1})`;
    hint.className = "field-hint hint-agreed";
  } else {
    hint.textContent = `disagreed (${c1}: ${v1 || "—"} vs ${c2}: ${v2 || "—"})`;
    hint.className = "field-hint hint-disagreed";
  }
  card.classList.toggle("missing", !state.form[formKey]);
}

function syncFormUI(row) {
  renderPillGroup("btnsReq", EXTENTS, "resolved_requirements_extent", "requirements_extent", row);
  renderPillGroup("btnsImpl", EXTENTS, "resolved_implementation_extent", "implementation_extent", row);
  renderPillGroup("btnsComp", COMPLETENESS, "resolved_body_completeness", "body_completeness", row);
  setFieldHint("hintReq", "cardReq", "requirements_extent", "resolved_requirements_extent", row);
  setFieldHint("hintImpl", "cardImpl", "implementation_extent", "resolved_implementation_extent", row);
  setFieldHint("hintComp", "cardComp", "body_completeness", "resolved_body_completeness", row);
  document.getElementById("resNoteInput").value = state.form.resolution_note;
}

function initFormForRow(row) {
  const [c1, c2] = state.coders;
  const prefill = (resolvedCol, coderCol, allowed) => {
    const existing = (row[resolvedCol] || "").trim();
    if (existing) return existing;
    const v1 = (row[`${coderCol}_${c1}`] || "").trim();
    const v2 = (row[`${coderCol}_${c2}`] || "").trim();
    if (v1 && v1 === v2 && allowed.includes(v1)) return v1;
    return "";
  };

  state.form = {
    resolved_requirements_extent: prefill("resolved_requirements_extent", "requirements_extent", EXTENTS),
    resolved_implementation_extent: prefill("resolved_implementation_extent", "implementation_extent", EXTENTS),
    resolved_body_completeness: prefill("resolved_body_completeness", "body_completeness", COMPLETENESS),
    resolution_note: row.resolution_note || "",
  };
}

async function showItem(idx) {
  if (idx < 0 || idx >= state.rows.length) return;
  state.currentIdx = idx;
  const row = state.rows[idx];
  document.getElementById("itemSelect").value = String(idx);
  setStatus("");

  initFormForRow(row);
  renderComparison(row);
  syncFormUI(row);

  const badges = document.getElementById("headerBadges");
  const disagreedList = String(row.fields_in_disagreement || "").split(";").filter(Boolean);
  const disBadges = disagreedList.map(f => `<span class="badge warn">${escapeHtml(f)}</span>`).join("");
  const statusBadge = isResolved(row)
    ? `<span class="badge good">Resolved</span>`
    : `<span class="badge">Unresolved</span>`;

  badges.innerHTML = `
    <span class="badge info"><strong>${escapeHtml(row.item_id)}</strong></span>
    <span class="badge">Batch ${escapeHtml(row.batch)}</span>
    ${statusBadge}
    ${disBadges}
  `;

  const res = await fetch(`/api/spec?id=${encodeURIComponent(row.item_id)}`);
  const data = await res.json();
  if (!res.ok) {
    document.getElementById("specScroll").textContent = data.error || "Failed to load spec.";
    document.getElementById("statsBar").textContent = "";
    return;
  }

  if (data.file_url) {
    badges.innerHTML += `<a class="gh-link" href="${escapeHtml(data.file_url)}" target="_blank" rel="noopener">GitHub</a>`;
  }
  renderStatsBar(data.summary);
  renderSpecText(data.raw_text, data.summary);
}

function copyFromCoder(coder) {
  const row = state.rows[state.currentIdx];
  const req = (row[`requirements_extent_${coder}`] || "").trim();
  const impl = (row[`implementation_extent_${coder}`] || "").trim();
  const comp = (row[`body_completeness_${coder}`] || "").trim();
  if (EXTENTS.includes(req)) state.form.resolved_requirements_extent = req;
  if (EXTENTS.includes(impl)) state.form.resolved_implementation_extent = impl;
  if (COMPLETENESS.includes(comp)) state.form.resolved_body_completeness = comp;
  syncFormUI(row);
  setStatus(`Filled from ${coder} (unsaved)`, "");
}

function moveRelative(delta) {
  if (state.filteredIndices.length === 0) return;
  const pos = state.filteredIndices.indexOf(state.currentIdx);
  const nextPos = pos === -1 ? 0 : Math.max(0, Math.min(state.filteredIndices.length - 1, pos + delta));
  showItem(state.filteredIndices[nextPos]);
}

function goNextUnresolved() {
  const pool = state.filteredIndices.length ? state.filteredIndices : state.rows.map((_, i) => i);
  const pos = pool.indexOf(state.currentIdx);
  for (let offset = 1; offset <= pool.length; offset++) {
    const idx = pool[(Math.max(pos, 0) + offset) % pool.length];
    if (!isResolved(state.rows[idx])) {
      showItem(idx);
      return;
    }
  }
  setStatus("All matching items resolved!", "ok");
}

async function saveCurrent(advanceUnresolved) {
  const row = state.rows[state.currentIdx];
  state.form.resolution_note = document.getElementById("resNoteInput").value;
  syncFormUI(row);

  if (!state.form.resolved_requirements_extent || !state.form.resolved_implementation_extent || !state.form.resolved_body_completeness) {
    setStatus("Select all 3 resolved fields before saving.", "err");
    return;
  }

  const res = await fetch("/api/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ item_id: row.item_id, ...state.form }),
  });
  const data = await res.json();
  if (!res.ok) {
    setStatus(data.error || "Save failed", "err");
    return;
  }

  state.rows[state.currentIdx] = data.row;
  updateCounts();

  const statusFilter = document.getElementById("statusFilter").value;
  if (advanceUnresolved) {
    if (statusFilter === "unresolved") {
      applyFilters(false);
    } else {
      const opt = document.querySelector(`#itemSelect option[value="${state.currentIdx}"]`);
      if (opt) opt.textContent = `✓ ${data.row.item_id} (B${data.row.batch}) [${data.row.fields_in_disagreement}]`;
      goNextUnresolved();
    }
    setStatus(`Saved ${data.row.item_id}`, "ok");
  } else {
    await showItem(state.currentIdx);
    const opt = document.querySelector(`#itemSelect option[value="${state.currentIdx}"]`);
    if (opt) opt.textContent = `✓ ${data.row.item_id} (B${data.row.batch}) [${data.row.fields_in_disagreement}]`;
    setStatus(`Saved ${data.row.item_id}`, "ok");
  }
}

document.getElementById("batchFilter").addEventListener("change", () => applyFilters(false));
document.getElementById("statusFilter").addEventListener("change", () => applyFilters(false));
document.getElementById("fieldFilter").addEventListener("change", () => applyFilters(false));
document.getElementById("itemSelect").addEventListener("change", e => {
  if (e.target.value !== "") showItem(Number(e.target.value));
});
document.getElementById("prevBtn").addEventListener("click", () => moveRelative(-1));
document.getElementById("nextBtn").addEventListener("click", () => moveRelative(1));
document.getElementById("nextUnresBtn").addEventListener("click", goNextUnresolved);
document.getElementById("copyCoder1Btn").addEventListener("click", () => copyFromCoder(state.coders[0]));
document.getElementById("copyCoder2Btn").addEventListener("click", () => copyFromCoder(state.coders[1]));
document.getElementById("saveBtn").addEventListener("click", () => saveCurrent(false));
document.getElementById("saveNextBtn").addEventListener("click", () => saveCurrent(true));
document.getElementById("resNoteInput").addEventListener("input", e => {
  state.form.resolution_note = e.target.value;
});

document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    saveCurrent(true);
    return;
  }
  const tag = (e.target && e.target.tagName || "").toUpperCase();
  if (tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT") return;
  if (e.key === "[") { e.preventDefault(); moveRelative(-1); }
  else if (e.key === "]") { e.preventDefault(); moveRelative(1); }
});

async function boot() {
  const res = await fetch("/api/state");
  const data = await res.json();
  state.csvName = data.csv_name;
  state.coders = data.coders;
  state.rows = data.rows;
  document.getElementById("sheetTitle").textContent = `Adjudicator: ${data.coders.join(" vs ")}`;
  updateCounts();
  applyFilters(false);
  const firstUnres = state.filteredIndices.find(i => !isResolved(state.rows[i]));
  if (firstUnres !== undefined) await showItem(firstUnres);
}
boot();
</script>
</body>
</html>
"""


def make_handler(ctx: AdjudicateAppContext):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            pass

        def send_json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/state":
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "csv_name": str(ctx.csv_path),
                        "coders": ctx.coders,
                        "fieldnames": ctx.fieldnames,
                        "rows": ctx.rows,
                    },
                )
                return

            if parsed.path == "/api/spec":
                qs = parse_qs(parsed.query)
                item_id = (qs.get("id") or [""])[0]
                if item_id not in ctx.index_by_id:
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown item_id: {item_id}"})
                    return
                spec_path = ctx.specs_dir / f"{item_id}.md"
                if not spec_path.exists():
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": f"Missing file: {spec_path}"})
                    return
                raw_text = spec_path.read_text(encoding="utf-8", errors="replace")
                summary = extract_objective_summary(raw_text)
                self.send_json(
                    HTTPStatus.OK,
                    {
                        "item_id": item_id,
                        "file_url": extract_file_url(raw_text),
                        "summary": summary,
                        "raw_text": raw_text,
                    },
                )
                return

            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/save":
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
                item_id = str(payload.get("item_id", "")).strip()
                if item_id not in ctx.index_by_id:
                    raise ValueError(f"Unknown item_id: {item_id}")
                updates = validate_resolution_payload(payload)
            except (json.JSONDecodeError, ValueError) as exc:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            idx = ctx.index_by_id[item_id]
            for col in RESOLUTION_COLS:
                ctx.rows[idx][col] = updates[col]
            write_csv_atomic(ctx.csv_path, ctx.fieldnames, ctx.rows)
            self.send_json(HTTPStatus.OK, {"row": ctx.rows[idx]})

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Local web UI for adjudicating double-coding disagreements."
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        default="labels/double/disagreements.csv",
        help="Path to disagreements CSV (default: labels/double/disagreements.csv)",
    )
    parser.add_argument("--port", type=int, default=8766, help="Local port (default: 8766)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    csv_path = Path(args.csv_path).resolve()
    if not csv_path.exists():
        print(f"Error: CSV file not found: {csv_path}", file=sys.stderr)
        return 1

    specs_dir = csv_path.parent / "specs"
    if not specs_dir.is_dir():
        print(f"Error: specs directory not found next to CSV: {specs_dir}", file=sys.stderr)
        return 1

    ctx = AdjudicateAppContext(csv_path, specs_dir)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(ctx))
    url = f"http://127.0.0.1:{args.port}/"
    print(
        f"Serving {csv_path} ({len(ctx.rows)} items, coders={ctx.coders}) at {url}"
    )
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
