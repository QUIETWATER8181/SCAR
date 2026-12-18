# SCAR · 状态收敛与残留

[打开离线演示](demo/scar-lab.html) · [从实例开始](examples/README.md) · [实验数据与反例](BENCHMARK.md) · [English](README.md) · [运算发现实验与复验](research/)

SCAR 面向把 AI 接进现有工具的开发者。它把三个问题连起来处理。

1. **AI 需要读多少？** 可以只取一个表格单元格、一层图形里的坐标、一个画面区域或某个时间窗。工程原文保留在本地。
2. **这次修改的依据还有效吗？** 宿主记录读过的元素和它们的依赖。拟写入时检查版本、归属和尚未保存的人工修改。拒绝的提案也有记录。
3. **改完会影响什么？** 在同一组规则下比较当前状态和候选状态，区分新增、加重、解决和丧失检查依据。只有涉及的字段发生变化，才需要重算对应规则。

## 先花一分钟试用

解压发行包，双击 `demo/scar-lab.html`，不用安装软件。拖动切点，对照原始提案和调整建议。页面使用本地检查器生成并逐项复核的状态，不连接模型，也不写工程。

要自己运行检查，使用 Python 3.10 或更高版本。发行包根目录提供单文件工具。

```sh
python scar.pyz --help
python scar.pyz review examples/timeline.json --changes examples/shorten.json --verify
python scar.pyz review examples/captions.srt --cuts examples/cuts.json
python scar.pyz project-demo
```

从源码运行时，将 `python scar.pyz` 换成 `python -m reference.cli`。核心功能只用 Python 标准库。办公文件、OCR 和媒体适配器的额外依赖见[格式表](README.md#read-coverage)和[依赖清单](requirements-optional.txt)。

## 一次提案如何通过检查

示例工程有三镜。作者想将首镜从 120 帧缩到 100 帧。SCAR 追踪到标题字幕、提示音、环境声和转盘相位，只重算 8 条规则中的 4 条。

| 对象 | 发现 | 一份可复查的候选调整 |
|---|---|---|
| 标题字幕 | 到第 110 帧才结束 | 将时长从 96 帧缩到 86 帧 |
| 提示音 | 算上声音尾部后多出 20 帧 | 将起点从第 88 帧移到第 68 帧 |
| 环境声 | 明确允许延续到下一镜 | 保持原样 |
| 转盘 | 首镜末态与次镜起点相差 60° | 将次镜起始相位改到 300°，并把第三镜改到 120° |

调整方案保留了首镜 100 帧这个要求。只有同样的权限检查和全量规则都通过，才会给出这份备选。规则无法判断声音是否应该提前、字幕是否来得及读，最后由作者决定。

## 给 AI 少传一点数据

示例可以在源码目录运行。安装本地 wheel 后将导入名换成 `scar_local`。

```python
from reference import Document

doc = Document({
    "curve": {"label": {"x": 12}, "points": [[0, 1], [2, 3]], "sourceId": "data"},
    "data": {"scale": 2}
}, infer=True)

view = doc.select({"x": {"id": "curve", "path": ["label", "x"]}})
print(view.page())
changes = {"x": {"set": 40}}
print(doc.preview_fields("agent:layout", view, changes))
event = doc.write_fields("agent:layout", view, changes)
assert event["ok"]
```

宿主保留完整旧值，AI 只接收所选字段。若上游 data 或目标 curve 在这期间被修改，提交时仍会重新校验。宿主提交的是完整对象，未选字段保留。日志也包含完整提案，不应直接塞回模型上下文。

本地合成样例中，修改含 2,048 个点的曲线标签，三次请求及响应合计从 18,960 降到 507 个 token。只有标签的小对象则从 456 增至 497。已知目标、文件大小、工具调用次数和分词器都会影响结果。

## 接入路径

- **只读文件**　`read` 支持目录、检索、单条聚焦、精确读取、续读和投影差异。`region` 能读图片选区、PDF 指定页、视频指定时刻和音频活动区间。OCR 需要显式启用。
- **反复检索**　`index` 把显式提供的文件存成一个 SQLite 项目快照，刷新时跳过未变文件。`linked` 可以按业务键跨文件对照。只有提交到索引的操作受这个入口检查，原始文件保持不变。
- **核对依赖**　可用 `python scar.pyz schema examples/private-link.json` 列出可能藏有关联的字段。启用 `infer=True` 并指定 `literal_fields` 后，遇到未分类的字段先检查整份版本。宿主确认引用关系后再用 `link_fields` 登记，避免长期误拦无关修改。
- **连接模型**　`agent` 通过[只读 JSON Lines 接口](spec/agent-interface.md)提供可重复调用的工具。由宿主指定输入，模型不能更换路径、授予强制修改权限或直接写盘。
- **管理逻辑文档**　`Document` 适合内存集成，`Journal` 用 SQLite 保留提交、被拒提案、接管历史与撤销信息。可用 `preview` 或 `preview_fields` 预演。正式写入仍会重新判定。
- **JavaScript**　[独立 ES 模块](portable/README.md)支持显式依赖、直接规则、交接、撤销和预演。自动推导、公式、文件适配和持久化目前由 Python 版提供。

## 能证明什么

哈希能判断给定输入有没有改变。SCAR 进一步约定应检查哪些输入、如何处理内容相同但交接历史已变的情况，以及如何评估尚未写入的候选状态。依赖完整时，只关心数值新鲜度的任务也可以用一组简单的哈希检查。

要注意三条边界。其一，只有明确登记的字段和规则可以可靠推导。未知私有字段可能漏判，请声明 `link_fields`，或保守地使用全局版本检查。其二，图片颜色和 OCR、音频活动段都不等于完整语义理解。其三，宿主负责验证身份、保护本地缓存与日志、协调外部文件修改。SCAR 不保证跨文件原子写入。

## 复核与参与

```sh
python -m unittest discover -s tests -v
python -m reference.verify --steps 500 --benchmark 1000
python tools/compare_runtimes.py
```

[基础协议](spec/SCR-2.md) · [增量检查与持久化](spec/SCR-2-incremental.md) · [文件适配范围](spec/SCR-2-profiles.md) · [一致性用例](conformance/README.md) · [贡献说明](CONTRIBUTING.md)

欢迎提供可复现的反例。请写明原始状态、读取范围、谁先改变了哪些内容、下一笔提案和期望结果。项目使用 Apache-2.0 许可证。
