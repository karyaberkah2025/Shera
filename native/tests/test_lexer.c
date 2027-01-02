#include <stddef.h>
typedef int (*SheraTokenFn)(void *,const char *,const char *,size_t,unsigned,unsigned);
int shera_lex(const unsigned char *,size_t,SheraTokenFn,void *,char *,size_t);
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct{unsigned n;char last[16];unsigned line,col;int saw_realm,saw_text;} C;
static int cb(void*v,const char*k,const char*s,size_t n,unsigned l,unsigned c){C*x=v;x->n++;snprintf(x->last,sizeof(x->last),"%s",k);x->line=l;x->col=c;if(!strcmp(k,"REALM"))x->saw_realm=1;if(!strcmp(k,"TEXT")&&n==5&&!memcmp(s,"hello",5))x->saw_text=1;return 0;}
int main(void){const unsigned char good[]="realm x\n-- comment\nact main [] give Text { give \"hello\" }\n";char e[128]={0};C x={0};assert(!shera_lex(good,sizeof(good)-1,cb,&x,e,sizeof(e)));assert(x.n>10&&!strcmp(x.last,"EOF")&&x.line==4&&x.col==1&&x.saw_realm&&x.saw_text);const unsigned char badsrc[]="realm x\n@";memset(&x,0,sizeof(x));assert(shera_lex(badsrc,sizeof(badsrc)-1,cb,&x,e,sizeof(e)));assert(strstr(e,"unexpected character"));const unsigned char str[]="act x [] give Text { give \"oops }";assert(shera_lex(str,sizeof(str)-1,cb,&x,e,sizeof(e)));assert(strstr(e,"unterminated string"));const unsigned char comment[]="--[[ never closed";assert(shera_lex(comment,sizeof(comment)-1,cb,&x,e,sizeof(e)));assert(strstr(e,"unterminated block comment"));puts("native lexer assertions: PASS (4 groups)");return 0;}
