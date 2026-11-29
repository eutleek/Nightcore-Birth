# Nightcore Birth — 开发档案

版本：v22（2026-11-29）
项目目录：`C:\Users\biaoj\WorkBuddy\2026-11-28-10-22-21`
运行入口：`nightcore_agent\start_nightcore.bat`（或 `.venv\Scripts\python.exe nightcore_agent\server.py 8765`）

---

## 一、项目概览

**定位**：单机版 Nightcore Birth（原名 Nightcore 转换工具）。上传一首自己有权处理的音乐，自动完成分析与变速变调、响度处理、质检，按源的内容量导出 FLAC 或 MP3 加处理报告，全程文件不出本机。

**能力边界**（v10 起）：

| 做 | 不做 |
|---|---|
| 单曲转换、批量串行转换 | 人声/伴奏分离、混音、母带重制 |
| 参考音频反推参数（复刻别人成品） | 音乐视频渲染（已于 v7 移除，见附录） |
| NCM（网易云）自动解码 | 账号、云端存储、多用户 |
| A-B 同步试听、频谱对比、BPM 估计 | 自动抓取网络音频 |
| 输出文件夹自定义（默认下载文件夹） | 跨设备同步、云盘直传 |

**技术栈**

- Python 3.13.14（`.venv`），运行时只用标准库 `http.server` / `threading` / `subprocess` / `json`
- 数值计算：NumPy 2.5.5（BPM、频谱、互相关）
- 音频处理：FFmpeg（通过 `imageio-ffmpeg` 定位，本机实际为 gyan.dev 9.0.2 essentials 构建，含 `libmp3lame` 与 `librubberband`）
- NCM 解码：`ncmdump` 0.1.1；音频标签：`mutagen` 1.48.1
- 前端：单文件 HTML + 原生 JS + SVG，无框架、无构建步骤

**启动**

```bat
nightcore_agent\start_nightcore.bat
```

等价的命令行：`python nightcore_agent\server.py 8765 --no-browser`。服务只绑定 `127.0.0.1`，默认端口 8765。

---

## 二、目录结构

```
2026-11-28-10-22-21\
├─ .venv\                     Python 3.13 虚拟环境
├─ requirements.txt           运行依赖（与 .venv 实测版本一致）
├─ DEVELOPMENT.md             本文件
├─ Nightcore_全文.txt         最初的需求方案（由 Nightcore.docx 提取）
├─ .workbuddy\memory\         每日工作记录
├─ _removed_video_20261128\   v7 移除的视频扩展存档（未删除，可随时恢复）
└─ nightcore_agent\
   ├─ core.py       1112 行   分析 / 变速变调 / 响度 / 质检 / 导出 / 索引 / 清理 / 目录浏览
   ├─ server.py     1072 行   HTTP 服务 + 全部前端（HTML 内嵌在模块字符串里）
   ├─ start_nightcore.bat     双击启动
   ├─ state.json             任务索引（运行时生成，可删，删后历史任务不再显示）
   ├─ settings.json          输出文件夹设置（运行时生成，删后回到默认下载文件夹）
   ├─ compare\               两个实测对比案例报告 + 对方成品 MP3
   ├─ 项目调研_借鉴点.md      Suncore / Stayput 两个同类项目的实现分析与借鉴排序
   ├─ uploads\               上传原文件（按 job_id 命名）
   └─ results\               每个任务的 WAV / FLAC / 报告
```

---

## 三、处理管线

### 阶段 1 · 上传

`POST /api/upload`，文件走 `application/octet-stream` + `X-File-Name` 头（URL 编码），上限 300 MB。落盘为 `uploads/{job_id}_{安全文件名}`，`safe_filename()` 去掉路径与非法字符。若扩展名是 `.ncm`，立刻用 `ncmdump` 解出 MP3，任务标记 `decoded_from_ncm`。

### 阶段 2 · 分析（`core.analyze`）

| 项 | 来源 |
|---|---|
| 有效性、时长、编码、采样率、声道 | `ffmpeg -i` 的 stderr，正则解析 `Duration` 与 `Stream ... Audio:` |
| 综合响度、真峰值、LRA、阈值 | `loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json` 扫一遍，取 `input_*` |
| 削波 | 真峰值 > 0 dBTP |
| BPM | `estimate_bpm()` |

`estimate_bpm()`：4 kHz 单声道取前 90 秒 → 25 ms 帧短时能量 → 正向差分得 onset 强度 → 归一化后自相关 → 在 50–200 BPM 对应 lag 区间找峰值 → 折叠到 80–160。纯音或无节拍返回 `None`。质检时用 `with_bpm=False` 省掉这一步。

### 阶段 3 · 变速变调（`_speed_chain`）

两个引擎，数学上互相独立：

```
ratio = 2^(extra_semitones/12)          # 额外半音的频率倍数
linked = (speed if pitch_link else 1) * ratio
```

- **Rubber Band（默认）**：`rubberband=tempo={speed}:pitch={linked}:transients=crisp`。tempo 与 pitch 分开控制，音质最接近 Stayput 的 WSOLA 思路。
- **FFmpeg asetrate（旧引擎）**：改采样率同时改音高与时长，再用 `atempo` 把时长补回目标速度。
  - 联动：`asetrate=sr*linked, aresample, atempo=1/ratio`
  - 保调：`asetrate=sr*ratio, aresample, atempo=speed/ratio`

### 阶段 4 · 响度与防爆音（`_render` / `_filter_chain`）

默认两遍 loudnorm：第一遍在**变速链之后**测量实测值（`measured_I/measured_TP/measured_LRA/measured_thresh/offset`），第二遍带实测值用 `linear=true` 精准归一化。

**关键约定**：两遍模式不再追加 `alimiter`。实测加上 limiter 会把 −16 LUFS 抬到 −14，破坏精准目标；单遍或关闭标准化时才用 `alimiter`（阈值按真峰值目标换算线性幅度）。测量失败自动降级为单遍。

输出先写 `pcm_s16le` WAV（采样率沿用原文件），作为渲染中间件供质检与试听；成品再由此转成 FLAC（`-c:a flac -compression_level N`，默认 5，可选 8 / 12 / 0）或 256 kbps 起的 MP3。WAV 不再复制到输出文件夹。

v20 起导出格式按「源的内容量与是否多一代有损」决定。v22 起判据是两个量一起看：高频上限 ≥17.5 kHz 且没有 18 dB 以上的断崖才出 FLAC，否则出 MP3（码率下限 256 kbps）。v14–v19 期间固定出 FLAC 加 WAV，v14 之前出 MP3；旧任务保留原有格式，前端与 `/export` 会按任务实际格式回退。

带宽检测（`detect_high_freq`）的实测依据：取最响的 25% 帧做平均功率谱，上限取最后一段高于峰值 65 dB 的位置；断崖取 5–20 kHz 上 200 Hz 切片、400 Hz 内最大陡降。校准数据——真无损与 mp3 320k 的陡降只有 2–5 dB，mp3 96k/128k/192k 转存的陡降是 47/42/43 dB。只用带宽会在两头出错：母带偏暗的真无损被峰值 −50 dB 的旧阈值判成 15.8 kHz（实际内容到 20.8 kHz），而 192k 转存能测出 18.6 kHz，光看带宽反而放行。

### 阶段 5 · 质检与返工（`_quality_check`）

判定项：

1. 输出可解码（再次跑 `analyze`）。
2. 时长比 `原时长 / 输出时长` 与设定速度的偏差 ≤ 0.08。
3. 真峰值 > −0.3 dBTP 判削波失败；高于目标 +1 dB 只记警告。

不通过时把速度下调 0.03 重渲，最多三次。三次仍不过 → 任务状态 `warning`，成品照样导出，报告写明 `REWORK（已重试 2 次）`。这样既不隐瞒问题，也不让用户拿不到文件。

### 阶段 6 · 导出

结果目录留一份固定名（`nightcore_version.wav/.flac/.mp3/nightcore_report.txt`），其中 WAV 只是中间件；成品与报告复制到**输出文件夹**，命名：

```
YYYYMMDD_原名_1.15x_+2.42半音.{flac|mp3,txt}
```

输出文件夹默认是用户主目录下的 `Downloads`，可在上传卡片里改：输入路径回车，或点「更改文件夹」打开页面内目录浏览器（`GET /api/fs/list` 逐层列子目录，从盘符进入，带桌面/下载/音乐/文档/图片快捷入口与「上一级」，选中后点「用这个文件夹」写回）。输入稍宽松：完整路径直接生效；`桌面\20261129`、`Desktop/20261129` 会映射到桌面同名目录；只写 `20261129` 这类名字时，按桌面 → 下载 → 用户主目录的顺序找已存在的目录。设置写入 `settings.json`，重启后保留；「恢复默认设置」只重置音频参数，不会动它。路径失效（移动硬盘拔掉）时自动退回默认下载文件夹。

`semitones` = 速度联动 + 额外微调（保调时联动为 0）。重名自动追加 `_2`、`_3`。文件名前缀始终是处理当天日期，跨天也不会重复。

---

## 四、辅助能力

**参考音频反推（`match_reference`）**：把对方的成品按候选倍率 `r ∈ [1.00, 1.50]`（步长 0.01）用 `asetrate=44100/r` 反向还原，与原版前 12 秒做 FFT 互相关，取归一化相关系数最高者。相关系数 ≥ 0.8 可信度高，≥ 0.5 认为可能同曲，低于 0.5 多半不是同一首歌。v19 用同一首歌合成 1.05 / 1.18 / 1.32 / 1.45 四档验证，反推全部命中，相关系数 0.978–1.000；旧上限 1.35 会把 1.4 以上的 Nightcore 卡在边界，是反推失败的常见原因。计算量约 51 次 FFmpeg 解码，耗时数十秒。

**批量（`start_batch`）**：单独线程串行调用 `_process`，避免多路 FFmpeg 抢 CPU；每个任务状态仍可单独查，批次状态走 `batch_status`。

**A-B 同步试听（v7 重写）**：见第六节。

**频谱对比（`spectrum_data`）**：22.05 kHz 单声道、4096 点 FFT、对数分 48 段（20 Hz–11 kHz），dB 归一化并截断 −80 dB 噪声底，前端画成双曲线 SVG（虚线原版、实线成品）。取样窗口 120 秒（v7 由 60 秒放宽）。

---

## 五、HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 主页面（HTML 内嵌于 server.py） |
| POST | `/api/upload` | 上传原文件，返回 `job_id` |
| POST | `/api/reference` | 上传参考音频，返回 `ref_id` |
| POST | `/api/match` | 反推参考音频倍率，结果写入任务 |
| POST | `/api/process` | 提交单曲转换（参数见下） |
| POST | `/api/batch` | 批量转换，返回 `batch_id` |
| GET | `/api/status?job=` | 任务状态、分析、报告、导出文件名 |
| GET | `/api/batch_status?id=` | 批次进度与各项状态 |
| GET | `/api/spectrum?job=` | 原版与成品的 48 段频谱 |
| POST | `/api/cleanup` | 按天数清理旧任务文件（v7 新增） |
| GET | `/api/exportdir` | 读取当前输出文件夹、默认值、是否默认 |
| POST | `/api/exportdir` | 设置输出文件夹（支持绝对路径或桌面/下载里的文件夹名，不存在会创建） |
| POST | `/api/exportdir/browse` | 旧版系统文件夹对话框，v10 起弃用（选中无响应），仅保留代码 |
| GET | `/api/fs/list?path=` | 列出某个文件夹下的子文件夹（path 为空返回盘符），供页面内选择器 |
| POST | `/api/openfolder` | 在资源管理器打开输出文件夹（body 可选 `path`，空则用当前设置） |
| POST | `/api/openfile` | 用默认程序打开某个任务的成品（`job` + `kind`，缺省 flac，缺失时依次退回 wav / mp3） |
| GET | `/file/{job}/{name}` | 结果目录内三个固定名文件 |
| GET | `/original/{job}` | 原版音频（A-B 的 A 轨） |
| GET | `/export/{job}/{kind}` | 输出文件夹成品下载，带 UTF-8 文件名（按任务自己的导出目录，不受后续更改影响）；`kind` 取 `flac/mp3/report`（旧任务还可能是 `wav`），缺失时按 `flac → mp3 → wav` 回退 |
| GET | `/ffmpeg-check` | FFmpeg 可用性与版本（诊断用） |

转换参数（`/api/process`、`/api/batch` 共用）：`speed`（1.05–1.5）、`pitch_link`、`normalize`、`two_pass`、`limit`、`tp_target`（−6…−0.5）、`lufs_target`（−23…−9）、`engine`（默认 `rubberband`，v7 修正）、`extra_semitones`（±12）、`flac_level`（0–12，默认 5）。

音频传输统一走 `_serve_audio`，支持 `Range` 分段（206 + `Content-Range`），大文件不再整读内存，播放器可拖动。

---

## 六、前端结构与 A-B 播放器

页面卡片顺序：① 上传 → ② 转换结果 → ③ 参考音频匹配 → ④ 转换参数 → ⑤ 原始分析 → ⑥ A-B 试听 → ⑦ 频谱 → ⑧ 报告 → ⑨ 批量 → ⑩ 任务与清理（v16 起序号按这个顺序重编，页面实际显示也按此排列）。前端状态全部在内存变量里，无本地存储依赖。

v14 起每张卡片带 `data-pane`，当前页的卡片加 `on` 类，其余 `display:none`；顶栏 `#tabBar` 每个 `.tab` 用同名 `data-pane` 对应，一个页签可对应多张卡（v16 的「分析与试听」就挂了分析、A-B、频谱、报告四张）。`setPane(name)` 负责切换并 `history.replaceState` 写 `#name`，加载时读 `location.hash` 直接落到对应页。

v16 的页签共 6 个：转换（上传 + 结果）、参考匹配、转换参数、分析与试听、批量、任务。结果卡跟着上传卡放在同一页，进度跑完往下就是成品；「分析与试听」带 `cond` 类，四张卡只要有一张不带 `hide` 就显示，靠 `syncTabs()` 统一判定，`resetResult()` 时收回并退回「转换」页。

**视觉与适配（v18）**

- 设计令牌集中在 `:root`：间距 `--s-1…--s-8`（4/8/12/16/20/24/32）按 8pt 网格、圆角 `--r-sm/md/lg`、阴影两级、语义色 `--ink/--muted/--line/--brand/--ok/--warn/--err`，正文对比度按 WCAG AA 选色（`--muted` 在纯白上约 5.5:1）。
- 字体栈按平台回退：`-apple-system`（macOS/iOS）→ `Segoe UI Variable`（Windows 11）→ `Inter/Roboto`（Linux/Android）→ `Noto Sans SC / PingFang SC / Microsoft YaHei`（中文字形）。
- 参数页改成网格：前两行各三列，第三行 `params-row-4` 用 `1.15fr .8fr 1fr 1fr`；≤860px 转两列，≤720px 单列。统计格统一 `min-height` 与垂直居中，同排卡片等高。
- 响应式与可用性：≤720px 页签自动换行、卡片内边距收窄、按钮与播放器加高到 44px；`viewport-fit=cover` 配 `env(safe-area-inset-*)`；`:focus-visible` 统一焦点环；`prefers-reduced-motion` 时关闭过渡。

上传卡片内另有一个「开始转换」按钮，与参数卡片里的按钮共用同一个 `startJob()` 和 `setStartEnabled()`：上传成功后两个按钮同时解锁，提交后同时禁用，进度条与提示文字在两处同步显示（`#bar` / `#topBar`、`#msg` / `#topMsg`），参数仍取参数卡片的当前值。

上传卡片里还有「输出文件夹」一行：文本框显示当前路径（可直接输入后回车保存），右侧「更改文件夹」打开页面内的目录选择框（此电脑/盘符 → 逐层进入，带桌面、下载、音乐、文档、图片快捷键与「上一级」），选中后点「用这个文件夹」生效；右侧另有「打开文件夹」，直接在当前输出目录里打开资源管理器，转换完找成品省一次手点。设置与转换参数完全分离，`resetParams` 不读取也不改写它；页面加载时用 `/api/exportdir` 回填。文件夹下面的「当前：…」提示行在 v12 隐藏，只在操作成功或失败时临时显示结果。

进度条下「处理完成 · 100%」右侧有「打开文件」：任务状态为 `done` / `warning` 时出现，`failed` 或重置时隐藏；点击走 `POST /api/openfile`，用系统默认播放器打开该任务的 FLAC 成品，没有 FLAC 的旧任务退回 mp3，再退回 wav。

参数卡片标题右侧有「恢复默认设置」：把预设、速度（1.15×）、引擎（Rubber Band）、额外半音（0）、真峰值（−1.5 dBTP）、响度标准（−16 LUFS）、码率（VBR）与四个开关全部改回页面初始值，同时刷新音高与峰值的显示文字，按钮短暂变为「已恢复」后复原。

**v7 修掉的播放按钮 bug（旧实现两个硬伤）**

1. 两条 `<audio controls>` 各自挂了 `play`/`pause` 监听，去调用对方的 `play()`/`pause()`，用一个同步布尔 `abSyncing` 防重入。事件是异步派发的，标志早已复位，于是 A 播→B 播→A 播……形成回环；用户点原生播放键时经常变成"点了没反应"或立刻被另一条轨道的 `pause` 打断。
2. 两条轨道都挂 `timeupdate`，每条都无条件把另一条的 `currentTime` 设成"自己换算后的位置"。`timeupdate` 每秒约 4 次，两条轨道互相拉扯、反复 seek，表现为进度条抖动、声音卡顿甚至停住。

**新实现**

- 隐藏原生控件（`.ab-hidden`），改用页面自己的 ▶ / ⏸ / 进度条，播放状态只有一个来源，不再有跨元素 play/pause 事件。
- 单一时间轴：以 A（原版）的秒数为准，B 的目标位置 = `A.currentTime / speed`。
- `requestAnimationFrame` 轮询校正，容差 0.15 秒；只有漂移超容差才把 B 校准一次，且校准期间设 `abSeeking` 跳过后续校正，不会每帧 seek。
- 播放中 seek 允许（浏览器会继续播放），暂停、结束、拖动滑杆状态一致；"B 轨同时播放"可关掉，单独听原版。
- 载入成品时 `abLoad(job)` 重置两条轨并刷新时长显示（`A 0:00 / 7:11`、`B 0:00 / 6:15` 各自独立显示真实时长）。

---

## 七、状态、并发与运维

**任务索引 `state.json`**

- 每次建任务、每次处理结束（成功或失败）都写一次；先写 `.tmp` 再替换，避免半截文件。
- 启动时 `_load_state()` 恢复历史任务；上次没跑完（`uploaded` / `processing` / `queued`）的一律标成 `failed`，错误写"服务重启，任务中断，请重新提交"，不会永远卡在进度条。
- 只存可 JSON 序列化的公开字段（`_PERSIST_KEYS`），`ref:` 开头的参考音频条目不入库。
- 批次（`BATCHES`）仍只在内存，重启后批次视图失效，但单任务记录仍在。

**清理 `/api/cleanup`**

按 `created_at` 找超过 N 天（1–365，默认 14）的任务，删除其 `uploads` 原文件与 `results` 目录，并从索引移除；**输出文件夹里的成品不动**，那是用户交付物。前端"任务与清理"卡片手动触发，不做定时删除。

**输出文件夹设置（v9–v10）**

- `settings.json` 只存一项 `export_dir`，位于 `nightcore_agent\`，已被 `.gitignore`；删掉它即回到默认 `%USERPROFILE%\Downloads`。
- `_resolve_export_path()` 做宽松解析：绝对路径直接用；`桌面\xxx`、`Desktop/xxx` 映射到桌面；裸名按桌面 → 下载 → 用户主目录找已存在的目录；三处都没有才抛错。
- `set_export_dir()` 会 `mkdir` 缺的目录、写盘并刷新内存里的 `EXPORT_DIR`；`refresh_export_dir()` 在每次读设置时确认目录还在，移动盘拔掉就退回默认，不阻塞转换。
- 任务在处理时把当时的输出目录快照进任务记录，`/export/{job}/{kind}` 按任务自己的目录取文件；事后改目录不会让老任务的下载链接失效。
- 前端选择器：`#pickDirBtn` 打开 `#dirModal`，`dirLoad(path)` 调 `/api/fs/list`，列表只列子文件夹，`data-go` 逐层进入，「上一级」用接口返回的 `parent`，「此电脑」回到盘符列表，`#dirUse` 把当前目录交给 `saveExportDir()`。
- 系统对话框（`powershell.exe -STA` + `FolderBrowserDialog`）在 v10 弃用：界面能弹出来但选不中任何文件夹，`/api/exportdir/browse` 保留代码不再被前端调用。
- `open_export_folder()` 用 `os.startfile` 在当前（或指定）输出目录打开资源管理器，路径不存在直接报错，不静默失败；对应接口 `POST /api/openfolder`。

**并发模型**：`ThreadingHTTPServer`，一个请求一个线程；单曲转换各自起后台线程；批量串行；所有 `JOBS`/`BATCHES` 读写加 `LOCK`。适合单用户本机，不做多进程/队列。

**日志**：`start_nightcore.bat` 启动时控制台即日志；隐藏窗口启动可重定向到 `server.out.log` / `server.err.log`（已忽略进 git）。

---

## 八、参数默认值与行业标准

| 参数 | 默认 | 说明 |
|---|---|---|
| 速度 | 1.15× | 柔和复刻；预设可选 1.10 轻度 / 1.15 柔和 / 1.18 经典 / 1.20 褪色 / 1.28 原始模板 / 1.35 经典标准 |
| 音高 | 联动 | 12·log2(1.15) ≈ +2.42 半音 |
| 引擎 | Rubber Band | 备选 asetrate |
| 响度 | −16 LUFS | Apple Music 标准；可选 −14 Spotify/YouTube、−13 Amazon、−18 播客、−23 EBU R128 |
| 真峰值 | −1.5 dBTP | 可调 −6…−0.5 |
| FLAC | 压缩级别 5 | 无损；可选 8（更小）/ 12（最小最慢）/ 0（最快最大） |
| 导出格式 | 自动 | 自动按源内容量选 FLAC 或 MP3；可强制「仅 FLAC」或「仅 MP3」 |
| 输出 | FLAC 或 MP3 + 报告 | WAV 仅作渲染中间件，不导出 |

Nightcore 没有正式国际标准，只有风格约定：原始挪威二人组模板约加速 25–30%（160–180 BPM），维基百科现代定义约 35%（≈ +5 半音）。所以速度上限开到 1.5×，前端在下拉里标注归属。响度是真有国际标准的部分（ITU-R BS.1770 / EBU R128），工具按目标平台给预设。

---

## 九、测试与验证记录（v7 起）

用 6 秒双正弦合成音频走完整链路，结果：

- 上传 → 转换 → 质检全通，`status=done`，引擎 `rubberband`（未传 engine 时后端默认值生效）
- 时长比 1.149（目标 1.150），响度 −16.02 LUFS，真峰值 −12.79 dBTP
- 导出三件套落到设定的输出文件夹，报告含"速度倍率: 1.150x"与 `PASS`
- `Range: bytes=0-999` → 206、1000 字节、`Content-Range: 0-999/52642`
- `/original/{job}` 200
- 退役接口 `/studio/`、`/api/video/status`、`/videofile/`、`/videoexport/` 全部 404
- `/api/cleanup {days:365}` → 删除 0 个任务，`keep_days=365`
- `state.json` 记录任务，重启读回正常
- 页面内嵌 JS 通过 `node --check`（18,480 字符）

**v8–v10 追加验证**

- 两个「开始转换」按钮同步：上传后同时解锁，提交后同时禁用，两处进度条与提示文字一致（无头 Chrome 截图确认）。
- 「恢复默认设置」把六项参数与四个开关复位，输出文件夹不受影响（设成 `Desktop\20261129` 后点该按钮，路径与 `settings.json` 均未变）。
- 输出文件夹：临时目录 → 转换 → 三件套落盘 → `/export` 200 → 切回默认，`settings.json` 复原；测试任务与上传文件已清理。
- 宽松解析：`20261129`、`桌面\20261129` 都解析为 `C:\Users\biaoj\Desktop\20261129`；不存在的名字返回明确提示。
- `/api/fs/list`：空路径返回 4 个盘符，`桌面` 返回 25 个子文件夹，`Desktop\20261129` 返回 0 个子文件夹且 `parent` 正确。
- v10 页面 JS 再次通过 `node --check`（新增选择器代码）。

测试产生的音频、任务目录与导出文件已清理。

---

## 十、变更记录

| 版本 | 内容 |
|---|---|
| v1 | 按 `Nightcore.docx` 方案搭出 core + 标准库 Web UI + 启动脚本，端到端跑通 MP3/WAV/报告 |
| v2 | 接入 Audacity「打开成品」按钮；自动探测 Audacity 4 安装路径 |
| v3 | 「在 Audacity 中打开」完善；两案例对比报告（NCM 解码、反向变速互相关） |
| v4 | 参考音频一键反推倍率；MP3 码率档位 |
| v5 | BPM 估计；两遍精准 loudnorm（并发现 alimiter 会抬高响度，改为两遍时跳过） |
| v6 | 频谱对比、A-B 试听（旧实现）、批量串行；响度标准预设；速度预设；Range 支持；NCM 上传；固定命名导出到桌面 |
| v6.1 | 调研 Suncore / Stayput，落地 Rubber Band 引擎 + 独立半音微调 |
| v6.2 | 试验 DJ 双 Deck 混音，后按用户要求完整回退 |
| **v7** | 移除视频扩展；A-B 播放器重写修 bug；导出日期改为按天刷新；`state.json` 持久化 + 重启恢复；旧任务清理接口与卡片；后端引擎默认值对齐前端；去掉无效变量与重复分析；频谱窗口放宽到 120 秒；补 `requirements.txt`、`.gitignore`、本档案、git 仓库 |
| **v8** | 上传卡片新增「开始转换」按钮与独立进度（双按钮共用 `startJob`）；转换参数新增「恢复默认设置」；输出文件夹可设置（默认下载文件夹，`settings.json` 持久化，系统文件夹对话框，与恢复默认互不影响）；上传提示去掉"NCM 自动解码"字样 |
| **v9** | 输出文件夹独立设置项落地：默认下载文件夹、路径失效自动退回、老任务按各自目录下载；输入兼容 桌面\20261129 与裸文件夹名（桌面→下载→主目录依次查找） |
| **v10** | 弃用系统文件夹对话框（选不中），改为页面内目录浏览器 `/api/fs/list`：盘符/常用位置/子目录逐层进入，弹窗内点「用这个文件夹」完成 |
| **v11** | 「更改文件夹」旁新增「打开文件夹」：`core.open_export_folder()` 用 `os.startfile` 在当前输出目录拉起资源管理器，接口 `POST /api/openfolder` |
| **v12** | 进度条下「处理完成 · 100%」右侧新增「打开文件」：完成后出现、失败隐藏，`POST /api/openfile` 用默认播放器打开成品 mp3（缺失退回 wav）；隐藏输出文件夹下方的「当前：…」说明行 |
| **v13** | 顶部新增「转换 / 转换参数」标签页，转换参数卡片独立成页；`data-pane` 控制显隐，`#params` 可直接定位参数页 |
| **v14** | 导出格式由 MP3 改为 FLAC：`_render` 改 `-c:a flac -compression_level`，参数 `mp3_bitrate` → `flac_level`（默认 5），导出名与结果文件改 `.flac`；参数卡「MP3 码率」换成「FLAC 压缩级别」；结果卡播放器改 `flacPlayer`；`/export` 与 `/api/openfile` 支持 `flac` 并对旧任务回退 mp3；`/file` 显式返回 `audio/flac`（Windows `mimetypes` 不认 `.flac`） |
| **v15** | 每张卡片各自独立标签页（转换 / 参考匹配 / 转换参数 / 分析 / 结果 / A-B 试听 / 频谱 / 报告 / 批量 / 任务）；结果卡拆成结果、A-B、频谱、报告四张卡；分析、结果、A-B、频谱、报告五个页签按数据就绪自动出现，完成后自动跳到「结果」页 |
| **v16** | 按使用顺序重排：结果卡移到上传卡下方（同一个「转换」页，播完进度直接看到成品），播放器提到结果卡最前（播放器 → 下载 → 统计）；分析、A-B、频谱、报告合并成「分析与试听」一个页签，页签收敛到 6 个；卡片序号按页面实际顺序重编 1–10 |
| **v17** | 新增速度预设「褪色」（1.20x，约 +3.16 半音），插在 1.28 与 1.18 之间；`PRESET_SPEED` 加 `faded:1.2`，滑杆拖到 1.20x 时预设自动回显「褪色」 |
| **v18** | 更名 Nightcore Birth（页面标题、浏览器标题、启动日志、报告首行同步）；视觉系统重做：8pt 间距令牌、统一圆角与阴影、系统字体栈（macOS / Windows / Linux 回退）、`select` 与应用风格统一、禁用态改中性灰；参数页改为三列网格，第三行单独 4 列权重；卡片与统计格 `align-items:stretch` 等高对齐；响应式三档（≤900 / ≤860 参数两列 / ≤720 单列 + 页签换行）、`viewport-fit=cover` 与安全区、44px 触控目标、`:focus-visible` 焦点环、`prefers-reduced-motion`；文案全量校对 |
| **v19** | 反推参数可用性与精度：`match_reference` 扫描区间由 1.00–1.35 扩到 1.00–1.50（避免 1.4× 以上 Nightcore 被卡在边界）；「反推参数」按钮不再随前置条件置灰，缺原版或参考音频时在卡片内给出具体提示；参考音频改用自定义「选择参考音频」按钮 + 文件名 chip，不再显示原生文件框；反推结果一键填入后自动跳到「转换参数」页 |
| **v20** | 按内容量与编码代数决定导出格式：新增 `detect_bandwidth_khz`（44.1 kHz 单声道解码、4096 点 FFT、24 帧平均、峰值 -50 dB 判上限），`analyze` 补 `bandwidth_khz` / `source_kbps` / `lossless`；`plan_export` 规则——无损且带宽 ≥17.5 kHz 走 FLAC+WAV，有损源或「无损容器里只有低带宽内容」走 MP3，MP3 码率下限 `MP3_TRANSCODE_FLOOR=256`（实测 192 kbps 在密集段落零差只有 -26 dB，256 起 -31 dB，再往上收益递减），且不低于源码率 98%；新增 `measure_null_db` 零差测试，MP3 模式渲染后自动测一次，误差写进报告与结果卡；`_render` 加 `make_flac` 开关，MP3 模式下不再生成 FLAC、不复制 WAV，内部 WAV 保留供试听与质检；导出名加 `.mp3`，报告新增「源码率 / 真实高频上限 / 导出格式决策 / 二次编码误差」，结果卡显示格式、成品大小、决策依据、零差，播放器与下载按钮按格式切换；参数页新增「导出格式」选择（自动 / FLAC+WAV / 仅 MP3）与实时建议；`export_plan`、`export_format`、`mp3_kbps` 纳入 `state.json` 持久化与 `/api/status` 白名单；修 `export_names` 按扩展名各自编号导致 mp3 与报告序号错位、可能覆盖已有文件的问题，改为四个扩展名共用一个序号 |
| **v21** | 去掉人工微调链路：导出不再复制 WAV（`keep_wav` 恒为 False），结果卡删掉「下载 WAV」与「在 Audacity 中打开 WAV」，结果卡的两个播放器合并为一个成品播放器；后端删除 `find_audacity` / `open_in_audacity` 与 `/api/audacity`；导出选项文案改「仅 FLAC（无损）」；报告把 WAV 归入「任务目录文件（不导出）」；有损源手选 FLAC 时的说明改为「内容与源解码逐样本一致、不会多一代有损，但不会补回缺失细节」；FLAC 模式不再显示「二次编码误差」行 |
| **v22** | 修「真无损被误判成假无损」：旧 `detect_bandwidth_khz` 用峰值 −50 dB 的绝对阈值，母带偏暗的抒情歌实测只测到 15.8 kHz（实际内容到 20.8 kHz），导致无损源被导出成 MP3；改为 `detect_high_freq` 返回 `bandwidth_khz` + `cliff_khz` / `cliff_db`（最响 25% 帧的平均功率谱，上限阈值放到 −65 dB，另在 5–20 kHz 找 400 Hz 内最大陡降），`plan_export` 用「带宽 <17.5 kHz 或存在 ≥18 dB 断崖」判假无损；`analyze` 增加 `cliff_khz` / `cliff_db`，报告新增「高频断崖」行，参数页分析网格新增该统计，`planText` 优先显示断崖原因。校准：真无损与 320k 陡降 2–5 dB，96k/128k/192k 转存 47/42/43 dB；回归 7 例全部符合预期（Davichi 20.8 kHz 无断崖→FLAC，call 16.3 kHz→MP3，192k 转存 18.4 kHz 断 43 dB→MP3） |

---

## 十一、已知限制与待办

1. **BPM 估计是节拍近似**：自相关法对弱节奏、变速电子乐会给出倍频/半频，报告里的数字只作参考。
2. **Rubber Band 依赖 FFmpeg 构建**：换用不带 `librubberband` 的 FFmpeg 会直接渲染失败，`/ffmpeg-check` 只能看版本，不能探测滤镜可用性——可考虑启动时 `-filters | findstr rubberband` 自检并自动回退 asetrate。
3. **state.json 无上限**：任务只增不减，长期使用建议定期点清理，或加"只保留最近 N 条索引"。
4. **批次不持久化**：重启后批次进度视图丢失。
5. **单进程**：长音频（>10 分钟）渲染期间 Web 仍可响应，但同一时刻多首会排队；没有取消任务的入口。
6. **无鉴权**：只绑 `127.0.0.1`，本机任意程序可调用接口；不要改成 `0.0.0.0` 直接暴露。
7. **输出文件夹选择器只在本页面可用**：走 `/api/fs/list` 逐层列目录，没有搜索框、不显示文件，深目录要逐层点进去；路径很长时靠输入框直接粘贴更快。路径失效（移动硬盘拔掉）会自动退回默认下载文件夹，不会中断转换。
8. **任务目录内仍写完整 WAV**：渲染链需要 WAV 做质检（两遍 loudnorm 测量、真峰值、试听播放），所以 `results/<id>/nightcore_version.wav` 仍占与成品同级的磁盘（4 分钟约 42 MB）；v21 起不再复制到输出文件夹，也没有 Audacity 微调入口，靠「清理旧任务」按保留天数回收。要彻底省空间可把中间件改成 FLAC，或渲染完直接删除（会失去 WAV 试听源）。
9. **MP3 输出必然多一代有损**：源若是有损，导出 MP3 就是在已损失的基础上再编码一次。码率下限 256 kbps 把密集段落的零差压到 -31 dB 上下，安静段落 -50 dB，但严格来说不是零损失；要零新增损失只能选 FLAC。零差是时域逐样本比较，密集段落因掩蔽效应听感上通常不可闻，数字仅作相对比较，不等同于盲听结论。
10. **假无损判定有边界**：靠「高频上限 + 断崖」两个统计量判断，能认出 96k/128k/192k 转存，但 mp3 320k 转存的陡降只有 4–5 dB，和真无损几乎一样，会被当成真无损放行（320k 本身接近透明，放行代价不大）。另外只取前 90 秒，整首歌靠前部分是纯静音或无高频素材时会低估。

---

## 附录 · 已移除的视频扩展（v7）

原「音乐视频扩展」包含：FFmpeg `showfreqs` 频谱可视化（10 个预设、480p/720p/1080p、24/30/60fps、背景图、粒子层、暗角、`drawtext` 标题）、6 秒预览、MP4 导出，以及第三方 Sara Hoshino Visualizer（Node + FFmpeg 的浏览器可视化引擎，由 `/studio/` 静态托管）。

v7 按要求只保留音乐转换，相关代码与素材完整移到 `_removed_video_20261128\`：

| 文件/目录 | 内容 |
|---|---|
| `video.py` | 可视化渲染核心（15.7 KB） |
| `video_results\` | 历史渲染成品与预览 MP4 |
| `visualizer_engine\` | Sara Hoshino Visualizer 全量文件（含用户改过的 `visualizer.html/js`） |
| `backgrounds\`、`viz_tmp\` | 临时背景与字幕文件 |

对应后端路由（`/api/video/*`、`/videofile/`、`/videoexport/`、`/studio/`、`/progress`、`/audio`、`/export`）与前端卡片、脚本已从 `server.py` 删除，回归测试确认全部 404。要恢复，把 `video.py` 移回 `nightcore_agent\` 并恢复对应路由即可——但那意味着重新引入两套并行渲染路径，不建议。
