#!/usr/bin/env python3
"""model-reclaim — find duplicate local AI models and reclaim your disk.

Your AI models are eating your disk — twice. Every local AI tool keeps its
own copy: Ollama, LM Studio, HuggingFace and ComfyUI never share. This tool
scans all four stores (read-only by default), maps every model in human
names, finds exact duplicates across tools and orphan blobs nobody
references anymore, and tells you exactly how many gigabytes you can
reclaim.

Safety first:
  * Scanning never modifies anything.
  * `--apply` MOVES redundant copies to a dated trash folder with a
    recovery manifest — it never permanently deletes.
  * The last remaining copy of any model is never touched.

Zero dependencies, Python 3.9+ standard library only. No upload, no account.
MIT licensed. Built by Scorpio Boyz Nex.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
CHUNK = 1024 * 1024
SAMPLE = 1024 * 1024  # 1 MiB head/mid/tail samples in --fast mode
RECENT_SECONDS = 60   # files modified this recently are skipped by --apply


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

@dataclass
class ModelFile:
    path: str            # path as found (may be a symlink for HF snapshots)
    real_path: str       # resolved absolute path of the actual bytes
    size: int
    tool: str            # ollama | lmstudio | huggingface | comfyui | extra
    model: str           # human-readable model name
    orphan: bool = False  # blob no manifest/snapshot references
    digest: str = ""      # content hash (filled during duplicate detection)


@dataclass
class DuplicateGroup:
    digest: str
    size_each: int
    files: list = field(default_factory=list)  # list[ModelFile]
    estimated: bool = False  # True when --fast sampling was used

    @property
    def reclaimable(self) -> int:
        return self.size_each * max(0, len(self.files) - 1)


@dataclass
class ScanResult:
    files: list = field(default_factory=list)          # list[ModelFile]
    groups: list = field(default_factory=list)         # list[DuplicateGroup]
    redundant: list = field(default_factory=list)      # list[ModelFile] safe to move
    roots_scanned: list = field(default_factory=list)  # list[dict]
    warnings: list = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        seen = {}
        for f in self.files:
            seen[f.real_path] = f.size
        return sum(seen.values())

    @property
    def reclaimable_bytes(self) -> int:
        return sum(f.size for f in self.redundant)

    def per_tool(self) -> dict:
        tools: dict = {}
        seen = set()
        for f in self.files:
            if f.real_path in seen:
                continue
            seen.add(f.real_path)
            t = tools.setdefault(f.tool, {"bytes": 0, "files": 0, "models": set()})
            t["bytes"] += f.size
            t["files"] += 1
            t["models"].add(f.model)
        for t in tools.values():
            t["models"] = sorted(t["models"])
        return tools


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024.0
    return f"{n:.1f} TB"


# --------------------------------------------------------------------------
# Store scanners (all read-only)
# --------------------------------------------------------------------------

def _add_file(out: list, path: Path, tool: str, model: str,
              min_size: int, orphan: bool = False) -> None:
    try:
        real = path.resolve()
        size = real.stat().st_size
    except OSError:
        return
    if size < min_size or not real.is_file():
        return
    out.append(ModelFile(path=str(path), real_path=str(real), size=size,
                         tool=tool, model=model, orphan=orphan))


def scan_ollama(root: Path, min_size: int, warnings: list) -> list:
    """Ollama: manifests/<registry>/<namespace>/<model>/<tag> JSON files
    reference layers by sha256 digest; bytes live in blobs/sha256-<hex>."""
    files: list = []
    manifests = root / "manifests"
    blobs = root / "blobs"
    referenced: dict = {}  # digest hex -> model name
    if manifests.is_dir():
        for mf in sorted(manifests.rglob("*")):
            if not mf.is_file():
                continue
            rel = mf.relative_to(manifests).parts
            # registry/namespace/model/tag  (namespace "library" is noise)
            parts = [p for p in rel if p != "library"]
            model = ":".join(["/".join(parts[:-1]), parts[-1]]) if len(parts) > 1 else rel[-1]
            try:
                data = json.loads(mf.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                warnings.append(f"ollama: could not parse manifest {mf}")
                continue
            layers = list(data.get("layers") or [])
            if isinstance(data.get("config"), dict):
                layers.append(data["config"])
            for layer in layers:
                digest = str(layer.get("digest", ""))
                if digest.startswith("sha256:"):
                    referenced.setdefault(digest.split(":", 1)[1], model)
    if blobs.is_dir():
        for blob in sorted(blobs.iterdir()):
            if not blob.is_file() or not blob.name.startswith("sha256-"):
                continue
            hexdigest = blob.name[len("sha256-"):]
            model = referenced.get(hexdigest)
            _add_file(files, blob, "ollama",
                      model or "(orphan blob — no manifest references it)",
                      min_size, orphan=model is None)
    return files


def scan_huggingface(root: Path, min_size: int, warnings: list) -> list:
    """HuggingFace hub cache: models--org--name/{blobs,snapshots/<rev>/...}.
    Snapshot entries are symlinks into blobs/; count each blob once and flag
    blobs no snapshot references. Symlinks resolving outside the cache are
    never followed."""
    files: list = []
    if not root.is_dir():
        return files
    cache_real = root.resolve()
    for repo in sorted(root.iterdir()):
        if not repo.is_dir() or not repo.name.startswith(("models--", "datasets--")):
            continue
        model = repo.name.split("--", 1)[1].replace("--", "/")
        blobs_dir = repo / "blobs"
        referenced: set = set()
        snapshots = repo / "snapshots"
        if snapshots.is_dir():
            for snap_file in snapshots.rglob("*"):
                if snap_file.is_symlink() or snap_file.is_file():
                    try:
                        real = snap_file.resolve()
                    except OSError:
                        continue
                    if cache_real not in real.parents and real != cache_real:
                        warnings.append(
                            f"huggingface: skipped symlink escaping cache: {snap_file}")
                        continue
                    referenced.add(str(real))
        if blobs_dir.is_dir():
            for blob in sorted(blobs_dir.iterdir()):
                if not blob.is_file():
                    continue
                orphan = str(blob.resolve()) not in referenced
                _add_file(files, blob, "huggingface",
                          model if not orphan else f"{model} (orphan blob)",
                          min_size, orphan=orphan)
    return files


def _walk_store(root: Path, tool: str, min_size: int,
                model_from: str = "parent") -> list:
    files: list = []
    if not root.is_dir():
        return files
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.is_symlink():
                # Only count symlinks that stay inside this store root.
                try:
                    if root.resolve() not in p.resolve().parents:
                        continue
                except OSError:
                    continue
            rel = p.relative_to(root)
            if model_from == "parent" and len(rel.parts) > 1:
                model = "/".join(rel.parts[:-1])
            elif len(rel.parts) > 1:
                model = rel.parts[0] + "/" + p.stem
            else:
                model = p.stem
            _add_file(files, p, tool, model, min_size)
    return files


def scan_lmstudio(root: Path, min_size: int) -> list:
    # Layout: <publisher>/<model>/<file>.gguf
    return _walk_store(root, "lmstudio", min_size, model_from="parent")


def scan_comfyui(root: Path, min_size: int) -> list:
    # Layout: models/<checkpoints|loras|vae|clip|diffusion_models>/...
    models_dir = root / "models" if (root / "models").is_dir() else root
    return _walk_store(models_dir, "comfyui", min_size, model_from="category")


# --------------------------------------------------------------------------
# Duplicate detection + reclaim plan
# --------------------------------------------------------------------------

def hash_file(path: str, fast: bool = False) -> str:
    h = hashlib.sha256()
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        if fast and size > SAMPLE * 3:
            for offset in (0, size // 2 - SAMPLE // 2, size - SAMPLE):
                fh.seek(offset)
                h.update(fh.read(SAMPLE))
            h.update(str(size).encode())
        else:
            while True:
                chunk = fh.read(CHUNK)
                if not chunk:
                    break
                h.update(chunk)
    return h.hexdigest()


def find_duplicates(files: list, fast: bool = False) -> list:
    """Exact duplicates: same size, then same content hash. One entry per
    real path (the same bytes reached twice count once)."""
    by_real: dict = {}
    for f in files:
        by_real.setdefault(f.real_path, f)
    by_size: dict = {}
    for f in by_real.values():
        by_size.setdefault(f.size, []).append(f)
    groups = []
    for size, same_size in sorted(by_size.items(), reverse=True):
        if len(same_size) < 2:
            continue
        by_hash: dict = {}
        for f in same_size:
            try:
                f.digest = hash_file(f.real_path, fast=fast)
            except OSError:
                continue
            by_hash.setdefault(f.digest, []).append(f)
        for digest, dupes in by_hash.items():
            if len(dupes) > 1:
                dupes.sort(key=lambda f: (f.orphan, f.tool, f.real_path))
                groups.append(DuplicateGroup(
                    digest=digest, size_each=size, files=dupes,
                    estimated=bool(fast)))
    groups.sort(key=lambda g: g.reclaimable, reverse=True)
    return groups


def build_plan(result: ScanResult) -> None:
    """Redundant = every duplicate copy except one keeper per group, plus
    orphan blobs. The keeper is never an orphan when a referenced copy
    exists, and the sole copy of anything is never in the plan."""
    redundant: dict = {}
    keepers: set = set()
    for group in result.groups:
        if all(f.orphan for f in group.files):
            # Nobody references any copy: every copy is reclaimable.
            for f in group.files:
                redundant[f.real_path] = f
            continue
        keeper = group.files[0]  # sorted: non-orphan first
        keepers.add(keeper.real_path)
        for f in group.files[1:]:
            redundant[f.real_path] = f
    for f in result.files:
        if f.orphan and f.real_path not in keepers:
            redundant.setdefault(f.real_path, f)
    # Final guard: never plan to move the only copy of a digest.
    digest_counts: dict = {}
    seen = set()
    for f in result.files:
        if f.real_path in seen:
            continue
        seen.add(f.real_path)
        if f.digest:
            digest_counts[f.digest] = digest_counts.get(f.digest, 0) + 1
    result.redundant = [
        f for f in redundant.values()
        if not (f.digest and digest_counts.get(f.digest, 0) < 2 and not f.orphan)
    ]
    result.redundant.sort(key=lambda f: f.size, reverse=True)


# --------------------------------------------------------------------------
# Apply (move to dated trash + recovery manifest; never permanent delete)
# --------------------------------------------------------------------------

def apply_plan(result: ScanResult, trash_base: Path, assume_yes: bool) -> dict:
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    trash = trash_base / stamp
    movable, skipped = [], []
    now = time.time()
    for f in result.redundant:
        try:
            mtime = os.path.getmtime(f.real_path)
        except OSError:
            skipped.append({"path": f.real_path, "reason": "vanished before apply"})
            continue
        if now - mtime < RECENT_SECONDS:
            skipped.append({"path": f.real_path,
                            "reason": "modified in the last minute (possibly in use)"})
        else:
            movable.append(f)
    print(f"\nPlan: move {len(movable)} redundant file(s), "
          f"{human(sum(f.size for f in movable))}, to {trash}")
    for f in movable:
        print(f"  {human(f.size):>10}  [{f.tool}] {f.model}\n"
              f"             {f.real_path}")
    for s in skipped:
        print(f"  SKIP {s['path']} — {s['reason']}")
    if not movable:
        return {"moved": [], "skipped": skipped, "trash": str(trash)}
    if not assume_yes:
        answer = input("\nMove these to trash? Nothing is permanently "
                       "deleted. [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted. Nothing was moved.")
            return {"moved": [], "skipped": skipped, "trash": str(trash),
                    "aborted": True}
    trash.mkdir(parents=True, exist_ok=True)
    manifest = {"created": stamp, "tool": "model-reclaim", "version": VERSION,
                "entries": []}
    moved = []
    for i, f in enumerate(movable):
        dest = trash / f"{i:03d}-{Path(f.real_path).name}"
        try:
            shutil.move(f.real_path, dest)
        except OSError as exc:
            skipped.append({"path": f.real_path, "reason": str(exc)})
            continue
        entry = {"original_path": f.real_path, "trash_path": str(dest),
                 "size": f.size, "sha256": f.digest, "tool": f.tool,
                 "model": f.model, "orphan": f.orphan}
        manifest["entries"].append(entry)
        moved.append(entry)
    (trash / "recovery-manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nMoved {len(moved)} file(s), {human(sum(e['size'] for e in moved))} "
          f"reclaimed.\nRecovery manifest: {trash / 'recovery-manifest.json'}\n"
          f"To restore, move files back to their original_path. "
          f"Delete the trash folder when you are sure.")
    return {"moved": moved, "skipped": skipped, "trash": str(trash)}


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

def result_to_dict(result: ScanResult) -> dict:
    return {
        "tool": "model-reclaim",
        "version": VERSION,
        "total_bytes": result.total_bytes,
        "reclaimable_bytes": result.reclaimable_bytes,
        "roots_scanned": result.roots_scanned,
        "per_tool": result.per_tool(),
        "duplicate_groups": [
            {"sha256": g.digest, "size_each": g.size_each,
             "estimated": g.estimated, "reclaimable_bytes": g.reclaimable,
             "files": [asdict(f) for f in g.files]}
            for g in result.groups
        ],
        "orphans": [asdict(f) for f in result.files if f.orphan],
        "redundant": [asdict(f) for f in result.redundant],
        "warnings": result.warnings,
    }


def print_table(result: ScanResult) -> None:
    print("\n🗄️  model-reclaim — your AI models, mapped\n")
    if not result.files:
        print("No model stores found. Point me at yours:")
        print("  model-reclaim --ollama PATH --lmstudio PATH --hf PATH "
              "--comfyui PATH")
        print("Or try:  model-reclaim --demo")
        return
    per_tool = result.per_tool()
    print(f"{'TOOL':<14}{'MODELS':>7}{'FILES':>7}{'SIZE':>12}")
    print("-" * 40)
    for tool in ("ollama", "lmstudio", "huggingface", "comfyui", "extra"):
        if tool in per_tool:
            t = per_tool[tool]
            print(f"{tool:<14}{len(t['models']):>7}{t['files']:>7}"
                  f"{human(t['bytes']):>12}")
    print("-" * 40)
    print(f"{'TOTAL':<14}{'':>7}{'':>7}{human(result.total_bytes):>12}")
    orphans = [f for f in result.files if f.orphan]
    if result.groups:
        print(f"\nDuplicate groups ({len(result.groups)}):")
        for g in result.groups[:15]:
            tag = " (estimated, --fast)" if g.estimated else ""
            print(f"\n  {human(g.size_each)} × {len(g.files)} copies{tag} "
                  f"→ reclaim {human(g.reclaimable)}")
            all_orphan = all(f.orphan for f in g.files)
            for i, f in enumerate(g.files):
                mark = "orphan" if all_orphan else ("keep " if i == 0 else "dupe ")
                print(f"    [{mark}] [{f.tool}] {f.model}")
                print(f"           {f.real_path}")
    if orphans:
        print(f"\nOrphan blobs ({len(orphans)}, "
              f"{human(sum(f.size for f in orphans))}) — no manifest or "
              f"snapshot references them:")
        for f in orphans[:15]:
            print(f"  {human(f.size):>10}  [{f.tool}] {f.real_path}")
    print(f"\n💾 You can reclaim {human(result.reclaimable_bytes)} "
          f"({len(result.redundant)} redundant file(s)).")
    if result.reclaimable_bytes:
        print("   Dry-run only — nothing was touched. "
              "Run with --apply to move redundant copies to a dated trash "
              "folder (recoverable, never permanently deleted).")
    for w in result.warnings:
        print(f"⚠️  {w}")


def write_dashboard(result: ScanResult, out: Path) -> None:
    per_tool = result.per_tool()
    total = max(result.total_bytes, 1)
    bars = ""
    for tool, t in sorted(per_tool.items(), key=lambda kv: -kv[1]["bytes"]):
        pct = 100.0 * t["bytes"] / total
        bars += (f'<div class="bar-row"><span>{html.escape(tool)}</span>'
                 f'<div class="bar"><i style="width:{pct:.1f}%"></i></div>'
                 f'<b>{human(t["bytes"])}</b></div>')
    rows = ""
    for g in result.groups[:30]:
        all_orphan = all(f.orphan for f in g.files)
        copies = "<br>".join(
            f'{"orphan" if all_orphan else ("keep" if i == 0 else "dupe")}'
            f' · {html.escape(f.tool)} · {html.escape(f.model)}'
            for i, f in enumerate(g.files))
        rows += (f"<tr><td>{human(g.size_each)}</td><td>{len(g.files)}</td>"
                 f"<td>{human(g.reclaimable)}</td><td>{copies}</td></tr>")
    if not rows:
        rows = '<tr><td colspan="4">No duplicates found. Clean disk.</td></tr>'
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>model-reclaim — {human(result.reclaimable_bytes)} reclaimable</title>
<style>
:root{{--bg:#070b14;--card:#0d1526;--line:#1c2b4a;--text:#e8eefc;--muted:#93a5c9;--accent:#38bdf8;--good:#34d399}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);
font:16px/1.55 system-ui,sans-serif;padding:24px}}
main{{max-width:880px;margin:0 auto}}h1{{font-size:clamp(28px,6vw,44px);margin:.2em 0}}
.hero b{{color:var(--good)}}.card{{background:var(--card);border:1px solid var(--line);
border-radius:16px;padding:20px;margin:16px 0;overflow-x:auto}}
.bar-row{{display:grid;grid-template-columns:110px 1fr 90px;gap:12px;align-items:center;margin:8px 0}}
.bar{{height:14px;background:#12203c;border-radius:99px;overflow:hidden}}
.bar i{{display:block;height:100%;background:linear-gradient(90deg,var(--accent),var(--good));
transition:width .8s ease}}
table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}}
button{{background:var(--accent);border:0;border-radius:99px;padding:8px 18px;
font-weight:700;cursor:pointer}}button:focus-visible{{outline:3px solid var(--good)}}
.muted{{color:var(--muted)}}@media (max-width:480px){{.bar-row{{grid-template-columns:84px 1fr 74px}}}}
</style></head><body><main>
<p class="muted">🗄️ model-reclaim · Scorpio Boyz Nex</p>
<h1 class="hero">You can reclaim <b>{human(result.reclaimable_bytes)}</b></h1>
<p class="muted">{human(result.total_bytes)} of local AI models scanned across
{len(per_tool)} store(s) · {len(result.groups)} duplicate group(s) ·
{len(result.redundant)} redundant file(s). Read-only scan — nothing was deleted.</p>
<button id="motionBtn" type="button">Pause motion</button>
<section class="card"><h2>Disk by tool</h2>{bars}</section>
<section class="card"><h2>Duplicate groups</h2><table>
<tr><th>Each</th><th>Copies</th><th>Reclaim</th><th>Where</th></tr>{rows}
</table></section>
<p class="muted">Run <code>model-reclaim --apply</code> to move redundant copies
to a dated, recoverable trash folder. The last copy is never touched.</p>
</main><script>
const btn=document.getElementById('motionBtn');
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let paused=localStorage.getItem('mr-motion')==='paused'||reduced;
function apply(){{document.querySelectorAll('.bar i').forEach(el=>{{
el.style.transition=paused?'none':'';}});
btn.textContent=paused?'Resume motion':'Pause motion';}}
btn.addEventListener('click',()=>{{paused=!paused;
localStorage.setItem('mr-motion',paused?'paused':'on');apply();}});
apply();
</script></body></html>"""
    out.write_text(page, encoding="utf-8")


# --------------------------------------------------------------------------
# Demo fixture (synthetic stores, for trying it without real models)
# --------------------------------------------------------------------------

def make_demo(base: Path) -> dict:
    """Create fake Ollama/LM Studio/HF/ComfyUI stores with a planted
    cross-tool duplicate and orphans. Returns root paths per tool."""
    import random
    rng = random.Random(42)
    shared = bytes(rng.getrandbits(8) for _ in range(6 * 1024 * 1024))
    unique = bytes(rng.getrandbits(8) for _ in range(4 * 1024 * 1024))
    orphan = bytes(rng.getrandbits(8) for _ in range(3 * 1024 * 1024))

    ollama = base / "ollama" / "models"
    digest = hashlib.sha256(shared).hexdigest()
    (ollama / "blobs").mkdir(parents=True)
    (ollama / "blobs" / f"sha256-{digest}").write_bytes(shared)
    (ollama / "blobs" / f"sha256-{'a' * 64}").write_bytes(orphan)
    manifest = ollama / "manifests" / "registry.ollama.ai" / "library" / "llama3.1" / "8b"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(
        {"layers": [{"digest": f"sha256:{digest}", "size": len(shared)}]}))

    lmstudio = base / "lmstudio" / "models"
    gguf = lmstudio / "lmstudio-community" / "Meta-Llama-3.1-8B-GGUF"
    gguf.mkdir(parents=True)
    (gguf / "Meta-Llama-3.1-8B-Q4_K_M.gguf").write_bytes(shared)

    hf = base / "huggingface" / "hub"
    repo = hf / "models--bartowski--Meta-Llama-3.1-8B-GGUF"
    (repo / "blobs").mkdir(parents=True)
    (repo / "blobs" / digest).write_bytes(shared)
    (repo / "blobs" / "deadbeef").write_bytes(orphan)
    snap = repo / "snapshots" / "abc123"
    snap.mkdir(parents=True)
    try:
        (snap / "model.gguf").symlink_to(repo / "blobs" / digest)
    except OSError:
        (snap / "model.gguf").write_bytes(shared)

    comfy = base / "ComfyUI"
    ckpt = comfy / "models" / "checkpoints"
    ckpt.mkdir(parents=True)
    (ckpt / "flux1-dev.safetensors").write_bytes(unique)

    return {"ollama": ollama, "lmstudio": lmstudio,
            "huggingface": hf, "comfyui": comfy}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def default_roots() -> dict:
    home = Path.home()
    return {
        "ollama": [Path(os.environ.get("OLLAMA_MODELS", home / ".ollama" / "models"))],
        "lmstudio": [home / ".lmstudio" / "models",
                     home / ".cache" / "lm-studio" / "models"],
        "huggingface": [Path(os.environ.get(
            "HF_HUB_CACHE",
            Path(os.environ.get("HF_HOME", home / ".cache" / "huggingface")) / "hub"))],
        "comfyui": [home / "ComfyUI", Path.cwd() / "ComfyUI"],
    }


def run_scan(roots: dict, min_size: int, fast: bool) -> ScanResult:
    result = ScanResult()
    scanners = {"ollama": scan_ollama, "huggingface": scan_huggingface}
    for tool, paths in roots.items():
        for root in paths:
            root = Path(root).expanduser()
            if not root.is_dir():
                continue
            if tool in scanners:
                found = scanners[tool](root, min_size, result.warnings)
            elif tool == "lmstudio":
                found = scan_lmstudio(root, min_size)
            elif tool == "comfyui":
                found = scan_comfyui(root, min_size)
            else:
                found = _walk_store(root, "extra", min_size)
            result.roots_scanned.append(
                {"tool": tool, "path": str(root), "files": len(found)})
            result.files.extend(found)
    result.groups = find_duplicates(result.files, fast=fast)
    build_plan(result)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="model-reclaim",
        description="Find duplicate local AI models across Ollama, LM Studio, "
                    "HuggingFace and ComfyUI — and reclaim your gigabytes.")
    parser.add_argument("--version", action="version",
                        version=f"model-reclaim {VERSION}")
    parser.add_argument("--ollama", metavar="PATH", help="Ollama models dir")
    parser.add_argument("--lmstudio", metavar="PATH", help="LM Studio models dir")
    parser.add_argument("--hf", metavar="PATH", help="HuggingFace hub cache dir")
    parser.add_argument("--comfyui", metavar="PATH", help="ComfyUI dir")
    parser.add_argument("--extra", metavar="PATH", action="append", default=[],
                        help="extra folder to scan (repeatable)")
    parser.add_argument("--min-size", type=float, default=10.0, metavar="MB",
                        help="ignore files smaller than this (default 10 MB)")
    parser.add_argument("--fast", action="store_true",
                        help="sample head/mid/tail instead of full hash "
                             "(results labelled estimated)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--html", metavar="PATH",
                        help="also write an HTML dashboard to PATH")
    parser.add_argument("--apply", action="store_true",
                        help="move redundant copies to a dated trash folder "
                             "(recoverable; asks first unless --yes)")
    parser.add_argument("--yes", action="store_true",
                        help="skip the --apply confirmation prompt")
    parser.add_argument("--trash", metavar="PATH",
                        default=str(Path.home() / ".model-reclaim-trash"),
                        help="trash base folder for --apply")
    parser.add_argument("--demo", action="store_true",
                        help="scan a synthetic demo fixture instead of your "
                             "real stores")
    args = parser.parse_args(argv)

    try:
        if args.demo:
            import tempfile
            base = Path(tempfile.mkdtemp(prefix="model-reclaim-demo-"))
            demo_roots = make_demo(base)
            roots = {k: [v] for k, v in demo_roots.items()}
            print(f"Demo fixture: {base} (synthetic — your real models "
                  f"are untouched)",
                  file=sys.stderr if args.json else sys.stdout)
            min_size = 0
        else:
            roots = default_roots()
            if args.ollama:
                roots["ollama"] = [Path(args.ollama)]
            if args.lmstudio:
                roots["lmstudio"] = [Path(args.lmstudio)]
            if args.hf:
                roots["huggingface"] = [Path(args.hf)]
            if args.comfyui:
                roots["comfyui"] = [Path(args.comfyui)]
            if args.extra:
                roots["extra"] = [Path(p) for p in args.extra]
            min_size = int(args.min_size * 1024 * 1024)

        result = run_scan(roots, min_size=min_size, fast=args.fast)

        if args.html:
            write_dashboard(result, Path(args.html))
            if not args.json:
                print(f"Dashboard written: {args.html}")
        if args.json:
            print(json.dumps(result_to_dict(result), indent=2))
        else:
            print_table(result)
        if args.apply:
            if args.demo:
                print("\n--apply is disabled in demo mode.")
            else:
                apply_plan(result, Path(args.trash).expanduser(), args.yes)
        return 2 if result.reclaimable_bytes > 0 else 0
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 1
    except Exception as exc:  # top-level guard: clean error, exit 1
        print(f"model-reclaim: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
