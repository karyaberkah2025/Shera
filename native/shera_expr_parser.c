#include "shera_expr_parser.h"
#include "shera_lexer.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { char *kind, *value; unsigned line, column; } Tok;
typedef struct { Tok *items; size_t count, capacity; } Tokens;
typedef struct {
  Tokens tokens; size_t at; unsigned depth; char *error; size_t error_capacity;
} Parser;

static char *copy_n(const char *s, size_t n) {
  char *p = malloc(n + 1); if (!p) return NULL;
  memcpy(p, s, n); p[n] = 0; return p;
}
static int collect(void *ctx, const char *kind, const char *value, size_t n,
                   unsigned line, unsigned column) {
  Tokens *t = ctx;
  if (t->count == t->capacity) {
    size_t cap = t->capacity ? t->capacity * 2 : 32;
    Tok *p = realloc(t->items, cap * sizeof(*p)); if (!p) return 1;
    t->items = p; t->capacity = cap;
  }
  Tok *x = &t->items[t->count++];
  x->kind = copy_n(kind, strlen(kind)); x->value = copy_n(value, n);
  x->line = line; x->column = column;
  return !x->kind || !x->value;
}
static void tokens_free(Tokens *t) {
  for (size_t i=0; i<t->count; i++) { free(t->items[i].kind); free(t->items[i].value); }
  free(t->items); memset(t, 0, sizeof(*t));
}
static Tok *peek(Parser *p) { return p->at < p->tokens.count ? &p->tokens.items[p->at] : NULL; }
static int is(Parser *p, const char *s) {
  Tok *t=peek(p); return t && (!strcmp(t->kind,s) || !strcmp(t->value,s));
}
static void skip_lines(Parser *p) { while (is(p,"NEWLINE")) p->at++; }
static void fail(Parser *p, const char *message) {
  if (p->error && p->error_capacity) {
    Tok *t=peek(p);
    if (t) snprintf(p->error,p->error_capacity,"%s at %u:%u",message,t->line,t->column);
    else snprintf(p->error,p->error_capacity,"%s at end of input",message);
  }
}
static SheraExpr *node(SheraExprKind kind, const char *value) {
  SheraExpr *e=calloc(1,sizeof(*e)); if (!e) return NULL;
  e->kind=kind; e->value=value?copy_n(value,strlen(value)):NULL;
  if (value && !e->value) { free(e); return NULL; }
  return e;
}
static int child(SheraExpr *parent, SheraExpr *value) {
  SheraExpr **p=realloc(parent->children,(parent->child_count+1)*sizeof(*p));
  if (!p) return 1;
  parent->children=p; parent->children[parent->child_count++]=value; return 0;
}
void shera_expr_free(SheraExpr *e) {
  if (!e) return;
  for (size_t i=0;i<e->child_count;i++) shera_expr_free(e->children[i]);
  free(e->children); free(e->value); free(e);
}
const char *shera_expr_kind_name(SheraExprKind k) {
  static const char *names[]={"number","text","bool","result","ident","list","member","call","unary","binary","old"};
  return (unsigned)k < sizeof(names)/sizeof(names[0]) ? names[k] : "invalid";
}
static int precedence(Tok *t, int *right) {
  *right=0;
  if (!strcmp(t->kind,"IMPLIES") || !strcmp(t->value,"implies")) { *right=1; return 1; }
  if (!strcmp(t->value,"||")) return 2;
  if (!strcmp(t->value,"&&")) return 3;
  if (!strcmp(t->value,"==")||!strcmp(t->value,"!=")||!strcmp(t->value,"<")||
      !strcmp(t->value,"<=")||!strcmp(t->value,">")||!strcmp(t->value,">=")) return 4;
  if (!strcmp(t->value,"+")||!strcmp(t->value,"-")) return 5;
  if (!strcmp(t->value,"*")||!strcmp(t->value,"/")||!strcmp(t->value,"%")) return 6;
  return 0;
}
static SheraExpr *expr(Parser *p, int min_prec);
static SheraExpr *primary(Parser *p) {
  skip_lines(p); Tok *t=peek(p); if (!t) { fail(p,"expected expression"); return NULL; }
  SheraExpr *e=NULL;
  if (!strcmp(t->kind,"NUMBER")) { p->at++; return node(SHERA_EXPR_NUMBER,t->value); }
  if (!strcmp(t->kind,"TEXT")) { p->at++; return node(SHERA_EXPR_TEXT,t->value); }
  if (!strcmp(t->kind,"TRUE")||!strcmp(t->kind,"FALSE")) { p->at++; return node(SHERA_EXPR_BOOL,t->value); }
  if (!strcmp(t->kind,"RESULT")) { p->at++; return node(SHERA_EXPR_RESULT,"result"); }
  if (!strcmp(t->kind,"IDENT")) { p->at++; return node(SHERA_EXPR_IDENT,t->value); }
  if (!strcmp(t->kind,"OLD")) {
    p->at++; if (!is(p,"(")) { fail(p,"expected '(' after old"); return NULL; } p->at++;
    if (!is(p,"IDENT")) { fail(p,"expected identifier in old()"); return NULL; }
    e=node(SHERA_EXPR_OLD,peek(p)->value); p->at++;
    if (!is(p,")")) { shera_expr_free(e); fail(p,"expected ')' after old identifier"); return NULL; }
    p->at++; return e;
  }
  if (is(p,"(")) {
    p->at++; e=expr(p,1); skip_lines(p);
    if (!e) return NULL;
    if (!is(p,")")) { shera_expr_free(e); fail(p,"expected ')'"); return NULL; }
    p->at++; return e;
  }
  if (is(p,"[")) {
    p->at++; e=node(SHERA_EXPR_LIST,NULL); if (!e) return NULL; skip_lines(p);
    if (!is(p,"]")) {
      for (;;) {
        SheraExpr *item=expr(p,1); if (!item || child(e,item)) { shera_expr_free(item); shera_expr_free(e); return NULL; }
        skip_lines(p); if (!is(p,",")) break; p->at++; skip_lines(p);
        if (is(p,"]")) break;
      }
    }
    if (!is(p,"]")) { shera_expr_free(e); fail(p,"expected ']' after list"); return NULL; }
    p->at++; return e;
  }
  fail(p,"expected expression primary"); return NULL;
}
static SheraExpr *postfix(Parser *p) {
  SheraExpr *e=primary(p); if (!e) return NULL;
  for (;;) {
    skip_lines(p);
    if (is(p,".")) {
      p->at++; if (!is(p,"IDENT")) { shera_expr_free(e); fail(p,"expected member name after '.'"); return NULL; }
      SheraExpr *m=node(SHERA_EXPR_MEMBER,peek(p)->value); p->at++;
      if (!m || child(m,e)) { shera_expr_free(m); shera_expr_free(e); return NULL; } e=m;
    } else if (is(p,"[")) {
      p->at++; SheraExpr *call=node(SHERA_EXPR_CALL,NULL);
      if (!call || child(call,e)) { shera_expr_free(call); shera_expr_free(e); return NULL; }
      skip_lines(p);
      if (!is(p,"]")) {
        for (;;) {
          SheraExpr *arg=expr(p,1); if (!arg || child(call,arg)) { shera_expr_free(arg); shera_expr_free(call); return NULL; }
          skip_lines(p); if (!is(p,",")) break; p->at++; skip_lines(p);
          if (is(p,"]")) break;
        }
      }
      if (!is(p,"]")) { shera_expr_free(call); fail(p,"expected ']' after call arguments"); return NULL; }
      p->at++; e=call;
    } else break;
  }
  return e;
}
static SheraExpr *unary(Parser *p) {
  if (p->depth >= 256) { fail(p,"expression nesting limit exceeded"); return NULL; }
  p->depth++; skip_lines(p);
  SheraExpr *result=NULL;
  if (is(p,"-")||is(p,"!")) {
    char *op=copy_n(peek(p)->value,strlen(peek(p)->value)); p->at++;
    SheraExpr *e=node(SHERA_EXPR_UNARY,op); free(op);
    SheraExpr *v=unary(p);
    if (!e||!v||child(e,v)) { shera_expr_free(e); shera_expr_free(v); }
    else result=e;
  } else result=postfix(p);
  p->depth--; return result;
}
static SheraExpr *expr(Parser *p, int min_prec) {
  if (p->depth >= 256) { fail(p,"expression nesting limit exceeded"); return NULL; }
  p->depth++;
  SheraExpr *left=unary(p);
  if (!left) { p->depth--; return NULL; }
  for (;;) {
    skip_lines(p); Tok *t=peek(p); if (!t) break;
    int right=0, prec=precedence(t,&right); if (!prec||prec<min_prec) break;
    char *op=copy_n(t->value,strlen(t->value)); if (!op) { shera_expr_free(left); p->depth--; return NULL; }
    if (!*op && !strcmp(t->kind,"IMPLIES")) { free(op); op=copy_n("implies",7); }
    p->at++; SheraExpr *rhs=expr(p,prec+(right?0:1));
    SheraExpr *combined=node(SHERA_EXPR_BINARY,op); free(op);
    if (!rhs||!combined) {
      shera_expr_free(combined); shera_expr_free(left); shera_expr_free(rhs); p->depth--; return NULL;
    }
    if (child(combined,left)) {
      shera_expr_free(combined); shera_expr_free(left); shera_expr_free(rhs); p->depth--; return NULL;
    }
    if (child(combined,rhs)) {
      shera_expr_free(combined); shera_expr_free(rhs); p->depth--; return NULL;
    }
    left=combined;
  }
  p->depth--; return left;
}
int shera_parse_expression(const unsigned char *source,size_t length,SheraExpr **out,char *error,size_t cap) {
  Tokens tokens={0}; Parser p={0}; int rc=1;
  if (out) *out=NULL;
  if (!source||!out) return 1;
  if (length > 1024u*1024u) { if(error&&cap) snprintf(error,cap,"expression source exceeds 1 MiB limit"); return 1; }
  if (shera_lex(source,length,collect,&tokens,error,cap)) { tokens_free(&tokens); return 1; }
  p.tokens=tokens; p.error=error; p.error_capacity=cap;
  SheraExpr *root=expr(&p,1); skip_lines(&p);
  if (root && is(&p,"EOF")) { *out=root; rc=0; }
  else { if (root) { shera_expr_free(root); fail(&p,"unexpected trailing token"); } }
  tokens_free(&tokens); return rc;
}
int shera_expr_main(int argc,char **argv) {
  FILE *f; long n; unsigned char *src; char error[256]={0}; SheraExpr *ast=NULL;
  if (argc!=2) { fprintf(stderr,"usage: shera expr <expression.sx>\n"); return 2; }
  f=fopen(argv[1],"rb"); if (!f) { perror(argv[1]); return 2; }
  if (fseek(f,0,SEEK_END)||(n=ftell(f))<0||fseek(f,0,SEEK_SET)) { fclose(f); return 2; }
  if (n > 1024L*1024L) { fclose(f); fprintf(stderr,"PARSE ERROR: expression source exceeds 1 MiB limit\\n"); return 1; }
  src=malloc((size_t)n+1); if (!src) { fclose(f); return 2; }
  if (fread(src,1,(size_t)n,f)!=(size_t)n) { free(src); fclose(f); return 2; }
  fclose(f); int rc=shera_parse_expression(src,(size_t)n,&ast,error,sizeof(error)); free(src);
  if (rc) { fprintf(stderr,"PARSE ERROR: %s\n",error); return 1; }
  puts("EXPRESSION PARSE: PASS"); shera_expr_free(ast); return 0;
}
