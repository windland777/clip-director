# ClipDirector｜面向技术演示的多模态视频剪辑 Agent

把一分钟项目录屏剪成半分钟。第一轮按“实验结果、操作过程、评测数据”重排，第二轮保留首尾，把操作替换成程序报错分析。用户交代内容，模型挑片段，程序负责时间线、字幕和成片验收。所有推理在本机完成。

[打开两轮回放](demo/index.html) · [系统设计](ARCHITECTURE.md) · [选段对照](docs/clip-eval.md) · [依赖与素材](SOURCES.md)

下载仓库后，用浏览器打开 demo/index.html 即可播放两轮成片，无需安装模型。

## 先看第 14 秒

先播[初剪](demo/v1/export.mp4)，再播[重剪](demo/v2/export.mp4)。源片顺序和成片顺序不同。以下是一次真实运行的结果，程序不预填这些区间。

| 成片 | 0 到 10 秒 | 10 到 20 秒 | 20 到 30 秒 | 耗时 |
|---|---|---|---|---|
| 初剪 | 结果 20–30 | 操作 0–10 | 评测 40–50 | 11.567 秒 |
| 重剪 | 同上 | 故障 50–60 | 同上 | 8.091 秒 |

本机对同一录屏建索引用了 23.479 秒，另计。以上两轮含启动模型、选段、渲染和核验，复用了索引。两版各 750 帧，重剪复用 2/3 个编码片段，锁定的 500 帧逐帧一致。[会话记录](demo/session.json) · [第二轮工具](demo/v2/tools.json) · [验收](demo/v2/audit.json)。撤销后把新指令改成模型训练，另一轮改选了 30–40 秒。

## 不跑模型，先动手

在当前文件夹打开 PowerShell。前两项各用已保存的索引和预测，第三项需要本机成片与验收文件。离线页面只回放，上传和编辑需要启动服务。

~~~powershell
$py = '.\.repro\studio\Scripts\python.exe'
& $py -X utf8 study.py search '程序报错分析'
& $py -X utf8 study.py score
& $py -X utf8 study.py compare
$src = 'runs/clip-inputs/tracewise.mp4'
& $py -X utf8 workbench.py serve $src runs/clip-studio
~~~

浏览器打开 http://127.0.0.1:8765 ，从示例新建会话或上传自己的素材。工作台只监听本机。用 Ctrl+C 停止。

## 用一条新录屏执行剪辑

Windows、Python 3.12、微软雅黑字体、FFmpeg 和 ffprobe 需可用。建索引用 faster-whisper-small CPU int8 和本地 Qwen3-VL-2B-Instruct Q4。视觉推理默认用 Vulkan，可设置 `$env:CLIP_VLM_CPU='1'`。文本选段在 CPU 上运行，端口 18089。以下安装步骤仅在新机器上需要。权重等大文件不随源码提供。

~~~powershell
py -3.12 -m venv .repro/studio
$py = '.\.repro\studio\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py -X utf8 runtime/assets.py --studio
~~~

在本机试同一录屏，可直接执行下列命令。其他录屏自行替换素材路径，删去校对表参数。也可把离线包里的 original.mp4 当素材。

~~~powershell
$py = '.\.repro\studio\Scripts\python.exe'
$src = 'runs/clip-inputs/tracewise.mp4'
$out = Join-Path runs ([guid]::NewGuid().ToString('N'))
& $py -X utf8 studio.py demo $src $out --corrections docs/tracewise-caption-review.json
& $py -X utf8 workbench.py build $src $out
Start-Process "$out/index.html"
~~~

自行下达指令时先用 `studio.py index`，然后两次 `studio.py edit`。每条命令依次传素材、同一会话目录和可选指令。撤销用 `studio.py undo`。仅支持单素材、三段各 10 秒、一次锁首尾换中段。完整演示至少需要四个完整时间窗和中文语音。静音视频可检索画面。

## 结果怎样解释

在两段浏览器录屏和一段模拟终端上，固定切片命中 5/18，仅语音和融合检索均为 18/18。12 项编辑任务乘三种检索方式共 36 次导出，全部可解码。该对照单测检索和工程链路，不估计对话模型成功率。口播由本机合成，原始转写与人工校对分开保存。检索不会读取校对表和评分区间。

~~~powershell
& $py -X utf8 -m unittest discover -s tests -q
& $py -X utf8 -m unittest discover -s evaluation -q
~~~
