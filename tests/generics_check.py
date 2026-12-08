"""Focused generics checks: specialization, value/reference boundaries and alias guards."""
from pathlib import Path
import argparse,json,os,subprocess,tempfile,time
ROOT=Path(__file__).resolve().parents[1]
CORE='''Prefix
Do Call Load ( & "io" )
Generic ( T ) ( Struct Box ( Field T Value ) )
Generic ( T ) ( Def T Identity ( T X ) ( Return X ) )
Generic ( T ) ( Def Bool Same ( T X T Y ) ( Return == X Y ) )
Generic ( T ) ( Def Func Capture ( T Value ) ( Return Lambda T () ( Value ) ( Return Value ) ) )
Generic ( T ) ( Class Cell (
 Public Field T Value
 Init ( T X ) ( Assign Member Value Self X )
 Public Def T Get () ( Return Member Value Self )
) )
Generic ( T ) ( Struct Packet ( Field Int Tag Field Type List ( T ) Items ) )
Var Type List ( Int ) Items List ( 1 2 )
Var Type Packet ( Int ) Original New Type Packet ( Int ) ( 1 Items )
Var Type Packet ( Int ) Copy Call Type Identity ( Type Packet ( Int ) ) ( Original )
Assign Member Tag Copy 9
Do ListPush Member Items Copy 3
Do Call Require ( == Member Tag Original 1 & "Struct copies value" )
Do Call Require ( == ListSize Member Items Original 3 & "List field shares reference" )
Var Type Box ( String ) Text New Type Box ( String ) ( & "hello" )
Do Call Require ( Call TextEqual ( Member Value Text & "hello" ) & "String field" )
Do Call Require ( Call TextEqual ( Call Type Identity ( String ) ( & "same" ) & "same" ) & "String specialization" )
Do Call Require ( Call Type Same ( String ) ( & "x" & "x" ) & "generic comparison" )
Var Func F Function Type Identity ( Int )
Do Call Require ( == Call Value F ( 7 ) 7 & "function value" )
Var Func Closure Call Type Capture ( String ) ( & "captured" )
Do Call Require ( Call TextEqual ( Call Value Closure () & "captured" ) & "generic closure capture" )
Var Type Cell ( String ) C New Type Cell ( String ) ( & "cell" )
Do Call Require ( Call TextEqual ( Call Member Get C () & "cell" ) & "generic class" )
Var Type List ( Long ) Big New Type List ( Long ) ( Long 3 )
Do Call Require ( == ListGet Big 0 3 & "typed New List" )
Var Type List ( Type List ( Int ) ) Grid List ( List ( 4 ) )
Do ListPush ListGet Grid 0 5
Do Call Require ( == ListGet ListGet Grid 0 1 5 & "nested container" )
Var List Raw List ( 1 )
Var Type List ( Int ) Bound Raw
Var Any Alias Raw
Try ( Do ListPush Alias & "bad" ) Catch Error E ( Do Call EchoLine ( & "push guarded" ) )
Try ( Do ListSet Alias 0 & "bad" ) Catch Error E ( Do Call EchoLine ( & "set guarded" ) )
Do Call Require ( && == ListSize Raw 1 == ListGet Raw 0 1 & "failed writes do not mutate" )
Var Map RawMap Map ( Pair & "x" 1 )
Var Type Map ( String Int ) BoundMap RawMap
Var Any MapAlias RawMap
Try ( Do MapSet MapAlias & "x" & "bad" ) Catch Error E ( Do Call EchoLine ( & "map guarded" ) )
Def Any WrongKey () ( Return 1 )
Var Func Key Function WrongKey
Try ( Do MapSet MapAlias Call Value Key () 8 ) Catch Error E ( Do Call EchoLine ( & "map key guarded" ) )
Def Int WriteMap () ( For Int I From 0 To 10 ( Do MapSet RawMap & "x" 1.5 ) Return 0 )
Try ( Do Call WriteMap () ) Catch Error E ( Do Call EchoLine ( & "numeric alias guarded" ) )
Do Call Require ( == MapGet RawMap & "x" 1 & "map guard rollback" )
Var List InnerA List ( 1 )
Var List InnerB List ( & "wrong" )
Var List Outer List ( InnerA InnerB )
Try ( Var Type List ( Type List ( Int ) ) Rejected Outer ) Catch Error E ( Do Call EchoLine ( & "adoption rejected" ) )
Do ListPush InnerA & "still untyped"
Do Call Require ( == ListSize InnerA 2 & "transactional constraint adoption" )
Var Type List ( Any ) Cycle List ()
Do ListPush Cycle Cycle
Var Type Map ( String Int ) Empty New Type Map ( String Int ) ()
Do MapSet Empty & "ok" 9
Do Call Require ( == MapGet Empty & "ok" 9 & "empty typed Map" )
Do Call Require ( Call TextEqual ( Call Format ( & "{0}" Items ) & "1" ) & "typed List formatting" )
Do Call Require ( Call TextEqual ( Call FormatMap ( & "{ok}" Empty ) & "9" ) & "typed Map formatting" )
Do Call EchoLine ( & "generics passed" )
'''
EXPECTED='push guarded\nset guarded\nmap guarded\nmap key guarded\nnumeric alias guarded\nadoption rejected\ngenerics passed\n'
NEGATIVE=[
 ('list-element','Var Type List ( Int ) L List ( & "bad" )','Generic type mismatch'),
 ('list-push','Var Type List ( Int ) L List () Do ListPush L & "bad"','Generic type mismatch'),
 ('list-invariance','Var Type List ( Int ) A List () Var Type List ( String ) B A','Generic type mismatch'),
 ('map-key','Var Type Map ( Int String ) M Map ()','String keys'),
 ('type-arity','Var Type List ( Int String ) L List ()','requires 1 type arguments'),
 ('generic-function','Generic ( T ) ( Def T Id ( T X ) ( Return X ) ) Do Call Type Id ( Int ) ( & "bad" )','Generic type mismatch'),
 ('generic-struct','Generic ( T ) ( Struct Box ( Field T X ) ) Var Type Box ( Int ) B New Type Box ( Int ) ( & "bad" )','Generic type mismatch'),
 ('unknown-template','Var Type Missing ( Int ) X 0','Unknown generic definition'),
 ('private-container-field','Var Type List ( Int ) L List ( 1 ) Do Member __element L','Container fields are private'),
]
def invoke(host,file,backend='ir',debug=False):
 env=dict(os.environ,VERYSH_BACKEND=backend,VERYSH_NATIVE_CPP='0',VERYSH_LIBRARY_DIR=str(host.parent/'lib'),VERYSH_COMPILER=str(host))
 env.pop('VERYSH_DEBUG_DIR',None)
 if not debug:return subprocess.run([str(host),str(file)],cwd=ROOT,env=env,text=True,encoding='utf8',capture_output=True,timeout=30)
 folder=file.parent/'debug';folder.mkdir();env['VERYSH_DEBUG_DIR']=str(folder)
 p=subprocess.Popen([str(host),str(file)],cwd=ROOT,env=env,text=True,encoding='utf8',stdout=subprocess.PIPE,stderr=subprocess.PIPE)
 seen=0;command=1;deadline=time.monotonic()+25
 try:
  while p.poll()is None:
   event=folder/'events.jsonl'
   if event.exists():
    lines=event.read_text(encoding='utf8').splitlines()
    for line in lines[seen:]:
     try:value=json.loads(line)
     except ValueError:break
     seen+=1
     if value.get('event')=='paused':
      (folder/(str(command)+'.json')).write_text(json.dumps({'op':'continue'}),encoding='utf8');command+=1
   if time.monotonic()>deadline:raise TimeoutError('debug session did not complete')
   time.sleep(.01)
  out,err=p.communicate(timeout=2);return subprocess.CompletedProcess(p.args,p.returncode,out,err)
 finally:
  if p.poll()is None:p.kill();p.communicate()
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--host',type=Path,default=ROOT/'.cache/cmake-x64/bin/vwtcc.exe');ap.add_argument('--backend',choices=['ir','jit','both'],default='both' if os.name=='nt' else 'ir');ap.add_argument('--artifacts',action='store_true');ap.add_argument('--debug',action='store_true');a=ap.parse_args();host=a.host.resolve();records=[]
 with tempfile.TemporaryDirectory(prefix='generics-',dir=ROOT/'.cache')as temp:
  work=Path(temp);file=work/'core.verysh';file.write_text(CORE,encoding='utf8')
  for backend in (['ir','jit'] if a.backend=='both' else [a.backend]):
   r=invoke(host,file,backend);assert r.returncode==0 and r.stdout==EXPECTED,(backend,r.stdout,r.stderr);records.append(backend)
  if a.debug:
   r=invoke(host,file,debug=True);assert r.returncode==0 and r.stdout==EXPECTED,(r.stdout,r.stderr);records.append('debug/unfused')
  for name,source,error in NEGATIVE:
   case=work/(name+'.verysh');case.write_text('Prefix\nDo Call Load ( & "io" )\nDo Call EchoLine ( & "must not execute" )\n'+source+'\n',encoding='utf8')
   r=invoke(host,case);assert r.returncode!=0 and error in r.stderr and not r.stdout,(name,r.returncode,r.stdout,r.stderr)
  # Imported ordinary wrappers can instantiate their own file-local templates.
  (work/'helper.verysh').write_text('Prefix\nStruct Point ( Field Int N )\nGeneric ( T ) ( Def T Id ( T X ) ( Return X ) )\nDef Int Run ( Int X ) ( Return Call Type Id ( Int ) ( X ) )\nExport ( Run Point )\n',encoding='utf8')
  case=work/'module.verysh';case.write_text('Prefix\nDo Call Load ( & "io" )\nImport H & "helper.verysh"\nDo Call EchoLine ( $ Call From H Run ( 8 ) )\n',encoding='utf8')
  r=invoke(host,case);assert r.returncode==0 and r.stdout=='8\n',(r.stdout,r.stderr);records.append('module wrapper')
  case=work/'selected.verysh';case.write_text('Prefix\nDo Call Load ( & "io" )\nImport H & "helper.verysh"\nGeneric ( T ) ( Struct Box ( Field T Value ) )\nVar Type Box ( From H Point ) B New Type Box ( From H Point ) ( New From H Point ( 6 ) )\nDo Call EchoLine ( $ Member N Member Value B )\n',encoding='utf8')
  r=invoke(host,case);assert r.returncode==0 and r.stdout=='6\n',(r.stdout,r.stderr);records.append('selected concrete type argument')
  if a.artifacts:
   file.write_text(CORE.replace('Prefix\n','Prefix\nCompile True\n',1),encoding='utf8')
   env=dict(os.environ,VERYSH_LIBRARY_DIR=str(host.parent/'lib'),VERYSH_NATIVE_CPP='0')
   r=subprocess.run([str(host),'--compile-only',str(file)],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf8',timeout=30);assert r.returncode==0,r.stderr
   r=subprocess.run([str(file.with_suffix('.exe'))],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf8',timeout=30);assert r.returncode==0 and r.stdout==EXPECTED,(r.stdout,r.stderr);records.append('standalone EXE')
   target='X64'if'x64'in str(host)else'X86';dll=(work/'typed.dll').as_posix()
   dynamic='Prefix\nDo Call Load ( & "io" )\nGeneric ( T ) ( Def T LocalIdentity ( T X ) ( Return X ) )\nVar Type List ( Int ) Values List ( 17 )\nVar Code Unit Code ( Def Int Get () ( Return Call Type LocalIdentity ( Int ) ( ListGet Values 0 ) ) Export ( Get ) )\nVar Artifact Built Compile DLL Unit ( Output & "'+dll+'" Target '+target+' Capture ( Pair Values Values ) )\nVar Module M LoadArtifact Built\nDo Call EchoLine ( $ Call From M Get () )\n'
   case=work/'dynamic.verysh';case.write_text(dynamic,encoding='utf8');r=invoke(host,case);assert r.returncode==0 and r.stdout=='17\n',(r.stdout,r.stderr);records.append('captured typed-container DLL')
  repl='Generic ( T ) ( Def T Id ( T X ) ( Return X ) )\nCall Type Id ( Int ) ( 7 )\nCall Type Id ( String ) ( & "ok" )\n:quit\n'
  r=subprocess.run([str(host),'--repl'],input=repl,cwd=ROOT,env=dict(os.environ,VERYSH_LIBRARY_DIR=str(host.parent/'lib'),VERYSH_NATIVE_CPP='0'),capture_output=True,text=True,encoding='utf8',timeout=20)
  assert r.returncode==0 and r.stdout=='7\nok\n'and not r.stderr,(r.stdout,r.stderr);records.append('REPL successive instances')
 report={'host':str(host),'passed':records,'negative_cases':len(NEGATIVE),'value_copy_and_shared_alias_guards':True}
 print(json.dumps(report));return report
if __name__=='__main__':main()
