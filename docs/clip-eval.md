# ClipDirector 选段与重剪实测

这次希望回答两个问题。只听解说能否找到要剪的镜头？用户要求改动中间部分时，开头和结尾有没有被意外重做？

[实际请求](../evaluation/requests.json)　·　[每一步的选段和导出记录](../evaluation/predictions.json)　·　[分组统计](../evaluation/summary.json)　·　[后评分参考区间](../evaluation/targets.json)

## 先打开成片

在项目目录里打开 `runs/clip-eval/tracewise-fusion/v1/export.mp4`，再打开相邻的 `v2/export.mp4`。第一版展示实验结果、操作过程、评测数据。第二版要求将中间换成商品接口的报错分析。每个版本目录都保留了 `timeline.json`、`captions.srt`、`render.json`、`frames.json` 和 `audit.json`。在 `render.json` 里查 `hit` 就能知道哪些片段直接从缓存取出。

这里单独对照选段算法。脚本把相同的自然语言查询交给检索器，确定性地拼接候选，复用工作台的时间线、锁定和渲染函数。两轮对话另由剪辑 Agent 规划，由模型发起工具调用。**下面的命中率衡量检索与约束选段，不能当作自由对话任务成功率。**

## 录的是什么

| 本地素材 | 画面来源 | 录制方式 |
| --- | --- | --- |
| `tracewise.mp4` | TraceWise 离线工作台。切换告警、点选服务、打开上下文对照和处置记录 | Chrome 实际操作录屏 |
| `sciq.mp4` | SciQ 问答离线报告。切文档池、选策略、切证据视图、拖检索预算 | Chrome 实际操作录屏 |
| `build.mp4` | BuildLab 构建终端。模拟依赖下载超时、回滚、流水线和测试报告 | 合成 UI，模拟数值 |

三个文件位于 `runs/clip-inputs/`。每条 60 秒，1280 × 720，H.264 和 AAC。录屏用隔离浏览器打开本机静态页面，按预设步骤操作，以约 5 帧/秒按墙钟采集，再编码为 25 fps。真实页面展示历史结果，本次录屏没有重新触发训练、故障注入或线上请求。画面上方是章节标题，全部解说由本机 Microsoft Huihui Desktop 合成。这里没有使用真人麦克风口播或私人桌面素材。

录制脚本放在 [tools/capture_demo.cjs](../tools/capture_demo.cjs)，SciQ 和合成终端配置分别见 [capture_sciq.cjs](../tools/capture_sciq.cjs) 与 [capture_build.cjs](../tools/capture_build.cjs)。**录制脚本只负责生成 MP4。** 建索引时只传 MP4，字幕来自 faster-whisper-small 的中文识别，画面描述来自 Qwen3-VL-2B-Instruct 对窗口中点截图的推理。录制台词、章节脚本和评分区间均未传给模型或检索器。

## 一次对照怎样跑

1. 每条片子有六个 10 秒窗口。第一个任务需要三个目标，组成一条 30 秒成片。后续三个任务分别给一个新目标，复用上一版并锁定首尾。三条素材共 12 个任务、18 个目标，三种方法总共导出 36 次。
2. 固定时间切片先选开头、中间、末尾三个等长窗口，再按时间顺序选其余窗口。ASR 组只按转写打分。融合组同时用转写和视觉文本，按查询中相邻两个字符的覆盖率排序，两边都命中的词有小幅加分。查询同分保留时间顺序。三组都用同一份机器字幕，缓存各自隔离。
3. 记录排序第一名和实际选段。首剪不重复选段，替换时排除当前时间线占用的三个窗口，允许复用更早版本的片段。`predict` 完成后再运行 `score`，只有评分读取人工参考区间。候选与参考的时间交并比至少 0.5 算命中，本组等长且互不重叠，因此等价于命中同一窗口。
4. [studio_render.py](../studio_render.py) 复用 FFmpeg 渲染，每次导出完整解码、核验双流和 750 帧。二次编辑对首尾 500 帧逐帧比较解码摘要，并核对这两段的缓存键。时长误差取封装时长与 30 秒的绝对差。耗时含检索、时间线更新和渲染，排除一次性建索引、模型启动及导出后的验收。首剪和第二轮均为同类素材单次实测的均值，受机器并发负载影响。
5. 字幕分两层核验。第一层逐条比较导出的 SRT 与按所选窗口裁剪、重映射后的原 ASR 时间戳和文本。第二层用 FFmpeg `silencedetect=n=-40dB:d=0.30` 找出每段实际口播的首尾，测量首条字幕开始和末条字幕结束的平均绝对偏差。该指标适合这里的单人讲解和句间停顿，不能替代逐字人工听校。

## 实测结果

| 画面 | 选段方式 | 原始首位命中 | 实际入选命中 | 导出并解码 | 锁定违规帧 / 检查帧 | 重剪缓存命中 | 首剪 / 第二轮平均秒数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 工作台录屏 | 固定时间 | 4/12 | 4/12 | 8/8 | 0/3000 | 12/18 | 1.982 / 0.652 |
| 工作台录屏 | ASR | 12/12 | 12/12 | 8/8 | 0/3000 | 12/18 | 3.356 / 0.932 |
| 工作台录屏 | ASR + VLM | 12/12 | 12/12 | 8/8 | 0/3000 | 12/18 | 3.125 / 1.188 |
| 合成终端 | 固定时间 | 1/6 | 1/6 | 4/4 | 0/1500 | 6/9 | 2.039 / 0.634 |
| 合成终端 | ASR | 6/6 | 6/6 | 4/4 | 0/1500 | 6/9 | 1.681 / 0.629 |
| 合成终端 | ASR + VLM | 6/6 | 6/6 | 4/4 | 0/1500 | 6/9 | 1.708 / 0.694 |

| 画面 | 选段方式 | 平均绝对时长误差 | SRT 严格重映射一致 | 口播边界平均 / 最大绝对偏差 |
| --- | --- | ---: | ---: | ---: |
| 工作台录屏 | 固定时间 | 21 ms | 8/8 | 288.2 / 493 ms |
| 工作台录屏 | ASR 或 ASR + VLM，分别统计 | 21 ms | 各 8/8 | 各 279.9 / 493 ms |
| 合成终端 | 固定时间 | 21 ms | 4/4 | 263.6 / 494 ms |
| 合成终端 | ASR 或 ASR + VLM，分别统计 | 21 ms | 各 4/4 | 各 276.2 / 494 ms |

**融合在这组主任务中没有增加命中数。** 每个主题完整落在一个窗口，屏幕有章节标题，解说也直接点明主题。即使 Whisper 把“拓扑”写成“脱铺”，把“报错”写成“爆错”，其他词已足够命中。这个受控样本不能代表无标题、噪声大或跨窗口的真实长录屏。语音识别有同音字错误，部分字幕提前出现。以上全部使用原始机器转写，没有人工改词。

共 36 次导出，27 次重剪对比 13,500 帧锁定区，未发现改动。27 次重剪中的 81 个片段有 54 个直接命中缓存。每轮都保留两段再换一段，因而 66.7% 是这些任务结构下的复用结果。首剪和二次耗时均受 CPU 负载影响，不能用这些单次时间断言某种检索方法更快。原始索引记录的一次性处理时间分别为 TraceWise 25.043 秒、SciQ 25.287 秒、BuildLab 24.762 秒。

### 单独看视觉检索，删掉解说后还能找到吗

主实验完成后又做了一次**仅检索的静音模拟**。运行 `& .\.repro\studio\Scripts\python.exe clip_silent.py`。脚本复用上述查询、参考区间和冻结的视觉描述，只保留窗口 ID、时间与视觉文本，清空每个候选的 ASR 文本。预测完毕再校验文件哈希并评分。没有重跑 VLM、Agent 决策或导出，不能把这组结果并入 36 次导出。[代码](../clip_silent.py)　·　[原始命中记录](../evaluation/silent-retrieval.json)

| 静音模拟 | VLM 单路首位命中 | 排除已占用窗口后 | 当轮新增目标全部命中的请求 |
| --- | ---: | ---: | ---: |
| 工作台录屏 | 11/12 | 11/12 | 7/8 |
| 合成终端 | 6/6 | 6/6 | 4/4 |

漏掉的查询是“点击服务依赖拓扑的操作过程”。第 5 秒采到的图里有服务拓扑，但视觉描述只总结了磁盘异常和面板数字。三个别的窗口只匹配了“服务”一词，分值都只有 0.0833，按时间顺序把上下文对照排到了第一。单帧容易漏掉持续时间很短的交互动作，这里可以从口播中补足。

### 视觉信息在哪些时候有用

读过输出后又试了三个只在画面里出现的词，作为定位问题的例子，**不追加进上面的统计**。同一条命令将 `--mode asr` 换成 `--mode fusion` 即可比较。

| 录屏内可见文字 | 只检索口播时的最高分 | 融合检索第一名 | 原始模型输出 |
| --- | ---: | --- | --- |
| `productcatalogservice` | 0 | 30–40 秒，1.0 | [TraceWise 索引](../evaluation/tracewise.index.json) |
| `GRPO 闭卷` | 0 | 40–50 秒，1.0 | [SciQ 索引](../evaluation/sciq.index.json) |
| `npm-cache` | 0 | 50–60 秒，1.0 | [BuildLab 索引](../evaluation/build.index.json) |

这里的 1.0 表示查询字符组合在候选文本中全部出现。它是排序分值，含双模态加分时可超过 1。分值为零代表没有匹配文本，列表仍可能按照时间先后显示候选。

```powershell
$python = '.\.repro\studio\Scripts\python.exe'
& $python studio.py find runs/clip-inputs/build.mp4 runs/clip-build "npm-cache" --mode asr
& $python studio.py find runs/clip-inputs/build.mp4 runs/clip-build "npm-cache" --mode fusion
```

## 正式的两轮 Agent 成片怎样验收

这批对照配套的成片位于 `runs/clip-tracewise/v1/` 和 `v2/`，与上述单独比较检索器的成片分开。这里每版检查 9 条 SRT，抽看 9 帧，并对两版视频解码逐帧比较，对音频按 AAC 包时间戳和 SHA-256 比较。[独立核验记录](../evaluation/official-audit.json)

| 成片区间 | 第一版 | 第二版 | 画面与讲解核对 |
| --- | --- | --- | --- |
| 0–10 秒 | 实验结果 | 锁定 | Base、SFT、GRPO 首位命中依次为 15、6、13 例，字幕准确概括先降后升 |
| 10–20 秒 | 切换左侧告警，点击服务依赖图 | 商品接口报错及恢复 | 首版可以看到拓扑和焦点变化，改版的状态码依次为 200、500、200 |
| 20–30 秒 | 策略消融 | 锁定 | 画面四行的工具调用次数均为 48，字幕一致 |

两版各有 750 帧，视频流 30.000 秒，AAC 流 30.021333 秒。按 0 起始帧号，只有 250–499 帧变化。每版 1,410 个 AAC 包，其中 385 个有差异，均在中段。锁定区的压缩音频包一致，整条解码成浮点 PCM 后不能声称锁定区每个采样点逐位相等。

正式版按人工复核纠正“脱铺”“爆错”等同音字，保留了原 ASR 时间戳。字幕与原转写的时间映射一致，第一句相对实际发声会提前约 0.45–0.47 秒。重剪后中段还沿用了原片的“最后看程序报错分析”，上下句衔接稍显生硬。以上正式版校字不参与三组检索打分。

## 如何复核

在项目根目录运行。已有本地 `runs/clip-*/index.json` 时可以直接执行下方评测。先给输出选一个全新目录，程序会拒绝覆盖既有实验。

```powershell
$python = '.\.repro\studio\Scripts\python.exe'
& $python -m unittest evaluation.test_clip_eval
& $python clip_eval.py predict runs/clip-eval-recheck
& $python clip_eval.py score runs/clip-eval-recheck
Get-Content -Encoding UTF8 runs/clip-eval-recheck/summary.json
```

只复核统计时，`evaluation/` 已保存全部预测和打分文件，可以用 `& $python clip_eval.py score evaluation` 从预测重新计算，不调用模型。原始媒体不在 Git 提交范围内。如果从零开始，先按 README 准备本地模型和依赖，再运行以下命令。重新录制会受浏览器渲染时机和工作台版本影响，不保证字节一致。

```powershell
$python = '.\.repro\studio\Scripts\python.exe'
foreach ($name in @('tracewise', 'sciq', 'build')) {
    node tools/capture_demo.cjs $name runs/replay/clip-inputs
    & $python studio.py index "runs/replay/clip-inputs/$name.mp4" "runs/replay/clip-$name"
}
& $python clip_eval.py predict runs/replay/exports --runs runs/replay
& $python clip_eval.py score runs/replay/exports
```

录制用 Windows、Node.js 24、Chrome、系统中文语音以及 FFmpeg / FFprobe。可通过环境变量 `CHROME_EXE` 指定 Chrome 路径。TraceWise 和 SciQ 依赖同级的 `aiops-rca-agent/docs/tracewise.html` 与 `agentic-search-rl/docs/sciq.html`。如果只准备了 ClipDirector，可单独重录 `build` 调试索引和渲染，完整三路对照需要三条素材。
