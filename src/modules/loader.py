from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.ast.nodes import Program
from src.lexer.lexer import LexError
from src.parser.parser import ParseError, parse


class ModuleResolutionError(ValueError):
    """A deterministic source/module/import resolution failure."""


@dataclass(frozen=True)
class LinkedProject:
    entry: Program
    program: Program
    modules: dict[str, Program]
    order: tuple[str, ...]


@dataclass(frozen=True)
class BringSpec:
    realm: str
    symbols: tuple[str, ...] | None


def parse_bring(value: str) -> BringSpec:
    marker = ".{"
    if marker not in value:
        if not value or any(part in ("", ".", "..") for part in value.split(".")):
            raise ModuleResolutionError(f"invalid bring realm {value!r}")
        return BringSpec(value, None)
    realm, raw_symbols = value.split(marker, 1)
    if not raw_symbols.endswith("}"):
        raise ModuleResolutionError(f"invalid bring selector {value!r}")
    symbols = tuple(part.strip() for part in raw_symbols[:-1].split(",") if part.strip())
    if not realm or not symbols or len(set(symbols)) != len(symbols):
        raise ModuleResolutionError(f"invalid or duplicate bring selector {value!r}")
    if any(any(ch in name for ch in ".{} /\\") for name in symbols):
        raise ModuleResolutionError(f"invalid symbol in bring selector {value!r}")
    return BringSpec(realm, symbols)


def _path_for_realm(root: Path, realm: str) -> Path:
    parts = realm.split(".")
    if any(part in ("", ".", "..") for part in parts):
        raise ModuleResolutionError(f"invalid realm path {realm!r}")
    if parts[0] == "std":
        if len(parts) < 2:
            raise ModuleResolutionError("the std realm requires a module name")
        path = root / "stdlib" / Path(*parts[1:]).with_suffix(".sx")
    else:
        path = root / Path(*parts).with_suffix(".sx")
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ModuleResolutionError(f"realm path escapes project root: {realm}") from exc
    return path


def _realm_for_path(path: Path, root: Path) -> str:
    try:
        parts = list(path.relative_to(root).with_suffix("").parts)
    except ValueError as exc:
        raise ModuleResolutionError(f"source file is outside project root: {path}") from exc
    if not parts or path.suffix != ".sx":
        raise ModuleResolutionError(f"module source must be a .sx file inside project root: {path}")
    if parts[0] == "stdlib":
        if len(parts) < 2:
            raise ModuleResolutionError(f"invalid standard-library source path: {path}")
        parts = ["std", *parts[1:]]
    return ".".join(parts)


def _parse_source(path: Path) -> Program:
    if path.suffix != ".sx":
        raise ModuleResolutionError(
            f"source domain error: Shera parser accepts only .sx files, got {path.name}"
        )
    try:
        return parse(path.read_text(encoding="utf-8"))
    except (OSError, ParseError, LexError) as exc:
        raise ModuleResolutionError(f"{path}: {exc}") from exc


def _symbols(program: Program) -> dict[str, tuple[str, object]]:
    found: dict[str, tuple[str, object]] = {}

    def add(name: str, kind: str, declaration: object) -> None:
        if name in found:
            raise ModuleResolutionError(
                f"duplicate module symbol {name!r} in realm {program.realm}"
            )
        found[name] = (kind, declaration)

    for form in program.forms:
        add(form.name, "form", form)
    for bond in program.bonds:
        add(bond.name, "bond", bond)
    for shape in program.shapes:
        add(shape.name, "shape", shape)
        for variant, _ in shape.variants:
            add(variant, "shape_variant", shape)
    for seal in program.seals:
        add(seal.name, "seal", seal)
    for act in program.acts:
        add(act.name, "act", act)
    return found


def _select_program(program: Program, requested: set[str] | None) -> dict[str, list]:
    if requested is None:
        return {
            "forms": list(program.forms),
            "bonds": list(program.bonds),
            "shapes": list(program.shapes),
            "seals": list(program.seals),
            "acts": list(program.acts),
        }
    symbols = _symbols(program)
    missing = sorted(requested - set(symbols))
    if missing:
        raise ModuleResolutionError(
            f"realm {program.realm} does not export requested symbol(s): {', '.join(missing)}"
        )
    selected_shapes = {
        id(value)
        for name in requested
        for kind, value in [symbols[name]]
        if kind in ("shape", "shape_variant")
    }
    return {
        "forms": [item for item in program.forms if item.name in requested],
        "bonds": [item for item in program.bonds if item.name in requested],
        "shapes": [item for item in program.shapes if id(item) in selected_shapes],
        "seals": [item for item in program.seals if item.name in requested],
        "acts": [item for item in program.acts if item.name in requested],
    }


def _declaration_symbols(collection: str, declaration: object) -> tuple[str, ...]:
    if collection == "shapes":
        return (declaration.name, *(name for name, _ in declaration.variants))
    return (declaration.name,)


def load_linked_project(
    entry_path: str | Path,
    project_root: str | Path | None = None,
) -> LinkedProject:
    """Resolve the entry realm's bring graph and assemble imported declarations.

    Sources beneath stdlib/ map to std.<path>; other source paths map directly
    to dotted realm names. Import cycles fail closed until cycle semantics are specified.
    """
    root = Path(project_root or Path.cwd()).resolve()
    source = Path(entry_path)
    source = (Path.cwd() / source).resolve() if not source.is_absolute() else source.resolve()
    try:
        source.relative_to(root)
    except ValueError as exc:
        raise ModuleResolutionError(f"entry source is outside project root: {source}") from exc
    if not source.is_file():
        raise ModuleResolutionError(f"entry source does not exist: {source}")

    entry = _parse_source(source)
    # Preserve v0.1.1 single-file execution for standalone programs and golden
    # fixtures stored outside their canonical realm path. Path/graph validation
    # is required only once the entry program declares explicit imports.
    if not entry.brings:
        return LinkedProject(
            entry=entry,
            program=entry,
            modules={entry.realm: entry},
            order=(entry.realm,),
        )

    expected_entry_realm = _realm_for_path(source, root)
    if entry.realm != expected_entry_realm:
        raise ModuleResolutionError(
            f"realm/path mismatch: {source.relative_to(root)} declares {entry.realm!r}; "
            f"expected {expected_entry_realm!r}"
        )

    modules: dict[str, Program] = {entry.realm: entry}
    requested: dict[str, set[str] | None] = {}
    visiting: list[str] = []
    visited: set[str] = set()
    order: list[str] = []

    def visit(program: Program) -> None:
        realm = program.realm
        if realm in visiting:
            cycle = visiting[visiting.index(realm):] + [realm]
            raise ModuleResolutionError("cyclic bring is not supported: " + " -> ".join(cycle))
        if realm in visited:
            return
        visiting.append(realm)
        for raw_bring in program.brings:
            bring = parse_bring(raw_bring)
            target_path = _path_for_realm(root, bring.realm)
            if not target_path.is_file():
                raise ModuleResolutionError(
                    f"realm {realm} brings missing realm {bring.realm!r} "
                    f"(expected {target_path.relative_to(root)})"
                )
            dependency = modules.get(bring.realm)
            if dependency is None:
                dependency = _parse_source(target_path)
                expected = _realm_for_path(target_path, root)
                if dependency.realm != expected or dependency.realm != bring.realm:
                    raise ModuleResolutionError(
                        f"realm/path mismatch: {target_path.relative_to(root)} declares "
                        f"{dependency.realm!r}; expected {bring.realm!r}"
                    )
                modules[bring.realm] = dependency
            available = _symbols(dependency)
            if bring.symbols is not None:
                missing = sorted(set(bring.symbols) - set(available))
                if missing:
                    raise ModuleResolutionError(
                        f"realm {bring.realm} does not export requested symbol(s): {', '.join(missing)}"
                    )
                current = requested.get(bring.realm, set())
                if current is not None:
                    requested[bring.realm] = set(current) | set(bring.symbols)
            else:
                requested[bring.realm] = None
            visit(dependency)
        visiting.pop()
        visited.add(realm)
        order.append(realm)

    visit(entry)

    merged = {"forms": [], "bonds": [], "shapes": [], "seals": [], "acts": []}
    owners: dict[str, str] = {}
    for realm in order:
        program = modules[realm]
        selection = None if realm == entry.realm else requested.get(realm, set())
        selected = _select_program(program, selection)
        for collection, declarations in selected.items():
            for declaration in declarations:
                for name in _declaration_symbols(collection, declaration):
                    previous = owners.get(name)
                    if previous is not None and previous != realm:
                        raise ModuleResolutionError(
                            f"ambiguous imported symbol {name!r} from realms {previous} and {realm}"
                        )
                    owners[name] = realm
                merged[collection].append(declaration)

    linked_program = Program(
        realm=entry.realm,
        brings=list(entry.brings),
        forms=merged["forms"],
        bonds=merged["bonds"],
        shapes=merged["shapes"],
        seals=merged["seals"],
        acts=merged["acts"],
    )
    return LinkedProject(entry=entry, program=linked_program, modules=modules, order=tuple(order))
