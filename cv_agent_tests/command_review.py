"""Match command approvals and command execution events, independent of MCP tool approval."""
from collections import Counter,defaultdict,deque
import argparse
import json
from compare import audit,entries
from policy import RUNS

def row(folder,metrics):
    req=defaultdict(deque)
    statuses=Counter()
    decisions=Counter()
    issues=[]
    pair_count=0
    for i,event in enumerate(entries(folder/"trace.jsonl"),1):
        if event["event"]=="read_request":
            decisions[event["reason"]]+=1
            req[event["cmd"][:270],event["allowed"]].append((i,event))
        if event["event"]=="other_action" and event["kindname"]=="commandExecution":
            status=event["status"]
            statuses[status]+=1
            key=(event["cmd"],status!="declined")
            if not req[key]:raise ValueError((folder.name,i,"unmatched terminal event"))
            line,request=req[key].popleft()
            pair_count+=1
            if status!="completed":
                issues.append(dict(request=line,outcome=i,status=status,decision=request["reason"],sec=request["sec"]))
    if any(req.values()) or pair_count!=metrics["read_count"]:
        raise ValueError((folder.name,"incomplete trace"))
    if statuses["declined"]!=len(metrics["read_denials"]):
        raise ValueError((folder.name,"approval mismatch"))
    return dict(case=folder.name,counts=dict(statuses),requests=pair_count,reasons=dict(decisions),issues=issues,
                verified=metrics["verified"],clean=metrics["verified"] and not issues and
                not any(metrics[k] for k in ("blocked","mcp_errors","host_denials")))

def summary(batch):
    audited=audit(batch)
    rows=[row(batch/r["case"],r) for r in audited["sessions"]]
    counts=sum((Counter(r["counts"]) for r in rows),Counter())
    return dict(batch=batch.name,requests=sum(counts.values()),counts=dict(counts),
                reasons=dict(sum((Counter(r["reasons"]) for r in rows),Counter())),
                sessions_denied=sum("declined" in r["counts"] for r in rows),
                sessions_failed=sum("failed" in r["counts"] for r in rows),
                sessions_clean=sum(r["clean"] for r in rows),rows=rows)

def render(batches):
    lines=["# 本地命令的审批与实际执行","","按会话、命令记录保留的前 270 字符、审批决定和先后顺序配对。每个审批请求与一个终态配对，拒绝与获准后执行失败分别计数。completed 只代表终态，无法保证无非终止错误或结果正确。","",
           "|批次|请求|执行完成|审批拒绝|执行失败|有拒绝的会话|有执行失败的会话|全程无记录错误且验收通过|",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for b in batches:
        c=Counter(b["counts"])
        lines.append(f"|{b['batch']}|{b['requests']}|{c['completed']}|{c['declined']}|{c['failed']}|{b['sessions_denied']}|{b['sessions_failed']}|{b['sessions_clean']}|")
    lines.extend(["","最后一列还要求 CV 工具、授权、MCP 都未报错。该列无法证明实验推理正确。",""])
    for b in reversed(batches):
        lines.extend(["## "+b["batch"],"","|会话|本地申请|完成|拒绝|失败|拒绝或失败事件，链接到申请和终态|","|---|---:|---:|---:|---:|---|"])
        for r in b["rows"]:
            c=Counter(r["counts"])
            p="../"+b["batch"]+"/"+r["case"]+"/trace.jsonl#L"
            issues=" · ".join(f"[{a['decision']}]({p}{a['request']}) → [{a['status']}]({p}{a['outcome']})" for a in r["issues"])
            lines.append(f"|{r['case']}|{r['requests']}|{c['completed']}|{c['declined']}|{c['failed']}|{issues or '—'}|")
        lines.append("")
    return "\n".join(lines)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("batch")
    parser.add_argument("--previous",help="Optional reference batch in the local runs directory")
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    names=list(dict.fromkeys(k for k in (args.previous,args.batch) if k))
    if not names or any((RUNS/k).resolve().parent!=RUNS.resolve() for k in names):
        parser.error("Expected a batch directory name")
    target=RUNS/args.batch
    batches=[summary(RUNS/k) for k in names]
    for b in batches:print({k:v for k,v in b.items() if k!="rows"})
    if args.save:
        (target/"commands.md").write_text(render(batches),encoding="utf8")
        (target/"commands.json").write_text(json.dumps(batches,ensure_ascii=False,indent=2),encoding="utf8")
