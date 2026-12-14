<div align="center">

<img src="docs/banner.png" alt="model-reclaim — free duplicate AI model finder for Ollama, LM Studio, HuggingFace and ComfyUI, reclaim disk space from duplicate GGUF models, neon blue cyberpunk banner" width="100%">

# 🗄️ model-reclaim

### Free Duplicate AI Model Finder — Reclaim Your Disk from Ollama, LM Studio, HuggingFace & ComfyUI

**68 GB of AI models. Half of it duplicates. See exactly what you can reclaim — in 10 seconds.**

Ollama · LM Studio · HuggingFace · ComfyUI · GGUF · orphan blobs

[![Free](https://img.shields.io/badge/Free-No_Account_No_Upload-00d4ff?style=for-the-badge)](#-install)
[![Tests](https://github.com/scorpioboyznex/model-reclaim/actions/workflows/ci.yml/badge.svg)](https://github.com/scorpioboyznex/model-reclaim/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-ff2ea6?style=for-the-badge)](LICENSE)
[![100% Local](https://img.shields.io/badge/100%25-Local-0891b2?style=for-the-badge)](#-safe-by-design)
[![Read-Only Scan](https://img.shields.io/badge/Scan-Read--Only-0e7490?style=for-the-badge)](#-safe-by-design)
[![Zero Dependencies](https://img.shields.io/badge/Single_File-Zero_Dependencies-155e75?style=for-the-badge)](#-install)

**One command. No account. Your models never leave your machine.**

```bash
curl -fsSL https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main/install.sh | bash
```

<img src="docs/screenshot.png" alt="model-reclaim terminal report — duplicate local AI models across Ollama, LM Studio, HuggingFace and ComfyUI with reclaimable disk space" width="860">

### 🎬 Demo — scan, find duplicates, reclaim

<img src="docs/demo.gif" alt="model-reclaim demo: scanning four AI model stores, finding duplicate GGUF models, reclaimable space report" width="520">

</div>

---

## 🤔 Why model-reclaim?

Every local AI tool keeps its own copy of your models. The same 8B model in
Ollama, LM Studio and HuggingFace is **31 GB for one model**. One developer
audited his machine and found **68 GB** buried across four AI caches — the
same models downloaded twice, Ollama blobs named with random hashes so you
can't tell what they even are.

Paid apps now charge $10–29 to show you this. **model-reclaim does it free,
open-source, locally** — one report across all four stores, and it never
touches anything without `--apply`.

model-reclaim is a **duplicate model finder**, **disk cleanup tool** and
**model manager** for **local AI**: find **duplicate GGUF** files, **orphan
Ollama blobs** and **HuggingFace cache** waste, check how much **disk space**
your **local LLM** collection really uses, and **reclaim gigabytes** safely —
a free **storage cleaner** for Ollama, LM Studio, HuggingFace and ComfyUI
that runs 100% locally with zero dependencies.

## ✨ Features

- 🔍 **Ollama** — manifests decoded to real model names, orphan blobs flagged
- 🔍 **LM Studio** — every GGUF mapped by publisher/model
- 🔍 **HuggingFace** — hub cache with symlinks resolved, each blob counted once
- 🔍 **ComfyUI** — checkpoints, LoRAs, VAE, CLIP, diffusion models
- 🧬 **Exact duplicates only** — size + SHA-256; different quantizations
  (Q4_K_M vs Q8_0) are different files and are **never** merged
- 👻 **Orphan detection** — blobs no manifest or snapshot references anymore
- 🌐 **Neon HTML dashboard** — `--html out.html`, open it in any browser
- 🤖 **Script-friendly** — `--json` output, exit codes `0` clean ·
  `2` reclaimable found · `1` error, drop it in CI or cron
- 🔒 **100% local** — no server, no upload, no account, no telemetry

## 📥 Install

### One command (zero dependencies, Python 3.9+ stdlib only)

```bash
curl -fsSL https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main/install.sh | bash
```

### Or just grab the single file

```bash
curl -O https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main/model_reclaim.py
python3 model_reclaim.py
```

No account. No upload. Your models never leave your machine.

## ⌨️ Usage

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

Example (`--demo` fixture — on a real machine that last line reads in
gigabytes):

```console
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

## 🔒 Safe by design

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

## 🧪 Tested, not just claimed

- ✅ 10 unit tests on synthetic fixtures for all four store layouts
  (Ollama, LM Studio, HuggingFace, ComfyUI)
- 🤖 CI on Ubuntu / macOS / Windows × Python 3.10 / 3.12, every push
- 📦 Clean-HOME install from raw GitHub verified end-to-end
- 🌐 Neon dashboard checked desktop + 375px, no overflow

Honestly unverified yet: a scan against real model stores on real user
hardware, default Windows/macOS paths on real machines, and hash timing on
a real 40 GB file. Issues with real-world reports are very welcome.

## ❓ FAQ

### Is this really free?

Yes — MIT, no account, no telemetry, no upload. Similar paid tools charge
$10–29; this is the open-source answer.

### Will it break my Ollama / LM Studio setup?

The scan can't — it's read-only. `--apply` only moves *redundant* copies
(exact byte duplicates or unreferenced orphans) to a recoverable trash
folder, and prints every path before asking.

### Why not just `ollama rm` / `hf cache prune`?

Those only see their own store. They can't tell you the same model also
lives in LM Studio and ComfyUI, and they don't surface orphan blobs.
Cross-tool is the whole point.

### Windows / macOS / Linux?

All three — pure Python stdlib. Default paths cover the standard
locations; every store can be overridden by flag or the usual env vars
(`OLLAMA_MODELS`, `HF_HOME`, `HF_HUB_CACHE`).

### How fast is the hash on 40 GB files?

Full SHA-256 only runs on files whose sizes already match. `--fast`
samples head/middle/tail instead and labels the result *estimated*.

## 🗺️ Roadmap

- [x] Cross-tool duplicate + orphan scan (Ollama, LM Studio, HuggingFace, ComfyUI)
- [x] Neon HTML dashboard, JSON output, CI exit codes
- [ ] Real-hardware verification reports (Windows/macOS default paths)
- [ ] Scheduled re-scan reminders when the hoard grows back

## 🤝 Sister tools

- [MetaClean](https://github.com/scorpioboyznex/metaclean) — free metadata
  remover for photos & videos, 100% local
- [freellmwatch](https://github.com/scorpioboyznex/freellmwatch) — are your
  free LLM API keys still alive?
- [clone-guard](https://github.com/scorpioboyznex/clone-guard) — scan a repo
  before your AI agent opens it

## 📄 License

[MIT](LICENSE) © Scorpio Boyz Nex — free to use, modify, and share.

---

<div align="center">

**If model-reclaim gave you gigabytes back, consider giving it a ⭐**

*Silent. Loyal. Next.*

</div>
