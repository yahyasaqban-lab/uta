---
name: lora-finetuning
description: "Curate JSONL instruction datasets, run LoRA/QLoRA fine-tuning, verify chat templates, and export/upload weights."
---

# LoRA / QLoRA Fine-Tuning Workflow

1. **Curate Dataset:** Store examples as clean UTF-8 JSONL (`messages` array). Deduplicate prompts, filter empty/malformed turns, strip accidental secrets or PII, and hold out a stratified validation split (`5–10%`).
2. **Verify Chat Template:** Render 2–3 training rows through the exact tokenizer `apply_chat_template` before training. Confirm role markers, EOS/stop tokens, and assistant-only loss masking match inference.
3. **Train LoRA / QLoRA:** Start with conservative, reproducible hyperparameters (`r=16–32`, `lora_alpha=2*r`, `target_modules="all-linear"`, `lr=1e-4` to `2e-4` for LoRA, cosine schedule, gradient checkpointing). Monitor eval loss—stop early if validation loss diverges from train loss.
4. **Merge, Export & Verify:** Merge adapters in full precision (`merge_and_unload()`), convert to GGUF (`convert_hf_to_gguf.py`) if targeting `llama.cpp`, and evaluate on held-out prompts before uploading to Hugging Face Hub (`hf upload` / `huggingface-cli upload`).
