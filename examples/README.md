# 本地试用 · SCAR

所有命令从解压后的 SCAR 目录运行。需要 Python 3.10 或以上版本。没有单文件包时，将 `python scar.pyz` 换成 `python -m reference.cli`。想先看效果，可以直接打开[离线演示](../demo/scar-lab.html)。

## 1. 改一个切点，检查整条影响链

```sh
python scar.pyz review examples/timeline.json --changes examples/shorten.json --verify
```

[timeline.json](timeline.json) 有三镜。[shorten.json](shorten.json) 只要求把 open 的时长改成 100 帧。返回的第一个记录是判定摘要。`wouldAccept:false` 表示这次提案会被拒绝。接下来的三个记录指出提示音超出 20 帧、标题超出 10 帧、相位相差 60 度。`2:alternative` 包含一份保留原要求的调整建议，已经再次校验全部 8 条规则。

本例中 首镜 的时长单位是帧，运动速度单位是度每帧。声音开始帧加上素材长度除以播放倍率，再加尾音帧数，得到实际结束帧。`through` 用于声明允许延续到哪一镜。`reset` 用于声明新一镜刻意重置转盘。版式只有在显式指定 `changeLayout` 时才要求改变。

时间轴提案使用局部字段，如 `{"open":{"frames":100}}`。镜头顺序、归属、类型或规则意图发生变化时，应重新编译整个基线。不要直接把任意工程 JSON 当成这个时间轴格式。

## 2. 读真实字幕文件

```sh
python scar.pyz review examples/captions.srt --cuts examples/cuts.json --verify
```

[captions.srt](captions.srt) 是 UTF-8 编码的标准编号字幕。[cuts.json](cuts.json) 的切点以整数毫秒表示。第一条字幕恰好结束，第三条明确允许跨越 C。第二条超过 B 切点 400 毫秒，建议把结束时间移到 5,000 毫秒。

要检查自己的文件，另存一份切点清单并替换两个输入路径。例如 `{"cuts":{"A":2500,"B":5000},"allow":[["cue:3","B"]]}` 表示只允许第三条跨越 B。命令不会改字幕。若已知的跨镜例外由编辑决定，请在清单里显式标出。

## 3. 检查两份文件的数值是否仍然一致

使用一个新的本地测试索引。它会保存文件投影，勿分享含私人资料的数据库。

```sh
python scar.pyz index trial.scar.db sync --add parts examples/parts.csv --add card examples/card.json
python scar.pyz linked trial.scar.db examples/linked.json --add parts examples/parts-next.csv --add card examples/card.json
python scar.pyz linked trial.scar.db examples/linked.json --add parts examples/parts-next.csv --add card examples/card-next.json
```

- 第一步建立基线。SKU007 的数量和单价分别为 3、20，展示值为 60。
- 第二步预演换行并调整单价。系统按商品编号重新定位。计算结果变为 63，展示文件仍是 60，`eligible:false`。
- 第三步把修改后的展示文件一起纳入，`eligible:true`。两次预演都不会改变数据库。

要把合格的新投影写入索引，可在第三条命令末尾加 `--commit` 并传入该次返回的 `receipt`。提交前会再次校验。源文件、规则或项目版本已变时，需重新预演。这个入口只提交数据库以内的投影，不能替用户保存原生工程。

## 4. 接 AI 工具

```sh
python scar.pyz agent examples/timeline.json --project
```

每行输入一个 JSON 对象。先试 `{"op":"describe"}`，复制返回的 `source` 值用于后续请求的 `expect`。以下各行的 HASH 需换成该值。

```json
{"op":"read","ids":["open"],"expect":"HASH"}
{"op":"context","ids":["ring"],"expect":"HASH"}
{"op":"explain","id":"end/ring","expect":"HASH"}
{"op":"preview","changes":{"open":{"frames":100}},"expect":"HASH"}
```

这里只能读取和预演。`next` 非空时，将其原样放入下一次同参数请求的 `cursor`。若返回 `fragment`，按偏移拼接所有片段再解析。拒绝或预演本身不会改变真实工程。

## 5. 在 Python 中长期保存

安装发行包中的 wheel 文件后，可运行下列代码。源码用户将 `scar_local` 换成 `reference`。

```python
from scar_local import Journal

with Journal.create("demo-journal.scar.db", {"point": {"x": 12}}) as doc:
    view = doc.select({"x": {"id": "point", "path": ["x"]}})
    patch = {"x": {"set": 40}}
    if doc.preview_fields("agent:a", view, patch)["ok"]:
        doc.write_fields("agent:a", view, patch)

with Journal("demo-journal.scar.db") as doc:
    assert doc.state()["elements"]["point"]["x"] == 40
    doc.undo()
    assert doc.state()["elements"]["point"]["x"] == 12
```

`Journal.create` 只新建，文件存在时会拒绝覆盖。重开后请重新领取视图。日志中包含完整被拒提案，按私有数据保存。身份、授权和文件访问范围由接入方控制。
