# 参考文献探查（RefSweeper）

中文 | [English](README.en.md)

RefSweeper 1.0 是一款参考文献探查技能。**直接粘贴参考文献列表**或**上传题录文件**即可开始探查，无需提供引用论文的 DOI。也可以**提供已发表论文的 DOI**，由 RefSweeper 提取该文的参考文献。

RefSweeper 逐条查找撤稿、更正、关注声明、科研诚信标记和公开讨论，默认生成 Markdown 报告。报告按原编号列出证据和未能确认的条目。若能查到引用段落，还会说明疑点是否涉及实际使用的软件、方法或数据。见 [Nature 引文探查示例](#nature-引文探查示例)。

## 注意事项

- **标记不等于造假。** 标记仅表示文献中存在需要核实的异常，可能源于笔误、数据整理错误或图像误用，也可能是误报。是否存在错误或学术不端，应由作者、期刊和所在机构认定。
- **标记仍需重视。** 引用被标记的文献前，应查阅标记的具体内容、作者的回应和期刊的处理情况，并判断所引用的结论是否依赖存在疑问的图表或数据。
- **标记不构成删除引用的充分理由。** 是否保留、更换或加以说明，由作者根据核实结果决定。
- **"未发现记录"不表示文献不存在问题。** 所用名单仅覆盖少部分文献。
- **“未能探查”表示信息不足**，须人工确认。

## 安装

可将下面的提示词发给 agent。

```text
请安装 RefSweeper skill（https://github.com/Cloufield/refsweeper）。将整个仓库放在你的技能目录下，文件夹命名为 refsweeper。如果已经安装，请保留本地修改并检查更新。用安装后的脚本路径运行 python3 refsweeper.py --version，再确认技能列表中能找到 refsweeper。
```

运行环境为 Python 3.9 或更高版本，无第三方依赖，无需 API key。

**已在本地克隆仓库的 Codex 用户**可以在仓库根目录运行以下命令（macOS / Linux）。只需安装一次，链接会随本地仓库更新。若目标已存在，请先检查现有安装，避免重复。

```bash
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
test -e "$skills/refsweeper" || ln -s "$PWD" "$skills/refsweeper"
```

在 Codex CLI 中输入 `/skills`，确认列表里有 `refsweeper`。如果找不到，检查链接是否指向包含 `SKILL.md` 和 `refsweeper.py` 的目录，再重启 Codex。详见 [Codex 技能说明](https://developers.openai.com/codex/skills/)。

## 使用

在 Codex 中用 `$refsweeper` 调用技能。可以直接粘贴整份列表或其中几条。建议每条文献占一行，保留原编号。没有 DOI 的条目也可以提交，请尽量保留题名、作者、年份和期刊。

```text
$refsweeper 请只探查下面两条参考文献，保留原编号，分别列出正式通知和第三方标记。
[57] van der Weide RH et al. Hi-C analyses with GENOVA: a case study with cohesin variants. NAR Genom Bioinform. 2021. doi:10.1093/nargab/lqab040
[58] Rao SSP et al. A 3D Map of the Human Genome at Kilobase Resolution Reveals Principles of Chromatin Looping. Cell. 2014.
```

如果手头有题录文件或已发表论文的 DOI，也可以选用下面的提示词。

```text
$refsweeper 请探查 refs.bib 中的文献，列出撤稿、更正、标记和未能探查的条目。
$refsweeper 请探查 Nature 论文 10.1038/s41586-026-11418-2 的全部参考文献，按原编号区分正式通知与第三方标记，并说明对引用的影响。
$refsweeper 请单独复核第 57 条 GENOVA 论文（10.1093/nargab/lqab040），对照补充图和图注，列出已核实的事实与仍待确认的问题。
```

对已发表文献，skill 默认探查六个来源，再通过搜索引擎补查 PubPeer。对未发表稿件，向额外网站发送 DOI 或题录前先征得同意。

## Nature 引文探查示例

从 Oldenkamp 等的 [Cohesion establishment by CTCF and MCM3](https://www.nature.com/articles/s41586-026-11418-2) 出发，逐条核对期刊原文的 **82 条参考文献**。以下为 2026 年 12 月 29 日的探查报告节选。来源持续更新，重新探查时结果可能变化。

**第 57 条有第三方标记。** [Audit Science 第 13736 号记录](https://audit.science/finding/13736)指出，[GENOVA 论文](https://doi.org/10.1093/nargab/lqab040)补充图 S1D 和 S3B 的蓝线代表不同实验，形状却高度相似。该记录仅经来源方 AI 复核，发布于 Nature 论文上线之后。

**证据复核。** 从[补充文件](https://pmc-oa-opendata.s3.amazonaws.com/PMC8140737.1/lqab040_supplemental_files.zip)的 PDF 中提取两条蓝线，每条有 74 个绘图顶点。分别将每条曲线的横、纵坐标按各自范围缩放至 0–1，按绘制顺序逐点比较，纵坐标最大绝对差为纵向跨度的 **0.00371%**。这项比较只能说明图形相似，尚未追溯原始数据和制图脚本，无法据此判断成因。

**引用影响。** [Nature 论文的方法部分](https://www.nature.com/articles/s41586-026-11418-2#Methods)引用 GENOVA 软件生成 APA 和 ATA 汇总图。所查段落未见直接使用上述两条曲线的数据，也没有证据表明软件计算有误。现有证据不足以建议删除该引用。

| 自动探查分类 | 条数 | 原编号与复核结果 |
|---|---:|---|
| 撤稿或撤回 | 0 | 已查范围内未发现 |
| 更正或勘误 | 3 | [49](https://www.nature.com/articles/s41586-026-11436-0) 涉及试剂信息。[58](https://doi.org/10.1016/j.cell.2015.07.024) 未取得勘误正文，影响待核实。[75](https://pmc.ncbi.nlm.nih.gov/articles/PMC10646546/) 涉及结构模型和图 EV4G，同一通知按 DOI 合并 |
| 第三方标记 | 1 | 第 57 条，见上文 |
| 未能探查 | 1 | 第 82 条为 Crossref 未收录的软件。另经 [DataCite](https://api.datacite.org/dois/10.5281/zenodo.23890855) 确认版本 v1.1.0 与项目记录的关系 |
| 已查范围内未发现记录 | 77 | 其余条目 |

脚本自动探查六个来源。原图比对、引用段落核对、软件版本确认和 PubPeer 站外搜索由 agent 另行完成。82 个 DOI 均已检索，第 57 条另按题名补查，未找到可确认的 PubPeer 匹配。搜索引擎可能漏收讨论。

## 查看报告

脚本默认在当前目录保存 Markdown 自动探查报告，并在终端显示全文。中文报告名为 `探查报告.md`，英文为 `report.md`。重名时自动加 `-2`、`-3` 等后缀。用 `-o -` 只打印，或用 `-o 文件` 指定保存路径。

报告先列结论和原编号，再分列正式通知、第三方线索、证据链接和未探查项。skill 在自动探查后查阅通知和作者回应，将实际复核结果写入报告。只需结构化数据时显式加 `--format json`，自动化调用也可使用该选项。

## 参考文献命令行用法

已有列表时，用 `--file` 读取文件，或用 `--file -` 从标准输入逐行读取。只有需要从 Crossref 提取某篇论文的参考文献时才使用 `--doi`。其他论文若有独立编号的补充文献表，请分别提取后用 `--file` 探查并保留各表编号。

```bash
python3 refsweeper.py --file - < refs.txt             # 从标准输入读取，每行一条
python3 refsweeper.py --file refs.bib --all --science-audit --lang zh  # 六个来源，保留全部条目及搜索链接
python3 refsweeper.py --file refs.bib --match-titles  # 对无 DOI 的条目按题录检索
python3 refsweeper.py --doi 10.1038/s41586-026-11418-2 --all --science-audit --refresh --lang zh  # 提取 Nature 论文的参考文献
echo '10.1093/nargab/lqab040' | python3 refsweeper.py --file - --all --science-audit --refresh --lang zh  # 直接探查第 57 条
python3 refsweeper.py --file refs.bib --lang zh      # 默认保存探查报告.md
python3 refsweeper.py --file refs.bib --format json  # 仅向标准输出写入 JSON
```

| 选项 | 说明 |
|---|---|
| `--doi`、`--file` | 查文献时二选一。支持的文件格式：`.bib`、`.ris`、`.nbib`、`.json`（CSL 或 Paperpile）、`.txt`、`.docx`、`.md`、`.tex` |
| `--match-titles` | 对无 DOI 的条目，按题录在 Crossref 中检索。相应条目的题录文字将发送至 Crossref |
| `--science-audit` | 向 scienceaudit.ai 逐个发送去重后的 DOI，查询近 30 天的记录 |
| `--all` | JSON 列出全部条目，Markdown 为所有带 DOI 的条目提供搜索链接 |
| `--format json\|md` | 输出格式，默认为 `md` |
| `--lang en\|zh` | 报告和提示信息的语言，默认为 `en`。JSON 的字段名和代码不受影响 |
| `--refresh` | 每次重新下载已启用的名单（默认） |
| `--use-cache` | 快速复查时复用获取不足 24 小时的名单，缓存缺失或过期时重新下载。按 DOI 查询的来源仍会联网 |
| `-o 文件` | 指定文件（覆盖同名文件），打印路径或 JSON 摘要。用 `-o -` 仅打印全文 |

对于 `.docx`、`.md` 和 `.tex` 文件，仅识别标注了 DOI 的文献。`.txt` 文件中的"参考文献"标题行会自动跳过。不支持 PDF，须先将参考文献提取为 `.txt` 文件，每行一条。

## 可选的 JSON 导出

以下用 1.0 版的输出格式展示 Nature 示例的完整统计，以及第 49、57 条和 Audit Science 的部分字段。PubPeer 由 agent 在自动探查后另行检索，脚本的 `not_queried` 仍列出该来源。

```json
{
 "schema_version": 1, "tool": "refsweeper", "version": "1.0",
 "ok": true, "complete": true, "checked_at": "2026-12-29T21:53:10+09:00",
 "input": {"type": "doi", "value": "10.1038/s41586-026-11418-2", "title": "Cohesion establishment by CTCF and MCM3"},
 "summary": {"total": 82, "retracted": 0, "notice": 3, "flagged": 1, "unchecked": 1, "none": 77, "with_flag": 1, "with_ai_flag": 1},
 "results": [
   {
     "index": 49, "status": "notice", "doi": "10.1038/s41586-026-10695-1",
     "updates": [{"type": "correction", "doi": "10.1038/s41586-026-11436-0", "date": "2026-11-19", "applies_to": "10.1038/s41586-026-10695-1"}],
     "flags": [], "reason": null
   },
   {
     "index": 57, "status": "flagged", "doi": "10.1093/nargab/lqab040",
     "title": "Hi-C analyses with GENOVA: a case study with cohesin variants",
     "doi_matched_by_title": false, "updates": [], "reason": null,
     "flags": [{"source": "audit", "review": "ai", "matched_by": "doi",
                "url": "https://audit.science/finding/13736", "flagged_doi": "10.1093/nargab/lqab040"}]
   }
 ],
 "sources": [{"id": "audit", "name": "Audit Science", "ok": true, "stale": false,
              "retrieval": "downloaded", "retrieved_at": "2026-12-29T21:52:03+09:00", "hits": 1}],
 "not_queried": ["PubPeer"],
 "warnings": []
}
```

### 条目状态

| `status` | 含义 |
|---|---|
| `retracted` | 已撤稿 |
| `notice` | 有更正或关注声明 |
| `flagged` | 有标记或公开讨论，待核实 |
| `unchecked` | 未能探查。`reason` 为 `no_doi`、`not_in_crossref` 或 `crossref_unavailable` |
| `none` | 未发现记录 |

每个条目仅归入一种状态，按上表顺序取首个符合者。已撤稿或已更正的条目也可能带有 `flags`，全部命中标记或公开讨论的条目数见 `with_flag`。`with_ai_flag` 仅统计 Blacklight Science、Metascience Observatory 和 Audit Science 命中的条目。两者都按条目去重。

### 主要字段

- `sources[].retrieval` 记录获取状态。`downloaded` 为本次下载，`cached` 为复用缓存，`fallback` 为刷新失败后使用旧缓存，`live` 为在线查询，`partial` 为部分查询失败，`failed` 为获取失败。
- `papers` 表示本次载入的文献数。`queried` 为成功查询的 DOI 数，Crossref 的 `matched_dois` 为其中有收录记录的 DOI 数。
- `sources[].hits` 为各名单或搜索来源命中的条目数。同一篇可能出现在多个来源，不能直接相加。
- `complete` 表示本次启用的自动查询是否正常完成。`not_queried` 列出脚本未查的来源。Science Audit 的 `queried` 为成功查询的 DOI 数，`failed_dois` 列出失败或中止的 DOI。没有 DOI 时跳过该来源。
- `pubpeer_search_url` 为搜索引擎链接，`pubpeer_url` 为站内人工检索链接。生成链接不会发起搜索。

- `updates[].applies_to`：撤稿或更正所针对的文献。引用预印本时，程序会同时探查其正式发表版本，此时该字段与 `doi` 不同。
- `flags[].review`：`human` 表示经人工复核；`ai` 表示仅经 AI 复核；`unspecified` 表示来源未说明。
- `flags[].matched_by`：匹配方式。`doi` 表示 DOI 一致；`related_doi` 表示引用与标记分别对应同一文献的预印本和正式版本；`title` 表示在本地按题目匹配，须人工确认。
- 无 DOI 的条目仍会按题目与名单比对，但无法确认撤稿状态，`reason` 保持为 `no_doi`。

### 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 探查完成 |
| 1 | 无法执行。默认向标准错误输出提示，JSON 模式返回 `ok: false` 和 `error` |
| 2 | 命令参数错误，输出格式同上 |
| 3 | 部分数据源获取失败，`complete` 为 `false`，结果不得视为未发现记录 |

## 数据源

报告按来源列出获取状态、获取时间、实际载入的去重文献数和命中数。按 DOI 查询的来源列出本次查询量，无法据此推算全站收录量。获取时间以本机下载或查询时间为准，上游可能另有发布日期。

### 已接入

| 来源 | 内容 | 复核情况 | 获取方式 | 数据许可 |
|---|---|---|---|---|
| [Crossref](https://www.crossref.org/)（含 [Retraction Watch](https://gitlab.com/crossref/retraction-watch-data)） | 撤稿、更正、关注声明 | 由期刊或 Retraction Watch 登记 | 公开 API，每秒 1 次请求 | 参见 Crossref 的说明 |
| [Blacklight Science](https://blacklight.science/posts/papers-report-rng-data/) | 与随机数生成器输出一致的数据 | 未说明是否经人工复核 | CSV 文件 | 未见说明 |
| [Metascience Observatory](https://metascienceobservatory.org/scaling-forensic-metascience/findings) | 同上 | 逐条注明，多数仅经 AI 复核 | 网页内嵌数据 | 未见说明 |
| [Audit Science](https://audit.science/) | 图像、数据、统计和试剂方面的异常；每篇文献仅取首条记录 | 经 AI 复核。网站标注为 confirmed，但不属于人工认定 | 网站自用的分页接口 | 代码采用 [MIT](https://github.com/marcusbuffett/science-audit) 许可；名单未见说明 |
| [Paper Flags](https://paperflags.vercel.app/developers) | 精选条目及历史撤稿记录，部分与 Crossref 重叠 | 需核对原始通知 | 公开目录和压缩归档，本地比对 | 未见说明 |
| [Science Audit](https://scienceaudit.ai/) | 近 30 天的公开讨论 | 需人工核实 | `--science-audit` 搜索并核对详情页 DOI | 未见说明 |

### PubPeer 站外搜索

按 [PubPeer 使用条款](https://pubpeer.com/terms)，脚本不抓取网站。skill 使用搜索引擎按 `site:pubpeer.com "DOI"` 补查，无 DOI 时使用公开论文标题。搜索引擎可能漏收，报告应分别说明实际搜索、命中和未查的条数。

名单在运行时下载至本地并进行比对，不纳入本仓库。在确认数据许可之前，请勿转发。

## 隐私

命令行默认只向 Crossref 发送 DOI。`--match-titles` 还会向 Crossref 发送无 DOI 条目的题录。`--science-audit` 会向 Science Audit 发送 DOI。站外搜索会把查询词发送给搜索引擎。脚本不上传稿件。

## 常见问题

**运行时间**
文献探查默认每次下载四份名单。快速复查可加 `--use-cache`。Science Audit 逐个查询，每个 DOI 至少预留 1 秒，命中后需另查详情。`--match-titles` 平均每条需要 4–8 秒。缓存位于 `~/.cache/refsweeper/`，可通过环境变量 `XDG_CACHE_HOME` 更改。

**名单刷新失败**
有可用缓存时，报告保留原获取时间并标明刷新失败。没有可用缓存时，该来源标为获取失败。两种情况均返回退出码 3，报告标为探查不完整。

**返回 `no_deposited_references`**
出版社未向 Crossref 提交该论文的参考文献，请改用 `--file`。

**条目数少于论文中的参考文献数**
部分出版社仅提交了部分参考文献。请将 `summary.total` 与论文的参考文献总数进行核对，如不一致，请改用 `--file`。

**退出码为 3**
请在 `sources` 中查看 `ok` 为 `false` 的来源，并稍后重试。如持续失败，可能是来源网站的页面结构已发生变化。

**arXiv 条目未能探查**
arXiv 的 DOI 不在 Crossref 登记。此类条目仍会与名单比对，但无法确认撤稿状态。

## 测试

```bash
python3 -m unittest discover tests
```

测试离线运行，不访问网络。

## 许可证

RefSweeper 的代码和文档采用 [MIT 许可证](LICENSE)。第三方数据和名单的使用与分发遵循各自来源的许可条款，详见[数据源](#数据源)。
