from __future__ import annotations
from src.lexer.lexer import Lexer, Token, LexError
from src.ast.nodes import *

class ParseError(ValueError): pass

class Parser:
    PRECEDENCE = {"implies":1, "||":2, "&&":3, "==":4, "!=":4, "<":4, "<=":4, ">":4, ">=":4, "+":5, "-":5, "*":6, "/":6, "%":6}
    def __init__(self, source: str):
        self.source=source; self.tokens=Lexer(source).tokenize(); self.i=0; self.suppress_form_literal=False
    def doc_for_line(self, line):
        lines=self.source.splitlines()
        index=line-2
        docs=[]
        while index>=0:
            stripped=lines[index].strip()
            if stripped.startswith("///"): docs.append(stripped[3:].lstrip())
            elif stripped.startswith("##"): docs.append(stripped[2:].lstrip())
            else: break
            index-=1
        return "\n".join(reversed(docs))
    def t(self): return self.tokens[self.i]
    def at(self, *k): return self.t().kind in k or self.t().value in k
    def take(self): x=self.t(); self.i+=1; return x
    def accept(self,k):
        if self.at(k): return self.take()
        return None
    def expect(self,k):
        if not self.at(k): raise ParseError(f"expected {k}, got {self.t().value or self.t().kind} at {self.t().line}:{self.t().column}")
        return self.take()
    def skip_lines(self):
        while self.accept("NEWLINE") or self.accept(";"): pass
    def name(self): return self.expect("IDENT").value
    def dotted(self):
        out=self.name()
        while self.at(".") and self.tokens[self.i+1].kind != "{":
            self.take()
            if self.t().kind in ("IDENT","RESULT","BOND"):
                out += "."+self.take().value
            else:
                raise ParseError(f"expected realm/import path component at {self.t().line}:{self.t().column}")
        return out
    def parse(self):
        self.skip_lines(); self.expect("REALM"); realm=self.dotted(); brings=[]
        self.skip_lines()
        while self.accept("BRING"):
            b=self.dotted()
            if self.accept("."):
                self.expect("{"); ids=[self.name()]
                while self.accept(","): ids.append(self.name())
                self.expect("}"); b += ".{"+",".join(ids)+"}"
            brings.append(b); self.skip_lines()
        p=Program(realm,brings)
        while not self.at("EOF"):
            if self.at("FORM"): p.forms.append(self.parse_form())
            elif self.at("BOND"): p.bonds.append(self.parse_bond())
            elif self.at("SHAPE"): p.shapes.append(self.parse_shape())
            elif self.at("SEAL"): p.seals.append(self.parse_seal())
            elif self.at("ACT"): p.acts.append(self.parse_act())
            else: raise ParseError(f"expected top-level declaration, got {self.t().value or self.t().kind} at {self.t().line}:{self.t().column}")
            self.skip_lines()
        return p
    def parse_type(self):
        tok=self.take()
        if tok.kind not in ("IDENT", "BOOL", "INT", "INT8", "INT16", "INT32", "INT64", "TEXT", "LIST", "OPTION", "RESULT", "CHANNEL"):
            raise ParseError(f"expected type at {tok.line}:{tok.column}")
        args=[]
        if self.accept("<"):
            args.append(self.parse_type())
            while self.accept(","): args.append(self.parse_type())
            self.expect(">")
        return TypeRef(tok.value,args)
    def parse_fields(self):
        fields=[]; self.skip_lines()
        if self.at("}","]"): return fields
        while True:
            self.skip_lines(); n=self.name(); self.expect("~"); typ=self.parse_type(); fields.append(Field(n,typ))
            if not self.accept(","): break
            self.skip_lines()
            if self.at("}","]"): break
        return fields
    def parse_form(self):
        tok=self.expect("FORM"); name=self.name(); self.expect("{"); fields=self.parse_fields(); self.skip_lines(); self.expect("}"); return FormDecl(name,fields,self.doc_for_line(tok.line))
    def parse_bond(self):
        self.expect("BOND"); name=self.name(); self.expect("{")
        fields=self.parse_fields(); self.skip_lines(); self.expect("}")
        return BondDecl(name,fields)
    def parse_shape(self):
        self.expect("SHAPE"); name=self.name(); self.expect("{"); variants=[]; self.skip_lines()
        if not self.at("}"):
            while True:
                self.skip_lines(); n=self.name(); fields=[]
                if self.accept("["): fields=self.parse_fields(); self.expect("]")
                variants.append((n,fields))
                if not self.accept(","): break
                self.skip_lines()
                if self.at("}"): break
        self.skip_lines(); self.expect("}"); return ShapeDecl(name,variants)
    def parse_seal(self):
        self.expect("SEAL"); n=self.name(); self.expect("~"); typ=self.parse_type(); self.expect("="); val=self.expr(); return SealDecl(n,typ,val)
    def parse_act(self):
        tok=self.expect("ACT"); name=self.name(); generic_params=[]
        # A single bounded trait parameter is recognized only when the first
        # bracket contains the reserved trait name Eq or Ord. Ordinary act
        # parameter lists retain their existing grammar.
        if self.at("[") and self.tokens[self.i+1].kind=="IDENT" and self.tokens[self.i+2].kind=="~" and self.tokens[self.i+3].kind=="IDENT" and self.tokens[self.i+3].value in ("Eq","Ord") and self.tokens[self.i+4].kind=="]":
            self.expect("["); generic_name=self.name(); self.expect("~"); trait=self.name(); self.expect("]")
            generic_params.append(GenericParam(generic_name,trait))
        self.expect("["); params=[]
        if not self.at("]"):
            while True:
                pn=self.name(); self.expect("~"); pt=self.parse_type(); params.append(Param(pn,pt))
                if not self.accept(","): break
        self.expect("]"); self.expect("GIVE"); ret=self.parse_type(); act=ActDecl(name,params,ret,line=tok.line,generic_params=generic_params,doc_string=self.doc_for_line(tok.line))
        self.skip_lines()
        while self.at("PACT","TOUCH","PROOF","BUDGET","FOREIGN"):
            if self.accept("PACT"):
                self.skip_lines(); count=0
                while self.at("ASK","VOW"):
                    kind=self.take().kind.lower(); e=self.expr(); (act.asks if kind=="ask" else act.vows).append(e); count+=1; self.skip_lines()
                if not count: raise ParseError(f"pact requires ask/vow at {self.t().line}:{self.t().column}")
            elif self.accept("TOUCH"):
                self.expect("["); effects=[]
                if not self.at("]"):
                    while True:
                        en=self.name()
                        if self.accept("<"):
                            et=self.parse_type(); self.expect(">")
                            en += "<"+str(et)+">"
                        effects.append(en)
                        if not self.accept(","): break
                self.expect("]"); act.touch=effects; self.skip_lines()
            elif self.accept("PROOF"):
                self.expect("BOUNDS"); self.expect("{"); act.proof_bounds=self.parse_bounds(); self.expect("}"); self.skip_lines()
            elif self.accept("BUDGET"):
                self.expect("BOUNDS"); self.expect("{"); act.budget_bounds=self.parse_bounds(); self.expect("}"); self.skip_lines()
            elif self.accept("FOREIGN"):
                act.foreign=self.expect("TEXT").value; self.skip_lines()
        self.expect("{"); act.body=self.parse_block_body(); return act
    def parse_bounds(self):
        out=[]
        while not self.at("}"):
            n=self.name()
            op=self.t().value
            if op not in ("=", "<=", ">=", "<", ">"):
                raise ParseError(f"expected bounds comparison operator, got {self.t().value or self.t().kind} at {self.t().line}:{self.t().column}")
            self.take()
            out.append(Bound(n,self.expr(),op))
            if not self.accept(","): break
        return out
    def parse_block_body(self):
        body=[]; self.skip_lines()
        while not self.at("}"):
            if self.at("EOF"): raise ParseError("unterminated block")
            body.append(self.parse_stmt()); self.skip_lines()
        self.expect("}"); return body
    def parse_stmt(self):
        tok=self.t()
        if self.accept("SPAWN"):
            self.expect("["); realm=self.dotted(); self.expect("]")
            moves=[]
            if self.accept("MOVE"):
                self.expect("[")
                if not self.at("]"):
                    moves.append(self.name())
                    while self.accept(","): moves.append(self.name())
                self.expect("]")
            self.expect("{"); body=self.parse_block_body()
            return Stmt("spawn",name=realm,body=body,line=tok.line,moves=moves)
        if self.accept("HOLD"):
            n=self.name(); typ=None
            if self.accept("~"): typ=self.parse_type()
            self.expect("="); return Stmt("hold",n,typ,self.expr(),line=tok.line)
        if self.accept("GIVE"): return Stmt("give",expr=self.expr(),line=tok.line)
        if self.accept("ASSUMED"): return Stmt("assumed",expr=Expr("text",self.expect("TEXT").value),line=tok.line)
        if self.at("PROOF"):
            self.take(); self.expect("{"); asserts=[]; self.skip_lines()
            while self.accept("ASSERT"):
                asserts.append(self.expr()); self.skip_lines()
            self.expect("}"); return Stmt("proof",body=[Stmt("assert",expr=x) for x in asserts],line=tok.line)
        if self.accept("FLOW"): return self.parse_flow_stmt(tok)
        if self.at("IDENT") and self.tokens[self.i+1].kind == "=":
            name=self.take().value; self.take()
            return Stmt("assign",name=name,expr=self.expr(),line=tok.line)
        return Stmt("expr",expr=self.expr(),line=tok.line)
    def parse_flow_stmt(self,tok):
        self.suppress_form_literal=True
        try: scrutinee=self.expr()
        finally: self.suppress_form_literal=False
        self.skip_lines()
        if self.accept("THEN"):
            yes=self.expr(); self.expect("ELSE"); no=self.expr()
            return Stmt("flow_expr",expr=Expr("ite",children=[scrutinee,yes,no]),line=tok.line)
        if self.accept("|"):
            if self.at("IDENT") and self.tokens[self.i+1].kind=="|":
                binder=self.take().value; self.expect("|"); self.expect("{"); body=self.parse_block_body()
                return Stmt("iter",name=binder,expr=scrutinee,body=body,line=tok.line)
            arms=[]
            while True:
                pattern=self.parse_pattern(); self.expect("->")
                if self.accept("{"):
                    val=self.parse_block_body()
                else: val=self.expr()
                arms.append((pattern,val)); self.skip_lines()
                if not self.accept("|"): break
            return Stmt("match",expr=scrutinee,arms=arms,line=tok.line)
        self.expect("{"); body=self.parse_block_body()
        return Stmt("loop",expr=scrutinee,body=body,line=tok.line)
    def parse_pattern(self):
        if self.at("IDENT") and self.t().value=="_": self.take(); return "_"
        if self.at("NUMBER","TEXT","TRUE","FALSE"): return self.parse_primary()
        n=self.name()
        if self.accept("["):
            parts=[]
            if not self.at("]"):
                parts.append(self.parse_pattern())
                while self.accept(","): parts.append(self.parse_pattern())
            self.expect("]"); return Expr("variant",n,parts)
        return Expr("binding",n)
    def expr(self,min_prec=1):
        left=self.unary()
        while True:
            op=self.t().value
            if op not in self.PRECEDENCE or self.PRECEDENCE[op] < min_prec: break
            self.take(); prec=self.PRECEDENCE[op]; right=self.expr(prec if op=="implies" else prec+1)
            left=Expr("binary",op,[left,right],left.line,left.column)
        return left
    def unary(self):
        if self.at("-","!"):
            tok=self.take(); return Expr("unary",tok.value,[self.unary()],tok.line,tok.column)
        if self.at("AWAIT"):
            tok=self.take()
            operation=self.unary()
            cancel_body=None
            if self.accept("ON_CANCEL"):
                self.expect("{"); cancel_body=self.parse_block_body()
            return Expr("await",cancel_body,[operation],tok.line,tok.column)
        return self.postfix()
    def postfix(self):
        x=self.parse_primary()
        while True:
            if self.accept("."):
                n=self.name(); x=Expr("member",n,[x],x.line,x.column)
            elif self.accept("["):
                args=[]
                if not self.at("]"):
                    args.append(self.expr())
                    while self.accept(","): args.append(self.expr())
                self.expect("]"); x=Expr("call",None,[x,*args],x.line,x.column)
            else: break
        return x
    def parse_primary(self):
        tok=self.t()
        if self.accept("CHANNEL"):
            self.expect("<"); payload=self.parse_type(); self.expect(">")
            return Expr("channel",payload,line=tok.line,column=tok.column)
        if self.accept("SEND"):
            self.expect("["); channel=self.expr(); self.expect(","); value=self.expr(); self.expect("]")
            return Expr("send",children=[channel,value],line=tok.line,column=tok.column)
        if self.accept("RECEIVE"):
            self.expect("["); channel=self.expr(); self.expect("]")
            return Expr("receive",children=[channel],line=tok.line,column=tok.column)
        if self.accept("NUMBER"): return Expr("number",int(tok.value),line=tok.line,column=tok.column)
        if self.accept("TEXT"): return Expr("text",tok.value,line=tok.line,column=tok.column)
        if self.accept("TRUE"): return Expr("bool",True,line=tok.line,column=tok.column)
        if self.accept("FALSE"): return Expr("bool",False,line=tok.line,column=tok.column)
        if self.accept("RESULT"): return Expr("result",line=tok.line,column=tok.column)
        if self.accept("OLD"):
            self.expect("("); n=self.name(); self.expect(")"); return Expr("old",n,line=tok.line,column=tok.column)
        if self.accept("["):
            xs=[]
            if not self.at("]"):
                xs.append(self.expr())
                while self.accept(","): xs.append(self.expr())
            self.expect("]"); return Expr("list",children=xs,line=tok.line,column=tok.column)
        if self.accept("("):
            x=self.expr(); self.expect(")"); return x
        if self.accept("FLOW"):
            cond=self.expr(); self.expect("THEN"); yes=self.expr(); self.expect("ELSE"); no=self.expr()
            return Expr("ite",children=[cond,yes,no],line=tok.line,column=tok.column)
        if self.at("IDENT"):
            n=self.take().value
            if not self.suppress_form_literal and self.accept("{"):
                fields={}
                if not self.at("}"):
                    while True:
                        fn=self.name(); self.expect("=")
                        if fn in fields:
                            raise ParseError(f"duplicate form literal field {fn} at {self.t().line}:{self.t().column}")
                        fields[fn]=self.expr()
                        if not self.accept(","): break
                        if self.at("}"): break
                self.expect("}"); return Expr("form",n,[Expr("field",k,[v]) for k,v in fields.items()],tok.line,tok.column)
            return Expr("ident",n,line=tok.line,column=tok.column)
        raise ParseError(f"expected expression, got {tok.value or tok.kind} at {tok.line}:{tok.column}")

def parse(source: str): return Parser(source).parse()
