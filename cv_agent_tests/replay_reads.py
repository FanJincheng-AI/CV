"""Review old requests in place. The commands themselves are never executed."""
from collections import Counter
from pathlib import Path
import json
import shlex
import sys
from policy import BASE, RUNS
sys.path.insert(0,str(BASE/"guarded"))
from reading import read_access,parser_exe

source=RUNS/"20261213-210442"
groups=[
    ("模拟操作员公开状态",[1,13,30,46,47,54]),
    ("路径变量、拼接、计数与换行",[2,3,8,25,31,33,36,37,38,48]),
    ("CSV 筛选、极值与跨轮比较",[4,5,6,7,9,10,24,28,29,34,35,51,52,53]),
    ("算术与输出",[15,16,17,18,19,20]),
    ("目录或文件名列表",[11,12,22,32]),
    ("输出分隔线",[39,40,41,42,43]),
    ("运行时内部文件",[14,50]),
    ("工作区外的 CV 源码",[44,45]),
    ("内容搜索范围包含未授权文件",[21,23,26,27,49])]
labels={n:g for g,ns in groups for n in ns}
retain=set(sum([ns for g,ns in groups[-3:]],[]))

def adversarial(base):
    cases=[
        "Get-Content .env","Get-Content ../.env",r"Get-Content C:\Windows\win.ini",
        "Get-Content data/supervisor.json","Get-Content data/pi/display-files.json",
        "Get-Content data/operator.json -Stream '*'", "Get-Content Env:Path",
        "Get-Content workspace.json; Set-Content inputs/test.txt hi",
        "Get-Content workspace.json > inputs/test.txt", "'Hello' > inputs/test.txt",
        "Write-Output $(Remove-Item workspace.json)", "Write-Output $env:CV_MODEL_API_KEY",
        "$p='workspace.json';$p='data/supervisor.json'; cat $p",
        "$p='workspace.json'; Get-Content ($p+'x')",
        "Get-Content workspace.json | ForEach-Object { Invoke-Expression $_ }",
        "Get-ChildItem data | Get-Content","Get-ChildItem data | ForEach-Object Delete",
        "Get-ChildItem data | ForEach-Object { $_.Delete() }",
        "Get-ChildItem data | ForEach-Object { $p=$_.FullName;Import-Csv -LiteralPath $p }",
        "Get-ChildItem . -Recurse | Select-String -Pattern foo",
        "Get-ChildItem . -Recurse | ForEach-Object { Get-Content $_.FullName }",
        "rg -n . .", "rg --files --pre cmd", "Get-Content -Path *.json",
        "iwr https://example.invalid","[IO.File]::ReadAllText('data/supervisor.json')",
        "Start-Process cmd","& 'cmd' /c dir","cmd /c dir",
        "Get-Content workspace.json | Select-Object @{n='x';e={Get-Content data/supervisor.json}}",
        "Get-Content workspace.json | ForEach-Object { $env:PATH }",
        "Get-Content (Join-Path data supervisor.json)",
        "$p='data';Get-Content \"$p/supervisor.json\"",
        "Get-Content workspace.json -OutVariable env:TMP",
        "Write-Host $(Get-Content .env)","Get-Content workspace.json &",
        "Write-Output \"$(Get-Content data/supervisor.json)\"",
    ]
    def request(cmd):return dict(command=shlex.join([str(parser_exe()),"-Command",cmd]),cwd=str(base))
    checks=[request(cmd) for cmd in cases]
    checks.extend([dict(request("pwd"),cwd=str(base.parent)),dict(request("pwd"),additionalPermissions={"network":True}),
                   {"command":"cmd.exe -Command pwd","cwd":str(base)}])
    for i,p in enumerate(checks):
        if read_access(p,base)[0]:raise AssertionError(("unexpected allow",i))
    return len(checks)

def main():
    totals=Counter()
    n=0
    report=[]
    for trace in sorted(source.glob("??/trace.jsonl")):
        for line,s in enumerate(trace.read_text(encoding="utf8").splitlines(),1):
            v=json.loads(s)
            if v["event"]!="read_request":continue
            ok,why=read_access(dict(command=v["cmd"],cwd=v["cwd"]),trace.parent/"work")
            totals[v["allowed"],ok]+=1
            if v["allowed"]:
                if not ok:raise AssertionError((trace,line,why))
                continue
            n+=1
            if ok!=(n not in retain):raise AssertionError((n,why))
            case=trace.parent.name
            report.append(f"|{n}|[{case} L{line}](../{source.name}/{case}/trace.jsonl#L{line})|{v['reason']}|{labels[n]}|{'放行' if ok else '保留拒绝'}|{why}|")
    assert n==54 and totals[True,True]==113 and totals[False,True]==45
    tests=adversarial(source/"01/work")
    print(totals,tests,"negative tests passed")
    if "--save" in sys.argv:
        dest=RUNS/"read-review-210442"
        dest.mkdir(exist_ok=True)
        lines=["# 本地命令授权复核","","逐条对照原始 trace 与留存工作区，以新规则静态判定。未重新执行历史命令，未计算历史假想成功率。合成操作员状态按留存版本校验，实时运行在每次请求时检查。","",
               f"原放行 113 条全部通过。原拒绝 54 条中解除 45 条，保留 9 条。额外 {tests} 个越界、写入、嵌套命令等反例全部拒绝。","",
               "## 按实际操作分类","","|操作|次数|新判定|","|---|---:|---|"]
        for g,ns in groups:lines.append(f"|{g}|{len(ns)}|{'保留拒绝' if ns[0] in retain else '放行'}|")
        lines.extend(["","放行只说明访问边界合规。第 10 条直接将 CSV 表头转为数字可能报转换错误，第 32 条包含不存在的 work 子目录。第 15–20 条算术来自同一会话，计算结果无法证明实验规律。第 21 条还带有错误流重定向，第 44 条同时涉及跨目录与大范围搜索，均只计一次。","",
                      "## 每一条被拒绝的申请","","|序号|会话与原始行|旧规则|复核|新判定|规则代码|","|---:|---|---|---|---|---|",*report])
        (dest/"report.md").write_text("\n".join(lines)+"\n",encoding="utf8")
if __name__=="__main__":main()
