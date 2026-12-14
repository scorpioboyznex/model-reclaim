# 🗄️ model-reclaim

**Your AI models are eating your disk — twice.**

[![CI](https://github.com/scorpioboyznex/model-reclaim/actions/workflows/ci.yml/badge.svg)](https://github.com/scorpioboyznex/model-reclaim/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#install)
[![Free](https://img.shields.io/badge/free-no%20account%2C%20no%20upload-brightgreen.svg)](#install)

Every local AI tool keeps its own copy of your models. The same 8B model in
Ollama, LM Studio and HuggingFace is **31 GB for one model**. One developer
audited his machine and found **68 GB** buried across four AI caches, the
same models downloaded twice, Ollama blobs named with random hashes so you
can't tell what they even are.

Paid apps now charge $10–29 to show you this. **model-reclaim does it free,
open-source, locally, in 10 seconds** — one report across all four stores:

- 🔍 **Ollama** — manifests decoded to real model names, orphan blobs flagged
- 🔍 **LM Studio** — every GGUF mapped by publisher/model
- 🔍 **HuggingFace** — hub cache with symlinks resolved, each blob counted once
- 🔍 **ComfyUI** — checkpoints, LoRAs, VAE, CLIP, diffusion models

## Install

One command, zero dependencies (Python 3.9+ standard library only):

```bash
curl -fsSL https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main/install.sh | bash
```

Or just grab the single file:

```bash
curl -O https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main/model_reclaim.py
python3 model_reclaim.py
```

No account. No upload. Your models never leave your machine.

## What it looks like

```
🗄️  model-reclaim — your AI models, mapped

TOOL           MODELS  FILES        SIZE
----------------------------------------
ollama              2      2      9.0 MB
lmstudio            1      1      6.0 MB
huggingface         2      2      9.0 MB
comfyui             1      1      4.0 MB
----------------------------------------
TOTAL                            28.0 MB

Duplicate groups (2):

  6.0 MB × 3 copies → reclaim 12.0 MB
    [keep ] [huggingface] bartowski/Meta-Llama-3.1-8B-GGUF
    [dupe ] [lmstudio] lmstudio-community/Meta-Llama-3.1-8B-GGUF
    [dupe ] [ollama] registry.ollama.ai/llama3.1:8b

💾 You can reclaim 18.0 MB (4 redundant file(s)).
```

*(Demo fixture numbers — run `model-reclaim --demo` to see it on synthetic
stores. On a real machine that last line reads in gigabytes.)*

## Usage

```bash
model-reclaim                 # read-only scan, human report
model-reclaim --json          # machine-readable (CI, scripts)
model-reclaim --html out.html # neon dashboard you can open in a browser
model-reclaim --fast          # sample-hash big files (labelled estimated)
model-reclaim --demo          # synthetic fixture, touches nothing real

# Custom store locations:
model-reclaim --ollama /data/ollama/models --hf /data/hf/hub \
              --lmstudio /data/lmstudio/models --comfyui ~/ComfyUI
```

Exit codes: `0` clean · `2` reclaimable space found · `1` error — drop it in
CI or a cron job and get told when your model hoard grows back.

## Safe by design

- **Scanning is read-only.** Nothing is modified, ever, without `--apply`.
- **`--apply` never permanently deletes.** Redundant copies are *moved* to a
  dated trash folder (`~/.model-reclaim-trash/2026-12-14-…/`) with a
  `recovery-manifest.json` (original path, size, SHA-256). Restore is a
  move back; empty the trash when you're sure.
- **The last copy is never touched.** One keeper per duplicate group always
  survives, and a referenced copy always wins over an orphan blob.
- **Orphans are first-class.** Blobs no Ollama manifest or HuggingFace
  snapshot references anymore are exactly the gigabytes `ollama rm` and
  Finder can't show you.
- Files modified in the last minute (possibly in use) are skipped by
  `--apply` and reported.
- Symlinks escaping a store root are never followed (HuggingFace snapshot
  links inside the cache are resolved and counted once).

Different quantizations are different files and are **never** merged —
Q4_K_M and Q8_0 of the same model are both kept.

## FAQ

**Is this really free?** Yes — MIT, no account, no telemetry, no upload.
Similar paid tools charge $10–29; this is the open-source answer.

**Will it break my Ollama / LM Studio setup?** The scan can't — it's
read-only. `--apply` only moves *redundant* copies (exact byte duplicates
or unreferenced orphans) to a recoverable trash folder, and prints every
path before asking.

**Why not just `ollama rm` / `hf cache prune`?** Those only see their own
store. They can't tell you the same model also lives in LM Studio and
ComfyUI, and they don't surface orphan blobs. Cross-tool is the whole point.

**Windows / macOS / Linux?** All three — pure Python stdlib. Default paths
cover the standard locations; every store can be overridden by flag or the
usual env vars (`OLLAMA_MODELS`, `HF_HOME`, `HF_HUB_CACHE`).

**How fast is the hash on 40 GB files?** Full SHA-256 only runs on files
whose sizes already match. `--fast` samples head/middle/tail instead and
labels the result *estimated*.

## Sister tools

- [MetaClean](https://github.com/scorpioboyznex/metaclean) — free metadata
  remover for photos & videos, 100% local
- [freellmwatch](https://github.com/scorpioboyznex/freellmwatch) — are your
  free LLM API keys still alive?

## License

MIT © Scorpio Boyz Nex — *Silent. Loyal. Next.*

**Comment SPACE** and we'll send you the link. 🦂
