"""Build a self-contained, source-linked reading guide from reviewed notes."""
import argparse
import base64
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
PENDING = "待核实"
FIELDS = "id stage question kind technique axes marks observation interpretation limit stats test answer transfer".split()
ROLES = {"caption": "图注", "body": "正文", "method": "方法", "extra": "其他证据"}
LABELS = dict(zip(FIELDS, "编号 论证阶段 问题 图型 方法名称 坐标与排列 图例 观察 解释 证据边界 统计 自测 参考答案 迁移".split()))
LABELS.update(title="标题", citation="文献信息", question="问题", route="读图顺序", trail="数据来源")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dump(obj, path):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def pdf_pages(path, work, prefix, dpi):
    import pymupdf as pdf

    with pdf.open(path) as doc:
        require(not doc.needs_pass, f"{path.name} 已加密，请提供可读版本")
        for n, page in enumerate(doc, 1):
            pid = f"{prefix}p{n}"
            pic = page.get_pixmap(dpi=dpi, colorspace=pdf.csRGB, alpha=False, annots=False)
            (work / f"{pid}.jpg").write_bytes(pic.tobytes("jpeg", jpg_quality=90))
            lines = []
            for block in page.get_text("dict", flags=0)["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(s["text"] for s in line["spans"]).strip()
                    if not text:
                        continue
                    r = pdf.Rect(line["bbox"]) * page.rotation_matrix
                    box = [round(100 * v / size, 3) for v, size in
                           zip(r, [page.rect.width, page.rect.height] * 2)]
                    lines.append([text, box])
            yield dict(id=pid, number=n, size=[pic.width, pic.height], lines=lines)


def prepare(args):
    work = args.work
    require(not work.exists() or (work.is_dir() and not any(work.iterdir())),
            "请给 prepare 一个新的空目录，避免覆盖已有标注")
    for path in args.files:
        require(path.is_file() and path.suffix.lower() in (".pdf", ".txt", ".md"),
                f"需要 PDF 或 UTF-8 TXT/MD 文件，无法使用 {path}")
    work.mkdir(parents=True, exist_ok=True)
    pages, hashes = [], []
    for i, path in enumerate(args.files, 1):
        prefix = f"d{i}"
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
        if path.suffix.lower() == ".pdf":
            items = pdf_pages(path, work, prefix, args.dpi)
        else:
            lines = [[s.strip(), None] for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
            items = [dict(id=prefix + "t1", number=None, lines=lines)]
        for item in items:
            item.update(file=path.name)
            pages.append(item)
            if not item["lines"]:
                print(item["id"], "无文本层，需查看页图，原句待核实")
            (work / (item["id"] + ".txt")).write_text(
                "\n".join(x[0] for x in item["lines"]), encoding="utf-8")
    require(pages, "没有可读页面")
    dump(dict(key=hashes[0], hashes=hashes, pages=pages), work / "index.json")
    unit = {k: "" for k in FIELDS}
    unit.update(id="U1", figure="", page="", box=None, route=[], trail=[], dialogue=[], terms=[],
                caption={}, body={}, method={}, extra=[])
    dump(dict(title="", citation="", question="", gaps=[], units=[unit]), work / "guide.json")
    print(f"{len(pages)} 个来源页或文本文件。请审阅页图并编辑 {work / 'guide.json'}")


def normalize(s):
    return "".join(unicodedata.normalize("NFC", s).split())


def locate(lines, quote):
    """Only a unique match can generate a highlight. Retain PDF line boundaries."""
    needle = normalize(quote)
    if not needle:
        return []
    parts = [normalize(x[0]) for x in lines]
    text = "".join(parts)
    start = text.find(needle)
    if start < 0 or text.find(needle, start + 1) >= 0:
        return []
    pos, hits = 0, []
    for i, part in enumerate(parts):
        end = pos + len(part)
        if pos < start + len(needle) and end > start and part:
            hits.append(i)
        pos = end
    return hits


def string(value, ctx):
    require(isinstance(value, str), f"{ctx} 应为字符串")
    return value.strip()


def strings(values, ctx):
    require(isinstance(values, list), f"{ctx} 应为数组")
    return [string(v, ctx) or PENDING for v in values]


def validate(data, pages):
    require(isinstance(data, dict), "guide.json 顶层应为对象")
    issues = strings(data.get("gaps", []), "gaps")
    for k in ("title", "citation", "question"):
        data[k] = string(data.get(k, ""), k) or PENDING
        if PENDING in data[k]:
            issues.append(f"{LABELS[k]}待核实")
    units = data.get("units")
    require(isinstance(units, list) and units, "至少需要一个精读单元")
    seen = set()
    for u in units:
        require(isinstance(u, dict), "精读单元应为对象")
        uid = string(u.get("id"), "id")
        require(uid and uid not in seen, f"单元 id 为空或重复 {uid}")
        seen.add(uid)
        u["figure"] = string(u.get("figure", ""), f"{uid}.figure")
        todo = []
        for k in FIELDS:
            u[k] = string(u.get(k, ""), f"{uid}.{k}") or PENDING
            if PENDING in u[k] and k != "transfer":
                todo.append(LABELS[k])
        for k in ("route", "trail"):
            u[k] = strings(u.get(k, []), f"{uid}.{k}")
            if not u[k] or any(PENDING in x for x in u[k]):
                todo.append(LABELS[k])
        for k in ("terms", "dialogue"):
            pairs = u.get(k, [])
            require(isinstance(pairs, list), f"{uid}.{k} 应为数组")
            u[k] = [strings(pair, f"{uid}.{k}") for pair in pairs]
            require(all(len(pair) == 2 for pair in u[k]), f"{uid}.{k} 请使用二元组")
        pid = string(u.get("page", ""), f"{uid}.page")
        require(not pid or pid in pages, f"{uid} 不存在的图页 {pid}")
        u["page"] = pid
        box = u.get("box")
        require(type(u.get("textOnly", False)) is bool, f"{uid}.textOnly 应为布尔值")
        if box is not None:
            require(pid and pages[pid].get("size") and isinstance(box, list) and len(box) == 4
                    and all(type(x) in (int, float) for x in box)
                    and 0 <= box[0] < box[2] <= 100 and 0 <= box[1] < box[3] <= 100,
                    f"{uid} 需要有效 PDF 图页及百分比坐标 [左,上,右,下]")
        elif not u.get("textOnly", False):
            todo.append("图像范围")
        if u.get("textOnly"):
            require(not pid and box is None, f"{uid} 文本单元请将 page 留空、box 设为 null")
        for role, name in ROLES.items():
            raw = u.get(role, [])
            items = raw if isinstance(raw, list) else [raw]
            refs = []
            for ref in items:
                require(isinstance(ref, dict), f"{uid}.{role} 需要来源对象或对象数组")
                if not ref:
                    continue
                page, quote, zh = [string(ref.get(k, ""), f"{uid}.{role}.{k}")
                                   for k in ("page", "quote", "zh")]
                require(not page or page in pages, f"{uid}.{role} 不存在的来源页 {page}")
                hits = locate(pages[page]["lines"], quote) if page else []
                if not hits:
                    todo.append(name + "原句未唯一匹配")
                elif not zh or PENDING in zh:
                    todo.append(name + "译意")
                if page and not pages[page]["number"]:
                    todo.append(name + "页码")
                refs.append(dict(page=page, quote=quote if hits else "", hits=hits,
                                 zh=zh if hits and zh else PENDING))
            u[role] = refs
            if not refs and role != "extra" and not (role == "caption" and u.get("textOnly")):
                todo.append(name)
        u["todo"] = list(dict.fromkeys(todo))
        if todo:
            issues.append(uid + " · " + "、".join(u["todo"]))
    data["gaps"] = issues


def build(args):
    work = args.work
    idx, data = read(work / "index.json"), read(work / "guide.json")
    pages = {p["id"]: p for p in idx["pages"]}
    validate(data, pages)
    print(f"{len(data['units'])} 个单元，{len(pages)} 个来源页或文本文件")
    for issue in data["gaps"]:
        print("待核实", issue)
    if args.check:
        return
    out = args.output or work / "reader.html"
    require(out.suffix.lower() == ".html", "输出文件需要 .html 后缀")
    require(args.replace or not out.exists(), f"{out} 已存在，确认后用 --replace 更新")
    for pid, page in pages.items():
        require(re.fullmatch(r"d\d+[pt]\d+", pid), "无效来源标识")
        if page.get("size"):
            page["image"] = base64.b64encode((work / (pid + ".jpg")).read_bytes()).decode("ascii")
    data.update(pages=pages, key=idx["key"])
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (ASSETS / "reader.html").read_text(encoding="utf-8")
    require(template.count("__GUIDE_JSON__") == 1, "模板缺少数据插槽")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template.replace("__GUIDE_JSON__", payload), encoding="utf-8")
    print(out.resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    prep = commands.add_parser("prepare")
    prep.add_argument("files", type=Path, nargs="+")
    prep.add_argument("--work", type=Path, required=True)
    prep.add_argument("--dpi", type=int, default=144)
    prep.set_defaults(run=prepare)
    render = commands.add_parser("build")
    render.add_argument("work", type=Path)
    render.add_argument("-o", "--output", type=Path)
    render.add_argument("--check", action="store_true")
    render.add_argument("--replace", action="store_true")
    render.set_defaults(run=build)
    args = parser.parse_args()
    try:
        args.run(args)
    except (ValueError, OSError, RuntimeError, KeyError, ImportError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
