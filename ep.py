#!/usr/bin/env python3
"""
ep.py — Cross-platform single-command CLI for AI Epistemology
(init / doctor / search / record / rules / pack [list|install|remove|export]).

Works identically for any AI Agent (Claude Code, Antigravity, Hermes, Cursor, Codex, OpenClaw)
or human terminal. Point all your AIs to the same directory via `WORKSPACE_ROOT` (or `--root`).

Pluggable Experience Packs live in isolated partitions `<WORKSPACE_ROOT>/memory/pack--<pack_id>/`,
making them immediately searchable by all search engines & Enforcer hooks, while unplugging cleanly
without ever touching your personal experiences in `memory/<category>/`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
PACK_PREFIX = "pack--"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def resolve_root(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env_root = os.environ.get("WORKSPACE_ROOT") or os.environ.get("AI_EPISTEMOLOGY_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return REPO_ROOT


def resolve_scripts_dir(root: Path) -> Path:
    if (root / "scripts" / "unified_search.py").is_file():
        return root / "scripts"
    return REPO_ROOT / "scripts"


def resolve_builtin_packs_dir() -> Path:
    return REPO_ROOT / "community-packs"


def _safe_pack_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]", "-", raw.strip().lower()).strip("-.")
    if not cleaned:
        raise ValueError(f"Invalid pack id: {raw!r}")
    return cleaned


def make_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["WORKSPACE_ROOT"] = str(root)
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("EPISTEMOLOGY_BROADCAST", "0")
    return env


def _read_pack_meta(pack_dir: Path) -> dict:
    mf = pack_dir / "pack.json"
    if mf.is_file():
        try:
            return json.loads(mf.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            pass
    return {"id": pack_dir.name.removeprefix(PACK_PREFIX), "name": pack_dir.name, "author": "unknown", "kind": "custom"}


def cmd_init(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    mem = root / "memory"
    (mem / "00-general").mkdir(parents=True, exist_ok=True)
    g = mem / "00-general" / "感性.md"
    r = mem / "00-general" / "理性.md"
    if not g.exists():
        g.write_text("# 00-general - 感性经验记录\n\n", encoding="utf-8")
    if not r.exists():
        r.write_text("# 00-general - 理性规律\n\n", encoding="utf-8")
    print(f"[ep init] Initialized shared epistemology pool at: {root}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    sdir = resolve_scripts_dir(root)
    mem = root / "memory"
    cats = []
    packs = []
    if mem.is_dir():
        for p in sorted(mem.iterdir()):
            if not p.is_dir() or p.name == "vectors":
                continue
            if p.name.startswith(PACK_PREFIX):
                packs.append(_read_pack_meta(p))
            else:
                cats.append(p.name)
    info = {
        "ok": (sdir / "unified_search.py").is_file() and (sdir / "log_entry.py").is_file() and mem.is_dir(),
        "root": str(root),
        "scripts_dir": str(sdir),
        "python": sys.executable,
        "personal_categories": cats,
        "installed_packs": [p.get("id") for p in packs],
        "installed_pack_details": packs,
        "has_vectors": (mem / "vectors" / "index.json").is_file(),
        "has_graph": (mem / "experience_graph.json").is_file(),
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info["ok"] else 1


def cmd_search(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    sdir = resolve_scripts_dir(root)
    query = " ".join(args.query).strip()
    if not query:
        print("ERROR: query cannot be empty", file=sys.stderr)
        return 2
    script = sdir / "unified_search.py"
    with tempfile.TemporaryDirectory(prefix="ep_search_") as td:
        out_path = Path(td) / "result.json"
        cmd = [sys.executable, str(script), "--top-k", str(args.top_k), "--output", str(out_path)]
        if args.categories:
            cmd.extend(["--categories", args.categories])
        if args.no_category_filter:
            cmd.append("--no-category-filter")
        cmd.extend(["--", query])
        proc = subprocess.run(cmd, capture_output=True, timeout=args.timeout, env=make_env(root), cwd=str(root))
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            out = proc.stdout.decode("utf-8", errors="replace").strip()
            print(err[-1500:] or out[-1500:] or f"unified_search.py exited {proc.returncode}", file=sys.stderr)
            return proc.returncode
        raw = out_path.read_text(encoding="utf-8", errors="replace")
        if args.json:
            print(raw)
            return 0
        data = json.loads(raw)
        ranked = data.get("ranked_results") or []
        if not ranked:
            print(f"[ep search] No matching experiences for {query!r} (root={root})")
            return 0
        print(f"[ep search] query={query!r} | hits={len(ranked)} | root={root}")
        for idx, item in enumerate(ranked[: args.top_k], 1):
            eid = item.get("exp_id") or item.get("id") or "unknown"
            score = item.get("rerank_score", item.get("score", 0.0))
            cat = item.get("category") or ""
            tag = f"pack:{cat.removeprefix(PACK_PREFIX)}" if cat.startswith(PACK_PREFIX) else cat
            preview = (item.get("content_preview") or "").strip()[: args.preview_chars]
            print(f"\n[{idx}] {eid} (score={score:.3f}) [{tag}]")
            if preview:
                print(f"    {preview}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    sdir = resolve_scripts_dir(root)
    script = sdir / "log_entry.py"
    cmd = [
        sys.executable,
        str(script),
        "--component",
        args.component,
        "--error-type",
        args.error_type,
        "--condition",
        args.condition,
        "--solution",
        args.solution,
        "--result",
        args.result,
        "--no-broadcast",
    ]
    if args.subcategory:
        cmd.extend(["--subcategory", args.subcategory])
    proc = subprocess.run(cmd, capture_output=True, timeout=60, env=make_env(root), cwd=str(root))
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    err = proc.stderr.decode("utf-8", errors="replace").strip()
    if proc.returncode != 0:
        print(err or out or f"log_entry.py exited {proc.returncode}", file=sys.stderr)
        return proc.returncode
    print(out)
    if not args.skip_vector and (sdir / "vector_store.py").is_file():
        exp_id = ""
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    d = json.loads(line)
                    exp_id = d.get("error_id") or d.get("id") or ""
                except Exception:
                    pass
        if exp_id:
            vtext = f"{args.error_type} | {args.condition} | {args.solution}"
            subprocess.run(
                [sys.executable, str(sdir / "vector_store.py"), "add", exp_id, vtext],
                capture_output=True,
                timeout=15,
                env=make_env(root),
                cwd=str(root),
            )
    return 0


def cmd_rules(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    mem = root / "memory"
    if not mem.is_dir():
        print(f"[ep rules] memory dir not found: {mem}", file=sys.stderr)
        return 1
    found = 0
    for cat_dir in sorted(mem.iterdir()):
        if not cat_dir.is_dir() or cat_dir.name == "vectors":
            continue
        if args.category and args.category.lower() not in cat_dir.name.lower():
            continue
        rf = cat_dir / "理性.md"
        if rf.is_file():
            txt = rf.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                found += 1
                print(f"=== {cat_dir.name} ({rf}) ===")
                print(txt[: args.max_chars])
                print()
    if found == 0:
        print(f"[ep rules] No distilled rational rules found under {mem}")
    return 0


def cmd_pack_list(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    mem = root / "memory"
    installed: dict[str, dict] = {}
    if mem.is_dir():
        for p in sorted(mem.iterdir()):
            if p.is_dir() and p.name.startswith(PACK_PREFIX):
                meta = _read_pack_meta(p)
                installed[p.name.removeprefix(PACK_PREFIX)] = {**meta, "partition": str(p)}

    available: dict[str, dict] = {}
    bdir = resolve_builtin_packs_dir()
    if bdir.is_dir():
        for p in sorted(bdir.iterdir()):
            if p.is_dir() and (p / "pack.json").is_file():
                meta = _read_pack_meta(p)
                available[meta.get("id", p.name)] = {**meta, "source": str(p), "installed": meta.get("id", p.name) in installed}

    out = {"root": str(root), "installed": list(installed.values()), "available_builtin": list(available.values())}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    print(f"[ep pack list] pool={root}")
    print(f"\nInstalled packs ({len(installed)}):")
    for pid, meta in installed.items():
        print(f"  - {pid:18s} | kind={meta.get('kind','-'):6s} | author={meta.get('author','-'):14s} | lessons={meta.get('lesson_count','?')} | {meta.get('name','')}")
    print(f"\nBuilt-in available packs ({len(available)}):")
    for pid, meta in available.items():
        mark = "[INSTALLED]" if meta["installed"] else "[available]"
        print(f"  {mark} {pid:16s} | kind={meta.get('kind','-'):6s} | author={meta.get('author','-'):14s} | lessons={meta.get('lesson_count','?')} | {meta.get('name','')}")
    return 0


def cmd_pack_install(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    mem = root / "memory"
    mem.mkdir(parents=True, exist_ok=True)

    target_spec = args.pack
    src_path = Path(target_spec).expanduser()
    if not src_path.is_dir():
        cand = resolve_builtin_packs_dir() / target_spec
        if cand.is_dir():
            src_path = cand
        else:
            print(f"ERROR: Pack not found as built-in name or local directory: {target_spec}", file=sys.stderr)
            return 1

    if not ((src_path / "理性.md").is_file() or (src_path / "感性.md").is_file()):
        print(f"ERROR: Pack directory must contain 理性.md and/or 感性.md: {src_path}", file=sys.stderr)
        return 1

    meta = _read_pack_meta(src_path)
    pack_id = _safe_pack_id(args.as_id or meta.get("id") or src_path.name)
    dst_dir = mem / f"{PACK_PREFIX}{pack_id}"
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    copied = []
    for fn in ("pack.json", "理性.md", "感性.md", "README.md"):
        sp = src_path / fn
        if sp.is_file():
            shutil.copy2(sp, dst_dir / fn)
            copied.append(fn)
    if "pack.json" not in copied:
        meta["id"] = pack_id
        (dst_dir / "pack.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = {
        "ok": True,
        "action": "installed",
        "pack_id": pack_id,
        "partition": str(dst_dir),
        "author": meta.get("author", "unknown"),
        "kind": meta.get("kind", "custom"),
        "lesson_count": meta.get("lesson_count"),
        "files": copied,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_pack_remove(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    pack_id = _safe_pack_id(args.pack)
    dst_dir = root / "memory" / f"{PACK_PREFIX}{pack_id}"
    if not dst_dir.is_dir():
        print(json.dumps({"ok": False, "error": f"Pack not installed: {pack_id}"}, ensure_ascii=False))
        return 1
    shutil.rmtree(dst_dir)
    print(json.dumps({"ok": True, "action": "removed", "pack_id": pack_id, "personal_memory_untouched": True}, ensure_ascii=False, indent=2))
    return 0


def cmd_pack_export(args: argparse.Namespace) -> int:
    root = resolve_root(args.root)
    mem = root / "memory"
    out_dir = Path(args.out).expanduser().resolve()
    pack_id = _safe_pack_id(args.id)
    cats = [c.strip() for c in args.categories.split(",") if c.strip()] if args.categories else []

    r_chunks = [f"# pack--{pack_id} - {args.name or pack_id} (理性规律)", ""]
    g_chunks = [f"# pack--{pack_id} - {args.name or pack_id} (感性经验)", ""]
    exported_cats = []
    for p in sorted(mem.iterdir()):
        if not p.is_dir() or p.name == "vectors" or p.name.startswith(PACK_PREFIX):
            continue
        if cats and not any(c.lower() in p.name.lower() for c in cats):
            continue
        exported_cats.append(p.name)
        if (p / "理性.md").is_file():
            r_chunks.append((p / "理性.md").read_text(encoding="utf-8", errors="replace").strip())
            r_chunks.append("")
        if (p / "感性.md").is_file():
            g_chunks.append((p / "感性.md").read_text(encoding="utf-8", errors="replace").strip())
            g_chunks.append("")

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "理性.md").write_text("\n".join(r_chunks), encoding="utf-8")
    (out_dir / "感性.md").write_text("\n".join(g_chunks), encoding="utf-8")
    meta = {
        "id": pack_id,
        "name": args.name or f"{args.author} Experience Pack",
        "kind": "author" if args.author else "custom",
        "author": args.author or "anonymous",
        "version": "1.0.0",
        "exported_categories": exported_cats,
        "note": "Review and scrub all personal paths, keys, and private details before sharing publicly.",
    }
    (out_dir / "pack.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "action": "exported", "out": str(out_dir), "meta": meta}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="AI Epistemology universal CLI with Pluggable Experience Packs")
    parser.add_argument("--root", help="Override WORKSPACE_ROOT epistemology pool directory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize a new shared epistemology pool directory")
    p_init.set_defaults(func=cmd_init)

    p_doc = sub.add_parser("doctor", help="Check pool health, personal categories, and installed packs")
    p_doc.set_defaults(func=cmd_doctor)

    p_s = sub.add_parser("search", help="Multi-path search across personal experiences and installed packs")
    p_s.add_argument("query", nargs="+")
    p_s.add_argument("--top-k", "--top", type=int, default=5)
    p_s.add_argument("--categories", default="")
    p_s.add_argument("--no-category-filter", action="store_true")
    p_s.add_argument("--json", action="store_true")
    p_s.add_argument("--timeout", type=int, default=45)
    p_s.add_argument("--preview-chars", type=int, default=420)
    p_s.set_defaults(func=cmd_search)

    p_r = sub.add_parser("record", help="Record a verified experience entry")
    p_r.add_argument("--component", required=True, help="Category code or name (e.g. 00, 01, 07)")
    p_r.add_argument("--subcategory", default="")
    p_r.add_argument("--error-type", required=True)
    p_r.add_argument("--condition", required=True)
    p_r.add_argument("--solution", required=True)
    p_r.add_argument("--result", choices=["success", "fail"], default="success")
    p_r.add_argument("--skip-vector", action="store_true")
    p_r.set_defaults(func=cmd_record)

    p_ru = sub.add_parser("rules", help="List distilled rational rules (理性.md) across personal + pack partitions")
    p_ru.add_argument("--category", default="")
    p_ru.add_argument("--max-chars", type=int, default=3000)
    p_ru.set_defaults(func=cmd_rules)

    # Pluggable Experience Packs
    p_pk = sub.add_parser("pack", help="Manage hot-pluggable author/domain experience packs")
    pk_sub = p_pk.add_subparsers(dest="pack_cmd", required=True)

    pk_l = pk_sub.add_parser("list", help="List installed and built-in packs")
    pk_l.add_argument("--json", action="store_true")
    pk_l.set_defaults(func=cmd_pack_list)

    pk_i = pk_sub.add_parser("install", help="Plug in a built-in pack (e.g. diaomaonoble) or local pack directory")
    pk_i.add_argument("pack", help="Built-in pack id (e.g. diaomaonoble, cdp-scraping) or path to a pack folder")
    pk_i.add_argument("--as-id", default="", help="Optional custom partition id")
    pk_i.set_defaults(func=cmd_pack_install)

    pk_rm = pk_sub.add_parser("remove", help="Unplug an installed pack cleanly (zero impact on personal memory)")
    pk_rm.add_argument("pack", help="Installed pack id to unplug")
    pk_rm.set_defaults(func=cmd_pack_remove)

    pk_ex = pk_sub.add_parser("export", help="Export selected personal categories as a shareable pluggable pack")
    pk_ex.add_argument("--id", required=True)
    pk_ex.add_argument("--author", default="")
    pk_ex.add_argument("--name", default="")
    pk_ex.add_argument("--categories", default="", help="Comma-separated category substrings to include")
    pk_ex.add_argument("--out", required=True)
    pk_ex.set_defaults(func=cmd_pack_export)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
