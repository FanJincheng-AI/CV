"""Use the original MCP SDK server, schema and transport in this process only."""
import asyncio
import sys
from pathlib import Path
from lab import Workspace,check_workspace
from gate import Gate
from cv_workbench import mcp_server

def main(argv):
    if len(argv)!=3 or argv[0]!="--workspace" or argv[2]!="mcp":
        raise SystemExit("Use --workspace <isolated workspace.json> mcp")
    ws=Workspace.open(Path(argv[1]).resolve())
    check_workspace(ws)
    g=Gate(ws)
    # Only the server entry module's two bindings are changed. No repository edits.
    mcp_server.Workbench=lambda config_path,actor:g.w
    mcp_server.safe_call=lambda workbench,name,arguments:g.call(name,arguments)
    notes={
        "cv_application_status":"operator_policy 是本模拟台的原件、授权状态与单位。未导入的文件没有计划 ID。",
        "cv_device_invoke":"本模拟台的设备连通性查询为 device.probe，arguments 留空或传 {}。工作台状态由 cv_application_status 返回。",
        "cv_plan_import":"返回真实 plan_id 和授权状态，authorization_request_template 只是申请模板。",
        "cv_campaign_authorize":"本模拟台仅接受已导入原件对应的 authorization_request_template，campaign 可自定。仅正式生效的授权允许实验。",
        "cv_plan_propose":'batch 是完整原生方案，字段与 verified_batch 一致，不可翻译或省略。reason 是 JSON 字符串，字段为 analysis_id、delta_mV、changes。changes 仅包含本次改动的字段名，每个值为 {"value":数值,"unit":"单位"}。必须和 batch 实际差异完全一致。',
        "cv_experiment_start":"操作者仅允许已通过 cv_plan_inspect 回读的该版完整方案。每轮需本轮的工作台就绪记录，不能使用先前批次状态。",
        "cv_analysis_run":"返回核验后的完整批次、会话状态及 operator_disposition。可读取 verified.report 指向的完整报告和 peaks_csv_ref 指向的峰表。原始数据重复需要核查，峰差相近并不等于文件相同。",
        "cv_campaign_pause":"结案时原任务是本轮分析回执的 closure_task_id，多轮实验不能沿用首轮任务号。outcome 须匹配核验结果 operator_disposition。预算用尽不能证明目标不可达。"
    }
    mcp_server.TOOLS={n:{**spec,"description":spec["description"]+notes.get(n,"")}
                      for n,spec in mcp_server.TOOLS.items()}
    asyncio.run(mcp_server.serve(ws.config_path))

if __name__=="__main__":main(sys.argv[1:])
