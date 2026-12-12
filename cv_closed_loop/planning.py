"""Translate a workbook to the existing cv_async batch snapshot."""

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


BATCH_FIELDS = ("空瓶字典", "分析仪参数", "金属浴参数", "单工位参数")
POSITION = re.compile(r"[左右][1-5]-[1-5]")
FIELDS = {
    "是否使用初始电位": "bool", "开始电位": "number", "开始电位的参考类型": "enum",
    "顶点电位1": "number", "顶点电位1参考类型": "enum",
    "顶点电位2": "number", "顶点电位2参考类型": "enum",
    "是否使用最终电位": "bool", "最终电位": "number", "最终电位参考类型": "enum",
    "扫描速率": "positive", "扫描圈数": "count",
    "电压量程是否自动": "enum", "电压量程": "text",
    "电流量程是否自动": "enum", "电流量程": "text",
    "电压滤波是否自动": "enum", "电压滤波": "text",
    "电流滤波是否自动": "enum", "电流滤波": "text",
    "静置时间": "nonnegative", "电位间隔": "positive",
}
REQUIRED = {"顶点电位1", "顶点电位2", "扫描速率", "扫描圈数", "电位间隔"}
SAMPLE_HEADERS = ("样品瓶位", *FIELDS)
INTENTS = {"measure", "repeat_reference"}
PLAN_SCHEMA = "cv-plan/1"


class PlanError(ValueError):
    def __init__(self, issues):
        self.issues = issues
        super().__init__("; ".join(issues))


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class Plan:
    batch: dict
    round: int = 1
    intent: str = "measure"
    targets: tuple[str, ...] = ()
    source_documents: dict | None = None

    @property
    def positions(self):
        return self.targets or tuple(self.batch["空瓶字典"])

    @property
    def assignments(self):
        return [{"position": position, "group": index // 3 + 1, "channel": index % 3 + 1}
                for index, position in enumerate(self.batch["空瓶字典"]) if position in self.positions]

    @property
    def digest(self):
        payload = {
            "version": PLAN_SCHEMA, "round": self.round, "intent": self.intent,
            "order": self.positions, "powder_order": [
                list(self.batch["空瓶字典"][p]) for p in self.batch["空瓶字典"]
            ], "batch": self.batch,
        }
        if self.targets:
            payload["batch_order"] = tuple(self.batch["空瓶字典"])
        if self.source_documents:
            payload["source_documents"] = self.source_documents
        return sha256(json_bytes(payload)).hexdigest()

    def snapshot_request(self):
        return {
            "operation": "batch.save",
            "arguments": {"artifact": f"cv-{self.digest}.json", "data": self.batch},
        }

    def to_record(self):
        return {
            "schema": PLAN_SCHEMA, "plan_sha256": self.digest, "round": self.round,
            "intent": self.intent, "positions": self.assignments,
            "batch_snapshot_request": self.snapshot_request(),
            **({"sample_order": list(self.batch["空瓶字典"])}
               if list(self.batch["空瓶字典"]) != sorted(self.batch["空瓶字典"]) else {}),
            **({"targets": list(self.targets)} if self.targets else {}),
            **({"source_documents": self.source_documents} if self.source_documents else {}),
        }


def _read_unique_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise PlanError([f"批次 JSON 键重复：{key}"])
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def read_batch(path):
    return _validate_batch(_read_unique_json(path))


def _validate_batch(batch):
    if not isinstance(batch, dict) or set(batch) != set(BATCH_FIELDS):
        raise PlanError(["批次 JSON 必须包含原项目的四个批次字段"])
    bottles, parameters, bath, liquid = (batch[k] for k in BATCH_FIELDS)
    if not isinstance(bottles, dict) or not bottles or not isinstance(parameters, dict):
        raise PlanError(["空瓶字典和分析仪参数必须是对象，批次至少有一个样品"])
    for position, solids in bottles.items():
        if not POSITION.fullmatch(position) or not isinstance(solids, dict):
            raise PlanError([f"无效的样品瓶位或加粉配置：{position}"])
        if not all(POSITION.fullmatch(p) and isinstance(v, str) for p, v in solids.items()):
            raise PlanError([f"{position} 的粉桶配置应使用原 CV 项目导出的形状"])
        if not isinstance(parameters.get(position), dict):
            raise PlanError([f"{position} 缺少分析仪参数"])
    if not isinstance(liquid, dict) or (bath is not None and not isinstance(bath, dict)):
        raise PlanError(["金属浴或单工位配方形状无效"])
    for position in bottles:
        lines = liquid.get(position, [])
        if not isinstance(lines, list) or not all(
            isinstance(line, dict) and {"孔位", "排液量", "加液量"} <= line.keys()
            and all(type(line[k]) in (int, float) and math.isfinite(line[k])
                    for k in ("孔位", "排液量", "加液量"))
            for line in lines
        ):
            raise PlanError([f'{position} 的单工位配方须为对象数组，例如 "单工位参数":{{"{position}":[{{"孔位":1,"排液量":0,"加液量":2}}]}}；不能填单个对象或数字数组'])
    json_bytes(batch)  # Reject non-finite values even in fields preserved verbatim.
    return batch


def _valid(value, kind):
    if kind == "text":
        return isinstance(value, str)
    if kind == "bool":
        return type(value) is bool
    if kind in {"enum", "count"}:
        return type(value) is int and (value > 0 if kind == "count" else value >= 0)
    if type(value) not in (float, int) or not math.isfinite(value):
        return False
    return (kind != "positive" or value > 0) and (kind != "nonnegative" or value >= 0)


def read_plan(path):
    return parse_plan(_read_unique_json(path))


def parse_plan(record):
    if not isinstance(record, dict) or record.get("schema") != PLAN_SCHEMA:
        raise PlanError(["计划 JSON 版本无效"])
    round_number, intent = record.get("round"), record.get("intent")
    if type(round_number) is not int or round_number < 1:
        raise PlanError(["计划 JSON 的轮次必须为正整数"])
    if not isinstance(intent, str) or intent not in INTENTS:
        raise PlanError(["计划 JSON 的执行意图无效"])
    batch = _validate_batch(record["batch_snapshot_request"]["arguments"]["data"])
    order = record.get("sample_order")
    if order is None and not record.get("targets"):
        positions = record.get("positions", [])
        if isinstance(positions, list) and all(isinstance(p, dict) and isinstance(p.get("position"), str) for p in positions):
            order = [p["position"] for p in positions]
    if order is not None:
        if (not isinstance(order, list) or not all(isinstance(p, str) for p in order)
                or len(set(order)) != len(order) or set(order) != set(batch["空瓶字典"])):
            raise PlanError(["计划的样品顺序必须完整且不重复"])
        batch = deepcopy(batch)
        batch["空瓶字典"] = {p: batch["空瓶字典"][p] for p in order}
    for position in batch["空瓶字典"]:
        params = batch["分析仪参数"][position]
        for field, kind in FIELDS.items():
            value = params.get(field)
            if value is None and field not in REQUIRED:
                continue
            if not _valid(value, kind):
                raise PlanError([f"计划 JSON 中 {position} 的 {field} 无效"])
        if params["顶点电位1"] == params["顶点电位2"]:
            raise PlanError([f"计划 JSON 中 {position} 的两个顶点电位必须不同"])
    targets = record.get("targets", [])
    if (not isinstance(targets, list) or not all(isinstance(p, str) for p in targets)
            or targets != [p for p in batch["空瓶字典"] if p in targets]):
        raise PlanError(["计划 JSON 中的目标瓶位必须按批次顺序列出且不能重复"])
    documents = record.get("source_documents")
    if documents:
        _validate_documents(documents)
    plan = Plan(batch, round_number, intent, tuple(targets), documents)
    canonical = plan.to_record()
    if "sample_order" not in record: canonical.pop("sample_order", None)
    if canonical != record:
        raise PlanError(["计划 JSON 内容与计划指纹或执行参数不一致"])
    return plan


SOURCE_DOCUMENTS = {"多工位加液配置数据.json", "参比分析仪参数.json", "酸洗分析仪参数.json"}


def _validate_documents(documents):
    if not isinstance(documents, dict) or set(documents) - SOURCE_DOCUMENTS:
        raise PlanError(["只允许修改已对接的多工位、参比和酸洗配置，不接受任意文件路径"])
    if len(json_bytes(documents)) > 200_000:
        raise PlanError(["实验配置文件内容过大"])
    for name, value in documents.items():
        if name == "多工位加液配置数据.json":
            if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
                raise PlanError(["多工位配置须为原程序的配方行数组"])
        elif not isinstance(value, dict) or not value:
            raise PlanError(["参比和酸洗配置须为原程序的参数对象"])


def experiment_payload(plan):
    """Editable scientific plan; identities and round numbers remain controller-owned."""
    return {"batch": deepcopy(plan.batch), "sample_order": list(plan.batch["空瓶字典"]),
            "source_documents": deepcopy(plan.source_documents or {})}


def experiment_from_payload(value, round_number):
    if not isinstance(value, dict) or set(value) - {"batch", "sample_order", "source_documents"} or "batch" not in value:
        raise PlanError(["完整方案只接受 batch、sample_order 和 source_documents"])
    batch = deepcopy(_validate_batch(value["batch"]))
    order = value.get("sample_order", list(batch["空瓶字典"]))
    if (not isinstance(order, list) or not all(isinstance(p, str) for p in order)
            or len(set(order)) != len(order) or set(order) != set(batch["空瓶字典"])):
        raise PlanError(["sample_order 必须恰好列出全部样品且不重复"])
    if set(batch["分析仪参数"]) != set(order) or set(batch["单工位参数"]) - set(order):
        raise PlanError(['完整方案的样品、CV参数和加液配方必须对应；单工位参数按样品孔位分组，例如 {"左1-1":[{"孔位":1,"排液量":0,"加液量":2}]}，不按液路孔位分组'])
    for position in order:
        if set(batch["分析仪参数"][position]) - set(FIELDS):
            raise PlanError(["CV参数包含未知字段"])
        for encoded in batch["空瓶字典"][position].values():
            parts = encoded.split(',')
            try:
                mass = float(parts[0].split(':')[1].strip())
                precision = parts[1].split(':')[1].strip()
                if len(parts) != 2 or not math.isfinite(mass) or mass <= 0 or precision not in {"标准", "精细"}:
                    raise ValueError()
            except (IndexError, ValueError):
                raise PlanError(["加粉配方须沿用原格式：质量:正数,精度:标准或精细"])
        for row in batch["单工位参数"].get(position, []):
            if any(type(row[k]) is not int or not 0 <= row[k] <= 2147483647 for k in ("孔位", "排液量", "加液量")):
                raise PlanError(["源程序加液孔位和体积须为非负Int32整数"])
    bath = batch["金属浴参数"]
    if bath is not None:
        if set(bath) != {"目标温度", "目标转数", "目标延时"}:
            raise PlanError(["金属浴配置须含目标温度、目标转数和目标延时"])
        try:
            if any(not isinstance(v, str) or not -2147483648 <= int(v) <= 2147483647 for v in bath.values()):
                raise ValueError()
            if int(bath["目标延时"]) < 0: raise ValueError()
        except ValueError:
            raise PlanError(["金属浴值须为源程序可读取的整数字符串，延时不能为负"])
    batch["空瓶字典"] = {p: batch["空瓶字典"][p] for p in order}
    documents = value.get("source_documents", {})
    _validate_documents(documents)
    plan = Plan(batch, round_number, source_documents=deepcopy(documents) or None)
    return parse_plan(plan.to_record())


def read_input_plan(source):
    source = Path(source).resolve(strict=True)
    if (source / "plan.json").exists() and (source / "plan.xlsx").exists():
        raise PlanError(["输入不能同时包含 plan.json 和 plan.xlsx"])
    if (source / "plan.json").exists():
        path = (source / "plan.json").resolve(strict=True)
        if path.parent != source or path.stat().st_size > 2_000_000:
            raise PlanError(["无效计划文件"])
        return read_plan(path)
    paths = [(source / n).resolve(strict=True) for n in ("batch.json", "plan.xlsx")]
    if any(p.parent != source or p.stat().st_size > 20_000_000 for p in paths):
        raise PlanError(["无效首轮输入文件"])
    return read_workbook(read_batch(paths[0]), paths[1])


def _add_row(sheet, values):
    sheet.append(list(values))
    # Configuration strings are literal data, even if they start with '='.
    for cell in sheet[sheet.max_row]:
        if cell.data_type == "f":
            cell.data_type = "s"


def write_workbook(batch, path):
    workbook = Workbook()
    sample = workbook.active
    sample.title = "CV参数"
    _add_row(sample, SAMPLE_HEADERS)
    for position in batch["空瓶字典"]:
        params = batch["分析仪参数"][position]
        _add_row(sample, (position, *(params.get(field) for field in FIELDS)))
    sample.auto_filter.ref = sample.dimensions
    sample.freeze_panes = "B2"
    for cell in sample[1]:
        cell.fill = PatternFill("solid", fgColor="245168")
        cell.font = Font(bold=True, color="FFFFFF")
        sample.column_dimensions[cell.column_letter].width = 24
        if cell.value == "扫描速率":
            cell.comment = Comment("单位 V/s", "CV")
        elif cell.value in {"开始电位", "顶点电位1", "顶点电位2", "最终电位", "电位间隔"}:
            cell.comment = Comment("单位 V", "CV")
    workbook.save(path)
    workbook.close()


def read_workbook(base, path):
    if isinstance(path, (str, Path)):
        path = Path(path)
        if path.suffix.lower() != ".xlsx":
            raise PlanError(["仅接受 .xlsx 模板"])
    with ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > 20_000_000:
            raise PlanError(["Excel 解压后超过 20 MB"])
    workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        return _parse(base, workbook)
    finally:
        workbook.close()


def _parse(base, workbook):
    sheets = set(workbook.sheetnames)
    if sheets == {"计划", "CV参数"}:
        # Accept first-round legacy inputs, but never reinterpret an old
        # reference-only continuation as a sample measurement.
        legacy = workbook["计划"]
        if (legacy["B2"].value, legacy["B3"].value, legacy["B4"].value) != (PLAN_SCHEMA, 1, "measure"):
            raise PlanError(["旧版后续轮次请使用对应的 next-plan.json"])
    elif sheets != {"CV参数"}:
        raise PlanError(["Excel 参数模板应只有「CV参数」工作表"])
    sheet = workbook["CV参数"]
    if sheet.max_column != len(SAMPLE_HEADERS) or tuple(
        c.value for c in next(sheet.iter_rows(max_row=1))
    ) != SAMPLE_HEADERS:
        raise PlanError(["CV参数!1 表头必须与模板一致"])
    if sheet.max_row > 51:
        raise PlanError(["CV参数 最多 50 个瓶位"])
    issues = []
    positions = []
    batch = deepcopy(base)
    for row_number, row in enumerate(sheet.iter_rows(min_row=2), 2):
        if all(cell.value is None for cell in row):
            continue
        position = row[0].value
        if not isinstance(position, str) or position not in base["空瓶字典"] or row[0].data_type == "f":
            issues.append(f"CV参数!A{row_number} 瓶位应来自批次 JSON")
            continue
        if position in positions:
            issues.append(f"CV参数!A{row_number} 瓶位重复：{position}")
            continue
        positions.append(position)
        params = batch["分析仪参数"][position]
        for col, (field, kind) in enumerate(FIELDS.items(), 2):
            cell = row[col - 1]
            value = cell.value
            address = f"CV参数!{get_column_letter(col)}{row_number}"
            if cell.data_type in {"f", "e"}:
                issues.append(f"{address} {field} 必须是常量")
                continue
            if value is None:
                value = params.get(field)
                if value is None and field not in REQUIRED:
                    continue
            if not _valid(value, kind):
                issues.append(f"{address} {field} 的值无效（{kind}）")
            else:
                params[field] = value
        if params.get("顶点电位1") == params.get("顶点电位2"):
            issues.append(f"CV参数!{row_number} 两个顶点电位必须不同")
    missing = set(base["空瓶字典"]) - set(positions)
    if missing:
        issues.append("CV参数 缺少批次瓶位：" + "、".join(sorted(missing)))
    if issues:
        raise PlanError(issues)
    batch["空瓶字典"] = {p: batch["空瓶字典"][p] for p in positions}
    return Plan(batch)
