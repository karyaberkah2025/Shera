#ifndef SHERA_PROGRAM_PARSER_H
#define SHERA_PROGRAM_PARSER_H
#include <stddef.h>
#include "shera_expr_parser.h"
typedef struct SheraType SheraType;
struct SheraType { char *name; SheraType **args; size_t arg_count; };
typedef struct { char *name; SheraType *type; } SheraField;
typedef struct { char *name; SheraField *fields; size_t field_count; } SheraVariant;
typedef struct { char *path; char **names; size_t name_count; } SheraBring;
typedef struct { char *name; SheraField *fields; size_t field_count; } SheraRecordDecl;
typedef struct { char *name; SheraVariant *variants; size_t variant_count; } SheraShapeDecl;
typedef struct { char *name; SheraType *type; SheraExpr *value; } SheraSealDecl;
typedef struct { char *name; SheraType *type; } SheraParam;
typedef struct { char *name; char *trait; } SheraGenericParam;
typedef struct { char *name; SheraParam *params; size_t param_count; SheraGenericParam *generics; size_t generic_count; SheraType *return_type; char *body_source; size_t body_length; unsigned line; size_t body_offset; } SheraActDecl;
typedef struct { char *realm; SheraBring *brings; size_t bring_count; SheraRecordDecl *forms; size_t form_count; SheraRecordDecl *bonds; size_t bond_count; SheraShapeDecl *shapes; size_t shape_count; SheraSealDecl *seals; size_t seal_count; SheraActDecl *acts; size_t act_count; } SheraProgram;
int shera_parse_program(const unsigned char*,size_t,SheraProgram**,char*,size_t);
void shera_program_free(SheraProgram*);
int shera_program_main(int,char**);
#endif
