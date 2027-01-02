#include "shera_program_parser.h"
#include "shera_lexer.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define MAX_SOURCE (1024u*1024u)
#define MAX_TOKENS 65536u
#define MAX_DEPTH 256u
typedef struct { char *kind,*value; size_t start,end; unsigned line,column; } Token;
typedef struct { Token *v; size_t n,cap; const unsigned char *src; size_t len; } TokenVec;
typedef struct { TokenVec t; size_t i; const unsigned char *src; size_t len; char *err; size_t errcap; unsigned depth; } Parser;
static char *dup_n(const char*s,size_t n){char*p=malloc(n+1);if(!p)return NULL;memcpy(p,s,n);p[n]=0;return p;}
static char *dup_s(const char*s){return s?dup_n(s,strlen(s)):NULL;}
static void seterr(Parser*p,const char*m){if(!p->err||!p->errcap)return;Token*t=p->i<p->t.n?&p->t.v[p->i]:NULL;if(t)snprintf(p->err,p->errcap,"%s at %u:%u",m,t->line,t->column);else snprintf(p->err,p->errcap,"%s at end of input",m);}
static int collect_token(void*ctx,const char*k,const char*v,size_t n,unsigned line,unsigned col){
 TokenVec*t=ctx;if(t->n>=MAX_TOKENS)return 1;if(t->n==t->cap){size_t c=t->cap?t->cap*2:64;Token*q=realloc(t->v,c*sizeof(*q));if(!q)return 1;t->v=q;t->cap=c;}
 Token*x=&t->v[t->n++];memset(x,0,sizeof(*x));x->kind=dup_s(k);x->value=dup_n(v,n);x->line=line;x->column=col;if(!x->kind||!x->value)return 1;
 if(strcmp(k,"EOF")){size_t off=(size_t)(v-(const char*)t->src);if(!strcmp(k,"TEXT")){x->start=off-1;x->end=off+n+1;}else{x->start=off;x->end=off+n;}}else x->start=x->end=t->len;return 0;
}
static void tokens_free(TokenVec*t){for(size_t i=0;i<t->n;i++){free(t->v[i].kind);free(t->v[i].value);}free(t->v);memset(t,0,sizeof(*t));}
static Token*peek(Parser*p){return p->i<p->t.n?&p->t.v[p->i]:NULL;}
static int is(Parser*p,const char*s){Token*t=peek(p);return t&&(!strcmp(t->kind,s)||!strcmp(t->value,s));}
static Token*take(Parser*p){Token*t=peek(p);if(t)p->i++;return t;}
static int expect(Parser*p,const char*s){if(!is(p,s)){char b[128];snprintf(b,sizeof(b),"expected %s",s);seterr(p,b);return 1;}take(p);return 0;}
static void skip(Parser*p){while(is(p,"NEWLINE")||is(p,";"))take(p);}
static char*read_name(Parser*p){if(!is(p,"IDENT")){seterr(p,"expected identifier");return NULL;}return dup_s(take(p)->value);}
static int path_token(Parser*p){return is(p,"IDENT")||is(p,"RESULT")||is(p,"BOND");}
static char*read_dotted(Parser*p){if(!path_token(p)){seterr(p,"expected dotted name");return NULL;}char*out=dup_s(take(p)->value);if(!out)return NULL;while(is(p,".")&&!(p->i+1<p->t.n&&!strcmp(p->t.v[p->i+1].value,"{"))){take(p);if(!path_token(p)){free(out);seterr(p,"expected path component");return NULL;}Token*t=take(p);size_t a=strlen(out),b=strlen(t->value);char*q=realloc(out,a+b+2);if(!q){free(out);return NULL;}out=q;out[a]='.';memcpy(out+a+1,t->value,b+1);}return out;}
static int append(void**v,size_t*n,size_t item){void*q=realloc(*v,(*n+1)*item);if(!q)return 1;*v=q;memset((char*)q+(*n)*item,0,item);(*n)++;return 0;}
static void type_free(SheraType*t){if(!t)return;for(size_t i=0;i<t->arg_count;i++)type_free(t->args[i]);free(t->args);free(t->name);free(t);}
static SheraType*parse_type(Parser*p){
 if(p->depth++>=MAX_DEPTH){p->depth--;seterr(p,"type nesting limit exceeded");return NULL;}
 if(!is(p,"IDENT")&&!is(p,"BOOL")&&!is(p,"INT")&&!is(p,"INT8")&&!is(p,"INT16")&&!is(p,"INT32")&&!is(p,"INT64")&&!is(p,"TEXT")&&!is(p,"LIST")&&!is(p,"OPTION")&&!is(p,"RESULT")&&!is(p,"CHANNEL")){p->depth--;seterr(p,"expected type");return NULL;}
 SheraType*t=calloc(1,sizeof(*t));if(!t){p->depth--;return NULL;}t->name=dup_s(take(p)->value);if(!t->name)goto bad;
 if(is(p,"<")){take(p);for(;;){SheraType*a=parse_type(p);if(!a)goto bad;if(append((void**)&t->args,&t->arg_count,sizeof(a))){type_free(a);goto bad;}t->args[t->arg_count-1]=a;if(!is(p,","))break;take(p);}if(expect(p,">"))goto bad;}p->depth--;return t;
bad:type_free(t);p->depth--;return NULL;
}
static void fields_free(SheraField*f,size_t n){for(size_t i=0;i<n;i++){free(f[i].name);type_free(f[i].type);}free(f);}
static int parse_fields(Parser*p,const char*close,SheraField**out,size_t*n){
 *out=NULL;*n=0;skip(p);if(is(p,close))return 0;for(;;){skip(p);SheraField f={0};f.name=read_name(p);if(!f.name||expect(p,"~")){free(f.name);return 1;}f.type=parse_type(p);if(!f.type){free(f.name);return 1;}if(append((void**)out,n,sizeof(f))){free(f.name);type_free(f.type);return 1;}(*out)[*n-1]=f;if(!is(p,","))break;take(p);skip(p);if(is(p,close))break;}return 0;
}
static int parse_expr_line(Parser*p,SheraExpr**out){
 *out=NULL;Token*first=peek(p);if(!first||is(p,"NEWLINE")||is(p,"EOF")||is(p,";")){seterr(p,"expected expression");return 1;}size_t start=first->start,end=start;int par=0,br=0;
 while(peek(p)&&!is(p,"EOF")){if(par==0&&br==0&&(is(p,"NEWLINE")||is(p,";")))break;Token*t=take(p);if(!strcmp(t->value,"("))par++;else if(!strcmp(t->value,")"))par--;else if(!strcmp(t->value,"["))br++;else if(!strcmp(t->value,"]"))br--;if(par<0||br<0){seterr(p,"unbalanced expression delimiter");return 1;}end=t->end;}
 if(par||br||end<=start){seterr(p,"incomplete expression");return 1;}char e[256]={0};if(shera_parse_expression(p->src+start,end-start,out,e,sizeof(e))){if(p->err&&p->errcap)snprintf(p->err,p->errcap,"expression: %.220s",e);return 1;}return 0;
}
static void bring_free(SheraBring*b){free(b->path);for(size_t i=0;i<b->name_count;i++)free(b->names[i]);free(b->names);}
static int parse_bring(Parser*p,SheraProgram*pr){take(p);SheraBring b={0};b.path=read_dotted(p);if(!b.path)return 1;if(is(p,".")){take(p);if(expect(p,"{"))goto bad;for(;;){char*n=read_name(p);if(!n)goto bad;if(append((void**)&b.names,&b.name_count,sizeof(n))){free(n);goto bad;}b.names[b.name_count-1]=n;if(!is(p,","))break;take(p);}if(expect(p,"}"))goto bad;}if(append((void**)&pr->brings,&pr->bring_count,sizeof(b)))goto bad;pr->brings[pr->bring_count-1]=b;return 0;bad:bring_free(&b);return 1;}
static int parse_record(Parser*p,SheraRecordDecl**v,size_t*n){take(p);SheraRecordDecl d={0};d.name=read_name(p);if(!d.name||expect(p,"{")||parse_fields(p,"}",&d.fields,&d.field_count)||expect(p,"}"))goto bad;if(append((void**)v,n,sizeof(d)))goto bad;(*v)[*n-1]=d;return 0;bad:free(d.name);fields_free(d.fields,d.field_count);return 1;}
static int parse_shape(Parser*p,SheraProgram*pr){take(p);SheraShapeDecl d={0};d.name=read_name(p);if(!d.name||expect(p,"{"))goto bad;skip(p);if(!is(p,"}"))for(;;){SheraVariant v={0};v.name=read_name(p);if(!v.name)goto bad;if(is(p,"[")){take(p);if(parse_fields(p,"]",&v.fields,&v.field_count)||expect(p,"]")){free(v.name);fields_free(v.fields,v.field_count);goto bad;}}if(append((void**)&d.variants,&d.variant_count,sizeof(v))){free(v.name);fields_free(v.fields,v.field_count);goto bad;}d.variants[d.variant_count-1]=v;if(!is(p,","))break;take(p);skip(p);if(is(p,"}"))break;}skip(p);if(expect(p,"}"))goto bad;if(append((void**)&pr->shapes,&pr->shape_count,sizeof(d)))goto bad;pr->shapes[pr->shape_count-1]=d;return 0;bad:free(d.name);for(size_t i=0;i<d.variant_count;i++){free(d.variants[i].name);fields_free(d.variants[i].fields,d.variants[i].field_count);}free(d.variants);return 1;}
static int parse_seal(Parser*p,SheraProgram*pr){take(p);SheraSealDecl d={0};d.name=read_name(p);if(!d.name||expect(p,"~"))goto bad;d.type=parse_type(p);if(!d.type||expect(p,"=")||parse_expr_line(p,&d.value))goto bad;if(append((void**)&pr->seals,&pr->seal_count,sizeof(d)))goto bad;pr->seals[pr->seal_count-1]=d;return 0;bad:free(d.name);type_free(d.type);shera_expr_free(d.value);return 1;}
static int skip_balanced(Parser*p,const char*open,const char*close,size_t*inner_start,size_t*inner_end){if(!is(p,open)){seterr(p,"expected block delimiter");return 1;}Token*o=take(p);if(inner_start)*inner_start=o->end;unsigned depth=1;while(peek(p)&&!is(p,"EOF")){Token*t=take(p);if(!strcmp(t->value,open)){if(++depth>MAX_DEPTH){seterr(p,"block nesting limit exceeded");return 1;}}else if(!strcmp(t->value,close)){if(--depth==0){if(inner_end)*inner_end=t->start;return 0;}}}seterr(p,"unterminated declaration body");return 1;}
static int skip_square(Parser*p){return skip_balanced(p,"[","]",NULL,NULL);}
static int parse_act(Parser*p,SheraProgram*pr){
 Token*start=take(p);SheraActDecl d={0};d.line=start->line;d.name=read_name(p);if(!d.name)goto bad;
 if(is(p,"[")&&p->i+4<p->t.n&&!strcmp(p->t.v[p->i+1].kind,"IDENT")&&!strcmp(p->t.v[p->i+2].value,"~")&&!strcmp(p->t.v[p->i+3].kind,"IDENT")&&(!strcmp(p->t.v[p->i+3].value,"Eq")||!strcmp(p->t.v[p->i+3].value,"Ord"))&&!strcmp(p->t.v[p->i+4].value,"]")){take(p);SheraGenericParam g={0};g.name=read_name(p);if(!g.name||expect(p,"~")){free(g.name);goto bad;}g.trait=read_name(p);if(!g.trait||expect(p,"]")){free(g.name);free(g.trait);goto bad;}if(append((void**)&d.generics,&d.generic_count,sizeof(g))){free(g.name);free(g.trait);goto bad;}d.generics[d.generic_count-1]=g;}
 if(expect(p,"[")) goto bad;
 skip(p);
 if(!is(p,"]")) {
  for(;;) {
   SheraParam a={0};
   a.name=read_name(p);
   if(!a.name||expect(p,"~")) { free(a.name); goto bad; }
   a.type=parse_type(p);
   if(!a.type) { free(a.name); goto bad; }
   if(append((void**)&d.params,&d.param_count,sizeof(a))) { free(a.name); type_free(a.type); goto bad; }
   d.params[d.param_count-1]=a;
   if(!is(p,",")) break;
   take(p);
  }
 }
 if(expect(p,"]")||expect(p,"GIVE")) goto bad;
 d.return_type=parse_type(p);
 if(!d.return_type) goto bad;
 skip(p);
 while(is(p,"PACT")||is(p,"TOUCH")||is(p,"PROOF")||is(p,"BUDGET")||is(p,"FOREIGN")){
  if(is(p,"PACT")){take(p);skip(p);if(!is(p,"ASK")&&!is(p,"VOW")){seterr(p,"pact requires ask/vow");goto bad;}while(is(p,"ASK")||is(p,"VOW")){take(p);SheraExpr*contract=NULL;if(parse_expr_line(p,&contract)){shera_expr_free(contract);goto bad;}shera_expr_free(contract);skip(p);}}
  else if(is(p,"TOUCH")){take(p);if(skip_square(p))goto bad;skip(p);}
  else if(is(p,"PROOF")||is(p,"BUDGET")){take(p);if(expect(p,"BOUNDS")||skip_balanced(p,"{","}",NULL,NULL))goto bad;skip(p);}
  else {take(p);if(!is(p,"TEXT")){seterr(p,"foreign requires text literal");goto bad;}take(p);skip(p);}
 }
 if(!is(p,"{")){seterr(p,"expected act body");goto bad;}size_t body_start=0,body_end=0;if(skip_balanced(p,"{","}",&body_start,&body_end))goto bad;d.body_offset=body_start;d.body_length=body_end-body_start;d.body_source=dup_n((const char*)p->src+body_start,d.body_length);if(!d.body_source)goto bad;
 if(append((void**)&pr->acts,&pr->act_count,sizeof(d))) goto bad;
 pr->acts[pr->act_count-1]=d;
 return 0;
bad:free(d.name);for(size_t i=0;i<d.param_count;i++){free(d.params[i].name);type_free(d.params[i].type);}free(d.params);for(size_t i=0;i<d.generic_count;i++){free(d.generics[i].name);free(d.generics[i].trait);}free(d.generics);type_free(d.return_type);free(d.body_source);return 1;
}
static int parse_unit(Parser*p,SheraProgram*pr){skip(p);if(expect(p,"REALM"))return 1;pr->realm=read_dotted(p);if(!pr->realm)return 1;skip(p);while(is(p,"BRING")){if(parse_bring(p,pr))return 1;skip(p);}while(!is(p,"EOF")){if(is(p,"FORM")){if(parse_record(p,&pr->forms,&pr->form_count))return 1;}else if(is(p,"BOND")){if(parse_record(p,&pr->bonds,&pr->bond_count))return 1;}else if(is(p,"SHAPE")){if(parse_shape(p,pr))return 1;}else if(is(p,"SEAL")){if(parse_seal(p,pr))return 1;}else if(is(p,"ACT")){if(parse_act(p,pr))return 1;}else{seterr(p,"expected top-level declaration");return 1;}skip(p);}return 0;}
void shera_program_free(SheraProgram*p){if(!p)return;free(p->realm);for(size_t i=0;i<p->bring_count;i++)bring_free(&p->brings[i]);free(p->brings);for(size_t i=0;i<p->form_count;i++){free(p->forms[i].name);fields_free(p->forms[i].fields,p->forms[i].field_count);}free(p->forms);for(size_t i=0;i<p->bond_count;i++){free(p->bonds[i].name);fields_free(p->bonds[i].fields,p->bonds[i].field_count);}free(p->bonds);for(size_t i=0;i<p->shape_count;i++){free(p->shapes[i].name);for(size_t j=0;j<p->shapes[i].variant_count;j++){free(p->shapes[i].variants[j].name);fields_free(p->shapes[i].variants[j].fields,p->shapes[i].variants[j].field_count);}free(p->shapes[i].variants);}free(p->shapes);for(size_t i=0;i<p->seal_count;i++){free(p->seals[i].name);type_free(p->seals[i].type);shera_expr_free(p->seals[i].value);}free(p->seals);for(size_t i=0;i<p->act_count;i++){SheraActDecl*a=&p->acts[i];free(a->name);for(size_t j=0;j<a->param_count;j++){free(a->params[j].name);type_free(a->params[j].type);}free(a->params);for(size_t j=0;j<a->generic_count;j++){free(a->generics[j].name);free(a->generics[j].trait);}free(a->generics);type_free(a->return_type);free(a->body_source);}free(p->acts);free(p);}
int shera_parse_program(const unsigned char*src,size_t n,SheraProgram**out,char*err,size_t cap){if(out)*out=NULL;if(!src||!out)return 1;if(n>MAX_SOURCE){if(err&&cap)snprintf(err,cap,"program source exceeds 1 MiB limit");return 1;}TokenVec t={0};t.src=src;t.len=n;Parser p={0};p.src=src;p.len=n;p.err=err;p.errcap=cap;if(shera_lex(src,n,collect_token,&t,err,cap)){tokens_free(&t);if(err&&cap&&!*err)snprintf(err,cap,"tokenization failed or token limit exceeded");return 1;}p.t=t;SheraProgram*program=calloc(1,sizeof(*program));if(!program){tokens_free(&t);return 1;}int rc=parse_unit(&p,program);tokens_free(&t);if(rc){shera_program_free(program);return 1;}*out=program;return 0;}
static int read_file(const char*path,unsigned char**out,size_t*n){FILE*f=fopen(path,"rb");if(!f){perror(path);return 1;}if(fseek(f,0,SEEK_END)){fclose(f);return 1;}long z=ftell(f);if(z<0||z>(long)MAX_SOURCE||fseek(f,0,SEEK_SET)){fclose(f);fprintf(stderr,"PARSE ERROR: invalid file size or exceeds 1 MiB limit\n");return 1;}unsigned char*b=malloc((size_t)z+1);if(!b){fclose(f);return 1;}if(fread(b,1,(size_t)z,f)!=(size_t)z){free(b);fclose(f);return 1;}fclose(f);*out=b;*n=(size_t)z;return 0;}
int shera_program_main(int argc,char**argv){if(argc!=2){fprintf(stderr,"usage: shera parse <program.sx>\n");return 2;}unsigned char*src=NULL;size_t n=0;if(read_file(argv[1],&src,&n))return 2;char err[256]={0};SheraProgram*p=NULL;int rc=shera_parse_program(src,n,&p,err,sizeof(err));free(src);if(rc){fprintf(stderr,"PROGRAM PARSE ERROR: %s\n",err);return 1;}printf("PROGRAM PARSE: PASS\nrealm=%s\nbrings=%zu\nforms=%zu\nbonds=%zu\nshapes=%zu\nseals=%zu\nacts=%zu\n",p->realm,p->bring_count,p->form_count,p->bond_count,p->shape_count,p->seal_count,p->act_count);shera_program_free(p);return 0;}
