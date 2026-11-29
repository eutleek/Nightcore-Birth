"""Nightcore 音频转换核心：分析、变速变调、质检、导出。"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
BASE = Path(__file__).resolve().parent
UPLOADS = BASE / "uploads"
RESULTS = BASE / "results"
UPLOADS.mkdir(exist_ok=True)
RESULTS.mkdir(exist_ok=True)

# 成品导出到用户设置的文件夹，默认下载文件夹；文件名格式：日期_原名_速度_半音
DEFAULT_EXPORT_DIR = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Downloads"
SETTINGS_FILE = BASE / "settings.json"


def _load_settings() -> dict:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


_SETTINGS = _load_settings()
EXPORT_DIR = Path(_SETTINGS.get("export_dir") or DEFAULT_EXPORT_DIR)
_STATE_FILE = BASE / "state.json"
# state.json 只存可 JSON 序列化的公开字段，不存线程/文件句柄类对象
_PERSIST_KEYS = (
    "id", "status", "progress", "message", "input_path", "input_name",
    "decoded_from_ncm", "result_dir", "created_at", "analysis", "speed",
    "engine", "extra_semitones", "linked_semitones", "semitones",
    "tp_target", "lufs_target", "loudness_standard", "speed_standard",
    "loudness_mode", "flac_level", "flac_kbps", "mp3_kbps", "output_duration",
    "outputs", "export_format", "export_plan",
    "export_dir", "export_files", "qc_notes", "qc_pass", "report", "error",
    "match_result",
)

JOBS: dict[str, dict] = {}
BATCHES: dict[str, dict] = {}
LOCK = threading.Lock()


def refresh_export_dir() -> Path:
    """确保导出文件夹存在；失效（如移动硬盘拔掉）时退回默认下载文件夹。"""
    global EXPORT_DIR
    try:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        if EXPORT_DIR.is_dir():
            return EXPORT_DIR
    except OSError:
        pass
    EXPORT_DIR = DEFAULT_EXPORT_DIR
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORT_DIR


def export_dir_info() -> dict:
    """当前导出文件夹与默认值。"""
    refresh_export_dir()
    return {
        "path": str(EXPORT_DIR),
        "default": str(DEFAULT_EXPORT_DIR),
        "is_default": str(EXPORT_DIR) == str(DEFAULT_EXPORT_DIR),
    }


def _resolve_export_path(raw: str) -> Path:
    """把用户输入解析成绝对路径。

    接受三种写法：完整绝对路径；「桌面\\20261129」「Desktop/20261129」；
    只写桌面或下载文件夹里已有的文件夹名（如 20261129）。
    """
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    text = (raw or "").strip().strip('"\'“”‘’').strip()
    if not text:
        raise ValueError("路径不能为空")
    if re.fullmatch(r"(桌面|Desktop)", text, re.I):
        return home / "Desktop"
    m = re.match(r"(?:桌面|Desktop)[\\/]+(.+)", text, re.I)
    if m:
        text = str(home / "Desktop" / m.group(1).strip())
    path = Path(os.path.expandvars(os.path.expanduser(text)))
    if path.is_absolute():
        return path
    # 裸文件夹名：按桌面 → 下载文件夹 → 用户主目录的顺序找已存在的目录
    for root in (home / "Desktop", DEFAULT_EXPORT_DIR, home):
        candidate = root / text
        if candidate.is_dir():
            return candidate
    raise ValueError(
        "没找到这个文件夹。请填完整路径，例如 C:\\Users\\biaoj\\Desktop\\20261129；"
        "也可以只写桌面或下载里已有的文件夹名，例如 20261129"
    )


def set_export_dir(value: str) -> dict:
    """设置输出文件夹：支持绝对路径或桌面/下载里的文件夹名，成功后写入 settings.json。"""
    global EXPORT_DIR
    path = _resolve_export_path(value)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"无法创建文件夹：{exc}") from exc
    if not path.is_dir():
        raise ValueError("该路径不是文件夹")
    EXPORT_DIR = path
    _SETTINGS["export_dir"] = str(path)
    try:
        SETTINGS_FILE.write_text(json.dumps(_SETTINGS, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except OSError:
        pass
    return export_dir_info()


def pick_export_dir(initial: str | None = None) -> str:
    """弹系统文件夹选择框（PowerShell + WinForms），返回所选路径；取消返回空串。"""
    out_file = BASE / "_pick_dir.txt"
    out_file.unlink(missing_ok=True)
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
        "$d.Description = '选择 Nightcore 输出文件夹';"
        "$d.ShowNewFolderButton = $true;"
        "if ($env:NC_PICK_INIT) { $d.SelectedPath = $env:NC_PICK_INIT };"
        "if ($d.ShowDialog() -eq 'OK') {"
        "  [IO.File]::WriteAllText($env:NC_PICK_OUT, $d.SelectedPath, [Text.Encoding]::UTF8)"
        "}"
    )
    env = dict(os.environ, NC_PICK_INIT=str(initial or ""), NC_PICK_OUT=str(out_file))
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300, env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[:300] or "无法打开文件夹选择框")
    if out_file.exists():
        text = out_file.read_text(encoding="utf-8").strip()
        out_file.unlink(missing_ok=True)
        return text
    return ""


def open_export_folder(value: str | None = None) -> dict:
    """在资源管理器里打开输出文件夹。value 为空时打开当前输出文件夹。"""
    path = _resolve_export_path(value) if value else EXPORT_DIR
    if not path.is_dir():
        raise ValueError(f"文件夹不存在：{path}")
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return {"path": str(path)}


def open_result_file(job_id: str, kind: str = "flac") -> dict:
    """用系统默认程序打开某个任务的成品（优先 flac，缺失时退回 wav）。"""
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise ValueError("任务不存在")
        files = dict(job.get("export_files") or {})
        folder = Path(job.get("export_dir") or EXPORT_DIR)
    if not files:
        raise ValueError("该任务还没有导出文件")
    order = [kind] + [k for k in ("flac", "mp3", "wav") if k != kind]
    for k in order:
        name = files.get(k)
        if name and (folder / name).exists():
            path = folder / name
            break
    else:
        raise ValueError("成品文件已被移动或删除")
    if hasattr(os, "startfile"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return {"path": str(path), "kind": path.suffix.lstrip(".")}


def _shortcut_dirs() -> list[dict]:
    """文件选择器上的常用位置。"""
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    out = []
    for label, sub in (("桌面", "Desktop"), ("下载", "Downloads"),
                       ("音乐", "Music"), ("文档", "Documents"), ("图片", "Pictures")):
        p = home / sub
        if p.is_dir():
            out.append({"name": label, "path": str(p)})
    return out


def list_dirs(path: str | None) -> dict:
    """列出某个文件夹下的子文件夹；path 为空时返回盘符。供页面内选择器使用。"""
    if not path:
        drives = [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if Path(f"{c}:\\").exists()]
        return {"path": "", "dirs": [{"name": d, "path": d} for d in drives],
                "parent": None, "shortcuts": _shortcut_dirs()}
    base = _resolve_export_path(path)
    if not base.is_dir():
        raise ValueError(f"不是文件夹：{base}")
    dirs = []
    try:
        for child in sorted(base.iterdir(), key=lambda x: x.name.lower()):
            try:
                if child.is_dir():
                    dirs.append({"name": child.name, "path": str(child)})
            except OSError:
                continue
    except PermissionError:
        pass
    parent = str(base.parent) if base.parent != base else ""
    return {"path": str(base), "dirs": dirs, "parent": parent, "shortcuts": _shortcut_dirs()}


def _persist() -> None:
    """把任务索引写入 state.json：先写临时文件再替换，避免留下半截文件。"""
    with LOCK:
        snapshot = {
            jid: {k: v for k, v in job.items() if k in _PERSIST_KEYS}
            for jid, job in JOBS.items()
            if not jid.startswith("ref:")
        }
    tmp = _STATE_FILE.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(_STATE_FILE)
    except OSError:
        pass


def _remove_path(value: str | None) -> int:
    """删除任务文件/目录，返回删除的文件数；空路径直接跳过。"""
    if not value:
        return 0
    path = Path(value)
    if not path.exists():
        return 0
    try:
        if path.is_dir():
            count = len(list(path.iterdir()))
            shutil.rmtree(path, ignore_errors=True)
            return count
        path.unlink()
        return 1
    except OSError:
        return 0


def _load_state() -> None:
    """启动时恢复历史任务；上次没跑完的任务标为失败，避免一直卡在 processing。"""
    if not _STATE_FILE.exists():
        return
    try:
        raw = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(raw, dict):
        return
    restored: dict[str, dict] = {}
    for jid, job in raw.items():
        if not isinstance(job, dict) or not job.get("input_path"):
            continue
        if job.get("status") in ("uploaded", "processing", "queued"):
            job["status"] = "failed"
            job["progress"] = 100
            job["message"] = "处理失败"
            job["error"] = "服务重启，任务中断，请重新提交"
        restored[jid] = job
    if restored:
        with LOCK:
            JOBS.update(restored)


def cleanup_old(days: int = 14) -> dict:
    """删除超过 days 天的任务文件（uploads / results），并从索引里移除。"""
    cutoff = time.time() - max(1, int(days)) * 86400
    with LOCK:
        old_ids = [jid for jid, job in JOBS.items()
                   if float(job.get("created_at") or 0) < cutoff]
    removed_jobs = removed_files = 0
    for jid in old_ids:
        with LOCK:
            job = JOBS.pop(jid, None)
        if not job:
            continue
        removed_files += _remove_path(job.get("input_path"))
        removed_files += _remove_path(job.get("result_dir"))
        removed_jobs += 1
    _persist()
    return {"removed_jobs": removed_jobs, "removed_files": removed_files,
            "keep_days": int(days)}


_load_state()


def _run(args: list[str], timeout: int = 1800) -> subprocess.CompletedProcess:
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "info", *args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _duration_from_stderr(stderr: str) -> float | None:
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
    if not m:
        return None
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def _stream_from_stderr(stderr: str) -> tuple[str | None, int | None, str | None]:
    m = re.search(
        r"Stream #0:\d+[^:\n]*: Audio:\s*([^,\n]+),\s*(\d+)\s*Hz,\s*([^,\n]+)",
        stderr,
    )
    if not m:
        return None, None, None
    codec, rate, channels = m.groups()
    return codec.strip(), int(rate), channels.strip()


LOSSLESS_CODECS = {"flac", "alac", "wavpack", "ape", "tta", "truehd", "mlp"}
# 输出 MP3 的码率下限：低于 256 kbps 时二次编码的量化误差会明显上来
MP3_TRANSCODE_FLOOR = 256


def _is_lossless(codec: str | None) -> bool:
    c = (codec or "").lower()
    return c.startswith("pcm_") or c in LOSSLESS_CODECS


def detect_high_freq(path: Path, max_seconds: float = 90.0) -> dict:
    """测量源音频的高频上限与断崖，用于识别“假无损”。

    两个量一起看，缺一个都会误判：

    - bandwidth_khz：取最响的 25% 帧的平均功率谱，找最后一段高于峰值
      65 dB 的频率。阈值必须足够低，否则母带偏暗的真无损会被误判
      （实测一首抒情歌用峰值 -50 dB 判会得出 15.8 kHz，实际内容到 20 kHz）。
    - cliff_khz / cliff_db：在 5–20 kHz 上按 200 Hz 切片，找 400 Hz 内
      最大的陡降。有损编码在码率上限处切得很硬，实测 mp3 96k/128k/192k
      分别有 47/47/43 dB 的断崖，而真无损与 320k 只有 4–7 dB。
    """
    import numpy as np

    sr = 44100
    x = _pcm(path, None, max_seconds, sr)
    n_fft = 4096
    if x.size < n_fft * 8:
        return {"bandwidth_khz": None, "cliff_khz": None, "cliff_db": None}
    hop = n_fft // 2
    nf = (x.size - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(nf)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * np.hanning(n_fft), axis=1)) ** 2
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)

    energy = mag.sum(axis=1)
    loud = energy > np.percentile(energy, 75)
    spec = mag[loud].mean(axis=0)
    db = 10 * np.log10(spec / spec.max() + 1e-20)

    above = np.where((freqs > 3000) & (db > -65.0))[0]
    bw = round(min(22.05, float(freqs[above[-1]]) / 1000.0), 1) if above.size else None

    bins = np.arange(5000, 20000, 200)
    vals = np.array([db[(freqs >= b) & (freqs < b + 200)].mean() if ((freqs >= b) & (freqs < b + 200)).any() else -120.0 for b in bins])
    drops = [(bins[i], vals[i] - vals[i + 2]) for i in range(len(bins) - 2)]
    edge, drop = max(drops, key=lambda t: t[1])
    return {
        "bandwidth_khz": bw,
        "cliff_khz": round(float(edge) / 1000.0, 1) if drop >= 18.0 else None,
        "cliff_db": round(float(drop), 1),
    }


def detect_bandwidth_khz(path: Path, max_seconds: float = 90.0) -> float | None:
    """兼容旧调用：只返回高频上限。"""
    return detect_high_freq(path, max_seconds).get("bandwidth_khz")


def pick_mp3_bitrate(src_kbps: float) -> int:
    """按源码率选 MP3 码率：不低于源码率 98% 的最小标准档。"""
    steps = (96, 112, 128, 160, 192, 224, 256, 320)
    for s in steps:
        if s >= src_kbps * 0.98:
            return s
    return 320


def plan_export(original: dict, speed: float, want: str = "auto") -> dict:
    """决定导出格式：无损源给 FLAC，有损源给源码率匹配的 MP3。

    want 取值 auto / flac / mp3。auto 时按源编码与真实带宽判断。
    """
    codec = str(original.get("codec") or "")
    duration = original.get("duration") or 0
    src_kbps = float(original.get("source_kbps") or 0)
    bw = original.get("bandwidth_khz")
    cliff_khz = original.get("cliff_khz")
    lossless = _is_lossless(codec)
    # 两种“假无损”：内容到不了 17.5 kHz，或者频谱高处有 18 dB 以上的陡崖
    # （后者是低码率源转存 FLAC 的铁证，例如 192k 在 18.4 kHz 处断 43 dB）
    cliffed = cliff_khz is not None
    bandlimited = (bw is not None and bw < 17.5) or cliffed

    if want == "flac":
        fmt = "flac"
    elif want == "mp3":
        fmt = "mp3"
    else:
        fmt = "flac" if (lossless and not bandlimited) else "mp3"

    after_bw = round(min(22.05, (bw or 22.05) * speed), 1)
    if fmt == "mp3":
        # 带宽只决定“有没有内容可编码”，码率下限由二次编码的量化误差决定：
        # 实测 192 kbps 仍只有 -30 dB，256 kbps 才降到 -42 dB 以下。
        need_bw = (after_bw if bw else 22.05) * 8.0
        need = max(need_bw, MP3_TRANSCODE_FLOOR)
        if not lossless:
            need = max(need, src_kbps * 0.98)
        bitrate = pick_mp3_bitrate(need)
    else:
        bitrate = None
    keep_wav = False

    sr = int(original.get("sample_rate") or 44100)
    ch = 2 if str(original.get("channels") or "2").find("stereo") >= 0 else 2
    wav_mb = sr * ch * 2 * duration / 1024 / 1024 if duration else 0
    flac_mb = wav_mb * 0.55 if wav_mb else 0
    mp3_mb = (bitrate or 320) * duration / 8 / 1024 if duration else 0

    if fmt == "flac":
        if lossless:
            reason = f"源为无损编码（{codec}），真实内容到 {bw or 22.05:.1f} kHz，导出 FLAC 不损失任何细节，大小约 {flac_mb:.0f} MB。"
        else:
            reason = (
                f"按手动选择导出 FLAC：内容与源解码结果逐样本一致，不会再多一代有损编码；"
                f"但源本身是 {src_kbps:.0f} kbps 有损（{codec}，真实上限 {bw or 0:.1f} kHz），"
                f"FLAC 不会补回缺失的细节，只是体积涨到约 {flac_mb:.0f} MB。"
            )
    elif lossless and bandlimited:
        cliff_db = original.get("cliff_db")
        if cliffed:
            head = (
                f"源文件是 {codec} 容器，但频谱在 {cliff_khz:.1f} kHz 处陡降 {cliff_db:.0f} dB，"
                f"这是低码率有损源转存成无损的典型痕迹（真无损只会有 4–7 dB 的自然滚降）。"
            )
        else:
            head = (
                f"源编码是 {codec}，但真实高频只到 {bw:.1f} kHz，内容本身就没有更高频，"
                f"多半是低码率源转存的。"
            )
        reason = (
            head
            + f"FLAC 会把这点内容摊成约 {flac_mb:.0f} MB；导出 {bitrate} kbps MP3 约 {mp3_mb:.1f} MB，"
            f"码率下限按二次编码误差设定（同一段密集素材实测：192 kbps -26 dB、256 kbps -31 dB、320 kbps -36 dB）。"
        )
    else:
        bw_txt = f"{bw:.1f} kHz" if bw else "未知"
        reason = (
            f"源是 {src_kbps:.0f} kbps 有损音频（{codec}），真实高频上限约 {bw_txt}；"
            f"升调 {speed:.2f}x 后约 {after_bw:.1f} kHz。"
            f"FLAC 保留源码的全部细节，约 {flac_mb:.0f} MB；导出 {bitrate} kbps MP3 约 {mp3_mb:.1f} MB，"
            f"码率下限按二次编码误差设定（同一段密集素材实测：192 kbps -26 dB、256 kbps -31 dB、320 kbps -36 dB）。"
        )

    return {
        "format": fmt,
        "bitrate_kbps": bitrate,
        "keep_wav": keep_wav,
        "source_bandwidth_khz": bw,
        "output_bandwidth_khz": after_bw if bw else None,
        "est_flac_mb": round(flac_mb, 1),
        "est_mp3_mb": round(mp3_mb, 1),
        "reason": reason,
    }


def measure_null_db(wav_path: Path, mp3_path: Path, seconds: float = 60.0) -> float | None:
    """零差测试：解码 MP3 与 WAV 前 N 秒逐样本相减，返回误差相对信号的电平。

    实测 44.1 kHz 立体声素材，128–192 kbps 的误差约在 -25 ~ -30 dB，
    256 kbps 起降到 -42 dB 以下，320 kbps 约 -49 dB。数字越负越接近透明。
    """
    import numpy as np

    def decode(path: Path):
        proc = subprocess.run(
            [FFMPEG, "-v", "error", "-i", str(path), "-t", str(seconds),
             "-f", "f32le", "-ac", "2", "-ar", "44100", "-"],
            capture_output=True,
        )
        if proc.returncode != 0 or not proc.stdout:
            return None
        return np.frombuffer(proc.stdout, dtype=np.float32).reshape(-1, 2).mean(axis=1)

    a, b = decode(wav_path), decode(mp3_path)
    if a is None or b is None:
        return None
    n = min(a.size, b.size)
    if n == 0:
        return None
    sig = float(np.sqrt(np.mean(a[:n] ** 2)))
    err = float(np.sqrt(np.mean((a[:n] - b[:n]) ** 2)))
    if sig <= 0:
        return None
    if err <= 0:
        return -120.0
    return round(20 * float(np.log10(err / sig)), 1)


def _encode_mp3(wav_path: Path, mp3_path: Path, bitrate: int | None) -> None:
    args = ["-y", "-i", str(wav_path), "-c:a", "libmp3lame"]
    if bitrate:
        args += ["-b:a", f"{int(bitrate)}k"]
    else:
        args += ["-q:a", "1"]
    args.append(str(mp3_path))
    proc = _run(args)
    if proc.returncode != 0:
        raise RuntimeError(f"MP3 编码失败: {proc.stderr[-800:]}")


def _loudnorm_stats(path: Path) -> dict:
    proc = _run(
        [
            "-i", str(path),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f", "null", "-",
        ]
    )
    m = re.search(r'\{\s*"input_i".*?\}', proc.stderr, re.S)
    if not m:
        return {}
    try:
        raw = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    return {
        "integrated_lufs": raw.get("input_i"),
        "true_peak_dbtp": raw.get("input_tp"),
        "loudness_range": raw.get("input_lra"),
        "threshold": raw.get("input_thresh"),
    }


def estimate_bpm(path: Path, max_seconds: float = 90.0) -> float | None:
    """用能量包络 onset + 自相关估计 BPM（约 50-200）。

    取前 max_seconds 秒，降采样到单声道计算短时能量，做半波差分得到
    onset 强度，再对 onset 序列做自相关，在 50-200 BPM 对应的 lag 范围
    内找峰值。纯音/无节拍音频会返回 None。
    """
    import numpy as np

    sr = 4000
    hop = 100  # 25 ms @ 4 kHz
    x = _pcm(path, None, max_seconds, sr)
    if x.size < sr * 5:
        return None
    # 短时能量包络
    n_frames = x.size // hop
    if n_frames < 32:
        return None
    frames = x[: n_frames * hop].reshape(n_frames, hop)
    energy = np.sqrt((frames ** 2).mean(axis=1) + 1e-9)
    # onset 强度：能量的正向差分
    onset = np.maximum(np.diff(energy), 0)
    onset = onset - onset.mean()
    if onset.std() < 1e-9:
        return None
    onset = onset / onset.std()
    # 自相关
    corr = np.correlate(onset, onset, mode="full")[onset.size - 1:]
    fps = sr / hop  # 每秒帧数 = 40
    # 60/fps 秒每帧；BPM -> lag(帧) = 60*fps/BPM
    min_lag = max(1, int(60 * fps / 200))   # 200 BPM -> 12 帧
    max_lag = min(corr.size - 1, int(60 * fps / 50))  # 50 BPM -> 48 帧
    if max_lag <= min_lag:
        return None
    segment = corr[min_lag:max_lag + 1]
    best_lag = int(np.argmax(segment)) + min_lag
    if corr[best_lag] <= 0:
        return None
    bpm = 60.0 * fps / best_lag
    # 折叠到 80-160 的常用区间（倍频/半频消歧）
    while bpm < 80:
        bpm *= 2
    while bpm > 160:
        bpm /= 2
    return round(bpm, 1)


def analyze(path: Path, with_bpm: bool = True) -> dict:
    """分析输入音频，返回结构化结果。"""
    proc = _run(["-i", str(path), "-f", "null", "-"])
    stderr = proc.stderr
    codec, sample_rate, channels = _stream_from_stderr(stderr)
    duration = _duration_from_stderr(stderr)
    stats = _loudnorm_stats(path) if proc.returncode == 0 else {}

    clipping = False
    try:
        clipping = float(stats.get("true_peak_dbtp", "-99")) > 0.0
    except (TypeError, ValueError):
        pass

    bpm = None
    if with_bpm and proc.returncode == 0:
        try:
            bpm = estimate_bpm(path)
        except Exception:  # noqa: BLE001
            bpm = None

    bandwidth = None
    cliff_khz = None
    cliff_db = None
    src_kbps = None
    if with_bpm and proc.returncode == 0:
        try:
            hf = detect_high_freq(path)
            bandwidth = hf.get("bandwidth_khz")
            cliff_khz = hf.get("cliff_khz")
            cliff_db = hf.get("cliff_db")
        except Exception:  # noqa: BLE001
            bandwidth = None
        try:
            size = path.stat().st_size
            if duration:
                src_kbps = round(size * 8 / duration / 1000, 1)
        except OSError:
            src_kbps = None

    return {
        "valid": proc.returncode == 0 and "Audio:" in stderr,
        "duration": duration,
        "codec": codec,
        "sample_rate": sample_rate or 44100,
        "channels": channels,
        "loudness": stats,
        "clipping": clipping,
        "tempo_estimate": bpm,
        "bandwidth_khz": bandwidth,
        "cliff_khz": cliff_khz,
        "cliff_db": cliff_db,
        "source_kbps": src_kbps,
        "lossless": _is_lossless(codec),
    }


def _pcm(path: Path, af: str | None, seconds: float, sr: int) -> "object":
    """解码音频前 seconds 秒为单声道 float 采样，供相关性分析使用。"""
    import numpy as np
    cmd = [FFMPEG, "-v", "error", "-i", str(path), "-t", str(seconds)]
    if af:
        cmd += ["-af", af]
    cmd += ["-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    proc = subprocess.run(cmd, capture_output=True, timeout=600)
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def spectrum_data(path: Path, max_seconds: float = 120.0) -> dict:
    """计算平均频谱，按对数频率分到固定频段，返回 dB 归一化数据供前端画图。

    original 与 nightcore 用同一坐标系（频率轴），便于观察 EQ / 高频变化。
    """
    import numpy as np

    sr = 22050
    x = _pcm(path, None, max_seconds, sr)
    n_fft = 4096
    if x.size < n_fft:
        raise RuntimeError("音频过短，无法生成频谱")
    # 分帧做 FFT，取平均幅度谱
    hop = n_fft // 2
    frames = []
    for i in range(0, x.size - n_fft, hop):
        w = x[i:i + n_fft] * np.hanning(n_fft)
        frames.append(np.abs(np.fft.rfft(w)))
    if not frames:
        raise RuntimeError("音频过短，无法生成频谱")
    spec = np.mean(frames, axis=0)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    # 对数频段边界：20Hz -> 11kHz，共 48 段
    edges = np.logspace(np.log10(20), np.log10(11000), 49)
    bands_db = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (freqs >= lo) & (freqs < hi)
        val = float(np.sqrt(np.mean(spec[mask] ** 2))) if mask.any() else 0.0
        db = 20 * np.log10(val + 1e-9)
        bands_db.append(max(-80.0, db))  # 截断噪声下限，避免图上出现 -180 尖刺
    centers = [float(np.sqrt(lo * hi)) for lo, hi in zip(edges[:-1], edges[1:])]
    return {"bands": [round(v, 2) for v in bands_db],
            "freqs": [round(c, 1) for c in centers]}


def _spectrum_for_job(job_id: str) -> dict:
    """返回某任务原版与成品的原始频谱（同一坐标系，可见整体频移）。"""
    with LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise KeyError("任务不存在")
    if "outputs" not in job:
        raise RuntimeError("任务尚未完成，没有成品频谱")
    result_dir = Path(job["result_dir"])
    wav = result_dir / job["outputs"]["wav"]
    if not wav.exists():
        raise RuntimeError("成品文件不存在")
    original = spectrum_data(Path(job["input_path"]))
    output = spectrum_data(wav)
    return {
        "original": original,
        "output": output,
        "freqs": original["freqs"],
    }


def match_reference(original_path: Path, reference_path: Path,
                    lo: float = 1.0, hi: float = 1.5) -> dict:
    """反推参考音频相对原版的变速倍率。

    对每个候选倍率 r，把参考音频按 1/r 反向变速变调还原后，与原版做
    FFT 互相关；相关系数最高者即为对方所用倍率。返回倍率、半音与可信度。
    """
    import numpy as np
    import math

    a = _pcm(original_path, None, 12, 8000)
    a = a - a.mean()
    if a.size < 8000:
        raise RuntimeError("原版音频过短，无法反推参数")
    n = len(a)
    best_corr, best_rate = -2.0, None
    rate = lo
    while rate <= hi + 1e-9:
        af = f"asetrate={44100 / rate:.6f},aresample=44100"
        b = _pcm(reference_path, af, 12, 8000)
        b = b[:n]
        if b.size < n:
            b = np.pad(b, (0, n - b.size))
        b = b - b.mean()
        denom = float(np.sqrt(np.sum(a * a) * np.sum(b * b)))
        if denom > 0:
            cc = np.fft.ifft(np.fft.fft(a) * np.conj(np.fft.fft(b))).real
            cc = np.concatenate([cc[-(n // 2):], cc[:n // 2]])
            corr = float(np.max(cc) / denom)
            if corr > best_corr:
                best_corr, best_rate = corr, round(rate, 2)
        rate = round(rate + 0.01, 4)

    if best_rate is None:
        raise RuntimeError("反推失败，无法读取参考音频")
    semitones = 12 * math.log2(best_rate)
    confidence = "高" if best_corr >= 0.8 else ("中" if best_corr >= 0.5 else "低")
    return {
        "speed": best_rate,
        "semitones": round(semitones, 2),
        "correlation": round(best_corr, 4),
        "confidence": confidence,
        "same_song": best_corr >= 0.5,
        "message": (
            "确认是同一首歌，反推结果可信" if best_corr >= 0.8 else
            "可能是同一首歌，结果仅供参考" if best_corr >= 0.5 else
            "两首音频相关性低，可能不是同一首歌或变速方式不同"
        ),
    }


def loudness_standard_name(lufs: float) -> str:
    """把常见响度目标映射到对应的流媒体/广播标准。"""
    table = {
        -14.0: "Spotify / YouTube 标准",
        -16.0: "Apple Music 标准",
        -13.0: "Amazon Music 标准",
        -18.0: "播客常用标准",
        -23.0: "EBU R128 广播标准",
    }
    return table.get(round(float(lufs), 1), "自定义目标")


def speed_standard_name(speed: float) -> str:
    """标注速度倍率相对 Nightcore 风格约定的位置。"""
    if speed >= 1.33:
        return "经典标准（约 +5 半音）"
    if speed >= 1.25:
        return "原始模板区间（25–30% 加速）"
    if speed >= 1.10:
        return "温和加速（流行的 sped-up 风格）"
    return "轻度加速"


def safe_filename(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^\w.\-]+", "_", name, flags=re.UNICODE)
    return name or "input.mp3"


def _unique_export_name(stem: str, ext: str) -> str:
    """返回不与导出文件夹内现有文件冲突的文件名。"""
    name = f"{stem}{ext}"
    i = 2
    while (EXPORT_DIR / name).exists():
        name = f"{stem}_{i}{ext}"
        i += 1
    return name


def export_names(input_name: str, speed: float, semitones: float) -> dict:
    """按固定格式生成导出文件名：日期_原名_速度_半音。

    四个扩展名共用同一个序号后缀，避免出现 mp3 是 _2、报告是 _3 的错位。
    """
    refresh_export_dir()
    stem = Path(safe_filename(input_name)).stem
    base = f"{time.strftime('%Y%m%d')}_{stem}_{speed:.2f}x_{semitones:+.2f}半音"
    exts = (".wav", ".flac", ".mp3", ".txt")
    suffix = ""
    i = 2
    while any((EXPORT_DIR / f"{base}{suffix}{e}").exists() for e in exts):
        suffix = f"_{i}"
        i += 1
    return {
        "wav": f"{base}{suffix}.wav",
        "flac": f"{base}{suffix}.flac",
        "mp3": f"{base}{suffix}.mp3",
        "report": f"{base}{suffix}.txt",
    }


def copy_exports(sources: dict, names: dict) -> dict:
    """把 WAV / FLAC / 报告复制到输出文件夹，返回实际文件名。"""
    refresh_export_dir()
    done = {}
    for kind, src in sources.items():
        target = EXPORT_DIR / names[kind]
        shutil.copy2(src, target)
        done[kind] = target.name
    return done


def _speed_chain(sample_rate: int, speed: float, pitch_link: bool,
                 engine: str = "asetrate", extra_semitones: float = 0.0) -> str:
    """构建变速/变调链。

    engine=rubberband：tempo 与 pitch 独立，音质更好（对标 WSOLA）。
    engine=asetrate  ：原引擎，改采样率实现，可能有金属感。

    联动时 pitch 随 speed 上升，再叠加 extra_semitones；保调时 pitch 只取额外半音。
    """
    ratio = 2 ** (extra_semitones / 12.0)  # 额外半音对应的频率倍数
    linked = (speed if pitch_link else 1.0) * ratio

    if engine == "rubberband":
        # rubberband 的 tempo / pitch 互相独立，无需 atempo 补偿
        return (f"rubberband=tempo={speed:.6f}:pitch={linked:.6f}:"
                "transients=crisp")

    # 旧引擎：asetrate 同时改时长和音高，用 atempo 把时长补回目标速度
    parts: list[str] = []
    if pitch_link:
        parts.append(f"asetrate={sample_rate}*{linked:.6f}")
        parts.append(f"aresample={sample_rate}:resampler=swr")
        if abs(ratio - 1.0) > 1e-6:
            parts.append(f"atempo={1.0 / ratio:.6f}")
    else:
        if abs(ratio - 1.0) > 1e-6:
            parts.append(f"asetrate={sample_rate}*{ratio:.6f}")
            parts.append(f"aresample={sample_rate}:resampler=swr")
        parts.append(f"atempo={speed / ratio:.6f}")
    return ",".join(parts)


def _measure_for_loudnorm(path: Path, tp_target: float,
                          pre_af: str | None = None,
                          lufs_target: float = -16.0) -> dict:
    """第一遍：测量 loudnorm 参数。pre_af 为变速链，测量变速后的音频。"""
    ln = (f"loudnorm=I={lufs_target:.2f}:TP={tp_target:.2f}:LRA=11:"
          "print_format=json")
    af = f"{pre_af},{ln}" if pre_af else ln
    proc = _run(["-i", str(path), "-af", af, "-f", "null", "-"])
    m = re.search(r'\{\s*"input_i".*?\}', proc.stderr, re.S)
    if not m:
        return {}
    try:
        raw = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    # 不同 FFmpeg 版本第二遍用 offset 或 target_offset，统一补上
    if raw.get("offset") in (None, ""):
        raw["offset"] = raw.get("target_offset")
    keys = ("input_i", "input_tp", "input_lra", "input_thresh", "offset")
    if any(raw.get(k) in (None, "", "-inf", "inf", "nan") for k in keys):
        return {}
    return raw


def _filter_chain(sample_rate: int, speed: float, pitch_link: bool,
                  normalize: bool, limit: bool, tp_target: float = -1.5,
                  measured: dict | None = None,
                  lufs_target: float = -16.0,
                  engine: str = "asetrate",
                  extra_semitones: float = 0.0) -> tuple[str, str]:
    """构建音频滤镜链，返回 (滤镜字符串, 响度模式)。"""
    parts = [_speed_chain(sample_rate, speed, pitch_link, engine, extra_semitones)]
    mode = "off"
    if normalize:
        if measured:
            parts.append(
                f"loudnorm=I={lufs_target:.2f}:TP={tp_target:.2f}:LRA=11:linear=true:"
                f"measured_I={measured['input_i']}:"
                f"measured_TP={measured['input_tp']}:"
                f"measured_LRA={measured['input_lra']}:"
                f"measured_thresh={measured['input_thresh']}:"
                f"offset={measured['offset']}"
            )
            mode = "two_pass"
        else:
            parts.append(f"loudnorm=I={lufs_target:.2f}:TP={tp_target:.2f}:LRA=11")
            mode = "single_pass"
    # 两遍 loudnorm 的 linear 模式已保证真峰值 ≤ 目标，额外 alimiter 会
    # 抬高整体响度、破坏精准归一化，故此时跳过；单遍/未归一化时才加。
    if limit and mode != "two_pass":
        limiter_level = min(0.99, 10 ** (tp_target / 20))
        parts.append(f"alimiter=limit={limiter_level:.3f}:attack=5:release=50")
    return ",".join(parts), mode


def _render(input_path: Path, wav_path: Path, flac_path: Path,
            sample_rate: int, speed: float, pitch_link: bool,
            normalize: bool, limit: bool, tp_target: float = -1.5,
            flac_level: int = 5, two_pass: bool = True,
            lufs_target: float = -16.0, engine: str = "asetrate",
            extra_semitones: float = 0.0, make_flac: bool = True) -> str:
    """渲染 WAV + FLAC，返回本次使用的响度模式（two_pass/single_pass/off）。"""
    measured: dict | None = None
    if normalize and two_pass:
        measured = _measure_for_loudnorm(
            input_path, tp_target,
            _speed_chain(sample_rate, speed, pitch_link, engine, extra_semitones),
            lufs_target,
        )
    af, mode = _filter_chain(
        sample_rate, speed, pitch_link, normalize, limit, tp_target, measured,
        lufs_target, engine, extra_semitones,
    )
    proc = _run(
        [
            "-y", "-i", str(input_path),
            "-af", af,
            "-ar", str(sample_rate),
            "-c:a", "pcm_s16le",
            str(wav_path),
        ]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"WAV 渲染失败: {proc.stderr[-1200:]}")

    if not make_flac:
        return mode

    level = max(0, min(12, int(flac_level)))
    proc = _run(
        ["-y", "-i", str(wav_path), "-c:a", "flac",
         "-compression_level", str(level), str(flac_path)]
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FLAC 渲染失败: {proc.stderr[-1200:]}")
    return mode


def _quality_check(original: dict, output: dict, speed: float,
                   tp_target: float = -1.5) -> tuple[bool, list[str]]:
    notes: list[str] = []
    ok = True

    if not output.get("valid"):
        return False, ["输出文件无法被解码"]

    o_dur, n_dur = original.get("duration"), output.get("duration")
    if o_dur and n_dur:
        ratio = o_dur / n_dur
        notes.append(f"时长比 {ratio:.3f}（目标 {speed:.3f}）")
        if abs(ratio - speed) > 0.08:
            ok = False
            notes.append("时长与设定速度不一致")

    try:
        tp = float(output.get("loudness", {}).get("true_peak_dbtp", "-99"))
        notes.append(f"真峰值 {tp:.2f} dBTP")
        if tp > -0.3:
            ok = False
            notes.append("检测到潜在削波")
        elif tp > tp_target + 1.0:
            notes.append(f"真峰值高于目标 {tp_target:.2f} dBTP")
    except (TypeError, ValueError):
        pass

    try:
        lufs = float(output.get("loudness", {}).get("integrated_lufs", "-99"))
        notes.append(f"响度 {lufs:.2f} LUFS")
    except (TypeError, ValueError):
        pass

    return ok, notes


def _set(job_id: str, **fields) -> None:
    with LOCK:
        JOBS.setdefault(job_id, {}).update(fields)


def _progress(job_id: str, value: int, message: str) -> None:
    _set(job_id, progress=value, message=message)


def decode_ncm(path: Path) -> tuple[Path, bool]:
    """若输入是 NCM 则解码为 MP3，返回（实际路径，是否发生解码）。"""
    if not path.name.lower().endswith(".ncm"):
        return path, False
    try:
        import ncmdump  # 延迟导入，普通音频不依赖它
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("缺少 NCM 解码依赖 ncmdump") from exc
    decoded = path.with_suffix(".mp3")
    try:
        ncmdump.dump(str(path), str(decoded))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"NCM 解码失败：{exc}") from exc
    return decoded, True


def create_job(original_name: str, data: bytes) -> str:
    job_id = uuid.uuid4().hex[:12]
    name = safe_filename(original_name)
    input_path = UPLOADS / f"{job_id}_{name}"
    input_path.write_bytes(data)
    input_path, decoded_from_ncm = decode_ncm(input_path)

    job_dir = RESULTS / job_id
    job_dir.mkdir(exist_ok=True)
    _set(
        job_id,
        id=job_id,
        status="uploaded",
        progress=0,
        message="已上传，等待处理",
        input_path=str(input_path),
        input_name=name,
        decoded_from_ncm=decoded_from_ncm,
        result_dir=str(job_dir),
        created_at=time.time(),
    )
    _persist()
    return job_id


def create_reference(original_name: str, data: bytes) -> str:
    """上传参考音频（别人转好的版本），返回引用 id，仅用于参数反推。"""
    ref_id = uuid.uuid4().hex[:12]
    name = safe_filename(original_name)
    path = UPLOADS / f"ref_{ref_id}_{name}"
    path.write_bytes(data)
    path, _ = decode_ncm(path)
    with LOCK:
        JOBS.setdefault(f"ref:{ref_id}", {}).update(
            id=f"ref:{ref_id}", reference_path=str(path), reference_name=name
        )
    return ref_id


def run_match(job_id: str, ref_id: str) -> dict:
    """用原版任务与参考音频反推倍率，并把结果写入任务。"""
    with LOCK:
        job = JOBS.get(job_id)
        ref = JOBS.get(f"ref:{ref_id}")
    if not job:
        raise KeyError("原版任务不存在，请先上传原版音频")
    if not ref:
        raise KeyError("参考音频不存在，请重新上传")
    result = match_reference(Path(job["input_path"]), Path(ref["reference_path"]))
    _set(job_id, match_result=result)
    return result


def start_job(job_id: str, params: dict) -> None:
    with LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise KeyError(job_id)
    thread = threading.Thread(target=_process, args=(job_id, params), daemon=True)
    thread.start()


def start_batch(job_ids: list[str], params: dict) -> str:
    """串行批量处理多个已上传任务，返回批次 id。

    用单独线程逐个调用 _process，避免多个 FFmpeg 同时跑造成资源竞争；
    每个任务的状态仍可通过 /api/status 单独查询。
    """
    with LOCK:
        for jid in job_ids:
            if jid not in JOBS:
                raise KeyError(jid)
    batch_id = uuid.uuid4().hex[:12]
    with LOCK:
        BATCHES[batch_id] = {
            "id": batch_id,
            "job_ids": list(job_ids),
            "total": len(job_ids),
            "done": 0,
            "status": "running",
            "created_at": time.time(),
        }
    thread = threading.Thread(
        target=_batch_worker, args=(batch_id, list(job_ids), params), daemon=True
    )
    thread.start()
    return batch_id


def _batch_worker(batch_id: str, job_ids: list[str], params: dict) -> None:
    for jid in job_ids:
        with LOCK:
            if BATCHES.get(batch_id, {}).get("status") != "running":
                break
        try:
            _process(jid, params)  # 同步执行，串行
        except Exception:  # noqa: BLE001 — _process 内部已写 failed 状态
            pass
        with LOCK:
            if batch_id in BATCHES:
                BATCHES[batch_id]["done"] += 1
    with LOCK:
        if batch_id in BATCHES:
            BATCHES[batch_id]["status"] = "done"


def batch_status(batch_id: str) -> dict:
    with LOCK:
        b = BATCHES.get(batch_id)
        if not b:
            raise KeyError(batch_id)
        snapshot = dict(b)
    items = []
    for jid in snapshot["job_ids"]:
        with LOCK:
            j = JOBS.get(jid, {})
        items.append({
            "id": jid,
            "status": j.get("status"),
            "progress": j.get("progress"),
            "message": j.get("message"),
            "input_name": j.get("input_name"),
            "outputs": j.get("outputs"),
            "export_files": j.get("export_files"),
            "export_dir": j.get("export_dir"),
            "error": j.get("error"),
        })
    snapshot["items"] = items
    return snapshot


def _process(job_id: str, params: dict) -> None:
    try:
        _set(job_id, status="processing", progress=5, message="开始分析音频")
        with LOCK:
            job = JOBS[job_id]
        input_path = Path(job["input_path"])
        result_dir = Path(job["result_dir"])

        original = analyze(input_path)
        if not original["valid"]:
            raise RuntimeError("无法读取音频文件，请确认格式受支持且文件未损坏")
        _set(job_id, analysis=original)
        _progress(job_id, 20, "分析完成，开始转换")

        speed = float(params.get("speed", 1.18))
        speed = min(1.5, max(1.0, speed))
        pitch_link = bool(params.get("pitch_link", True))
        normalize = bool(params.get("normalize", True))
        limit = bool(params.get("limit", True))
        try:
            tp_target = float(params.get("tp_target", -1.5))
        except (TypeError, ValueError):
            tp_target = -1.5
        tp_target = min(-0.5, max(-6.0, tp_target))
        try:
            lufs_target = float(params.get("lufs_target", -16.0))
        except (TypeError, ValueError):
            lufs_target = -16.0
        lufs_target = min(-9.0, max(-23.0, lufs_target))
        try:
            flac_level = int(params.get("flac_level", 5))
        except (TypeError, ValueError):
            flac_level = 5
        flac_level = max(0, min(12, flac_level))
        two_pass = bool(params.get("two_pass", True))
        engine = str(params.get("engine", "asetrate"))
        if engine not in ("asetrate", "rubberband"):
            engine = "asetrate"
        try:
            extra_semitones = float(params.get("extra_semitones", 0.0))
        except (TypeError, ValueError):
            extra_semitones = 0.0
        extra_semitones = min(12.0, max(-12.0, extra_semitones))
        sample_rate = int(original.get("sample_rate") or 44100)

        wav_path = result_dir / "nightcore_version.wav"
        flac_path = result_dir / "nightcore_version.flac"
        mp3_path = result_dir / "nightcore_version.mp3"
        report_path = result_dir / "nightcore_report.txt"
        refresh_export_dir()

        export_format = str(params.get("export_format", "auto"))
        if export_format not in ("auto", "flac", "mp3"):
            export_format = "auto"
        plan = plan_export(original, speed, export_format)
        _set(job_id, export_plan=plan)

        passed = False
        notes: list[str] = []
        last_output: dict = {}
        used_speed = speed
        loudness_mode = "off"
        for attempt in range(3):
            current_speed = round(speed - attempt * 0.03, 4)
            used_speed = current_speed
            _progress(job_id, 30 + attempt * 15,
                      f"转换中（第 {attempt + 1} 次，速度 {current_speed:.2f}x）")
            loudness_mode = _render(
                input_path, wav_path, flac_path, sample_rate,
                current_speed, pitch_link, normalize, limit, tp_target,
                flac_level, two_pass, lufs_target, engine, extra_semitones,
                make_flac=(plan["format"] == "flac"),
            )
            _progress(job_id, 65 + attempt * 10, "质检中")
            output = analyze(wav_path, with_bpm=False)
            last_output = output
            passed, notes = _quality_check(original, output, current_speed, tp_target)
            if passed:
                break

        speed = used_speed
        import math
        linked_semitones = 12 * math.log2(speed) if pitch_link else 0.0
        semitone_value = linked_semitones + extra_semitones
        output_duration = (last_output or {}).get("duration") if wav_path.exists() else None
        fmt = plan["format"]
        flac_kbps = None
        mp3_kbps = None
        if fmt == "flac" and output_duration and flac_path.exists():
            flac_kbps = flac_path.stat().st_size * 8 / output_duration / 1000
        if fmt == "mp3":
            _progress(job_id, 80, "编码 MP3")
            _encode_mp3(wav_path, mp3_path, plan.get("bitrate_kbps"))
            if output_duration and mp3_path.exists():
                mp3_kbps = mp3_path.stat().st_size * 8 / output_duration / 1000
                plan["actual_mp3_mb"] = round(mp3_path.stat().st_size / 1024 / 1024, 1)
        if fmt == "flac" and flac_path.exists():
            plan["actual_flac_mb"] = round(flac_path.stat().st_size / 1024 / 1024, 1)
        if fmt == "mp3" and mp3_path.exists():
            _progress(job_id, 88, "零差测试")
            plan["null_db"] = measure_null_db(wav_path, mp3_path)
        _set(job_id, export_plan=plan)
        export_files = export_names(job["input_name"], speed, semitone_value)

        lines = [
            "Nightcore Birth 转换完成" if passed else "Nightcore Birth 转换完成（质检有警告）",
            "",
            f"原文件名: {job['input_name']}",
            f"原始时长: {original.get('duration')} 秒",
            f"输出时长: {output_duration} 秒",
            ((f"FLAC: 无损，压缩级别 {flac_level}"
              + (f"，平均码率 {flac_kbps:.1f} kbps" if flac_kbps else "")) if fmt == "flac"
             else (f"MP3: {plan.get('bitrate_kbps')} kbps CBR"
                   + (f"，实际 {mp3_kbps:.1f} kbps" if mp3_kbps else "")
                   + (f"，二次编码误差 {plan['null_db']} dB" if plan.get("null_db") is not None else ""))),
            f"速度倍率: {speed:.3f}x（{speed_standard_name(speed)}）",
            f"变速引擎: {'Rubber Band（高质量）' if engine == 'rubberband' else 'FFmpeg asetrate（原引擎）'}",
            f"音高变化: {'+' if semitone_value >= 0 else ''}{semitone_value:.2f} 半音"
            f"（速度联动 {linked_semitones:+.2f} + 微调 {extra_semitones:+.2f}）",
            f"响度处理: {'标准化' if normalize else '未启用'}"
            + (f"（{('两遍精准' if loudness_mode == 'two_pass' else '单遍' if loudness_mode == 'single_pass' else '降级')}）"
               if normalize else ""),
            f"响度目标: {lufs_target:.1f} LUFS（{loudness_standard_name(lufs_target)}）" if normalize else "响度目标: 未启用",
            f"防爆音: {'开启' if limit else '关闭'}",
            f"真峰值目标: {tp_target:.2f} dBTP",
            f"输入来源: {'NCM 解码' if job.get('decoded_from_ncm') else '原始音频'}",
            "",
            "原始音频分析:",
            f"  编码: {original.get('codec')}",
            f"  采样率: {original.get('sample_rate')} Hz",
            f"  声道: {original.get('channels')}",
            f"  响度: {original.get('loudness', {}).get('integrated_lufs')} LUFS",
            f"  真峰值: {original.get('loudness', {}).get('true_peak_dbtp')} dBTP",
            f"  是否削波: {'是' if original.get('clipping') else '否'}",
            f"  BPM: {original.get('tempo_estimate') if original.get('tempo_estimate') else '未检测'}",
            f"  源码率: {original.get('source_kbps') or '—'} kbps",
            f"  真实高频上限: {original.get('bandwidth_khz') or '未测'} kHz",
            (f"  高频断崖: {original.get('cliff_khz')} kHz 处陡降 {original.get('cliff_db')} dB（疑似有损转存）"
             if original.get("cliff_khz") else
             (f"  高频断崖: 无（最大陡降 {original.get('cliff_db')} dB，属自然滚降）"
              if original.get("cliff_db") is not None else "  高频断崖: 未测")),
            "",
            "导出格式决策:",
            f"  {plan['reason']}",
            "",
            "质检结果:",
            *[f"  - {n}" for n in notes],
            f"  结论: {'PASS' if passed else 'REWORK（已重试 2 次）'}",
            "",
            "任务目录文件（不导出）:",
            f"  {wav_path.name}（渲染中间件，供质检与试听）",
            *([f"  {flac_path.name}"] if fmt == "flac" else [f"  {mp3_path.name}"]),
            f"  {report_path.name}",
            "",
            "固定格式导出（输出文件夹）:",
            f"  文件夹: {EXPORT_DIR}",
            *([f"  FLAC: {export_files['flac']}"] if fmt == "flac" else [f"  MP3: {export_files['mp3']}"]),
            f"  报告: {export_files['report']}",
        ]
        report_path.write_text("\n".join(lines), encoding="utf-8")
        sources: dict = {"report": report_path}
        if fmt == "flac":
            sources["flac"] = flac_path
        else:
            sources["mp3"] = mp3_path
        copied = copy_exports(sources, export_files)

        _set(
            job_id,
            status="done" if passed else "warning",
            progress=100,
            message="处理完成" if passed else "处理完成但质检有警告",
            speed=speed,
            engine=engine,
            extra_semitones=round(extra_semitones, 2),
            linked_semitones=round(linked_semitones, 2),
            semitones=round(semitone_value, 2),
            tp_target=tp_target,
            lufs_target=lufs_target,
            loudness_standard=loudness_standard_name(lufs_target) if normalize else "未启用",
            speed_standard=speed_standard_name(speed),
            loudness_mode=loudness_mode,
            flac_level=flac_level,
            flac_kbps=round(flac_kbps, 1) if flac_kbps else None,
            mp3_kbps=round(mp3_kbps, 1) if mp3_kbps else None,
            export_format=fmt,
            export_plan=plan,
            output_duration=output_duration,
            outputs=dict(
                {"wav": wav_path.name, "report": report_path.name},
                **({"flac": flac_path.name} if fmt == "flac" else {"mp3": mp3_path.name}),
            ),
            export_dir=str(EXPORT_DIR),
            export_files=copied,
            report="\n".join(lines),
            qc_notes=notes,
            qc_pass=passed,
        )
        _persist()
    except Exception as exc:  # noqa: BLE001
        _set(job_id, status="failed", progress=100, message="处理失败", error=str(exc))
        _persist()
