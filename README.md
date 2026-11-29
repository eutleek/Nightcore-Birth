# Nightcore Birth

单机版 Nightcore 音乐转换工具。上传一首你有权处理的音乐，自动完成分析、变速变调、响度处理与质检，按源文件内容量导出 FLAC 或 MP3，并附带处理报告。**全程文件不出本机**，不上传、不联网、不需要账号。

---

## 特性

- **变速变调**：Rubber Band 高质量引擎（tempo 与 pitch 独立控制）或 FFmpeg asetrate 引擎；速度 1.05–1.50×，支持独立半音微调（±12）
- **响度处理**：两遍 `loudnorm` 精准归一化，按平台预设（Apple −16 / Spotify −14 / Amazon −13 / 播客 −18 / EBU R128 −23 LUFS），真峰值可调
- **参考反推**：上传别人的 Nightcore 成品，反向变速 + FFT 互相关自动反推倍率与半音，一键填入参数
- **分析辅助**：响度、真峰值、LRA、削波检测、BPM 估计、48 段频谱对比
- **A-B 同步试听**：以原版为基准的单一时间轴，播放器自动校准，可单独听原版
- **批量串行**：多首任务排队处理，避免多路 FFmpeg 抢 CPU
- **NCM 解码**：网易云 `.ncm` 文件自动解码为 MP3 后再处理
- **质检返工**：时长/削波/可解码性检查，不通过时自动降速重渲，最多三次
- **导出策略**：按源的编码代数与高频特征自动选 FLAC 或 ≥256 kbps MP3（v20 起，v22 加入高频断崖判定，避免把母带偏暗的真无损误判成假无损），不复制中间 WAV（v21 起）
- **本地任务管理**：`state.json` 持久化历史任务，重启恢复；按保留天数清理旧任务

---

## 快速开始

### Windows

```bat
:: 1. 安装 Python 3.13（https://www.python.org/downloads/）
:: 2. 进入项目根目录
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

:: 3. 双击启动
nightcore_agent\start_nightcore.bat
```

浏览器打开 `http://127.0.0.1:8765/`。启动器会自动打开页面，服务只绑定 `127.0.0.1`。

### 其他平台

服务主体是纯 Python 标准库，可在 macOS / Linux 上运行，但 `start_nightcore.bat` 是 Windows 批处理，需改用命令行启动：

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python nightcore_agent/server.py 8765 --no-browser
```

> 页面内的目录浏览器在 Windows 上体验最好；其他平台可直接粘贴绝对路径到「输出文件夹」输入框。

### 验证变速引擎

```bash
# Windows
.\.venv\Scripts\python.exe -c "import imageio_ffmpeg,subprocess as s;p=imageio_ffmpeg.get_ffmpeg_exe();print(p);print('rubberband' in s.run([p,'-filters'],capture_output=True,text=True).stdout)"
```

输出 `True` 表示 Rubber Band 引擎可用。FFmpeg 由 `imageio-ffmpeg` 包自带，无需单独安装系统 FFmpeg；若输出 `False`，说明该构建缺少 `librubberband`，请在参数页改用 asetrate 引擎，或设置环境变量 `IMAGEIO_FFMPEG_EXE` 指向带该滤镜的 FFmpeg。

---

## 使用流程

1. **上传**：拖放或选择音频（MP3 / FLAC / WAV / NCM，上限 300 MB）
2. **参数**：速度预设、引擎、半音微调、响度标准、真峰值、导出格式
3. **转换**：点击「开始转换」，进度条实时更新
4. **试听与分析**：A-B 同步播放、频谱对比、BPM、处理报告
5. **成品**：到「输出文件夹」取 FLAC/MP3 与报告；可在页面内更改输出目录

页面顶部有 6 个页签：转换、参考匹配、转换参数、分析与试听、批量、任务。卡片序号按使用顺序排列。

---

## 参数一览

| 参数 | 默认 | 说明 |
|---|---|---|
| 速度 | 1.15× | 预设：1.10 轻度 / 1.15 柔和 / 1.18 经典 / 1.20 褪色 / 1.28 原始模板 / 1.35 经典标准 |
| 音高 | 联动 | 12·log2(1.15) ≈ +2.42 半音；可叠加独立半音微调 |
| 引擎 | Rubber Band | 备选 asetrate |
| 响度 | −16 LUFS | Apple 标准；可选 Spotify / Amazon / 播客 / EBU R128 |
| 真峰值 | −1.5 dBTP | 可调 −6 … −0.5 |
| 导出格式 | 自动 | 无损且带宽 ≥17.5 kHz、无 ≥18 dB 高频断崖出 FLAC，否则出 ≥256 kbps MP3；可强制 |
| FLAC 压缩级别 | 5 | 可选 0 / 8 / 12 |

Nightcore 没有正式国际标准，只有风格约定：原始挪威二人组模板约加速 25–30%（160–180 BPM），维基百科现代定义约 35%（≈ +5 半音）。响度则有真正的国际标准（ITU-R BS.1770 / EBU R128）。

---

## 项目结构

```
.
├─ nightcore_agent/
│  ├─ core.py              分析 / 变速变调 / 响度 / 质检 / 导出 / 索引 / 清理
│  ├─ server.py            HTTP 服务 + 全部前端（HTML 内嵌于模块字符串）
│  ├─ start_nightcore.bat  Windows 双击启动器
│  ├─ compare/             实测案例报告（原版音频不入库）
│  ├─ 项目调研_借鉴点.md   同类项目 Suncore / Stayput 的分析
│  ├─ state.json           任务索引（运行时生成，已忽略）
│  ├─ settings.json        输出文件夹设置（运行时生成，已忽略）
│  ├─ uploads/             上传原件（运行时生成，已忽略）
│  └─ results/             中间件与成品（运行时生成，已忽略）
├─ requirements.txt        Python 依赖
├─ DEVELOPMENT.md          完整开发档案：管线、接口、版本记录、已知限制
└─ README.md               本文件
```

---

## 技术栈

- Python 3.13，运行时只用标准库 `http.server` / `threading` / `subprocess` / `json`
- NumPy（BPM、频谱、互相关）、mutagen（音频标签）、ncmdump（NCM 解码）
- FFmpeg 由 `imageio-ffmpeg` 提供（gyan.dev essentials 构建，含 `librubberband`）
- 前端：单文件 HTML + 原生 JS + SVG，无框架、无构建步骤

---

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/upload` | 上传原文件，返回 `job_id` |
| POST | `/api/reference` | 上传参考音频，返回 `ref_id` |
| POST | `/api/match` | 反推参考音频倍率 |
| POST | `/api/process` | 提交单曲转换 |
| POST | `/api/batch` | 批量转换 |
| GET | `/api/status?job=` | 任务状态与报告 |
| GET | `/api/batch_status?id=` | 批次进度 |
| GET | `/api/spectrum?job=` | 原版与成品频谱 |
| GET | `/original/{job}` | 原版音频 |
| GET | `/export/{job}/{kind}` | 输出文件夹成品下载 |
| POST | `/api/cleanup` | 清理旧任务 |
| GET | `/api/exportdir` / POST | 读取 / 设置输出文件夹 |
| GET | `/api/fs/list?path=` | 目录浏览 |
| POST | `/api/openfolder` / `/api/openfile` | 打开文件夹 / 成品 |
| GET | `/ffmpeg-check` | FFmpeg 可用性诊断 |

完整接口与参数说明见 `DEVELOPMENT.md`。

---

## 已知限制

1. BPM 估计是节拍近似，对弱节奏或变速电子乐可能给出倍频/半频，仅作参考。
2. Rubber Band 依赖 FFmpeg 构建；缺少 `librubberband` 时需切换引擎（见上方自检命令）。
3. `state.json` 无上限，长期使用建议定期点「清理旧任务」。
4. 批次进度只在内存，重启后批次视图失效（单任务记录仍在）。
5. 单进程串行：长音频渲染期间 Web 仍可响应，但同一时刻只处理一首，没有取消入口。
6. 无鉴权：只绑 `127.0.0.1`，**不要改成 `0.0.0.0` 直接暴露到网络**。
7. 任务目录内保留完整 WAV 中间件供质检与试听，4 分钟约 42 MB，靠「清理旧任务」回收。
8. MP3 输出必然多一代有损；256 kbps 下限把密集段落的零差压到 −31 dB 左右，但严格来说不是零损失。

---

## 许可

本项目采用 [MIT License](LICENSE)，可自由使用、复制、修改、合并、发布、分发、再许可和/或销售本软件，但须保留版权声明与许可声明。软件按「原样」提供，不作任何明示或暗示的担保。

> 本项目仅供处理你有权使用的音频文件。请勿用于未经授权的版权音乐。
