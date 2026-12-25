"""Apply predicted edits (edits.json) to before/ and reconstruct the modified code.

Each edit {file_name, old_string, new_string} replaces old_string with new_string
(Appendix J of the paper). Edits are applied sequentially in the order of edits.json:
  * old_string occurs exactly once  -> replaced                      (status: ok)
  * old_string does not occur       -> the edit is not applied       (status: not_found)
  * old_string occurs more than once-> the first occurrence replaced (status: ok_ambiguous)
The result is written to <output> (same structure as before/) and apply_report.json next to it.
"""
import argparse
import json
import shutil
from pathlib import Path


def _resolve_file(file_name: str, available):
    """Resolve the file_name given by the model to a relative path in before/."""
    fn = file_name.strip().lstrip("./")
    if fn in available:
        return fn
    # fall back to a unique basename match (e.g., "styles.css" -> "css/styles.css")
    base = fn.split("/")[-1]
    matches = [a for a in available if a == base or a.split("/")[-1] == base]
    return matches[0] if len(matches) == 1 else None


def apply_edits(before_dir: Path, edits_json: Path, out_dir: Path):
    edits = json.loads(edits_json.read_text(encoding="utf-8")).get("edits", [])

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    contents = {p.relative_to(before_dir).as_posix(): p.read_text(encoding="utf-8", errors="replace")
                for p in sorted(before_dir.rglob("*")) if p.is_file()}
    available = set(contents)

    results = []
    for idx, e in enumerate(edits):
        file_name, old, new = e.get("file_name", ""), e.get("old_string", ""), e.get("new_string", "")
        rel = _resolve_file(file_name, available)
        rec = {"index": idx, "file_name": file_name, "resolved": rel}
        if rel is None:
            rec["status"] = "file_not_found"
        elif old == "":
            rec["status"] = "empty_old_string"
        else:
            count = contents[rel].count(old)
            if count == 0:
                rec["status"] = "not_found"
            else:
                contents[rel] = contents[rel].replace(old, new, 1)
                rec["status"] = "ok" if count == 1 else "ok_ambiguous"
                if count > 1:
                    rec["occurrences"] = count
        results.append(rec)

    for rel, text in contents.items():
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8")

    n_ok = sum(1 for r in results if r["status"].startswith("ok"))
    report = {"num_edits": len(edits), "applied": n_ok, "failed": len(edits) - n_ok, "results": results}
    (out_dir.parent / "apply_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entry_dir", required=True, help="Path to a real-world entry (contains before/)")
    parser.add_argument("--edits", required=True, help="Path to edits.json produced by predict_edits_*.py")
    parser.add_argument("--output", required=True, help="Output directory for the modified code")
    args = parser.parse_args()

    rep = apply_edits(Path(args.entry_dir) / "before", Path(args.edits), Path(args.output))
    print(f"applied {rep['applied']}/{rep['num_edits']} edits -> {args.output}")


if __name__ == "__main__":
    main()
