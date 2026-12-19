"""Offline integration test. The PDF, numbers and notes are fictional."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "skills" / "paper-close-reader" / "scripts" / "reader.py"
BODY = "The second segment took two minutes longer than the first."
CAP = "Figure 1. Travel time by segment, in minutes."
METHOD = "Time was measured once per segment with a stopwatch."


def make_files(folder):
    main, supp = folder / "样稿.pdf", folder / "附录.pdf"
    with pdf.open() as doc:
        p = doc.new_page(width=500, height=420)
        p.insert_text((40, 32), "FICTIONAL STUDY   /   Two segments on a walking route", fontsize=14)
        p.insert_text((40, 62), BODY)
        p.insert_text((40, 108), "Fig. 1     Walking time (min)", fontsize=14)
        p.draw_line((100, 160), (100, 300))
        p.draw_line((100, 300), (410, 300))
        for y, label, value in [(180, "A", 4), (250, "B", 6)]:
            p.insert_text((67, y + 15), label, fontsize=16)
            p.draw_rect((100, y - 8, 100 + value * 42, y + 24), color=None,
                        fill=(.08, .41, .39) if label == "A" else (.84, .49, .25))
            p.insert_text((108 + value * 42, y + 13), str(value), fontsize=15)
        for n in range(0, 8, 2):
            p.insert_text((96 + n * 42, 320), str(n), fontsize=12)
        p2 = doc.new_page()
        p2.insert_text((45, 80), CAP)
        p2.insert_text((45, 120), "Duplicate. Duplicate.")
        doc.save(main)
    with pdf.open() as doc:
        p = doc.new_page()
        p.insert_text((40, 72), METHOD)
        doc.save(supp)
    return main, supp


def run(*args, error=False):
    result = subprocess.run([sys.executable, "-X", "utf8", CLI, *args],
                            capture_output=True, encoding="utf-8")
    assert bool(result.returncode) == error, result.stderr + result.stdout
    return result.stdout + result.stderr


def payload(path):
    html = path.read_text(encoding="utf-8")
    return json.loads(html.split('id="payload">', 1)[1].split("</script>", 1)[0])


def example():
    return dict(
        title="两段步行路线的用时比较", citation="虚构教学样稿 · 仅供功能验证，非真实研究",
        question="第二段走得更久，能说明走得更慢吗？", gaps=[],
        units=[dict(
            id="Fig. 1", stage="从计时到比较", question="两段路分别走了几分钟？",
            kind="横向条形图", technique="秒表计时", page="d1p1", box=[6, 19, 88, 80],
            axes="横轴从零起，以分钟计。纵向两行分别是 A 段和 B 段。",
            marks="条形长度表示用时，末端数字给出分钟数。",
            route=["确认横轴从 0 开始。", "读 A 和 B 末端的数字。", "用 B 减去 A，检查单位。"],
            observation="图 1 标出 A 段 4 分钟、B 段 6 分钟。正文报告第二段多用 2 分钟。",
            interpretation="这次计时中，B 段用时更长。", limit="没有距离数据，无法由用时判断速度。",
            stats="附录第 1 页写明每段仅测一次，无法估计重复测量的波动。",
            trail=["将路线分为两段。", "各用秒表记录一次。", "按分钟绘制条形。"],
            caption=dict(page="d1p2", quote=CAP, zh="图 1　分段用时，单位为分钟。"),
            body=dict(page="d1p1", quote=BODY, zh="第二段比第一段多用两分钟。"),
            method=dict(page="d2p1", quote=METHOD, zh="用秒表对每一段各计时一次。"),
            dialogue=[["哪一段用时更长？", "看条形末端。B 段是 6 分钟，比 A 段多 2 分钟。"],
                      ["能判断哪一段走得更快吗？", "还需要每段距离。"]],
            terms=[["segment", "路线中的一段"]], test="B 段多用几分钟？",
            answer="图 1 中 6 减 4，得到 2 分钟。", transfer="若两段距离不同，怎样比较步行速度？")])


def test(folder):
    main, supp = make_files(folder)
    work = folder / "精读"
    run("prepare", main, supp, "--work", work)
    run("prepare", main, "--work", work, error=True)
    guide, output = work / "guide.json", work / "reader.html"
    data = example()
    u = data["units"][0]

    def write():
        guide.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    write()
    run("build", work)
    d = payload(output)
    assert not d["gaps"] and len(d["pages"]) == 3
    a = d["units"][0]
    for k, text in [("caption", CAP), ("method", METHOD), ("body", BODY)]:
        r = a[k][0]
        assert d["pages"][r["page"]]["lines"][r["hits"][0]][0] == text
    run("build", work, error=True)
    for field, bad in [("page", "d2p3"), ("box", [0, 0, 110, 80])]:
        old, u[field] = u[field], bad
        write()
        run("build", work, "--check", error=True)
        u[field] = old
    data["units"].append(u)
    write()
    run("build", work, "--check", error=True)
    data["units"].pop()
    u["body"]["quote"] = "fabricated"
    u["caption"]["quote"] = "Duplicate."
    u["method"] = {}
    u["question"] = "</script><script>throw 1</script>"
    write()
    run("build", work, "--replace")
    d = payload(output)
    a = d["units"][0]
    assert d["gaps"] and not a["body"][0]["quote"] and not a["caption"][0]["hits"]
    assert a["body"][0]["zh"] == "待核实" and not a["method"]
    assert "<script>throw" not in output.read_text(encoding="utf-8")
    txt = folder / "text.md"
    txt.write_text("Line one.\nLine two.", encoding="utf-8")
    tw = folder / "text"
    run("prepare", txt, "--work", tw)
    guide = tw / "guide.json"
    data = dict(units=[dict(id="T", textOnly=True, body=dict(
        page="d1t1", quote="Line one. Line two.", zh="两行"))])
    write()
    run("build", tw)
    item = payload(tw / "reader.html")["units"][0]
    assert item["body"][0]["hits"] == [0, 1] and "正文页码" in item["todo"]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))
    if "--demo" in sys.argv:
        folder = Path(tempfile.mkdtemp(prefix="demo-", dir=ROOT))
        work = folder / "精读"
        run("prepare", *make_files(folder), "--work", work)
        (work / "guide.json").write_text(json.dumps(example(), ensure_ascii=False, indent=2), encoding="utf-8")
        run("build", work)
        print(work / "reader.html")
    print("PASS")
