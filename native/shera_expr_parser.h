#ifndef SHERA_EXPR_PARSER_H
#define SHERA_EXPR_PARSER_H
#include <stddef.h>

typedef enum {
  SHERA_EXPR_NUMBER, SHERA_EXPR_TEXT, SHERA_EXPR_BOOL, SHERA_EXPR_RESULT,
  SHERA_EXPR_IDENT, SHERA_EXPR_LIST, SHERA_EXPR_MEMBER, SHERA_EXPR_CALL,
  SHERA_EXPR_UNARY, SHERA_EXPR_BINARY, SHERA_EXPR_OLD
} SheraExprKind;

typedef struct SheraExpr SheraExpr;
struct SheraExpr {
  SheraExprKind kind;
  char *value;
  SheraExpr **children;
  size_t child_count;
};

int shera_parse_expression(const unsigned char *source, size_t length,
                           SheraExpr **out, char *error, size_t error_capacity);
void shera_expr_free(SheraExpr *expr);
const char *shera_expr_kind_name(SheraExprKind kind);
int shera_expr_main(int argc, char **argv);
#endif
