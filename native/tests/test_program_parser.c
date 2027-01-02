#include "shera_program_parser.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(void){
 const char*src="realm syntax.result.bond\nbring std.result\nbring std.{Option, Result}\nform Account { id ~ Text, balance ~ Int, payload ~ Result<List<Text>, Option<Int>>, }\nbond Handle { path ~ Text, }\nshape Outcome { Paid, Rejected[reason ~ Text], }\nseal LIMIT ~ Int = 100\nact same[T ~ Eq] [a ~ T, b ~ T] give Bool\npact\nask a == b\nvow true\ntouch [state<Account>]\nproof bounds { steps <= 10 }\nbudget bounds { alloc = 0 }\nforeign \"native\"\n{ give true }\n";
 char err[256]={0};SheraProgram*p=NULL;assert(!shera_parse_program((const unsigned char*)src,strlen(src),&p,err,sizeof(err)));
 assert(!strcmp(p->realm,"syntax.result.bond"));assert(p->bring_count==2&&!strcmp(p->brings[1].path,"std")&&p->brings[1].name_count==2);
 assert(p->form_count==1&&p->forms[0].field_count==3&&!strcmp(p->forms[0].fields[1].type->name,"Int")&&p->forms[0].fields[2].type->arg_count==2&&p->forms[0].fields[2].type->args[0]->arg_count==1&&p->forms[0].fields[2].type->args[1]->arg_count==1);assert(p->bond_count==1&&p->bonds[0].field_count==1);
 assert(p->shape_count==1&&p->shapes[0].variant_count==2&&p->shapes[0].variants[1].field_count==1);
 assert(p->seal_count==1&&p->seals[0].value&&p->seals[0].value->kind==SHERA_EXPR_NUMBER);
 assert(p->act_count==1&&p->acts[0].generic_count==1&&!strcmp(p->acts[0].generics[0].trait,"Eq"));assert(p->acts[0].param_count==2&&!strcmp(p->acts[0].return_type->name,"Bool"));assert(strstr(p->acts[0].body_source,"give true")!=NULL);shera_program_free(p);
 const char*bad[]={"","realm","realm x\nunknown x","realm x\nform A { x Int }","realm x\nact f [] give Int","realm x\nshape S { A[x ~ ] }","realm x\nseal X ~ Int =","realm x\nact f [] give Int { give 1"};
 for(size_t i=0;i<sizeof(bad)/sizeof(bad[0]);i++){p=NULL;memset(err,0,sizeof(err));assert(shera_parse_program((const unsigned char*)bad[i],strlen(bad[i]),&p,err,sizeof(err))!=0);assert(p==NULL&&err[0]);}
 char huge[1024*1024+1];memset(huge,' ',sizeof(huge));p=NULL;assert(shera_parse_program((const unsigned char*)huge,sizeof(huge),&p,err,sizeof(err))!=0&&p==NULL);
 puts("native program parser assertions: PASS (10 groups)");return 0;
}
