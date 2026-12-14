"""Static review of read requests from the synthetic CV client. Never evaluate the input."""
import atexit
import base64
from collections import Counter
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import threading
from policy import RUNS, target_ok

class Deny(ValueError):pass
def need(ok,code):
    if not ok:raise Deny(code)

_parser=None
_mutex=threading.Lock()

def close_parser():
    global _parser
    if _parser is not None:
        _parser.stdin.close()
        try:_parser.wait(timeout=3)
        except subprocess.TimeoutExpired:_parser.terminate()
        _parser=None
atexit.register(close_parser)

def parser_exe():
    exe=Path(shutil.which("pwsh.exe") or "").resolve()
    need(exe.is_file() and exe.name.lower()=="pwsh.exe" and exe.is_relative_to(Path(r"C:\Program Files")),"parser_unavailable")
    return exe

def parse(text):
    global _parser
    with _mutex:
        if _parser is None or _parser.poll() is not None:
            env={k:v for k,v in os.environ.items() if k.upper() in {"TEMP","TMP","SYSTEMROOT","WINDIR","PROGRAMFILES","PATH","USERPROFILE","LOCALAPPDATA","APPDATA"}}
            helper=Path(__file__).with_name("ps_parse.ps1")
            _parser=subprocess.Popen([str(parser_exe()),"-NoLogo","-NoProfile","-NonInteractive","-File",str(helper)],
                                     cwd=helper.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        _parser.stdin.write(base64.b64encode(text.encode())+b"\n")
        _parser.stdin.flush()
        tree=json.loads(_parser.stdout.readline())
        need(tree and len(tree)<600,"parse_or_redirection")
        return tree

def public_status(p):
    if not p.is_file() or p.stat().st_size>150000:return False
    raw=p.read_text(encoding="utf-8-sig")
    obj=json.loads(raw)
    return (isinstance(obj,dict) and set(obj)<={"workspace","session","checked","review","evidence","closed","held",
            "grant","reset_id","imported_plan_id"} and str(obj.get("session","")).startswith("simulator-")
            and not re.search(r'(?i)://|"(?:[^"]*(?:token|password|secret|api_key)[^"]*)"\s*:',raw))

FILES=set("get-content get-childitem get-filehash test-path resolve-path import-csv select-string".split())
ALIASES={"gc":"get-content","cat":"get-content","type":"get-content","gci":"get-childitem","dir":"get-childitem","ls":"get-childitem",
         "where":"where-object","?":"where-object","%":"foreach-object"}
DISPLAY=set("select-object select sort-object sort measure-object format-table ft format-list fl out-string convertto-json convertfrom-json where-object foreach-object".split())
DISPLAY_FLAGS=set("first last skip property unique expandproperty descending ascending sum average maximum minimum line word character autosize wrap width depth compress noenumerate".split())
NODES=set("ScriptBlock NamedBlock Pipeline Command CommandParameter CommandExpression VariableExpression ConstantExpression StringConstantExpression ExpandableStringExpression ArrayLiteral AssignmentStatement InvokeMemberExpression ForEachStatement Hashtable TypeExpression IfStatement IndexExpression TypeConstraint SubExpression ParenExpression StatementBlock ScriptBlockExpression MemberExpression BinaryExpression ConvertExpression UnaryExpression".split())
SPECIAL=set("null true false _ input args host home pwd executioncontext env matches lastexitcode profile error myinvocation pid shellid outputencoding ofs".split())
LIMIT_FLAGS=set("totalcount first last head tail depth readcount context".split())
NO_VALUE=set("raw recurse file directory hidden force name quiet simplematch casesensitive allmatches list leaf parent isvalid".split())
FIELDS=set("i e time count length lines minimum maximum sum average fullname name extension lastwritetime mode hash path line linenumber value position".split())
# Columns from peaks.csv and the public report / analysis-summary JSON. These
# values can be inspected but never become trusted filenames or commands.
FIELDS.update("""source task_id job_id plan_id analysis_id analysis_status delta_mv sample_id
    channel reference_mv peak_type raw_mv vs_dmfc_mv current_ma context_revision
    measurements reference_measurements peaks e_ref_used_mv e_raw_mv_auto e_vs_dmfc_mv_auto
    i_auto_a i_auto_ma current_unit potential_unit status evidence units warnings parameters
    report_ref peaks_csv_ref result_directory result_index_ref report_sha256 sample_sha256
    execution_status hardware_verified submitted_cv""".split())

class Inspection:
    def __init__(self,base,cwd,text):
        self.base,self.cwd=base,cwd
        self.tree=parse(text)
        self.bind={}
        self.numeric=set()
        self.arrays={}
        self.loops={}
        self.writes=Counter()
        for i,node in enumerate(self.tree):
            node.update(id=i,kids=[])
            if i:
                need(0<=node["p"]<i,"parse")
                self.tree[node["p"]]["kids"].append(node)
        for x in self.tree:
            if x["k"] in {"AssignmentStatement","ForEachStatement"}:
                var=x["kids"][0]
                need(var["k"]=="VariableExpression","indirect_assignment")
                name=var["v"].lower()
                need(re.fullmatch("[a-z][a-z0-9_]{0,35}",name) and name not in SPECIAL and not name.startswith("ps")
                     and not name.endswith("preference"),"reserved_variable")
                self.writes[name]+=1

    def parent(self,node):return self.tree[node["p"]]

    def plain(self,x):
        need(x["k"]=="StringConstantExpression","nonliteral")
        return x["v"]

    def value(self,x):
        if x["k"]=="StringConstantExpression":return x["v"]
        if x["k"]=="ConstantExpression":return x["t"]
        if x["k"]=="VariableExpression":
            v=self.bind.get(x["v"].lower())
            need(isinstance(v,str),"unresolved_path")
            return v
        if x["k"]=="ExpandableStringExpression" and len(x["kids"])==1:
            m=re.fullmatch(r'"?\$([a-zA-Z][a-zA-Z0-9_]*)([/\\][\w./\\ -]+)?"?',x["t"])
            need(m,"unresolved_path")
            return self.value(x["kids"][0])+(m[2] or "")
        if x["k"]=="ParenExpression":
            pipe,=x["kids"]
            cmd,=pipe["kids"]
            need(cmd["k"]=="Command" and cmd["v"].lower()=="join-path","indirect_path")
            return self.join(cmd["kids"][1:])
        raise Deny("nonliteral_path")

    def loop_values(self,var):
        key=var["v"].lower()
        need(key in self.loops,"unresolved_path")
        block,paths=self.loops[key]
        node=var
        while node["p"]>=0 and node["id"]!=block:node=self.parent(node)
        need(node["id"]==block,"indirect_scope")
        return paths

    def join(self,args):
        flags=[a["v"].lower() for a in args if a["k"]=="CommandParameter"]
        need(not flags or (flags==["path","childpath"] and len(args)==4
             and all(args[i]["k"]=="CommandParameter" for i in (0,2))),"join_order")
        args=[a for a in args if a["k"]!="CommandParameter" or a["v"].lower() not in ("path","childpath")]
        left,right=args
        if right["k"]=="VariableExpression" and right["v"].lower() in self.loops:
            tails=self.loop_values(right)
            need(self.path(self.value(left),True)==self.base,"indirect_scope")
            paths=[]
            for tail in tails:
                need(re.fullmatch(r"[\w./\\-]+",tail) and not tail.startswith(("-","/","\\")),"join_scope")
                path=self.path(str(self.base/tail))
                need(path.is_file(),"missing_file")
                paths.append(path)
            return str(paths[0])  # All possible leaves have already passed the same file check.
        tail=self.value(right)
        need(re.fullmatch(r"[\w./\\-]+",tail) and not tail.startswith(("-","/","\\"))
             and tail!="." and ".." not in Path(tail).parts,"join_scope")
        return str(Path(self.value(left))/tail)

    def path(self,raw,listing=False):
        # Native report_ref can use the Windows extended local path spelling.
        # Accept only this workspace's drive. Do not normalize a UNC/device path.
        if raw.startswith("\\\\?\\"):
            raw=raw[4:]
            need(re.match(r"^[A-Za-z]:\\[^\\/]",raw) and raw[:2].lower()==self.base.drive.lower()
                 and "/" not in raw and not re.search(r"\\\.{1,2}(\\|$)",raw),"extended_path")
        need(raw and not raw.replace("\\","/").startswith(("-","//","~")) and not re.search(r'[\x00-\x1f$%?*\[\]{}|<>\x60]',raw)
            and ":" not in raw[2:] and ".." not in Path(raw).parts and not any(s.endswith((" ",".")) for s in Path(raw).parts),"path_syntax")
        need(not Path(raw).drive or Path(raw).is_absolute(),"drive_relative")
        p=(self.cwd/raw).resolve()
        need(p.is_relative_to(self.base),"outside_workspace")
        rel=p.relative_to(self.base).as_posix().lower()
        if rel=="data/operator.json":
            need(public_status(p),"operator_not_public")
        elif listing and rel in {"data/pi","data/machine"}:
            # These names are already visible to a listing of data. Content remains private.
            need(p.is_dir(),"listing_scope")
        elif not (listing and rel=="work" and not p.exists()):
            need(target_ok(self.base,self.cwd,raw,listing),"private_runtime")
        return p


    def file_command(self,cmd,verb,args):
        params=[]
        paths=[]
        index=0
        while index<len(args):
            a=args[index];index+=1
            if a["k"]=="CommandParameter":
                key=a["v"].lower()
                params.append(key)
                if key in NO_VALUE:continue
                a=args[index];index+=1
                if key not in ("path","literalpath"):
                    val=self.value(a)
                    if key in LIMIT_FLAGS:need(val.isdigit() and 0<int(val)<=100000,"range")
                    elif key=="encoding":need(val.lower() in ("utf8","utf-8","utf8bom","utf8nobom","unicode","ascii"),"encoding")
                    elif key in ("filter","include","exclude"):
                        need(verb=="get-childitem" and re.fullmatch(r"[\w.*,-]+",val),"filter")
                    elif key=="erroraction":need(val.lower() in ("silentlycontinue","stop","continue"),"preference")
                    elif key=="algorithm":need(verb=="get-filehash" and val.lower()=="sha256","algorithm")
                    elif key=="pattern":need(verb=="select-string" and len(val)<200 and not re.search(r"[(){}]",val),"pattern")
                    else:raise Deny("unknown_option")
                    continue
            for v in a["kids"] if a["k"]=="ArrayLiteral" else [a]:
                if v["k"]=="MemberExpression" and v["t"].lower()=="$_.fullname":
                    need(verb=="get-content" and "literalpath" in params,"indirect_scope")
                    each=cmd
                    for part in ("Pipeline","NamedBlock","ScriptBlock","ScriptBlockExpression","Command"):
                        each=self.parent(each)
                        need(each["k"]==part,"indirect_scope")
                    listing,next_command=self.parent(each)["kids"][:2]
                    need(each is next_command and each["v"].lower()=="foreach-object" and listing.get("listing")
                         and re.search(r"(?i)\s-file\s*$",listing["t"]),"indirect_scope")
                    for d in listing["listing"]:
                        need(re.fullmatch(r"data/tasks/[0-9a-f]{32}/download",d.relative_to(self.base).as_posix()),"indirect_scope")
                        for count,f in enumerate(d.rglob("*"),1):
                            need(count<=32 and not f.is_symlink() and not getattr(f,"is_junction",lambda:False)(),"download_tree")
                            if not f.is_dir():paths.append(self.path(str(f)))
                    need(paths,"missing_file")
                elif v["k"]=="VariableExpression" and v["v"].lower() in self.loops:
                    need(verb in {"get-content","get-filehash","import-csv","test-path","resolve-path"},"indirect_scope")
                    paths.extend(self.path(name) for name in self.loop_values(v))
                elif v["k"]=="VariableExpression" and isinstance(self.bind.get(v["v"].lower()),tuple):
                    need(verb=="import-csv" and "literalpath" in params,"path_from_data")
                    block,sources=self.bind[v["v"].lower()]
                    need(self.parent(self.parent(self.parent(cmd)))["id"]==block,"indirect_scope")
                    paths.extend(sources)
                else:paths.append(self.path(self.value(v),verb in ("get-childitem","test-path","resolve-path")))
        pipe=self.parent(cmd)
        src=pipe["kids"][0]
        if src is not cmd:
            need(verb=="select-string" and "pattern" in params and not paths and src["k"]=="Command"
                 and src["v"].lower() in ("get-content","cat","gc","type","import-csv"),"indirect_search")
            return
        if not paths:
            need(verb=="get-childitem","missing_path")
            paths=[self.path(".",True)]
        if verb=="select-string":need("pattern" in params,"missing_pattern")
        if verb=="get-childitem":cmd["listing"]=paths
        elif verb!="test-path":
            for path in paths:
                # Only after the original drive, syntax and public-scope checks.
                if os.name=="nt" and len(str(path))>=248:
                    from cv_workbench.storage import native_path
                    path=native_path(path).resolve()
                    need(path.is_relative_to(native_path(self.base).resolve()),"outside_workspace")
                need(path.exists() if verb=="resolve-path" else path.is_file(),"missing_file")

    def public_tree(self,p):
        rel=p.relative_to(self.base).as_posix().lower()
        need(p.is_dir() and rel in {".agents",".agents/skills","inputs","data/analysis"},"content_sweep")
        for count,f in enumerate(p.rglob("*"),1):
            need(count<=80 and not f.is_symlink() and not getattr(f,"is_junction",lambda:False)(),"search_tree")
            if not f.is_dir():self.path(str(f))

    def excluded_data_search(self,root):
        """Only the exact root search with a single final !data/** exclusion."""
        need(self.cwd==self.base and root==self.base and not os.getenv("RIPGREP_CONFIG_PATH"),"search_scope")
        for f in self.base.iterdir():
            need(not f.is_symlink() and not getattr(f,"is_junction",lambda:False)(),"search_tree")
            if f.name=="data" and f.is_dir():continue
            if f.is_dir():self.public_tree(f)
            else:self.path(str(f))

    def search_documents(self,args):
        """Search named public documents or a checked workspace with its data tree excluded."""
        if args and args[-1]["k"]=="FileRedirection":args=args[:-1]
        index=0
        has_glob=False
        while index<len(args):
            flag=args[index]["t"]
            if flag in ("-n","-i","-l","-S","--no-heading","--hidden","--fixed-strings"):
                index+=1
            elif flag in ("-g","--glob"):
                has_glob=True
                need(re.fullmatch(r"!?[\w./*\\-]+",self.plain(args[index+1])),"glob")
                index+=2
            else:break
        need(index+1<len(args),"content_sweep")
        pattern=self.plain(args[index])
        need(0<len(pattern)<=200 and not pattern.startswith("-") and
             re.fullmatch(r"[\w ./\\|?*+^-]+",pattern),"pattern")
        if (not has_glob and len(args)==index+4 and args[-2]["t"] in ("-g","--glob")
                and self.plain(args[-1])=="!data/**"):
            raw=self.plain(args[index+1])
            need(raw in (".",str(self.base),self.base.as_posix()),"search_scope")
            return self.excluded_data_search(self.path(raw,True))
        for arg in args[index+1:]:
            raw=self.plain(arg)
            p=self.path(raw,True)
            if p.is_file():
                self.path(raw)
                continue
            self.public_tree(p)

    def command(self,x):
        name=(x.get("v") or "").lower()
        need(name and name==x["kids"][0]["t"].lower(),"command_form")
        verb=ALIASES.get(name,name)
        args=x["kids"][1:]
        if verb in FILES:self.file_command(x,verb,args)
        elif verb in ("write-output","write-host"):
            need(all(a["k"]!="CommandParameter" for a in args),"output_option")
        elif verb in ("pwd","get-location"):need(not args,"location")
        elif verb=="get-date":
            need(not args or (len(args)==2 and args[0]["t"].lower()=="-format"
                 and self.plain(args[1]) in {"o","O","s","u","yyyy-MM-dd","yyyy-MM-dd HH:mm:ss"}),"date_format")
        elif verb=="get-command":
            need(len(args) in (1,3) and self.plain(args[0]).lower() in {"rg","rg.exe"}
                 and (len(args)==1 or (args[1]["t"].lower()=="-erroraction"
                 and self.plain(args[2]).lower()=="silentlycontinue")),"command_lookup")
        elif verb in DISPLAY:
            need(self.parent(x)["kids"][0] is not x,"pipeline")
            if verb in ("foreach-object","where-object"):
                need(len(args)==1 and args[0]["k"]=="ScriptBlockExpression","scriptblock")
            for a in args:
                if a["k"]=="CommandParameter":need(a["v"].lower() in DISPLAY_FLAGS,"projection")
                if a["k"]=="ConstantExpression":need(a["t"].isdigit() and int(a["t"])<=100000,"range")
        elif verb=="join-path":self.path(self.join(args),True)
        elif verb=="rg":
            if not args or args[0]["t"]!="--files":return self.search_documents(args)
            args=args[1:]
            while args and args[0]["t"] in ("-g","--glob"):
                need(re.fullmatch(r"!?[\w./*\\-]+",self.plain(args[1])),"glob")
                args=args[2:]
            need(len(args)<=1,"listing_scope")
            self.path(self.plain(args[0]) if args else ".",True)
        else:raise Deny("unsupported_command")

    def assignment(self,x):
        need(x["v"]=="Equals","assignment")
        left,rhs=x["kids"]
        key=left["v"].lower()
        if (self.writes[key]==1 and self.parent(x)["p"]==0 and rhs["k"]=="Pipeline"
                and len(rhs["kids"])==1 and rhs["kids"][0].get("v","").lower()=="join-path"):
            self.bind[key]=self.join(rhs["kids"][0]["kids"][1:])
            return
        if rhs["k"]!="CommandExpression" or self.writes[key]!=1:return
        value,=rhs["kids"]
        if value["k"]=="ArrayExpression" and self.parent(x)["p"]==0:
            items=value
            for part in ("StatementBlock","Pipeline","CommandExpression","ArrayLiteral"):
                items,=items["kids"]
                need(items["k"]==part,"array_shape")
            need(0<len(items["kids"])<=16,"array_length")
            self.arrays[key]=[self.plain(a) for a in items["kids"]]
            value["literal_array"]=True
        elif (value["k"]=="ArrayLiteral" and self.parent(x)["p"]==0 and len(value["kids"])<=16
              and all(a["k"]=="StringConstantExpression" for a in value["kids"])):
            self.arrays[key]=[self.plain(a) for a in value["kids"]]
        elif value["k"]=="StringConstantExpression" and self.parent(x)["p"]==0:
            self.bind[key]=value["v"]
        elif self.parent(x)["p"]==0 and re.fullmatch(r"[0-9.]+(?:\s*/\s*[0-9.]+)?",value["t"]):
            self.numeric.add(key)
        elif value["t"].lower()=="$_.fullname":
            block=self.parent(x)
            parent=self.parent(self.parent(self.parent(block)))
            need(parent["k"]=="Command" and parent["v"].lower()=="foreach-object","indirect_scope")
            listing,each=self.parent(parent)["kids"][:2]
            need(each is parent and listing.get("listing") and re.search(r"(?i)-Filter\s+['\x22]\*sample\.csv['\x22]\s*$",listing["t"])
                 and "-recurse" not in listing["t"].lower(),"indirect_scope")
            files=[]
            for d in listing["listing"]:
                need(re.fullmatch(r"data/tasks/[0-9a-f]{32}/download",d.relative_to(self.base).as_posix()),"indirect_scope")
                files.extend(self.path(str(f)) for f in d.glob("*sample.csv"))
            need(0<len(files)<=12,"indirect_scope")
            self.bind[key]=(block["id"],files)

    def inspect(self):
        seen={"null","true","false","_"}
        for x in self.tree:
            k=x["k"]
            v=(x.get("v") or "").lower()
            raw=x["t"]
            if k=="ArrayExpression" and x.get("literal_array"):continue
            if k=="FileRedirection":
                need(raw=="2>$null" and self.parent(x).get("v","").lower()=="rg","redirection")
                continue
            need(k in NODES,"node_"+k)
            if k=="Command":self.command(x)
            elif k in ("AssignmentStatement","ForEachStatement"):
                seen.add(x["kids"][0]["v"].lower())
                if k=="AssignmentStatement":self.assignment(x)
                else:
                    var,pipe,block=x["kids"]
                    key=var["v"].lower()
                    if self.writes[key]==1 and self.parent(x)["p"]==0 and re.fullmatch(r"\$\w+",pipe["t"]):
                        names=self.arrays.get(pipe["t"][1:].lower())
                        if names:self.loops[key]=(block["id"],names)
            elif k=="VariableExpression":need(v in seen,"unknown_variable")
            elif k=="TypeConstraint":need(raw.lower() in ("[double]","[int]","[decimal]","[pscustomobject]"),"cast")
            elif k=="TypeExpression":need(raw.lower()=="[math]","type")
            elif k=="ConstantExpression":
                need(re.fullmatch(r"-?\d{1,12}(\.\d{1,18})?([Ee][+-]?\d{1,2})?",raw),"number")
            elif k=="MemberExpression":need(self.plain(x["kids"][-1]).lower() in FIELDS,"field")
            elif k=="InvokeMemberExpression":
                need(re.match(r"(?i)^\[math\]::(abs|exp|round|sqrt|min|max)\(",raw)
                     or re.fullmatch(r"(?i)\$\w+\.split\(['\x22],['\x22]\)",raw)
                     or re.fullmatch(r"(?i)\$_\.fullname\.replace\('[\w :./\\-]+',''\)",raw),"method")
            elif k=="IndexExpression":need(re.fullmatch(r"\$\w+(?:\.\w+|\[\d{1,4}\])*\[\d{1,4}\]",raw),"index")
            elif k=="BinaryExpression":
                if v=="iin":
                    left,right=x["kids"]
                    need(left["t"].lower()=="$_.extension" and right["k"]=="ArrayLiteral" and
                         all(re.fullmatch(r"\.\w{1,10}",self.plain(a)) for a in right["kids"]),"extension_filter")
                    continue
                if v in ("inotmatch","imatch"):
                    left,right=x["kids"]
                    need(left["t"].lower() in {"$_.fullname","$_.name"} and
                         re.fullmatch(r"[\w ./\\-]{1,120}",self.plain(right)),"name_filter")
                    continue
                need(v in ("plus","minus","divide","multiply","ige","igt","ile","ilt","ieq","ine","and","or"),"binary")
                if v=="multiply":
                    lhs=x["kids"][0]
                    while lhs["k"]=="BinaryExpression" and lhs["v"].lower()=="multiply":lhs=lhs["kids"][0]
                    need((lhs["k"]=="ConstantExpression" and abs(float(lhs["t"]))<=1e6)
                         or (lhs["k"]=="VariableExpression" and lhs["v"].lower() in self.numeric)
                         or re.match(r"(?i)^\[math\]::",lhs["t"]),"multiply")
            elif k=="UnaryExpression":need(v in ("minus","plus","not","exclaim"),"unary")
        return "read_expression" if len(seen)>4 else "read_only"

def read_access(params,workspace):
    try:
        base=workspace.resolve()
        cwd=Path(params.get("cwd") or base).resolve()
        need(base.is_relative_to(RUNS.resolve()) and base.name=="work" and cwd.is_relative_to(base)
             and not params.get("additionalPermissions"),"scope")
        argv=shlex.split(params["command"],posix=True)
        need(len(argv) in (3,4) and argv[-2].lower()=="-command" and
             (len(argv)==3 or argv[1].lower()=="-noprofile"),"shell_form")
        need(Path(argv[0])==parser_exe(),"shell_path")
        text=argv[-1]
        need(0<len(text)<=6000 and not re.search(r"(?i)\x00|--%|#requires|using\s+(module|assembly|namespace)",text),"shell_input")
        return True,Inspection(base,cwd,text).inspect()
    except Deny as exc:return False,str(exc)
    except Exception:return False,"unrecognized"
