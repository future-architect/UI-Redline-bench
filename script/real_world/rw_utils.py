"""Shared helpers for the real-world subset scripts.

Each real-world entry is a directory `data/real_world/<owner>__<repo>__<commit>/` with
    before/         text files of the website before the revision (model input)
    after/          text files of the website after the revision (ground truth)
    metadata.json   repository / commit information and the patch of the commit
    LICENSE         license of the original repository
"""
import base64
import json
import sys
from mimetypes import guess_type
from pathlib import Path

# Make `llm_utils` (in the parent `script/` directory) importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Text files given to the model / judge, and their presentation order (html -> css -> js -> json).
INPUT_EXTS = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".json"}
_ORDER = {".html": 0, ".htm": 0, ".css": 1, ".js": 2, ".mjs": 2, ".cjs": 2, ".json": 3}


def load_input_files(code_dir: Path):
    """Return a list of (relpath, content) for the text files under `code_dir`, in presentation order."""
    files = []
    for p in sorted(Path(code_dir).rglob("*")):
        if not p.is_file() or p.suffix.lower() not in INPUT_EXTS:
            continue
        rel = p.relative_to(code_dir).as_posix()
        files.append((rel, p.read_text(encoding="utf-8", errors="replace")))
    files.sort(key=lambda rc: (_ORDER.get(Path(rc[0]).suffix.lower(), 9), rc[0]))
    return files


def image_to_base64(image_path) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def image_to_data_url(image_path) -> str:
    mime_type, _ = guess_type(str(image_path))
    return f"data:{mime_type or 'image/png'};base64,{image_to_base64(image_path)}"


def parse_json_response(text: str, required_keys):
    """Strip code fences and parse the JSON object (common post-processing for all models)."""
    text = text.strip()
    if text.startswith("```"):
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            raise ValueError("no JSON object in response")
        text = text[start:end + 1]
    # strict=False: allow raw control characters (e.g., tabs) inside strings
    obj = json.loads(text, strict=False)
    if not isinstance(obj, dict) or any(k not in obj for k in required_keys):
        raise ValueError(f"missing keys {required_keys} in response")
    return obj


def save_prediction(output_dir: Path, model_name: str, entry_dir: Path, files, latency, chat_response):
    """Save raw_response.txt and edits.json (or error_response.txt on parse failure)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "raw_response.txt").write_text(chat_response, encoding="utf-8")
    try:
        parsed = parse_json_response(chat_response, ["edits"])
    except Exception as e:
        (output_dir / "error_response.txt").write_text(f"parse error: {e}\n\n{chat_response}", encoding="utf-8")
        print(f"parse error: {e}", file=sys.stderr)
        return None
    parsed["_meta"] = {
        "entry": Path(entry_dir).name,
        "model": model_name,
        "latency_sec": latency,
        "input_files": [rp for rp, _ in files],
        "num_edits": len(parsed["edits"]),
    }
    (output_dir / "edits.json").write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{parsed['_meta']['num_edits']} edits saved to {output_dir / 'edits.json'} [{latency:.1f}s]")
    return parsed


def save_error(output_dir: Path, message: str):
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "error_response.txt").write_text(f"request failed: {message}", encoding="utf-8")
    print(f"request failed: {message}", file=sys.stderr)


def add_common_args(parser, default_model):
    parser.add_argument("--entry_dir", required=True,
                        help="Path to a real-world entry, e.g., data/real_world/<owner>__<repo>__<commit>")
    parser.add_argument("--image", required=True, help="Path to the instruction image")
    parser.add_argument("--output", required=True, help="Output directory (edits.json, raw_response.txt)")
    parser.add_argument("--model", default=default_model, help="Model name")


# ---------------------------------------------------------------------------
# Evaluation (LLM-as-a-judge)
# ---------------------------------------------------------------------------

def build_judge_text(entry_dir: Path, pred_dir: Path) -> str:
    """Build the judge prompt: original code in full, ground truth / prediction as diffs."""
    from judge_prompts import (USER_PROMPT_SOFT_GROUND_TRUTH_DIFF, build_gt_changes_block,
                               build_pred_changes_block)
    from prompts import build_files_block

    entry_dir, pred_dir = Path(entry_dir), Path(pred_dir)
    org_files = load_input_files(entry_dir / "before")
    pred_files = load_input_files(pred_dir)
    # Ground truth = patch of the commit, restricted to the files in after/
    allowed = {rp for rp, _ in load_input_files(entry_dir / "after")}
    gt_changes = build_gt_changes_block(entry_dir / "metadata.json", allowed)
    # Prediction = unified diff between before/ and the code with the predicted edits applied
    pred_changes = build_pred_changes_block(org_files, pred_files)
    return USER_PROMPT_SOFT_GROUND_TRUTH_DIFF.format(
        INSERT_ORIGINAL_FILES=build_files_block(org_files),
        INSERT_GROUND_TRUTH_CHANGES=gt_changes,
        INSERT_MODEL_PREDICTION_CHANGES=pred_changes,
    )


def add_judge_args(parser, default_model):
    parser.add_argument("--entry_dir", required=True,
                        help="Path to a real-world entry, e.g., data/real_world/<owner>__<repo>__<commit>")
    parser.add_argument("--pred_dir", required=True,
                        help="Directory with the modified code produced by apply_edits.py")
    parser.add_argument("--image", required=True, help="Path to the instruction image")
    parser.add_argument("--output", required=True, help="Path to the output JSON file")
    parser.add_argument("--model", default=default_model, help="Judge model name")


def write_judge_result(output_path, result, error=None):
    """Write {reasoning, score} (score in 0/1/2), or an error record with score "-"."""
    with open(output_path, "w", encoding="utf-8") as f:
        if result is not None:
            f.write(json.dumps(result) + "\n")
        else:
            f.write(json.dumps({"reasoning": "connection_error", "error": error, "score": "-"}) + "\n")


def no_prediction(pred_dir, output_path) -> bool:
    """If there is no prediction (e.g., inference failed), the instance is scored 0."""
    if Path(pred_dir).is_dir():
        return False
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"reasoning": "no_prediction", "score": 0}) + "\n")
    print(f"no prediction found at {pred_dir}; scored 0")
    return True
