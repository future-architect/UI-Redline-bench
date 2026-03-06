#!/bin/bash
TP_SIZE=${1:-4}
echo "Starting vLLM server with tensor-parallel-size: $TP_SIZE"
vllm serve Qwen/Qwen3-VL-32B-Thinking \
--tensor-parallel-size "$TP_SIZE" \
--trust-remote-code \
--reasoning-parser qwen3 \
--limit-mm-per-prompt.video 0 \
--limit-mm-per-prompt.image 2 \
--gpu-memory-utilization 0.95 \
--max_model_len 50000 \
--max_num_seqs 1 \
--api-key local