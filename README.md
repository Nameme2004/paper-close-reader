# paper-close-reader · 原文对照精读

给 Codex 一篇新论文和可用的补充材料，生成一份可直接用浏览器打开的中文精读网页。Codex 负责通读、核图和撰写解读。Python 脚本提取来源、核对引文位置并渲染离线 HTML。网页无需服务器或在线模型。

[参考页拆解与取舍](design.md) · [Skill 入口](skills/paper-close-reader/SKILL.md) · [标注格式](skills/paper-close-reader/references/annotation.md) · [GitHub 同步](#github-同步)

## 安装

Windows 下在项目根目录打开 PowerShell。需要 Python 3.10+。首次读取 PDF 时需要支持 `import pymupdf` 的 PyMuPDF。TXT 或 Markdown 不需要附加库。

```powershell
Set-Location -LiteralPath 'D:\应用下载\codex\paper-close-reader'
$env:PYTHONUTF8 = '1'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
python -c "import pymupdf; print(pymupdf.VersionBind)"
```

若提示找不到模块，可用 `python -m pip install "PyMuPDF>=1.24"`。使用虚拟环境时，在 Codex 任务中指定能导入 pymupdf 的 Python 路径。

推荐把 **skills 下面的 paper-close-reader 子目录**连接到本机技能目录。这样以后更新本地源码就能同时更新安装版本。仅在没有同名安装时执行，保持项目路径稳定。

```powershell
$base = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skills = Join-Path $base 'skills'
New-Item -ItemType Directory -Path $skills -Force | Out-Null
$src = (Resolve-Path '.\skills\paper-close-reader').Path
$dest = Join-Path $skills 'paper-close-reader'
if (Test-Path -LiteralPath $dest) { throw "已存在同名安装，请先核对 $dest" }
New-Item -ItemType Junction -Path $dest -Target $src
Get-Item -LiteralPath (Join-Path $dest 'SKILL.md')
```

若文件系统不支持目录联接，可把上面创建 Junction 的那一行换成 `Copy-Item -LiteralPath $src -Destination $dest -Recurse`。复制方式需要在每次更新后重新同步技能文件，注意先比对自己的改动。重新打开 Codex 或新建会话，检查能否选择 `$paper-close-reader`。也可暂不安装，直接在任务里给出本项目中 SKILL.md 的绝对路径并要求按它执行。

## 使用

附上论文文件或给出可访问路径。例如在 Codex 里输入

> 请用 $paper-close-reader 处理附件中的论文和补充 PDF。按全文推理顺序覆盖主图、子图和补图。原图、图注、结果、方法分别给出来源页，区分观察、推断和局限，证据不足处标待核实。输出离线网页和可编辑目录到 D:\论文学习\本次精读。

也可限定范围，例如“只做图 2 和图 3，重点核对坐标、基线、样本量和图注”。用户只需提供文献。下方命令用于了解或调试流程。

```powershell
$cli = '.\skills\paper-close-reader\scripts\reader.py'
python $cli prepare 'D:\论文学习\原文.pdf' 'D:\论文学习\附录.pdf' --work '.\work\study'
# 由 Codex 对照页图和原文填写 work\study\guide.json 后再构建
python $cli build '.\work\study' --check
python $cli build '.\work\study' -o '.\work\study\精读.html'
```

- prepare 只写新目录或空目录。每页导出 JPG、文本和定位索引。文件较大时可用 `--dpi 120` 减小页图，放大仍需能读清刻度。TXT/MD 以无页码文本处理。
- 修改标注后复用原目录并重新 build，明确要更新原有 HTML 时加 `--replace`。不要手改生成的 HTML。更换原文版本应重新提取、核图和核对标注。
- `--check` 遇到重复编号、错误页码或越界裁图会报错。可保留的材料缺口会列出“待核实”，仍可构建。唯一文本匹配无法证明翻译、统计解释或结论成立。扫描件无文本层时可回看页图，不会自动生成可检索的 OCR。
- HTML 内嵌全文页图、文本和讲解，可能较大。只在有权分享的范围内传递。笔记和进度保存在浏览器本地，建议导出 Markdown 备份。静态网页本身不发送数据。

## 基本验证

```powershell
python .\tests\smoke.py
python .\tests\smoke.py --demo
```

第一条在临时目录用虚构的步行用时样稿测试跨页图注、独立附录、错误页码、重复引文、缺失方法、裁图、转义、覆盖保护及无页码文本。预期末行是 `PASS`。第二条另生成一个独立的 demo-* 目录并打印网页路径。测试需要 PyMuPDF。

打开样稿，进入“逐图精读”，切换六步。原图应显示 A 段 4 分钟、B 段 6 分钟。点击图注应跳至样稿第 2 页，正文回到第 1 页，方法跳到附录第 1 页。检索 stopwatch，核对高亮。再写试讲笔记、选择自评、刷新并导出记录。浏览器禁用本地存储时，请在关闭前导出。

## GitHub 同步

当前交付是独立本地项目。**仓库归属、名称和可见性确认后**，才在自己的 GitHub 账户中选择或创建仓库。仓库仅存放 skill 源码、文档和虚构测试代码。请把论文、页图、用户笔记和输出物放在项目外或 work/ 中。提交前检查暂存区，.gitignore 只提供辅助保护。

对新建的空仓库，进入本项目根目录。以下为将来首次同步的命令，先把占位 URL 换成已确认的地址。若已有本地 Git 历史，跳过初始化并先检查 `git remote -v`。

```powershell
git init -b main
git add -- .gitignore README.md design.md skills/paper-close-reader tests/smoke.py
git diff --cached --stat
git diff --cached
git commit -m "Add offline paper close-reading skill"
git remote add origin https://github.com/OWNER/REPOSITORY.git
git push -u origin main
```

已有内容的远程仓库应先克隆到新的本地目录，再把上述源码和测试合入，保留已有文件与历史，按其分支约定提交。不要强推覆盖历史。若改用新克隆目录，安装路径也要指向该目录里的 skill。

日常修改前用 `git status` 核对当前分支和改动，工作区干净时用 `git pull --ff-only`。修改后运行测试，执行下列命令。若远端已更新导致推送被拒，先获取并检查双方改动，合并后重新测试。

```powershell
python .\tests\smoke.py
git add -- .gitignore README.md design.md skills/paper-close-reader tests/smoke.py
git diff --cached
git commit -m "Update reading guide and checks"
git push
```

从另一台机器更新本地技能时，在已克隆项目内执行 `git pull --ff-only`，检查变动并重跑测试，再新开 Codex 会话。目录联接读取的是本地工作树，尚未提交的改动也会生效。
