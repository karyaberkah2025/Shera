#include "shera_lexer.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct{const unsigned char*s;size_t n,i;unsigned line,col;SheraTokenFn cb;void*ctx;char*err;size_t cap;} S;
static unsigned char p(S*x,size_t n){return x->i+n<x->n?x->s[x->i+n]:0;}
static unsigned char g(S*x){unsigned char c=p(x,0);if(x->i<x->n){x->i++;if(c=='\n'){x->line++;x->col=1;}else x->col++;}return c;}
static int bad(S*x,const char*m){if(x->err&&x->cap)snprintf(x->err,x->cap,"%s at %u:%u",m,x->line,x->col);return 1;}
static int emit(S*x,const char*k,size_t a,size_t b,unsigned l,unsigned c){return x->cb(x->ctx,k,(const char*)x->s+a,b-a,l,c);}
static int alpha(unsigned char c){return(c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_';}
static int alnum_(unsigned char c){return alpha(c)||(c>='0'&&c<='9');}
static const char*word(const unsigned char*s,size_t n){
#define W(a,b) if(n==sizeof(a)-1&&!memcmp(s,a,n))return b
W("realm","REALM");W("bring","BRING");W("form","FORM");W("shape","SHAPE");W("act","ACT");W("hold","HOLD");W("give","GIVE");W("flow","FLOW");W("then","THEN");W("else","ELSE");W("pact","PACT");W("ask","ASK");W("vow","VOW");W("bond","BOND");W("touch","TOUCH");W("seal","SEAL");W("proof","PROOF");W("budget","BUDGET");W("bounds","BOUNDS");W("assumed","ASSUMED");W("foreign","FOREIGN");W("assert","ASSERT");W("implies","IMPLIES");W("spawn","SPAWN");W("channel","CHANNEL");W("send","SEND");W("receive","RECEIVE");W("await","AWAIT");W("move","MOVE");W("on_cancel","ON_CANCEL");W("true","TRUE");W("false","FALSE");W("result","RESULT");W("old","OLD");
#undef W
return "IDENT";}
int shera_lex(const unsigned char*src,size_t n,SheraTokenFn cb,void*ctx,char*err,size_t cap){
 S x={src,n,0,1,1,cb,ctx,err,cap};if(!src||!cb)return 1;
 while(x.i<x.n){unsigned char c=p(&x,0);if(c==' '||c=='\t'||c=='\r'){g(&x);continue;}
 if(c=='\n'){size_t a=x.i;unsigned l=x.line,k=x.col;g(&x);if(emit(&x,"NEWLINE",a,x.i,l,k))return bad(&x,"callback failed");continue;}
 if((c=='/'&&p(&x,1)=='/'&&p(&x,2)=='/')||(c=='#'&&p(&x,1)=='#')){while(x.i<x.n&&p(&x,0)!='\n')g(&x);continue;}
 if(c=='-'&&p(&x,1)=='-'){g(&x);g(&x);if(p(&x,0)=='['&&p(&x,1)=='['){g(&x);g(&x);while(x.i<x.n&&!(p(&x,0)==']'&&p(&x,1)==']'))g(&x);if(x.i>=x.n)return bad(&x,"unterminated block comment");g(&x);g(&x);}else while(x.i<x.n&&p(&x,0)!='\n')g(&x);continue;}
 unsigned l=x.line,k=x.col;
 if(c=='"'){g(&x);size_t a=x.i;while(x.i<x.n&&p(&x,0)!='"'){unsigned char q=g(&x);if(q=='\n')return bad(&x,"newline in string literal");if(q=='\\'){unsigned char e=g(&x);if(!(e=='n'||e=='r'||e=='t'||e=='"'||e=='\\'))return bad(&x,"invalid string escape");}}if(x.i>=x.n)return bad(&x,"unterminated string");size_t b=x.i;g(&x);if(emit(&x,"TEXT",a,b,l,k))return bad(&x,"callback failed");continue;}
 if(c>='0'&&c<='9'){size_t a=x.i;while(p(&x,0)>='0'&&p(&x,0)<='9')g(&x);if(emit(&x,"NUMBER",a,x.i,l,k))return bad(&x,"callback failed");continue;}
 if(alpha(c)){size_t a=x.i;while(alnum_(p(&x,0)))g(&x);if(emit(&x,word(src+a,x.i-a),a,x.i,l,k))return bad(&x,"callback failed");continue;}
 const char*two=NULL;if(c=='-'&&p(&x,1)=='>')two="->";else if(c=='='&&p(&x,1)=='=')two="==";else if(c=='!'&&p(&x,1)=='=')two="!=";else if(c=='<'&&p(&x,1)=='=')two="<=";else if(c=='>'&&p(&x,1)=='=')two=">=";else if(c=='&'&&p(&x,1)=='&')two="&&";else if(c=='|'&&p(&x,1)=='|')two="||";
 if(two){size_t a=x.i;g(&x);g(&x);if(emit(&x,two,a,x.i,l,k))return bad(&x,"callback failed");continue;}
 if(strchr("{}[](),;~.=+-*/%<>!|",c)){size_t a=x.i;char z[2]={(char)c,0};g(&x);if(emit(&x,z,a,x.i,l,k))return bad(&x,"callback failed");continue;}
 return bad(&x,"unexpected character");
 }
 return cb(ctx,"EOF","",0,x.line,x.col);
}
static int print_token(void*v,const char*k,const char*s,size_t n,unsigned l,unsigned c){int*e=v;if(printf("%s\t",k)<0)return *e=1;for(size_t i=0;i<n;i++){unsigned char q=(unsigned char)s[i];if(q=='\\'||q=='\t'||q=='\n'||q=='\r'){const char*z=q=='\\'?"\\\\":q=='\t'?"\\t":q=='\n'?"\\n":"\\r";if(fputs(z,stdout)==EOF)return *e=1;}else if(putchar(q)==EOF)return *e=1;}if(printf("\t%u\t%u\n",l,c)<0)return *e=1;return 0;}
int shera_lexer_main(int argc,char**argv){FILE*f;long n;unsigned char*s;char err[256]={0};int e=0;if(argc!=2){fprintf(stderr,"usage: shera lex <source.sx>\n");return 2;}f=fopen(argv[1],"rb");if(!f){perror(argv[1]);return 2;}if(fseek(f,0,SEEK_END)||(n=ftell(f))<0||fseek(f,0,SEEK_SET)){fclose(f);return 2;}s=malloc((size_t)n+1);if(!s){fclose(f);return 2;}if(fread(s,1,(size_t)n,f)!=(size_t)n){free(s);fclose(f);return 2;}fclose(f);int r=shera_lex(s,(size_t)n,print_token,&e,err,sizeof(err));free(s);if(r){fprintf(stderr,"LEX ERROR: %s\n",err);return 1;}return e?1:0;}
