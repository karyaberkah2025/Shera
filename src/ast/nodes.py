from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

@dataclass
class TypeRef:
    name: str
    args: list["TypeRef"] = field(default_factory=list)
    def __str__(self): return self.name if not self.args else f"{self.name}<" + ",".join(map(str,self.args)) + ">"

@dataclass
class Expr:
    kind: str
    value: Any = None
    children: list["Expr"] = field(default_factory=list)
    line: int = 0
    column: int = 0

@dataclass
class Field:
    name: str
    type: TypeRef

@dataclass
class Param:
    name: str
    type: TypeRef

@dataclass
class Bound:
    name: str
    expr: Expr
    op: str = "="

@dataclass
class Stmt:
    kind: str
    name: str | None = None
    type: TypeRef | None = None
    expr: Expr | None = None
    body: list["Stmt"] = field(default_factory=list)
    arms: list[tuple[Expr | str, Any]] = field(default_factory=list)
    line: int = 0
    moves: list[str] = field(default_factory=list)

@dataclass
class GenericParam:
    name: str
    trait: str

@dataclass
class ActDecl:
    name: str
    params: list[Param]
    return_type: TypeRef
    asks: list[Expr] = field(default_factory=list)
    vows: list[Expr] = field(default_factory=list)
    touch: list[str] | None = None
    proof_bounds: list[Bound] = field(default_factory=list)
    budget_bounds: list[Bound] = field(default_factory=list)
    foreign: str | None = None
    body: list[Stmt] = field(default_factory=list)
    line: int = 0
    generic_params: list[GenericParam] = field(default_factory=list)
    doc_string: str = ""

@dataclass
class BondDecl:
    name: str
    fields: list[Field]

@dataclass
class FormDecl:
    name: str
    fields: list[Field]
    doc_string: str = ""

@dataclass
class ShapeDecl:
    name: str
    variants: list[tuple[str, list[Field]]]

@dataclass
class SealDecl:
    name: str
    type: TypeRef
    value: Expr

@dataclass
class Program:
    realm: str
    brings: list[str]
    forms: list[FormDecl] = field(default_factory=list)
    bonds: list[BondDecl] = field(default_factory=list)
    shapes: list[ShapeDecl] = field(default_factory=list)
    seals: list[SealDecl] = field(default_factory=list)
    acts: list[ActDecl] = field(default_factory=list)
