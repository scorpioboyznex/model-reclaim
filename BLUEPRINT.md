# model-reclaim — BLUEPRINT (siap build, menunggu OK Dony 14 Des 2026)

Hero: "Your AI models are eating your disk — twice. Find every duplicate across Ollama, LM Studio, HuggingFace and ComfyUI, and reclaim your gigabytes."
CTA video: Comment SPACE. Nama repo dash: `model-reclaim` (aturan Dony 14 Des 2026).
Demand: skor 8/10 (riset 14 Des 2026, bukti 30 hari terakhir: 68 GB di 4 cache DEV 11 Des; pemain berbayar Prune/SpaceLens/MacPrune/Silo/Clarel Sep–Des 2026; versi open-source lintas-tool kosong).

## Produk v1 (pola freellmwatch/MetaClean)
- 1 file Python stdlib-only, zero dependency, lokal, tanpa upload, tanpa akun.
- Scan read-only default. Hapus HANYA dengan flag eksplisit + konfirmasi per grup; tidak pernah hapus satu-satunya salinan.
- Sumber: Ollama (`~/.ollama/models` manifests+blobs sha256), LM Studio (`~/.lmstudio/models`, `~/.cache/lm-studio/models`), HuggingFace hub cache (`~/.cache/huggingface/hub` snapshots/blobs, ikuti symlink, hitung blob sekali), ComfyUI (`models/` checkpoints/loras/vae/clip/diffusion_models). Path override via flag/env; Windows/macOS/Linux.
- Deteksi: (1) duplikat persis lintas-tool via ukuran + hash (hash penuh hanya kandidat ukuran sama; `--fast` sampling awal/tengah/akhir berlabel estimasi), (2) blob yatim Ollama/HF yang tidak dirujuk manifest/snapshot mana pun, (3) peta GB per tool per model (nama manusiawi dari manifest/snapshot, bukan hash).
- Output: tabel terminal (total GB, reclaimable GB, grup duplikat terbesar), `--json`, dashboard HTML lokal (motion gate + Pause/Resume), exit code 0 bersih / 2 ada reclaimable / 1 error.
- Aksi aman v1: `--apply` pindahkan salinan redundan ke trash folder bertanggal + tulis manifest pemulihan (path asal, hash, ukuran) — bukan rm permanen. Opsi hardlink hanya bila satu filesystem dan user memilih eksplisit.
- Keamanan: tidak mengikuti symlink keluar root scan kecuali blob HF yang terverifikasi di dalam cache; tidak menyentuh file yang sedang dipakai (cek mtime/lock sederhana, skip + laporkan); semua path dicetak sebelum aksi.

## Repo & rilis
- Publik github.com/scorpioboyznex/model-reclaim, MIT copyright Scorpio Boyz Nex, README viral (badge, demo GIF momen "42 GB kebebas", satu perintah install, FAQ, CTA), llms.txt, install.sh, topics 20 (reclaim-disk-space, ollama, lm-studio, huggingface, comfyui, local-llm, disk-cleanup, duplicate-finder, dll).
- Tes: fixture sintetis 4 layout tool (duplikat, blob yatim, symlink HF, satu-satunya salinan tidak tersentuh), CI, verifikasi install dari raw GitHub, dashboard 375px.
- Video: portrait 9:16 hook "68GB of AI models. Half of it duplicates." CTA Comment SPACE; auto-reply ikut pola MetaClean/freellmwatch setelah Dony OK posting.

## Bukan v1
GUI native, auto-delete terjadwal, cloud sync, dedupe di dalam file GGUF (quant berbeda = model berbeda, tidak digabung).
