"""Export an anonymized replication package for double-blind review.

Usage:
    python src/export_package.py [OUT_DIR] [--ref HEAD] [--force]

Reads the tracked files of a git commit (default HEAD, so uncommitted edits are never exported), keeps only
the paths the package needs, and writes them to OUT_DIR (default: ../openspec-fossils-package, outside this
repository). On the way it
  * renames the double-coding coders "nghiep" / "tran" to "coder1" / "coder2", in file names and in the text
    of code, configuration and result files (Coder 1 / Coder 2 in the paper; the v2 sheets already use the
    neutral keys N and T);
  * drops the author_login and author_name columns of data/derived/commit_actor_examples.csv and replaces
    the names of human co-authors in its trailers column with <person>;
  * replaces README.md with src/package_readme.md;
  * scans every exported text file for author, institution, course and local-path terms and exits with
    status 1 if any remains.

Spec texts and raw LLM outputs are third-party content from SpecMine. They are copied byte for byte: the
coder renaming is never applied to them, so a spec that happens to contain the word "tran" stays as it is.
This script, the proposal, the course report and private notes are not exported.
"""
import argparse
import csv
import io
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level paths that go into the package (everything else is left out).
INCLUDE = (
    "src/", "results/", "labels/", "data/derived/", "data/CHECKSUMS.txt",
    "requirements.txt", ".gitignore", "report/numbers.tex", "report/project.bib", "report/msr2027/",
)
EXCLUDE = (
    "src/export_package.py", "src/package_readme.md",
    "results/figures/slides/",
    "report/msr2027/paper.pdf",
)

# Third-party content: copied verbatim, never rewritten.
VERBATIM = re.compile(r"(^labels/.*/(specs|specs_numbered|items)/|/raw/|/raw_failed/|^labels/llm/colab/outputs_"
                      r"|^labels/llm/runs/[^/]+/labels\.csv$)")

CODER_RENAMES = (
    (re.compile(r"nghiep"), "coder1"),
    (re.compile(r"Nghiep"), "Coder1"),
    (re.compile(r"(?<![A-Za-z])tran(?![A-Za-z])"), "coder2"),
    (re.compile(r"(?<![A-Za-z])Tran(?![A-Za-z])"), "Coder2"),
    # The working repository's name and location.
    (re.compile(r"sdd-fossil"), "openspec-fossils"),
    (re.compile(r"/mnt/data/Fall26/DevOps/FinalProject"), "/path/to/package"),
)

# Terms that must not survive anywhere in the package, third-party content included (case-insensitive).
LEAK_TERMS = re.compile(
    r"nghiep|tran vo|polytechnique|montr[eé]al|log6309|qiaolin|heng li|fall26|sdd-fossil", re.IGNORECASE)
# Checked only outside third-party content, where specs and LLM outputs may hold them legitimately
# (Vietnamese owner names, home paths quoted from specs).
LEAK_LOCAL = re.compile(r"(?<![A-Za-z])tran(?![A-Za-z])|(?<![\w.-])/home/|(?<![\w.-])/mnt/data", re.IGNORECASE)

DROP_COLUMNS = {"data/derived/commit_actor_examples.csv": ("author_login", "author_name")}
# Co-author trailers: keep agent and bot names (they show why a commit counts as agent-authored), replace a
# person's name with <person>.
TRAILER_COLUMNS = {"data/derived/commit_actor_examples.csv": ("trailers",)}
NON_PERSON = re.compile(r"claude|anthropic|copilot|cursor|codex|openai|chatgpt|gpt-|gemini|devin|kilo|"
                        r"\bagents?\b|\[bot\]", re.IGNORECASE)
TRAILER = re.compile(r"(co-authored-by:\s*)([^|]*?)(\s*(?:\||$))", re.IGNORECASE)


def redact_trailers(value):
    return TRAILER.sub(lambda m: m.group(1) + (m.group(2) if NON_PERSON.search(m.group(2)) else "<person>")
                       + m.group(3), value)

TEXT_SUFFIXES = {".py", ".sh", ".md", ".txt", ".csv", ".json", ".jsonl", ".tex", ".bib", ".ipynb", ".yml",
                 ".yaml", ".toml", ".cfg", ".ini", ".bst", ".cls", ""}


def git(*args, binary=False):
    out = subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True)
    return out.stdout if binary else out.stdout.decode()


def selected(paths):
    for p in paths:
        if p.startswith(EXCLUDE) or p in EXCLUDE:
            continue
        if p.startswith(INCLUDE) or p in INCLUDE:
            yield p


def rename_path(p):
    if VERBATIM.search(p):
        return p
    for rx, new in CODER_RENAMES:
        p = rx.sub(new, p)
    return p


def rewrite_text(path, text):
    for rx, new in CODER_RENAMES:
        text = rx.sub(new, text)
    cols = DROP_COLUMNS.get(path)
    if cols:
        rows = list(csv.DictReader(io.StringIO(text)))
        for r in rows:
            for c in TRAILER_COLUMNS.get(path, ()):
                r[c] = redact_trailers(r[c])
        keep = [c for c in rows[0].keys() if c not in cols] if rows else []
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=keep, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        text = buf.getvalue()
    return text


def scan(out):
    hits = []
    for f in sorted(out.rglob("*")):
        if not f.is_file() or f.suffix not in TEXT_SUFFIXES and f.suffix != ".pdf":
            continue
        rel = f.relative_to(out).as_posix()
        if LEAK_TERMS.search(rel):
            hits.append(f"{rel}: path")
        if f.suffix == ".pdf":
            continue  # figures carry no names; PDF metadata is checked below
        text = f.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            m = LEAK_TERMS.search(line) or (None if VERBATIM.search(rel) else LEAK_LOCAL.search(line))
            if m:
                hits.append(f"{rel}:{n}: {m.group(0)!r} in {line.strip()[:120]}")
    for f in sorted(out.rglob("*.pdf")):
        meta = subprocess.run(["pdfinfo", str(f)], capture_output=True, text=True).stdout
        m = LEAK_TERMS.search(meta)
        if m:
            hits.append(f"{f.relative_to(out)}: PDF metadata {m.group(0)!r}")
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", nargs="?", default=str(ROOT.parent / "openspec-fossils-package"))
    ap.add_argument("--ref", default="HEAD", help="git commit to export (default HEAD)")
    ap.add_argument("--force", action="store_true", help="overwrite OUT_DIR if it exists")
    args = ap.parse_args()

    out = Path(args.out).resolve()
    if out == ROOT or ROOT in out.parents:
        sys.exit("OUT_DIR must be outside this repository")
    if out.exists():
        if not args.force:
            sys.exit(f"{out} exists; pass --force to overwrite")
        shutil.rmtree(out)

    paths = git("ls-tree", "-r", "--name-only", args.ref).splitlines()
    n = 0
    for p in selected(paths):
        data = git("show", f"{args.ref}:{p}", binary=True)
        dest = out / rename_path(p)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not VERBATIM.search(p) and Path(p).suffix in TEXT_SUFFIXES:
            dest.write_text(rewrite_text(p, data.decode("utf-8")), encoding="utf-8")
        else:
            dest.write_bytes(data)
        if p.endswith(".sh"):
            dest.chmod(0o755)
        n += 1
    shutil.copyfile(ROOT / "src" / "package_readme.md", out / "README.md")
    n += 1

    hits = scan(out)
    print(f"exported {n} files from {args.ref} to {out}")
    if hits:
        print(f"{len(hits)} possible identity leaks; fix them before sharing:")
        print("\n".join(hits))
        sys.exit(1)
    print("leak scan: clean")


if __name__ == "__main__":
    main()
