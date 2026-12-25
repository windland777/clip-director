# ClipDirector 依赖、素材与实验记录

## 主程序

在本工作区实现窗口索引、双模态打分、按位置组织证据、候选约束、本地工具执行、版本与锁、字幕映射、缓存、导出验收、回放与本机工作台。运行时通过 OpenCV 读取帧，通过 OpenAI Python 客户端访问本机 llama.cpp 的兼容端点。主程序不从相邻项目导入 Python 模块，无须外部仓库或付费 API。

- [Qwen3-VL-2B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/tree/52d6c8ffea26cc873ac5ad116f8631268d7eb503) 用 Q4_K_M 权重和 Q8_0 视觉投影。[llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13602) 使用 Windows Vulkan 构建。
- [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120) 在 CPU 转写，OpenCC 转简体。模型与程序的下载地址和校验值保存在 [资源脚本](runtime/assets.py)。[Python 依赖](requirements.txt) 不含本地模型。
- [FFmpeg 与 ffprobe](https://ffmpeg.org/) 用于音频提取、视频编码、拼接、解码与验收。字体使用本机微软雅黑。未将字体、模型或外部二进制打包到源码中。

## 素材与可追溯性

两条浏览器实录展示同工作区 TraceWise、SciQ 的实验回放，一条 BuildLab 模拟终端。中文讲解由本机 Microsoft Huihui Desktop 合成。录制脚本在 tools 下。人工参考区间仅用于评分。[错字表](docs/tracewise-caption-review.json) 按素材摘要限定，在选段后才应用。原始转写和校对成片分开保存。回答问题时请区分检索对照、历史会话和本机独立复跑。

[VideoCutGPT](https://github.com/mmjwxbc/VideoCutGPT/tree/950d1eb7f60b892b35c46ece23eec1948b43a603) 的工具运行时与抽帧函数曾用于联调及历史记录，未将其源码打包进主程序。独立检出、版权声明和相关实验均保留，未将其声明为自行编写。另参考 [MakeMyClip/editor](https://github.com/MakeMyClip/editor/tree/c1873ff7c2737f5a90311c73d1d63085acde40b4) 的转写驱动剪辑思路。完整来源记录、联调入口、标签样例和独立演示输出归档在工作区 output/archives/ClipDirector。历史运行数据在 runs 下，独立双轮实测在 runs/clip-studio。
