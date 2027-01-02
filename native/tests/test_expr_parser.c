#include "shera_expr_parser.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static SheraExpr *parse(const char *s) { SheraExpr *e=NULL; char err[256]={0}; assert(!shera_parse_expression((const unsigned char*)s,strlen(s),&e,err,sizeof(err))); return e; }
int main(void) {
  SheraExpr *e=parse("1 + 2 * 3");
  assert(e->kind==SHERA_EXPR_BINARY && !strcmp(e->value,"+"));
  assert(e->children[1]->kind==SHERA_EXPR_BINARY && !strcmp(e->children[1]->value,"*"));
  shera_expr_free(e);
  e=parse("!ready || count >= 4 && value != 0");
  assert(e->kind==SHERA_EXPR_BINARY && !strcmp(e->value,"||"));
  assert(e->children[1]->kind==SHERA_EXPR_BINARY && !strcmp(e->children[1]->value,"&&"));
  shera_expr_free(e);
  e=parse("max[items[0], account.balance]");
  assert(e->kind==SHERA_EXPR_CALL && e->children[0]->kind==SHERA_EXPR_IDENT);
  assert(e->children[2]->kind==SHERA_EXPR_MEMBER);
  shera_expr_free(e);
  e=parse("[1, true, \"hello\", result, old(balance)]");
  assert(e->kind==SHERA_EXPR_LIST && e->child_count==5);
  assert(e->children[4]->kind==SHERA_EXPR_OLD);
  shera_expr_free(e);
  e=parse("a implies b implies c");
  assert(e->kind==SHERA_EXPR_BINARY && !strcmp(e->value,"implies"));
  assert(e->children[1]->kind==SHERA_EXPR_BINARY);
  shera_expr_free(e);
  const char *bad[]={"1 +","(a + b","[1, 2","a b","foo.","a ** b"};
  for (size_t i=0;i<sizeof(bad)/sizeof(bad[0]);i++) {
    char err[256]={0}; SheraExpr *x=NULL;
    assert(shera_parse_expression((const unsigned char*)bad[i],strlen(bad[i]),&x,err,sizeof(err))!=0);
    assert(x==NULL && err[0]);
  }
  char deep[400]; memset(deep,'!',300); deep[300]='x'; deep[301]=0;
  char err[256]={0}; SheraExpr *x=NULL;
  assert(shera_parse_expression((const unsigned char*)deep,strlen(deep),&x,err,sizeof(err))!=0);
  assert(x==NULL && strstr(err,"nesting limit"));
  char one='x'; char size_err[256]={0}; SheraExpr *oversized=NULL;
  assert(shera_parse_expression((const unsigned char*)&one,1024u*1024u+1u,&oversized,size_err,sizeof(size_err))!=0);
  assert(oversized==NULL && strstr(size_err,"1 MiB limit"));
  puts("native expression parser assertions: PASS (8 groups)");
  return 0;
}
