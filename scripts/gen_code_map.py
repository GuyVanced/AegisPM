#!/usr/bin/env python3
"""Generate compact AST codebase signature map at docs/state/CODE_MAP.md (<150 lines)."""

from __future__ import annotations

import argparse
import ast
import pathlib
import sys
import textwrap
import tomllib

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG_ROOT = REPO_ROOT / "apps" / "api" / "src" / "aegispm"
PYPROJECT_PATH = REPO_ROOT / "apps" / "api" / "pyproject.toml"
OUT_PATH = REPO_ROOT / "docs" / "state" / "CODE_MAP.md"

EXTRA_SERVICE_FILES = [
    PKG_ROOT / "rbac" / "pdp.py",
    PKG_ROOT / "rbac" / "membership_service.py",
    PKG_ROOT / "tickets" / "collaboration_service.py",
]


def _short_type(node: ast.expr | None) -> str:
    if node is None:
        return ""
    raw = ast.unparse(node)
    for old, new in (
        ("AsyncSession", "Session"),
        ("uuid.UUID", "UUID"),
        ("datetime", "dt"),
    ):
        raw = raw.replace(old, new)
    return raw


def _format_sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = fn.args
    parts: list[str] = []
    pos_args = list(args.posonlyargs) + list(args.args)
    n_pos_defaults = len(args.defaults)
    first_default_idx = len(pos_args) - n_pos_defaults

    for idx, arg in enumerate(pos_args):
        ann = _short_type(arg.annotation)
        suffix = "=…" if idx >= first_default_idx else ""
        parts.append(f"{arg.arg}: {ann}{suffix}" if ann else f"{arg.arg}{suffix}")

    if args.kwonlyargs:
        parts.append("*")
        for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
            ann = _short_type(arg.annotation)
            suffix = "=…" if default is not None else ""
            parts.append(f"{arg.arg}: {ann}{suffix}" if ann else f"{arg.arg}{suffix}")

    ret = _short_type(fn.returns)
    prefix = "async " if isinstance(fn, ast.AsyncFunctionDef) else ""
    ret_part = f" -> {ret}" if ret else ""
    return f"{prefix}{fn.name}({', '.join(parts)}){ret_part}"


def _extract_module_functions(path: pathlib.Path) -> dict[str, str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    sigs: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            sigs[node.name] = _format_sig(node)
    return sigs


def _extract_public_signatures(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    local_sigs = _extract_module_functions(path)
    if local_sigs:
        return list(local_sigs.values())

    # Resolve re-exported facade symbols (e.g., tickets/service.py)
    all_names: list[str] = []
    reexport_sources: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                    for elt in node.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            all_names.append(elt.value)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("aegispm."):
            for alias in node.names:
                exported = alias.asname or alias.name
                reexport_sources[exported] = f"{node.module}:{alias.name}"

    cache: dict[str, dict[str, str]] = {}
    resolved: list[str] = []
    names = all_names or list(reexport_sources.keys())
    for name in names:
        src_ref = reexport_sources.get(name)
        if not src_ref:
            continue
        mod_path_str, orig_name = src_ref.split(":", 1)
        if mod_path_str not in cache:
            rel = mod_path_str.removeprefix("aegispm.").replace(".", "/") + ".py"
            sub_path = PKG_ROOT / rel
            cache[mod_path_str] = _extract_module_functions(sub_path) if sub_path.is_file() else {}
        sig = cache[mod_path_str].get(orig_name)
        if sig:
            resolved.append(sig)
    return resolved


def _extract_rbac_actions() -> tuple[list[str], list[str], list[str], list[str]]:
    policy_path = PKG_ROOT / "rbac" / "policy_matrix.py"
    tree = ast.parse(policy_path.read_text(encoding="utf-8"))
    global_roles: list[str] = []
    project_roles: list[str] = []
    global_actions: list[str] = []
    project_actions: list[str] = []

    for node in tree.body:
        name: str | None = None
        value: ast.expr | None = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, value = node.targets[0].id, node.value
        if name is None or value is None:
            continue
        if name == "GLOBAL_ROLES" and isinstance(value, (ast.Tuple, ast.List)):
            global_roles = [e.value for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        elif name == "PROJECT_ROLES" and isinstance(value, (ast.Tuple, ast.List)):
            project_roles = [e.value for e in value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        elif name == "GLOBAL_MATRIX" and isinstance(value, ast.Dict):
            global_actions = [k.value for k in value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        elif name == "PROJECT_MATRIX" and isinstance(value, ast.Dict):
            project_actions = [k.value for k in value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
    return global_roles, project_roles, global_actions, project_actions


def _extract_router_prefixes() -> list[str]:
    main_path = PKG_ROOT / "main.py"
    tree = ast.parse(main_path.read_text(encoding="utf-8"))
    imports: dict[str, str] = {}
    included: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("aegispm."):
            for alias in node.names:
                imports[alias.asname or alias.name] = node.module
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "app"
                and call.func.attr == "include_router"
                and call.args
                and isinstance(call.args[0], ast.Name)
            ):
                included.append(call.args[0].id)

    rows: list[str] = []
    for router_var in included:
        mod = imports.get(router_var)
        if not mod:
            continue
        rel = mod.removeprefix("aegispm.").replace(".", "/") + ".py"
        rpath = PKG_ROOT / rel
        prefix = ""
        tags = ""
        if rpath.is_file():
            rtree = ast.parse(rpath.read_text(encoding="utf-8"))
            for rnode in rtree.body:
                if isinstance(rnode, ast.Assign) and isinstance(rnode.value, ast.Call):
                    if isinstance(rnode.value.func, ast.Name) and rnode.value.func.id == "APIRouter":
                        for kw in rnode.value.keywords:
                            if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                                prefix = str(kw.value.value)
                            elif kw.arg == "tags":
                                tags = ast.unparse(kw.value)
        short_mod = mod.removeprefix("aegispm.")
        tag_str = f" tags={tags}" if tags else ""
        rows.append(f"- `{short_mod}` -> `{prefix or '/'}`{tag_str}")
    return rows


def _extract_import_boundaries() -> list[str]:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    contracts = data.get("tool", {}).get("importlinter", {}).get("contracts", [])
    rows: list[str] = []
    for c in contracts:
        srcs = ", ".join(s.removeprefix("aegispm.") for s in c.get("source_modules", []))
        forb = ", ".join(f.removeprefix("aegispm.") for f in c.get("forbidden_modules", []))
        rows.append(f"- `{srcs}` !-> `{forb}`")
    return rows


def generate_code_map() -> str:
    service_files = sorted(set(PKG_ROOT.rglob("service.py")) | {p for p in EXTRA_SERVICE_FILES if p.is_file()})
    lines: list[str] = [
        "# AegisPM Compact Code Map (Auto-Generated — Do Not Edit Manually)",
        "<!-- Regenerate: uv run --directory apps/api python ../../scripts/gen_code_map.py -->",
        "",
        "## 1. Public Service & PDP Signatures",
    ]

    for fpath in service_files:
        sigs = _extract_public_signatures(fpath)
        if not sigs:
            continue
        rel = fpath.relative_to(PKG_ROOT).as_posix()
        lines.append(f"### `{rel}`")
        for sig in sigs:
            lines.append(f"- `{sig}`")

    g_roles, p_roles, g_actions, p_actions = _extract_rbac_actions()
    lines.extend(
        [
            "",
            "## 2. RBAC Policy Matrix (`rbac/policy_matrix.py`)",
            f"- **Global Roles:** {', '.join(f'`{r}`' for r in g_roles)}",
            f"- **Project Roles:** {', '.join(f'`{r}`' for r in p_roles)}",
            f"- **Global Actions ({len(g_actions)}):** {', '.join(f'`{a}`' for a in g_actions)}",
        ]
    )
    wrapped_proj = textwrap.wrap(", ".join(f"`{a}`" for a in p_actions), width=115)
    lines.append(f"- **Project Actions ({len(p_actions)}):** {wrapped_proj[0] if wrapped_proj else ''}")
    for cont in wrapped_proj[1:]:
        lines.append(f"  {cont}")

    lines.extend(["", "## 3. FastAPI Routers (`main.py`)"])
    lines.extend(_extract_router_prefixes())

    lines.extend(["", "## 4. Module Boundaries (`pyproject.toml` `import-linter`)"])
    lines.extend(_extract_import_boundaries())
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or check docs/state/CODE_MAP.md")
    parser.add_argument("--check", action="store_true", help="Exit non-zero if CODE_MAP.md is out of sync")
    args = parser.parse_args()

    rendered = generate_code_map()
    line_count = len(rendered.splitlines())

    if args.check:
        if not OUT_PATH.is_file():
            print("CODE_MAP_MISSING: run scripts/gen_code_map.py", file=sys.stderr)
            return 1
        existing = OUT_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
        if existing != rendered:
            print("CODE_MAP_STALE: run uv run --directory apps/api python ../../scripts/gen_code_map.py", file=sys.stderr)
            return 1
        print(f"CODE_MAP_OK lines={line_count}")
        return 0

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(rendered)
    print(f"CODE_MAP_WRITTEN path={OUT_PATH.relative_to(REPO_ROOT).as_posix()} lines={line_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
