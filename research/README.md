# SCAR Operator Lab · 运算发现实验室

[中文研究报告](operators/README.md) · [只读接口与复验](operators/接口示例.md) · [Source](operators/scar_ops.py) · [Evidence](operators/evidence/) · [Apache-2.0](../LICENSE)

**Can experience help an agent decide what to test next?** Stages 35–43 explore how to discover small programs from observations, reuse them under explicit assumptions and withdraw them when their supporting evidence changes. This research prototype runs separately from the SCAR editing tools. It does not update model weights or grant write access.

**经验能不能帮 AI 选出下一次最值得做的实验？** 第 35—43 阶段研究如何从观测中提取小程序、在明确条件下复用，并在依据失效后撤回。研究原型独立于主仓库的编辑工具，不修改模型权重，也不授予写入权限。

## Try it offline · 离线体验

Download and extract the repository. Open [the interactive lab](operators/SCAR认知运算实验台.html) locally. In the second panel, compare rounds 4, 30, 74 and 76 to follow one operator over time.

下载并解压仓库，在本地浏览器中打开上方实验台。切换三个输入条件，再到第二栏查看第 4、30、74、76 轮，观察同一条运算怎样入库、退出、重新取得资格并被调用。

From the repository root, use Python 3.11 with the standard library. 从仓库根目录运行，使用 Python 3.11 标准库即可。

```sh
cd research/operators
python -B -S scar_ops.py
python -B -S verify_all.py
```

The verifier checks file hashes, recorded observations and scores. Add `--full` to recompute strategies from saved inputs. Neither mode calls a model or the original applications. Collecting new observations requires external projects and model assets described in the interface notes.

复验会检查文件摘要、保存的观测和评分。加 `--full` 可从保存的输入重算策略。两种方式都不会调用原应用或模型。重新采集数据另需接口文档列出的外部项目与模型资源。

## A controlled comparison · 受控对照

Across 144 synthetic tasks with 64 decisions each, the learner could ask up to 16 questions per task and defer unresolved decisions. The two strategies differed in how they selected questions.

144 个合成任务，每个任务有 64 项判断，最多查询 16 次，证据不足可以暂缓。两组采用不同的选问策略。

| Strategy / 选问策略 | Correct / 正确 | Wrong / 错误 | Deferred / 暂缓 |
|---|---:|---:|---:|
| No prior library / 不用旧库 | 3,453 | 0 | 5,763 |
| Library guides queries / 旧库指导选问 | 5,859 | 0 | 3,357 |

[Recorded results](operators/evidence/evolution.json) · [Experiment code](operators/evolve39.py)

Each task assumes two three-input Boolean functions combined by a binary function. The comparison excludes prior discovery costs. It measures coverage under a query budget. In a [separate timing test](operators/evidence/dispatch.json), cheap local functions ran faster in a direct batch.

实验预设六个输入可以分成两组三输入布尔函数，再用二元函数组合。上表只衡量固定查询预算下的覆盖率，未计入前期发现成本。另一次计时中，廉价本地函数直接批量调用更快。开放环境下的任意规律发现和真实业务长期收益仍待验证。
