#pragma once
#include <climits>
// Static checking of instantiated signatures and parameterized container operations.
// Unknown/Any values are checked at the runtime boundary, never assumed safe.
namespace native {
struct GenericChecks {
    using Env=std::map<std::string,int>;
    Program& p;Env globals;std::map<std::string,Env> captured;
    explicit GenericChecks(Program& program):p(program){}
    bool typed(int t)const{return t>=16&&t!=AnyValue&&p.object_types.at(t-6).name.find("__vshg_")!=std::string::npos;}
    int kind(int t)const {if(t==ListType||t==MapType)return t;if(t>=16&&t!=AnyValue){int b=p.object_types.at(t-6).base;if(b==ListType||b==MapType)return b;}return 0;}
    bool numeric(int t)const{return(t>=1&&t<=4)||t==N_LONG;}
    std::string name(int t,int depth=0)const{
        if(depth>24)return "...";static const char* simple[]={"Null","Bool","Char","Int","Double","String"};
        if(t<6&&t>=0)return simple[t];if(t==AnyValue)return "Any";if(t==N_LONG)return "Long";
        const auto& d=p.object_types.at(t-6);
        if(d.base==ListType)return "Type List ( "+name(d.fields.at(0).type,depth+1)+" )";
        if(d.base==MapType)return "Type Map ( String "+name(d.fields.at(1).type,depth+1)+" )";
        return d.name;
    }
    [[noreturn]] void error(int id,const std::string& message){
        const auto& span=p.debug_expressions.at(id);
        unsigned long long hash=14695981039346656037ull;for(unsigned char c:span.file+":"+std::to_string(span.start)+":"+std::to_string(span.end)){hash^=c;hash*=1099511628211ull;}std::ostringstream node;node<<std::hex<<std::setw(16)<<std::setfill('0')<<hash;
        throw std::runtime_error(span.file+":"+std::to_string(span.line)+":1: "+message+" [node generic "+node.str()+" bytes="+std::to_string(span.start)+".."+std::to_string(span.end)+"]");
    }
    int infer(int id,const Env& env,int owner=0){
        const auto& e=p.expressions.at(id);
        if(e.kind==String||e.kind==ToString||e.kind==StringRef)return N_STRING;
        if(e.kind==Number){if(e.text.find_first_of(".eE")!=std::string::npos)return N_DOUBLE;try{long long n=std::stoll(e.text);return n<INT_MIN||n>INT_MAX?N_LONG:N_INT;}catch(...){return AnyValue;}}
        if(e.kind==Name||e.kind==Array){if(e.text=="True"||e.text=="False")return N_BOOL;auto it=env.find(e.text);return it==env.end()?AnyValue:it->second;}
        if(e.kind==Cast||e.kind==NewObject)return e.aux;
        if(e.kind==SelfValue)return owner?owner:AnyValue;
        if(e.kind==BaseValue)return owner?p.object_types.at(owner-6).base:AnyValue;
        if(e.kind==NullValue)return 0;
        if(e.kind==Not||e.kind==IsNullValue||e.kind==IsAValue)return N_BOOL;
        if(e.kind==UserCall)return p.user_functions.at(e.aux).type;
        if(e.kind==FunctionValue||e.kind==LambdaValue)return FuncType;
        if(e.kind==Call){auto f=functions.find(e.text);return f==functions.end()?AnyValue:f->second.result_type;}
        if(e.kind==Member){int t=infer(e.children[0],env,owner);if(t>=16&&t!=AnyValue&&!kind(t))for(const auto& f:p.object_types.at(t-6).fields)if(f.name==e.text)return f.type;return AnyValue;}
        if(e.kind==MethodCall){int t=infer(e.children[0],env,owner);if(t>=16&&t!=AnyValue){auto m=p.object_types.at(t-6).methods.find(e.text);if(m!=p.object_types.at(t-6).methods.end())return p.user_functions.at(m->second).type;}return AnyValue;}
        if(e.kind==Binary){if(e.aux>=9)return N_BOOL;int a=infer(e.children[0],env,owner),b=infer(e.children[1],env,owner);if(a==AnyValue||b==AnyValue)return AnyValue;if(a==N_STRING||b==N_STRING)return a==b&&e.aux==1?N_STRING:AnyValue;return a==N_DOUBLE||b==N_DOUBLE?N_DOUBLE:a==N_LONG||b==N_LONG?N_LONG:N_INT;}
        if(e.kind==Collection){
            if(e.aux==MakeList)return ListType;if(e.aux==MakeMap)return MapType;if(e.aux==MakeError)return ErrorType;
            if(e.aux==ListSize||e.aux==ListPush||e.aux==MapSize)return N_INT;
            if(e.aux==ListSet||e.aux==MapSet||e.aux==MapHas||e.aux==MapRemove)return N_BOOL;
            int t=infer(e.children[0],env,owner);if(typed(t)&&kind(t))return p.object_types.at(t-6).fields.at(kind(t)==ListType?0:1).type;
        }return AnyValue;
    }
    void expect(int wanted,int id,const Env& env,int owner=0,bool exact=false){
        if(wanted==AnyValue)return;int actual=infer(id,env,owner);const auto& e=p.expressions.at(id);
        if(actual==AnyValue)return;
        if(typed(wanted)&&kind(wanted)){
            const auto& d=p.object_types.at(wanted-6);
            if(e.kind==Collection&&e.aux==(kind(wanted)==ListType?MakeList:MakeMap)){
                for(size_t i=0;i<e.children.size();++i)expect(kind(wanted)==ListType?d.fields[0].type:i%2?d.fields[1].type:N_STRING,e.children[i],env,owner,true);
                return;
            }
            if(actual==kind(wanted))return; // Existing untyped object is checked transactionally at runtime.
        }
        if(actual==wanted||actual==0&&(wanted>=6&&wanted!=N_LONG))return;
        if(!exact&&numeric(actual)&&numeric(wanted))return; // Preserve existing scalar conversions.
        if(!typed(wanted)&&(wanted==ListType||wanted==MapType)&&kind(actual)==wanted)return;
        if(wanted>=16&&actual>=16&&actual!=AnyValue&&!kind(wanted)&&p.object_types.at(wanted-6).is_class){
            int at=actual;while(at>=6){if(at==wanted)return;at=p.object_types.at(at-6).base;}
        }
        error(id,"Generic type mismatch: expected "+name(wanted)+", got "+name(actual));
    }
    void expression(int id,const Env& env,int owner,bool generic=false){
        auto& e=p.expressions.at(id);
        if(e.kind==CodeValue)return;
        for(int child:e.children)expression(child,env,owner,generic);
        if(generic&&(e.kind==Name||e.kind==Array)&&infer(id,env,owner)==N_STRING)e.kind=StringRef;
        if(e.kind==LambdaValue){for(const auto& f:p.user_functions)if(f.name==e.text)for(size_t i=0;i<f.captures.size()&&i<e.children.size();++i)captured[f.name][f.captures[i]]=infer(e.children[i],env,owner);}
        if(generic&&e.kind==Binary){int a=infer(e.children[0],env,owner),b=infer(e.children[1],env,owner);if(a==N_STRING||b==N_STRING){if((e.aux!=13&&e.aux!=14)&&(a!=AnyValue&&b!=AnyValue&&!(e.aux==1&&a==N_STRING&&b==N_STRING)))error(id,"Generic operator is not supported for "+name(a)+" and "+name(b));}}
        if(e.kind==UserCall){
            const auto& f=p.user_functions.at(e.aux);
            if(f.name.find("__vshg_")!=std::string::npos)
                for(size_t i=0;i<e.children.size();++i)expect(f.types.at(i),e.children[i],env,owner);
        }
        if(e.kind==NewObject){
            const auto& d=p.object_types.at(e.aux-6);
            if(d.base==ListType){for(int child:e.children)expect(d.fields.at(0).type,child,env,owner,true);}
            else if(d.base==MapType&&!e.children.empty())error(id,"Initialize a typed Map with Map ( Pair ... )");
            else if(!d.is_class&&typed(e.aux)){
                if(!e.children.empty()&&e.children.size()!=d.fields.size())error(id,"Generic Struct constructor argument count");
                for(size_t i=0;i<e.children.size();++i)expect(d.fields.at(i).type,e.children[i],env,owner);
            }
        }
        if(e.kind==Member){int t=infer(e.children[0],env,owner);if(typed(t)&&kind(t))error(id,"Container fields are private; use List/Map operations");}
        if(e.kind==Collection&&e.aux!=MakeList&&e.aux!=MakeMap&&e.aux!=MakeError&&!e.children.empty()){
            int t=infer(e.children[0],env,owner);if(typed(t)&&kind(t)){
                const auto& d=p.object_types.at(t-6);
                if(kind(t)==MapType&&e.children.size()>1)expect(N_STRING,e.children[1],env,owner,true);
                if(kind(t)==ListType&&(e.aux==ListGet||e.aux==ListSet))expect(N_INT,e.children[1],env,owner);
                if(e.aux==ListPush)expect(d.fields[0].type,e.children[1],env,owner,true);
                if(e.aux==ListSet)expect(d.fields[0].type,e.children[2],env,owner,true);
                if(e.aux==MapSet)expect(d.fields[1].type,e.children[2],env,owner,true);
            }
        }
    }
    void statement(int id,Env& env,int owner=0,int returns=AnyValue,bool generic=false){
        const auto& s=p.statements.at(id);
        if(s.kind==Declare)env[s.name]=s.type;
        for(int e:s.expressions)expression(e,env,owner,generic);
        if(s.kind==Assign){int type=infer(s.expressions[0],env,owner);if(typed(type))expect(type,s.expressions[1],env,owner);}
        if(s.kind==Return&&generic)expect(returns,s.expressions[0],env,owner);
        if(s.kind==Sequence){for(int child:s.children)statement(child,env,owner,returns,generic);return;}
        Env inner=env;if(s.kind==For)inner[s.name]=N_INT;
        if(s.kind==ForEach)for(const auto& n:s.bindings)inner[n]=AnyValue;
        for(int child:s.children){auto nested=inner;statement(child,nested,owner,returns,generic);}
    }
    void global(int id){const auto& s=p.statements[id];if(s.kind==Declare)globals[s.name]=s.type;else if(s.kind==Sequence)for(int child:s.children)global(child);}
    void run(){
        bool active=false;for(const auto& t:p.object_types)active|=t.name.find("__vshg_")!=std::string::npos;if(!active)for(const auto& f:p.user_functions)active|=f.name.find("__vshg_")!=std::string::npos;if(!active)return;
        for(int root:p.roots)global(root);auto env=globals;for(int root:p.roots)statement(root,env);
        for(const auto& f:p.user_functions){auto local=globals;for(size_t i=0;i<f.names.size();++i)local[f.names[i]]=f.types[i];for(const auto& n:f.captures){auto hit=captured[f.name].find(n);local[n]=hit==captured[f.name].end()?AnyValue:hit->second;}statement(f.body,local,f.owner,f.type,f.name.find("__vshg_")!=std::string::npos);}
    }
};
}
