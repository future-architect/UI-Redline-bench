# UI-Redline-bench

This repository provides the evaluation environment and scripts for **UI-Redline-bench**, a benchmark for Web UI code modification based on visual instructions.

**📄 Paper:** [arXiv:2612.03171](https://arxiv.org/abs/2612.03171) (accepted to Findings of EACL 2027)

**🤗 Hugging Face Dataset:** [https://huggingface.co/datasets/future-architect/UI-Redline-bench](https://huggingface.co/datasets/future-architect/UI-Redline-bench)
(The visual instruction images and metadata are hosted on Hugging Face.)

The benchmark consists of two subsets:

| | Synthetic subset | Real-world subset |
|---|---|---|
| Base websites | LLM-generated websites (3 site types × 3 CSS frameworks) | Human-authored websites from public GitHub repositories (MIT / Apache-2.0) |
| Modifications | Generated and human-verified modification suggestions | Real revisions taken from the commit histories |
| Instances | 175 cases × 2 styles (handwritten / digital) = 350 | 61 revision pairs × 2 styles = 122 |
| Output format | Full HTML/CSS files | Edits only (search-and-replace format) |
| Code in this repo | `data/{news,onlinestore,portfolio}/` | `data/real_world/` |
| Hugging Face config | `synthetic` (default) | `real_world` |

## Repository Structure

```text
.
├── data/
│   ├── news/ onlinestore/ portfolio/   # Synthetic subset
│   │   └── bootstrap/ tailwind/ vanilla/
│   │       ├── src/                    # Original website (index.html, styles.css, images/)
│   │       └── ref_XX/                 # Reference website (ground truth)
│   └── real_world/                     # Real-world subset
│       └── <owner>__<repo>__<commit>/
│           ├── before/                 # Text files before the revision (model input)
│           ├── after/                  # Text files after the revision (ground truth)
│           ├── metadata.json           # Repository, commit, license, and the patch of the commit
│           └── LICENSE                 # License of the original repository
├── script/
│   ├── llm_utils.py                    # Common utilities for LLM clients
│   ├── prediction_based_on_image_gpt5.py           # Synthetic: GPT-5 / GPT-5.4 (Azure OpenAI / OpenAI)
│   ├── prediction_based_on_image_claude.py         # Synthetic: Claude Sonnet 4 (Bedrock)
│   ├── prediction_based_on_image_claude_sonnet5.py # Synthetic: Claude Sonnet 5 (Bedrock)
│   ├── prediction_based_on_image_gemini.py         # Synthetic: Gemini 2.5 Pro / 3.1 Pro
│   ├── prediction_based_on_image_qwen.py           # Synthetic: Qwen3-VL-32B-Thinking (vLLM)
│   ├── llm_eval.py / llm_eval_claude.py / llm_eval_gemini.py  # Synthetic: judges (GPT-5 / Claude Sonnet 4 / Gemini 2.5 Pro)
│   ├── real_world/                     # Real-world subset (edit-replacement setting)
│   │   ├── predict_edits_gpt.py        # GPT-5 / GPT-5.4
│   │   ├── predict_edits_claude.py     # Claude Sonnet 4 / Claude Sonnet 5
│   │   ├── predict_edits_gemini.py     # Gemini 2.5 Pro / Gemini 3.1 Pro
│   │   ├── predict_edits_qwen.py       # Qwen3-VL-32B-Thinking (vLLM)
│   │   ├── apply_edits.py              # Apply the predicted edits to before/
│   │   ├── llm_eval_edits_{gpt5,claude,gemini}.py  # Judges
│   │   └── prompts.py / judge_prompts.py / rw_utils.py
│   ├── launch_vllm_server.sh           # Launch script for vLLM server (Qwen)
│   └── setup_images.py                 # Helper script to distribute image assets (synthetic)
├── cpu-env/                            # Environment for API-based models & evaluation
└── gpu-env/                            # Environment for local models (vLLM/Qwen)
```

## Setup

This project uses **[uv](https://github.com/astral-sh/uv)** for dependency management.
We separate environments into **`cpu-env`** (for API-based models and evaluation) and **`gpu-env`** (for local models needing CUDA).

### 1. Install uv (if not installed)

This project uses **[uv](https://github.com/astral-sh/uv)**.

### 2. Setup Environments

Run the sync command for the environment you need.

**For API Models & Evaluation (CPU):**
This environment is used for GPT, Claude, Gemini scripts, and the evaluation scripts.

```bash
uv sync --project cpu-env
```

**For Local Models (GPU):**
This environment is used for running Qwen (vLLM). Requires NVIDIA drivers.

```bash
uv sync --project gpu-env
```

### 3. Setup Image Assets (synthetic subset)

By default, image assets are stored only in the `src` directories to avoid duplication. To make the `ref` (Reference) HTML files render correctly in a browser or for evaluation, run the following script using the `cpu-env`.

```bash
uv run --project cpu-env script/setup_images.py
```

Now you can open any `index.html` (e.g., `data/news/bootstrap/ref_01/index.html`) in your browser to inspect the UI.

### 4. Get the Instruction Images

The instruction images are hosted on Hugging Face.

```python
from datasets import load_dataset

synthetic = load_dataset("future-architect/UI-Redline-bench", "synthetic", split="test")
real_world = load_dataset("future-architect/UI-Redline-bench", "real_world", split="test")
```

The path fields of each record (e.g., `src_html_path`, `before_dir`) are relative to the root of this repository.

The command-line examples below take the instruction image as a file.
To save all instruction images under `instruction_images/`, run the following at the root of this repository:

```bash
uv run --project cpu-env python - <<'EOF'
import os
from datasets import load_dataset

def save(image, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)

# instruction_images/synthetic/<style>/<web_type>/<css_framework>/ref_XX.png
for ex in load_dataset("future-architect/UI-Redline-bench", "synthetic", split="test"):
    case = os.path.dirname(ex["ref_html_path"]).removeprefix("data/")
    save(ex["image_instruct"], f"instruction_images/synthetic/{ex['style']}/{case}.png")

# instruction_images/real_world/<style>/<entry_id>.png
for ex in load_dataset("future-architect/UI-Redline-bench", "real_world", split="test"):
    save(ex["image_instruct"], f"instruction_images/real_world/{ex['style']}/{ex['entry_id']}.png")
EOF
```

## Prerequisites (API Keys)

Set the environment variables corresponding to the model you wish to use.

**For GPT (Azure OpenAI / OpenAI):**

```bash
# Azure OpenAI (Recommended)
export AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com/"
export OPENAI_API_KEY="your-api-key"
export OPENAI_API_VERSION="2024-10-21"

# Or Standard OpenAI
export OPENAI_API_KEY="your-api-key"
```

**For Claude (AWS Bedrock):**

```bash
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export AWS_DEFAULT_REGION="ap-northeast-1" # Region supporting the model
```

The Bedrock model IDs (inference profiles) depend on your region. Use `--model` to override the defaults.

**For Gemini (Google GenAI):**

```bash
export GEMINI_API_KEY="your-api-key"
```

**For Qwen (Local vLLM):**
You need a GPU environment (e.g., 4x GPUs for 32B model tensor parallelism) to run the local model.
Start the vLLM server using the `gpu-env` **before** running inference:

```bash
uv run --project gpu-env bash script/launch_vllm_server.sh
```

This will start the OpenAI-compatible server at `http://localhost:8000` with API key `local`.

## Synthetic Subset

### Inference

The models output the full modified HTML and CSS.

**Example usage (GPT-5) [CPU Env]:**

```bash
uv run --project cpu-env script/prediction_based_on_image_gpt5.py \
  --html_path "data/news/bootstrap/src/index.html" \
  --css_path "data/news/bootstrap/src/styles.css" \
  --image "instruction_images/synthetic/handwritten/news/bootstrap/ref_01.png" \
  --output "output/gpt-5/news/bootstrap/ref_01"
```

**Example usage (Qwen via vLLM) [GPU Env]:**

```bash
uv run --project gpu-env script/prediction_based_on_image_qwen.py \
  --html_path "data/news/bootstrap/src/index.html" \
  --css_path "data/news/bootstrap/src/styles.css" \
  --image "instruction_images/synthetic/handwritten/news/bootstrap/ref_01.png" \
  --output "output/qwen/news/bootstrap/ref_01"
```

**Available Scripts:**

| Model | Script | Env |
|---|---|---|
| GPT-5 | `script/prediction_based_on_image_gpt5.py` | `cpu-env` |
| GPT-5.4 | `script/prediction_based_on_image_gpt5.py --model gpt-5.4` | `cpu-env` |
| Claude Sonnet 4 | `script/prediction_based_on_image_claude.py` | `cpu-env` |
| Claude Sonnet 5 | `script/prediction_based_on_image_claude_sonnet5.py` | `cpu-env` |
| Gemini 2.5 Pro | `script/prediction_based_on_image_gemini.py` | `cpu-env` |
| Gemini 3.1 Pro | `script/prediction_based_on_image_gemini.py --model gemini-3.1-pro-preview` | `cpu-env` |
| Qwen3-VL-32B-Thinking | `script/prediction_based_on_image_qwen.py` | `gpu-env` |

### Evaluation

Each prediction is scored by three LLM judges (GPT-5, Claude Sonnet 4, and Gemini 2.5 Pro) on a 0/1/2 scale.
In the paper, we take the median of the three judges for each instance and report it on a 0–100 scale (×50).

```bash
for judge in llm_eval llm_eval_claude llm_eval_gemini; do
  uv run --project cpu-env script/${judge}.py \
    --org_html "data/news/bootstrap/src/index.html" \
    --org_css "data/news/bootstrap/src/styles.css" \
    --ref_html "data/news/bootstrap/ref_01/index.html" \
    --ref_css "data/news/bootstrap/ref_01/styles.css" \
    --pred_html "output/gpt-5/news/bootstrap/ref_01/index.html" \
    --pred_css "output/gpt-5/news/bootstrap/ref_01/styles.css" \
    --image "instruction_images/synthetic/handwritten/news/bootstrap/ref_01.png" \
    --output "output/gpt-5/news/bootstrap/ref_01/${judge}.json"
done
```

## Real-World Subset

Real-world websites consist of many files, so the models output only the edits.
Each edit consists of the target file, the string to be replaced, and its replacement (search-and-replace format).
The model input consists of the text files in `before/` (HTML, CSS, JavaScript, and JSON) and the instruction image.

### 1. Inference

```bash
ENTRY=data/real_world/<owner>__<repo>__<commit>
uv run --project cpu-env script/real_world/predict_edits_gpt.py \
  --entry_dir "$ENTRY" \
  --image "instruction_images/real_world/handwritten/<owner>__<repo>__<commit>.png" \
  --output "output_real/gpt-5/handwritten/<owner>__<repo>__<commit>"
```

This writes `edits.json` (the predicted edits) and `raw_response.txt` to the output directory.

| Model | Script | Env |
|---|---|---|
| GPT-5 / GPT-5.4 | `script/real_world/predict_edits_gpt.py [--model gpt-5.4]` | `cpu-env` |
| Claude Sonnet 4 / Sonnet 5 | `script/real_world/predict_edits_claude.py [--model claude-sonnet-5]` | `cpu-env` |
| Gemini 2.5 Pro / 3.1 Pro | `script/real_world/predict_edits_gemini.py [--model gemini-3.1-pro-preview]` | `cpu-env` |
| Qwen3-VL-32B-Thinking | `script/real_world/predict_edits_qwen.py` | `gpu-env` |

### 2. Applying the Edits

```bash
OUT=output_real/gpt-5/handwritten/<owner>__<repo>__<commit>
uv run --project cpu-env script/real_world/apply_edits.py \
  --entry_dir "$ENTRY" --edits "$OUT/edits.json" --output "$OUT/predicted_after"
```

Each edit is applied by locating the string to be replaced in the target file.
If the string is not found, the edit is not applied; if it occurs more than once, its first occurrence is replaced.
The status of each edit is recorded in `apply_report.json`.

### 3. Evaluation

The judges receive the original code in full, and the ground truth and the prediction as diffs against the original code.
The ground truth is the patch of the real commit (`metadata.json`).

```bash
for judge in gpt5 claude gemini; do
  uv run --project cpu-env script/real_world/llm_eval_edits_${judge}.py \
    --entry_dir "$ENTRY" \
    --pred_dir "$OUT/predicted_after" \
    --image "instruction_images/real_world/handwritten/<owner>__<repo>__<commit>.png" \
    --output "$OUT/${judge}-score.json"
done
```

If inference failed and `predicted_after` does not exist, the instance is scored 0.

## License

* **Code** (`script/`, `cpu-env/`, `gpu-env/`): MIT License (see [`LICENSE`](LICENSE)). The `LICENSE` file at the repository root applies to the code only; the data are licensed as follows.
* **Synthetic subset** (`data/news`, `data/onlinestore`, `data/portfolio`): CC BY 4.0. The code and the image assets (`src/images/`) of the websites were generated with GPT-5.
* **Real-world subset** (`data/real_world`): each entry is distributed under the license of its original repository (MIT or Apache-2.0), which is included as `LICENSE` in the entry directory together with the attribution information (repository name and commit hash) in `metadata.json`. See [`data/real_world/README.md`](data/real_world/README.md).
  The entries only contain the text files (HTML, CSS, JavaScript, and JSON) that are loaded from `index.html`; images and other binary files are not included.

## Citation

This paper has been accepted to Findings of EACL 2027. Until the proceedings are published, please cite the arXiv version:

```bibtex
@misc{hiai2026uiredline,
  title={{UI}-Redline-bench: A Benchmark for Web {UI} Code Modification based on Redline Instructions},
  author={Hiai, Satoshi and Fujii, Ryo and Kishinami, Yosuke and Morishita, Makoto},
  year={2026},
  eprint={2612.03171},
  archivePrefix={arXiv},
  primaryClass={cs.CL},
  url={https://arxiv.org/abs/2612.03171}
}
```
