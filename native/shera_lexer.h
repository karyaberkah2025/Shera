#ifndef SHERA_LEXER_H
#define SHERA_LEXER_H
#include <stddef.h>
typedef int (*SheraTokenFn)(void *,const char *,const char *,size_t,unsigned,unsigned);
int shera_lex(const unsigned char *,size_t,SheraTokenFn,void *,char *,size_t);
int shera_lexer_main(int,char **);
#endif
