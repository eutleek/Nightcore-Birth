"""Nightcore 转换工具本地 Web 服务（仅用 Python 标准库）。"""
from __future__ import annotations

import json
import mimetypes
import re
import shutil
import subprocess
import sys
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import core


def audio_ctype(name: str) -> str:
    """显式给出常见音频类型，避免 Windows 上 .flac 落到 octet-stream。"""
    ext = Path(name).suffix.lower()
    if ext == ".flac":
        return "audio/flac"
    if ext == ".mp3":
        return "audio/mpeg"
    return mimetypes.guess_type(name)[0] or "application/octet-stream"

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nightcore 转换工具</title>
<style>
:root{--bg:#f6f7fb;--card:#ffffff;--ink:#1b2233;--muted:#68718a;--line:#e3e7f0;--accent:#5b5bd6;--accent2:#7c3aed;--ok:#0f9d58;--warn:#d97706;--err:#dc2626}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:920px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:28px;margin:0 0 6px;letter-spacing:-.5px}.sub{color:var(--muted);margin:0 0 24px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:22px;margin-bottom:18px;box-shadow:0 4px 18px rgba(24,32,64,.04)}
.card h2{font-size:16px;margin:0 0 14px;display:flex;align-items:center;gap:8px}.card h2 span{width:22px;height:22px;border-radius:7px;background:#eeecff;color:var(--accent);display:grid;place-items:center;font-size:12px}
.drop{border:2px dashed #cdd4e6;border-radius:14px;padding:28px;text-align:center;cursor:pointer;transition:.2s;background:#fbfcff}
.drop:hover,.drop.over{border-color:var(--accent);background:#f4f3ff}.drop input{display:none}.drop b{color:var(--accent)}
.row{display:flex;gap:14px;align-items:center;flex-wrap:wrap}.file-chip{background:#f0f2f8;border-radius:10px;padding:8px 12px;font-size:13px;color:var(--muted)}
label.field{display:flex;flex-direction:column;gap:7px;font-size:13px;color:var(--muted);min-width:220px;flex:1}
input[type=range]{accent-color:var(--accent)}.val{font-weight:700;color:var(--accent)}
.checks{display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;font-size:14px}.checks label{display:flex;gap:7px;align-items:center;cursor:pointer}
button{border:0;border-radius:10px;padding:11px 20px;font-size:14px;font-weight:600;cursor:pointer;background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;box-shadow:0 4px 12px rgba(91,91,214,.25)}
button:disabled{opacity:.5;cursor:not-allowed;box-shadow:none}.ghost{background:#eef0f6;color:var(--ink);box-shadow:none}
.progress{height:8px;border-radius:99px;background:#eceef5;overflow:hidden;margin:14px 0 6px}.bar{height:100%;width:0;background:linear-gradient(90deg,var(--accent),#22c55e);transition:width .35s}
.msg{font-size:13px;color:var(--muted)}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.stat{background:#f8f9fd;border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:13px}.stat b{display:block;font-size:15px;color:var(--ink)}
audio{width:100%;height:40px}.dl{display:inline-flex;align-items:center;gap:6px;text-decoration:none;background:#eef0f6;color:var(--ink);border-radius:9px;padding:8px 12px;font-size:13px;font-weight:600;margin:4px 6px 0 0}
pre{white-space:pre-wrap;word-break:break-word;background:#f7f8fc;border:1px solid var(--line);border-radius:10px;padding:14px;font-size:12px;color:#374151;max-height:260px;overflow:auto}
.badge{display:inline-block;padding:3px 9px;border-radius:99px;font-size:12px;font-weight:700}.ok{background:#e7f7ed;color:var(--ok)}.warn{background:#fff3e0;color:var(--warn)}.err{background:#fee2e2;color:var(--err)}
.abbar{background:#f8f9fd;border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.abbar input[type=range]{width:100%;accent-color:var(--accent)}
.abtime{display:flex;justify-content:space-between;font-size:12px;color:var(--muted);margin-top:6px}
.ablegend{font-size:11px;color:var(--muted);margin-top:2px}
.ab-hidden{display:none}
.hide{display:none!important}@media(max-width:640px){.grid{grid-template-columns:1fr}}
.modal{position:fixed;inset:0;background:rgba(20,26,44,.45);display:flex;align-items:center;justify-content:center;z-index:50;padding:20px}
.modal-box{background:#fff;border-radius:16px;width:min(560px,100%);max-height:86vh;display:flex;flex-direction:column;box-shadow:0 18px 50px rgba(16,24,48,.24)}
.modal-head{display:flex;align-items:center;justify-content:space-between;padding:16px 18px;border-bottom:1px solid var(--line)}
.dir-path{font:13px/1.5 ui-monospace,Menlo,Consolas,monospace;color:var(--muted);padding:10px 18px;word-break:break-all;background:#fafbfe;border-bottom:1px solid var(--line)}
.dir-quick{display:flex;flex-wrap:wrap;gap:8px;padding:12px 18px;border-bottom:1px solid var(--line)}
.dir-list{overflow:auto;padding:6px 10px;flex:1;min-height:180px}
.dir-item{display:flex;gap:8px;align-items:center;padding:7px 10px;border-radius:9px;cursor:pointer;font-size:14px}
.dir-item:hover{background:#f2f4fb}.dir-item.on{background:#eef0fe;color:#4f46e5;font-weight:600}
.modal-foot{display:flex;justify-content:space-between;gap:10px;padding:14px 18px;border-top:1px solid var(--line)}
.tabs{display:flex;gap:6px;padding:6px;background:#e9ecf9;border-radius:12px;width:max-content;margin:0 0 18px}
.tab{border:0;background:transparent;color:var(--muted);font-family:inherit;font-size:14px;font-weight:600;padding:9px 20px;border-radius:9px;cursor:pointer;transition:background .15s,color .15s}
.tab:hover{color:var(--ink)}
.tab.active{background:#fff;color:var(--ink);box-shadow:0 2px 10px rgba(24,32,64,.08)}
.tab.cond{display:none}
.wrap .card{display:none}
.wrap .card.on{display:block}
.wrap .card.on.hide{display:none}
</style>
</head>
<body>
<div class="wrap">
  <h1>Nightcore 转换工具</h1>
  <p class="sub">上传音频 → 自动分析 → 变速变调 → 温和响度处理 → 质检 → 导出 FLAC / WAV</p>

  <div class="tabs" id="tabBar">
    <button class="tab active" data-pane="upload" type="button">转换</button>
    <button class="tab" data-pane="ref" type="button">参考匹配</button>
    <button class="tab" data-pane="params" type="button">转换参数</button>
    <button class="tab cond" data-pane="analysis" type="button">分析</button>
    <button class="tab cond" data-pane="result" type="button">结果</button>
    <button class="tab cond" data-pane="ab" type="button">A-B 试听</button>
    <button class="tab cond" data-pane="spec" type="button">频谱</button>
    <button class="tab cond" data-pane="report" type="button">报告</button>
    <button class="tab" data-pane="batch" type="button">批量</button>
    <button class="tab" data-pane="cleanup" type="button">任务</button>
  </div>

  <div class="card on" data-pane="upload">
    <h2><span>1</span>上传音频</h2>
    <div class="drop" id="drop">
      <input type="file" id="file" accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm">
      <div>点击选择文件，或把音频拖到这里</div>
      <div style="font-size:12px;color:var(--muted);margin-top:6px">支持 MP3 / WAV / FLAC / M4A / NCM（网易云），原文件不会被修改</div>
    </div>
    <div id="fileInfo" class="file-chip hide"></div>

    <div class="row" style="margin-top:16px;align-items:flex-end">
      <label class="field" style="flex:2;min-width:320px">输出文件夹
        <input type="text" id="exportDirInput" spellcheck="false" placeholder="默认为下载文件夹"
               style="font-size:13px;padding:8px;border:1px solid var(--line);border-radius:9px">
      </label>
      <button class="ghost" id="pickDirBtn" style="font-size:13px;font-weight:600;padding:9px 14px">更改文件夹</button>
      <button class="ghost" id="openDirBtn" style="font-size:13px;font-weight:600;padding:9px 14px">打开文件夹</button>
    </div>
    <div class="msg" id="exportDirMsg" style="margin-top:6px">默认为下载文件夹；可直接输入完整路径，或只写桌面/下载里已有的文件夹名（如 20261129）后回车</div>

    <div id="dirModal" class="modal hide">
      <div class="modal-box">
        <div class="modal-head"><b id="dirTitle">选择输出文件夹</b>
          <button class="ghost" id="dirClose" style="padding:4px 12px;font-size:13px">关闭</button></div>
        <div class="dir-path" id="dirPath">此电脑</div>
        <div class="dir-quick" id="dirQuick"></div>
        <div class="dir-list" id="dirList"></div>
        <div class="modal-foot">
          <button class="ghost" id="dirUp" style="font-size:13px;padding:8px 14px">上一级</button>
          <div style="display:flex;gap:10px">
            <button class="ghost" id="dirCancel" style="font-size:13px;padding:8px 14px">取消</button>
            <button id="dirUse" style="font-size:13px;padding:8px 16px">用这个文件夹</button>
          </div>
        </div>
      </div>
    </div>

    <div style="margin-top:16px"><button id="startTop" disabled>开始转换</button></div>
    <div class="progress"><div class="bar" id="topBar"></div></div>
    <div class="row" style="margin-top:2px;align-items:center;justify-content:space-between;gap:12px">
      <div class="msg" id="topMsg" style="margin:0">请先上传音频文件，选好后这里也能直接开始</div>
      <button class="ghost hide" id="openFileBtn" style="font-size:13px;font-weight:600;padding:7px 14px;white-space:nowrap">打开文件</button>
    </div>
  </div>

  <div class="card" data-pane="ref">
    <h2><span>2</span>参考音频匹配（可选）</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">上传别人转好的 Nightcore，自动反推它用了多少倍速 / 半音，一键复刻。需先上传原版。</p>
    <div class="row">
      <label class="field">参考音频
        <input type="file" id="refFile" accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm" style="font-size:13px">
      </label>
      <button class="ghost" id="matchBtn" disabled>反推参数</button>
    </div>
    <div id="matchBox" class="stat hide" style="margin-top:12px"></div>
  </div>

  <div class="card" id="paramsCard" data-pane="params">
    <h2><span>3</span>转换参数<button class="ghost" id="resetParams" style="margin-left:auto;font-size:12px;font-weight:600;padding:5px 11px;border-radius:8px">恢复默认设置</button></h2>
    <div class="row">
      <label class="field">速度预设
        <select id="preset">
          <option value="modern">经典标准（1.35x，约 +5.2 半音）</option>
          <option value="original">原始模板（1.28x，约 +4.3 半音）</option>
          <option value="classic">经典 Nightcore（1.18x，约 +2.87 半音）</option>
          <option value="soft" selected>柔和复刻（1.15x，约 +2.42 半音）</option>
          <option value="light">轻度加速（1.10x，约 +1.65 半音）</option>
          <option value="custom">自定义</option>
        </select>
      </label>
      <label class="field">速度倍率
        <input type="range" id="speed" min="1.05" max="1.5" step="0.01" value="1.15">
      </label>
      <div class="stat" style="min-width:150px">当前速度 <b id="speedVal" class="val">1.15x</b><span id="pitchVal">约 +2.42 半音</span></div>
    </div>
    <div class="row" style="margin-top:12px">
      <label class="field">变速引擎
        <select id="engine">
          <option value="rubberband" selected>Rubber Band（高质量，推荐）</option>
          <option value="asetrate">FFmpeg asetrate（原引擎）</option>
        </select>
      </label>
      <label class="field">音高微调（半音）
        <input type="range" id="extraPitch" min="-12" max="12" step="0.5" value="0">
      </label>
      <div class="stat" style="min-width:150px">额外 <b id="extraPitchVal" class="val">0 半音</b><span id="totalPitch">总变化 +2.42 半音</span></div>
    </div>
    <div class="row" style="margin-top:12px">
      <label class="field">真峰值目标（防爆音）
        <input type="range" id="tp" min="-6" max="-0.5" step="0.1" value="-1.5">
      </label>
      <div class="stat" style="min-width:150px">目标 <b id="tpVal" class="val">-1.5 dBTP</b></div>
      <label class="field" style="max-width:200px">响度标准
        <select id="lufs">
          <option value="-16" selected>Apple Music（−16 LUFS）</option>
          <option value="-14">Spotify / YouTube（−14）</option>
          <option value="-13">Amazon Music（−13）</option>
          <option value="-18">播客常用（−18）</option>
          <option value="-23">EBU R128 广播（−23）</option>
        </select>
      </label>
      <label class="field" style="max-width:200px">FLAC 压缩级别
        <select id="flacLevel">
          <option value="5" selected>5（默认，速度与体积平衡）</option>
          <option value="8">8（更小，编码慢一点）</option>
          <option value="12">12（最小，编码最慢）</option>
          <option value="0">0（最快，体积最大）</option>
        </select>
      </label>
    </div>
    <div class="checks">
      <label><input type="checkbox" id="pitchLink" checked> 音高与速度联动（传统 Nightcore）</label>
      <label><input type="checkbox" id="normalize" checked> 响度标准化</label>
      <label><input type="checkbox" id="twoPass" checked> 两遍精准归一化（更准、更保动态）</label>
      <label><input type="checkbox" id="limit" checked> 防爆音限制</label>
    </div>
    <div style="margin-top:18px"><button id="start" disabled>开始转换</button></div>
    <div class="progress"><div class="bar" id="bar"></div></div>
    <div class="msg" id="msg">请先上传音频文件</div>
  </div>

  <div class="card hide" id="analysisCard" data-pane="analysis">
    <h2><span>4</span>原始音频分析</h2>
    <div class="grid" id="analysisGrid"></div>
  </div>

  <div class="card hide" id="resultCard" data-pane="result">
    <h2><span>5</span>转换结果 <span id="qcBadge"></span></h2>
    <div class="grid" id="resultStats"></div>
    <div style="margin-top:16px">
      <div style="font-size:13px;color:var(--muted);margin-bottom:5px">WAV（无损）</div><audio id="wavPlayer" controls></audio>
      <div style="font-size:13px;color:var(--muted);margin:12px 0 5px">FLAC（无损压缩）</div><audio id="flacPlayer" controls></audio>
    </div>
    <div id="downloads" style="margin-top:14px"></div>
  </div>

  <div class="card hide" id="abCard" data-pane="ab">
    <h2 style="margin-top:0"><span>A</span>A-B 同步试听对比</h2>
    <p class="sub" style="font-size:12px;margin:0 0 10px">共用一个时间轴（以原版秒数为准），成品按速度倍率自动对齐。播放中只有漂移超过 0.15 秒才悄悄校正一次，不会反复跳转打断播放。</p>
    <div class="row" style="margin-bottom:10px">
      <button id="abPlay">▶ 同步播放</button>
      <button class="ghost" id="abPause">⏸ 暂停</button>
      <label class="checks" style="margin:0"><span><input type="checkbox" id="abBoth" checked> B 轨同时播放</span></label>
      <span class="msg" id="abState">未播放</span>
    </div>
    <div class="abbar">
      <input type="range" id="abSeek" min="0" max="1000" value="0" step="1">
      <div class="abtime"><span id="abNowA">A 0:00 / 0:00</span><span id="abNowB">B 0:00 / 0:00</span></div>
      <div class="ablegend">拖动滑杆，两条轨道跳到同一音乐位置</div>
    </div>
    <audio id="origPlayer" preload="auto" class="ab-hidden"></audio>
    <audio id="compPlayer" preload="auto" class="ab-hidden"></audio>
  </div>

  <div class="card hide" id="specCard" data-pane="spec">
    <h2 style="margin-top:0"><span>S</span>频谱对比</h2>
    <p class="sub" style="font-size:12px;margin:0 0 10px">横轴频率（对数，20Hz–11kHz），纵轴相对能量 dB。虚线为原版，实线为成品。</p>
    <div id="spectrumBox" style="min-height:40px;color:var(--muted);font-size:13px">点下方按钮生成频谱图</div>
    <button class="ghost" id="specBtn" style="margin-top:8px">生成频谱对比图</button>
  </div>

  <div class="card hide" id="reportCard" data-pane="report">
    <h2 style="margin-top:0"><span>6</span>处理报告</h2>
    <pre id="report"></pre>
  </div>

  <div class="card" data-pane="batch">
    <h2><span>B</span>批量处理</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">一次选择多首，用上面同一组参数串行转换（避免资源争抢）。</p>
    <div class="drop" id="batchDrop">
      <input type="file" id="batchFiles" multiple accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm">
      <div>点击选择多首，或把多个文件拖到这里</div>
      <div style="font-size:12px;color:var(--muted);margin-top:6px">不改变上面的单曲参数；逐首排队处理</div>
    </div>
    <div style="margin-top:12px"><button id="batchStart" disabled>开始批量转换</button></div>
    <div class="progress"><div class="bar" id="batchBar"></div></div>
    <div class="msg" id="batchMsg">请先选择多个文件</div>
    <div id="batchList" style="margin-top:12px"></div>
  </div>

  <div class="card" data-pane="cleanup">
    <h2><span>7</span>任务与清理</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">任务索引存在 state.json，重启服务后历史成品仍可下载；上传的原文件和中间产物按保留天数清理。</p>
    <div class="row">
      <label class="field" style="max-width:180px">保留天数
        <input type="number" id="keepDays" value="14" min="1" max="365" style="font-size:13px;padding:8px;border:1px solid var(--line);border-radius:9px">
      </label>
      <button class="ghost" id="cleanupBtn">清理旧任务文件</button>
      <span class="msg" id="cleanupMsg">—</span>
    </div>
  </div>

</div>
<script>
const $ = id => document.getElementById(id);
let jobId = null, timer = null, refId = null;
let batchTimer = null, batchId = null;
const semitones = s => 12 * Math.log2(s);
const currentParams = () => ({
  speed: parseFloat($('speed').value),
  pitch_link: $('pitchLink').checked,
  normalize: $('normalize').checked,
  two_pass: $('twoPass').checked,
  limit: $('limit').checked,
  tp_target: parseFloat($('tp').value),
  lufs_target: parseFloat($('lufs').value),
  engine: $('engine').value,
  extra_semitones: parseFloat($('extraPitch').value),
  flac_level: parseInt($('flacLevel').value, 10)
});

const startBtns = ['start', 'startTop'].map(id => $(id));
function setStartEnabled(on){ startBtns.forEach(b => b.disabled = !on); }

function setMsg(t){ $('msg').textContent = t; $('topMsg').textContent = t; }
function resetResult(){ ['resultCard','analysisCard','abCard','specCard','reportCard'].forEach(id => $(id).classList.add('hide')); $('bar').style.width='0%'; $('topBar').style.width='0%'; $('openFileBtn').classList.add('hide'); syncTabs(); }

function updatePitchDisplay(){
  const s = parseFloat($('speed').value);
  const linked = $('pitchLink').checked ? semitones(s) : 0;
  const extra = parseFloat($('extraPitch').value);
  const total = linked + extra;
  $('speedVal').textContent = s.toFixed(2) + 'x';
  $('pitchVal').textContent = $('pitchLink').checked ? ('约 +' + linked.toFixed(2) + ' 半音') : '保持原音高';
  $('extraPitchVal').textContent = (extra>=0?'+':'') + extra.toFixed(1) + ' 半音';
  $('totalPitch').textContent = '总变化 ' + (total>=0?'+':'') + total.toFixed(2) + ' 半音';
}
$('speed').addEventListener('input', updatePitchDisplay);
$('extraPitch').addEventListener('input', updatePitchDisplay);
$('pitchLink').addEventListener('change', updatePitchDisplay);
$('tp').addEventListener('input', () => { $('tpVal').textContent = parseFloat($('tp').value).toFixed(1) + ' dBTP'; });
function syncNormControls(){
  const on = $('normalize').checked;
  $('twoPass').disabled = !on;
  $('lufs').disabled = !on;
  $('twoPass').parentElement.style.opacity = on ? '1' : '.45';
  $('lufs').parentElement.style.opacity = on ? '1' : '.45';
}
$('normalize').addEventListener('change', syncNormControls);
syncNormControls();
const PRESET_SPEED = {modern:1.35, original:1.28, classic:1.18, soft:1.15, light:1.10};
$('preset').addEventListener('change', () => {
  const v = $('preset').value;
  if(PRESET_SPEED[v]) $('speed').value = String(PRESET_SPEED[v]);
  $('speed').dispatchEvent(new Event('input'));
});
$('speed').addEventListener('change', () => {
  const s = parseFloat($('speed').value);
  const hit = Object.keys(PRESET_SPEED).find(k => Math.abs(PRESET_SPEED[k]-s) < 0.005);
  $('preset').value = hit || 'custom';
  updatePitchDisplay();
});

// ===== 恢复默认设置（与页面初始值保持一致）=====
$('resetParams').onclick = () => {
  $('preset').value = 'soft';
  $('speed').value = '1.15';
  $('engine').value = 'rubberband';
  $('extraPitch').value = '0';
  $('tp').value = '-1.5';
  $('lufs').value = '-16';
  $('flacLevel').value = '5';
  $('pitchLink').checked = true;
  $('normalize').checked = true;
  $('twoPass').checked = true;
  $('limit').checked = true;
  syncNormControls();
  updatePitchDisplay();
  $('tpVal').textContent = '-1.5 dBTP';
  const btn = $('resetParams');
  btn.textContent = '已恢复';
  setTimeout(() => { btn.textContent = '恢复默认设置'; }, 1500);
};

const drop = $('drop');
drop.addEventListener('click', () => $('file').click());
drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('over'); });
drop.addEventListener('dragleave', () => drop.classList.remove('over'));
drop.addEventListener('drop', e => { e.preventDefault(); drop.classList.remove('over'); if(e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
$('file').addEventListener('change', e => { if(e.target.files[0]) upload(e.target.files[0]); });

// ===== 输出文件夹（与转换参数互不影响，恢复默认不会动它）=====
async function loadExportDir(){
  try{
    const j = await (await fetch('/api/exportdir')).json();
    if(!j.ok) return;
    $('exportDirInput').value = j.path;
    $('exportDirMsg').textContent = '';
  }catch(e){}
}
async function saveExportDir(path){
  const j = await (await fetch('/api/exportdir',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path})})).json();
  if(!j.ok) throw new Error(j.error || '设置失败');
  $('exportDirInput').value = j.path;
  $('exportDirMsg').textContent = '已保存：' + j.path;
  return j;
}
$('pickDirBtn').onclick = () => openDirPicker();

// 页面内文件夹选择器：逐层浏览真实目录，不依赖系统弹窗
let dirCur = '';
const escHtml = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function dirLoad(path){
  const url = '/api/fs/list' + (path ? '?path=' + encodeURIComponent(path) : '');
  const j = await (await fetch(url)).json();
  if(!j.ok) throw new Error(j.error || '读取失败');
  dirCur = j.path;
  $('dirPath').textContent = dirCur || '此电脑';
  $('dirUse').disabled = !dirCur;
  $('dirUp').disabled = !dirCur;
  $('dirUp').dataset.up = j.parent || '';
  const cur = $('exportDirInput').value.trim().toLowerCase();
  $('dirQuick').innerHTML =
    (j.shortcuts || []).map(s => `<button class="ghost" style="font-size:12px;padding:5px 10px" data-go="${escHtml(s.path)}">${escHtml(s.name)}</button>`).join('')
    + '<button class="ghost" style="font-size:12px;padding:5px 10px" data-go="">此电脑</button>';
  $('dirList').innerHTML = (j.dirs || []).map(d =>
    `<div class="dir-item${d.path.toLowerCase() === cur ? ' on' : ''}" data-go="${escHtml(d.path)}">📁 <span>${escHtml(d.name)}</span></div>`
  ).join('') || '<div class="msg" style="padding:12px">这里没有子文件夹</div>';
  $('dirList').querySelectorAll('.dir-item').forEach(el => el.onclick = () => dirLoad(el.dataset.go));
  $('dirQuick').querySelectorAll('button').forEach(el => el.onclick = () => dirLoad(el.dataset.go));
}
async function openDirPicker(){
  $('dirModal').classList.remove('hide');
  $('dirList').innerHTML = '<div class="msg" style="padding:12px">正在读取…</div>';
  try{ await dirLoad($('exportDirInput').value.trim()); }
  catch(e){ $('dirList').innerHTML = '<div class="msg" style="padding:12px;color:var(--err)">' + escHtml(e.message) + '</div>'; }
}
$('dirClose').onclick = () => $('dirModal').classList.add('hide');
$('dirCancel').onclick = () => $('dirModal').classList.add('hide');
$('dirModal').addEventListener('click', e => { if(e.target.id === 'dirModal') $('dirModal').classList.add('hide'); });
$('dirUp').onclick = () => { if($('dirUp').dataset.up !== undefined) dirLoad($('dirUp').dataset.up); };
$('dirUse').onclick = async () => {
  if(!dirCur) return;
  try{ await saveExportDir(dirCur); $('dirModal').classList.add('hide'); }
  catch(e){ $('exportDirMsg').textContent = '设置失败：' + e.message; }
};
$('exportDirInput').addEventListener('keydown', e => {
  if(e.key !== 'Enter') return;
  e.preventDefault();
  saveExportDir($('exportDirInput').value.trim())
    .catch(err => { $('exportDirMsg').textContent = '设置失败：' + err.message; });
});
$('openDirBtn').onclick = async () => {
  const btn = $('openDirBtn');
  btn.disabled = true;
  try{
    const j = await (await fetch('/api/openfolder',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({path:$('exportDirInput').value.trim()})})).json();
    if(!j.ok) throw new Error(j.error || '打不开文件夹');
    $('exportDirMsg').textContent = '已在资源管理器打开：' + j.path;
  }catch(e){ $('exportDirMsg').textContent = '打开失败：' + e.message; }
  finally{ setTimeout(() => { btn.disabled = false; }, 800); }
};
$('openFileBtn').onclick = async () => {
  if(!jobId) return;
  const btn = $('openFileBtn');
  btn.disabled = true;
  try{
    const j = await (await fetch('/api/openfile',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({job:jobId, kind:'flac'})})).json();
    if(!j.ok) throw new Error(j.error || '打不开文件');
    setMsg('已用默认播放器打开：' + j.path.split(/[\\/]/).pop());
  }catch(e){ setMsg('打开失败：' + e.message); }
  finally{ setTimeout(() => { btn.disabled = false; }, 800); }
};
// ===== 标签页：每张卡片一个页签 =====
const cardOf = pane => document.querySelector('.wrap .card[data-pane="' + pane + '"]');
function setPane(pane){
  if(!cardOf(pane)) pane = 'upload';
  document.querySelectorAll('.wrap .card').forEach(c => c.classList.toggle('on', c.dataset.pane === pane));
  $('tabBar').querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.pane === pane));
  history.replaceState(null, '', pane === 'upload' ? '#' : '#' + pane);
}
function syncTabs(){
  $('tabBar').querySelectorAll('.tab.cond').forEach(b => {
    const card = cardOf(b.dataset.pane);
    b.style.display = (card && !card.classList.contains('hide')) ? 'inline-block' : 'none';
  });
  const active = $('tabBar').querySelector('.tab.active');
  if(!active || active.style.display === 'none') setPane('upload');
}
$('tabBar').querySelectorAll('.tab').forEach(btn => { btn.onclick = () => setPane(btn.dataset.pane); });
setPane((location.hash || '').replace('#','') || 'upload');
syncTabs();

loadExportDir();

async function upload(file){
  resetResult(); setMsg('正在上传…');
  try{
    const r = await fetch('/api/upload', {method:'POST', headers:{'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(file.name)}, body:file});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '上传失败');
    jobId = j.job_id;
    $('fileInfo').textContent = '已选择：' + file.name + '（' + (file.size/1048576).toFixed(2) + ' MB）';
    $('fileInfo').classList.remove('hide');
    setStartEnabled(true);
    $('matchBtn').disabled = !refId;
    setMsg('就绪，点击“开始转换”');
  }catch(e){ setMsg('上传失败：' + e.message); }
}

$('refFile').addEventListener('change', async e => {
  const f = e.target.files[0];
  if(!f) return;
  setMsg('正在上传参考音频…');
  try{
    const r = await fetch('/api/reference', {method:'POST', headers:{'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(f.name)}, body:f});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '上传失败');
    refId = j.ref_id;
    $('matchBtn').disabled = !jobId;
    setMsg('参考音频就绪' + (jobId ? '，点击“反推参数”' : '，请先上传原版'));
  }catch(err){ setMsg('参考音频上传失败：' + err.message); }
});

$('matchBtn').addEventListener('click', async () => {
  if(!jobId || !refId) return;
  $('matchBtn').disabled = true;
  setMsg('正在反推参数（互相关扫描，约需数十秒）…');
  try{
    const r = await fetch('/api/match', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({job_id:jobId,ref_id:refId})});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '反推失败');
    const m = j.result;
    $('matchBox').innerHTML = `<span style="color:var(--muted)">反推结果</span><b>速度 ${m.speed.toFixed(2)}x · ${m.semitones>=0?'+':''}${m.semitones} 半音</b>` +
      `<span style="font-size:12px;color:var(--muted)">相关系数 ${m.correlation} · 可信度 ${m.confidence} · ${m.message}</span>` +
      `<button class="ghost" id="applyBtn" style="margin-top:8px">一键填入参数</button>`;
    $('matchBox').classList.remove('hide');
    setMsg('反推完成');
    $('applyBtn').onclick = () => {
      $('speed').value = m.speed;
      $('pitchLink').checked = true;
      $('extraPitch').value = '0';
      $('preset').value = 'custom';
      updatePitchDisplay();
      setMsg('已填入参数：' + m.speed.toFixed(2) + 'x / ' + m.semitones + ' 半音，可微调后转换');
    };
  }catch(err){ setMsg('反推失败：' + err.message); }
  $('matchBtn').disabled = false;
});

async function startJob(){
  if(!jobId) return;
  setStartEnabled(false);
  setMsg('正在提交任务…');
  const body = Object.assign({job_id: jobId}, currentParams());
  try{
    const r = await fetch('/api/process', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '提交失败');
    poll();
  }catch(e){ setMsg('提交失败：' + e.message); setStartEnabled(true); }
}
startBtns.forEach(b => b.addEventListener('click', startJob));

function fmt(v,d=2){ return (v===null||v===undefined||v==='') ? '—' : (typeof v==='number' ? v.toFixed(d) : v); }
function showAnalysis(a){
  if(!a) return;
  $('analysisGrid').innerHTML = [
    ['时长', fmt(a.duration,2)+' 秒'],['编码', a.codec||'—'],
    ['采样率', (a.sample_rate||'—')+' Hz'],['声道', a.channels||'—'],
    ['响度', fmt(a.loudness?.integrated_lufs)+' LUFS'],['真峰值', fmt(a.loudness?.true_peak_dbtp)+' dBTP'],
    ['削波', a.clipping?'检测到':'未检测到'],['节奏估计', a.tempo_estimate?fmt(a.tempo_estimate,1)+' BPM':'未检测']
  ].map(([k,v])=>`<div class="stat"><span style="color:var(--muted)">${k}</span><b>${v}</b></div>`).join('');
  $('analysisCard').classList.remove('hide');
  syncTabs();
}
function showResult(j){
  ['resultCard','abCard','specCard','reportCard'].forEach(id => $(id).classList.remove('hide'));
  const badge = j.status==='done' ? '<span class="badge ok">PASS</span>' : (j.status==='warning' ? '<span class="badge warn">有警告</span>' : '<span class="badge err">失败</span>');
  $('qcBadge').innerHTML = badge;
  $('resultStats').innerHTML = [
    ['速度', fmt(j.speed,3)+'x'],['音高变化', j.semitones!=null?((j.semitones>=0?'+':'')+j.semitones+' 半音'):'—'],
    ['变速引擎', j.engine==='rubberband'?'Rubber Band（高质量）':'FFmpeg asetrate'],
    ['音高微调', j.extra_semitones!=null?((j.extra_semitones>=0?'+':'')+j.extra_semitones+' 半音'):'—'],
    ['输出时长', fmt(j.output_duration,2)+' 秒'],['FLAC 平均码率', j.flac_kbps?fmt(j.flac_kbps,1)+' kbps':'—'],
    ['FLAC 压缩级别', j.flac_level!=null?String(j.flac_level)+'（无损）':'—'],
    ['响度模式', j.loudness_mode==='two_pass'?'两遍精准':(j.loudness_mode==='single_pass'?'单遍':(j.loudness_mode==='off'?'关闭':'—'))],
    ['BPM', j.analysis?.tempo_estimate?fmt(j.analysis.tempo_estimate,1)+' BPM':'未检测'],
    ['响度目标', j.lufs_target!=null?fmt(j.lufs_target,1)+' LUFS':'—'],
    ['响度标准', j.loudness_standard||'—'],
    ['速度定位', j.speed_standard||'—'],
    ['真峰值目标', j.tp_target!=null?fmt(j.tp_target,1)+' dBTP':'—'],['质检', (j.qc_notes||[]).join('；')||'—']
  ].map(([k,v])=>`<div class="stat"><span style="color:var(--muted)">${k}</span><b style="font-size:13px">${v}</b></div>`).join('');
  const base = '/file/' + j.id + '/';
  const cmpName = j.outputs.flac || j.outputs.mp3;
  $('wavPlayer').src = base + j.outputs.wav;
  $('flacPlayer').src = base + cmpName;
  abLoad(j);
  $('spectrumBox').innerHTML = '点下方按钮生成频谱图';
  const ex = '/export/' + j.id + '/';
  const exNames = j.export_files || {};
  const hasFlac = !!exNames.flac;
  $('downloads').innerHTML =
    `<div style="font-size:12px;color:var(--muted);margin-bottom:6px">输出文件夹：${j.export_dir||'—'}<br>固定文件名：${exNames.flac||exNames.mp3||'—'}</div>` +
    `<a class="dl" href="${ex}wav" title="${exNames.wav||''}">↓ 下载 WAV</a>` +
    `<a class="dl" href="${ex}flac" title="${exNames.flac||exNames.mp3||''}">↓ 下载 ${hasFlac ? 'FLAC' : 'MP3（旧任务）'}</a>` +
    `<a class="dl" href="${ex}report" title="${exNames.report||''}">↓ 下载报告</a>` +
    `<button class="ghost" id="openAudacity" style="margin-top:8px">在 Audacity 中打开 WAV（人工微调）</button>`;
  $('report').textContent = j.report || j.error || '';
  $('openAudacity').onclick = async () => {
    setMsg('正在打开 Audacity…');
    try{
      const r = await fetch('/api/audacity?job='+encodeURIComponent(j.id));
      const a = await r.json();
      setMsg(a.ok ? ('已在 Audacity 中打开成品：' + a.path) : ('打开失败：' + a.error));
    }catch(e){ setMsg('打开失败：'+e.message); }
  };
  syncTabs();
}
async function poll(){
  if(!jobId) return;
  try{
    const r = await fetch('/api/status?job='+encodeURIComponent(jobId));
    const j = await r.json();
    if(j.error){ setMsg(j.error); setStartEnabled(true); return; }
    $('bar').style.width = (j.progress||0)+'%';
    $('topBar').style.width = (j.progress||0)+'%';
    setMsg((j.message||'处理中') + ' · ' + (j.progress||0) + '%');
    if(j.analysis) showAnalysis(j.analysis);
    if(['done','warning','failed'].includes(j.status)){
      $('openFileBtn').classList.toggle('hide', j.status === 'failed' || !jobId);
      showResult(j); setStartEnabled(true); clearInterval(timer); timer=null;
      setPane('result');
    }else{
      clearInterval(timer); timer=setTimeout(poll,500);
    }
  }catch(e){ setMsg('查询状态失败：'+e.message); setStartEnabled(true); }
}

// ===== A-B 同步试听（自定义控制，避免两条 audio 互相触发）=====
let abSpeed = 1, abTicking = false, abSeeking = false;
const abO = $('origPlayer'), abC = $('compPlayer');
const mmss = v => {
  if(!isFinite(v) || v < 0) v = 0;
  return Math.floor(v / 60) + ':' + String(Math.floor(v % 60)).padStart(2, '0');
};
function abPaint(){
  const aDur = isFinite(abO.duration) ? abO.duration : 0;
  const bDur = isFinite(abC.duration) ? abC.duration : 0;
  const a = abO.currentTime || 0, b = abC.currentTime || 0;
  if(aDur > 0) $('abSeek').value = Math.min(1000, Math.round(a / aDur * 1000));
  $('abNowA').textContent = 'A ' + mmss(a) + ' / ' + mmss(aDur);
  $('abNowB').textContent = 'B ' + mmss(b) + ' / ' + mmss(bDur);
}
function abLoad(j){
  abTicking = false;
  abO.pause(); abC.pause();
  abSpeed = j.speed || 1.18;
  abO.src = '/original/' + j.id;
  abC.src = '/file/' + j.id + '/' + (j.outputs.flac || j.outputs.mp3);
  $('abState').textContent = '已载入成品，可同步试听';
  $('abSeek').value = 0;
  abPaint();
}
function abSeekPair(t, withComp){
  abSeeking = true;
  try{
    if(isFinite(abO.duration)) abO.currentTime = Math.max(0, Math.min(t, abO.duration - 0.05));
    if(withComp && isFinite(abC.duration)) abC.currentTime = Math.max(0, Math.min(t / abSpeed, abC.duration - 0.05));
  }catch(e){}
  abPaint();
  setTimeout(()=>{ abSeeking = false; }, 150);
}
function abNudge(t){
  abSeeking = true;
  try{ if(isFinite(abC.duration)) abC.currentTime = Math.max(0, Math.min(t, abC.duration - 0.05)); }catch(e){}
  setTimeout(()=>{ abSeeking = false; }, 100);
}
function abTick(){
  if(!abTicking) return;
  if(abO.paused){ abTicking = false; abPaint(); return; }
  if(!abSeeking && !abC.paused){
    const want = abO.currentTime / abSpeed;
    if(Math.abs(abC.currentTime - want) > 0.15) abNudge(want);
  }
  abPaint();
  requestAnimationFrame(abTick);
}
$('abPlay').onclick = async () => {
  if(!abO.src) return;
  try{
    const aDur = abO.duration;
    if(isFinite(aDur) && abO.currentTime >= aDur - 0.1) abSeekPair(0, $('abBoth').checked);
    if($('abBoth').checked){
      const want = (abO.currentTime || 0) / abSpeed;
      if(isFinite(abC.duration)) abC.currentTime = Math.max(0, Math.min(want, abC.duration - 0.05));
      await Promise.all([abO.play(), abC.play()]);
    }else{
      await abO.play();
    }
    $('abState').textContent = '播放中（A 为准' + ($('abBoth').checked ? '，B 跟随' : '，仅 A') + '）';
    abTicking = true;
    requestAnimationFrame(abTick);
  }catch(e){
    $('abState').textContent = '播放失败：' + e.message;
  }
};
$('abPause').onclick = () => {
  abTicking = false;
  abO.pause(); abC.pause();
  $('abState').textContent = '已暂停';
  abPaint();
};
$('abSeek').addEventListener('input', () => {
  const f = parseFloat($('abSeek').value) / 1000;
  const aDur = isFinite(abO.duration) ? abO.duration : 0;
  abSeekPair(f * aDur, $('abBoth').checked);
});
$('abBoth').addEventListener('change', () => {
  if(!$('abBoth').checked){ abC.pause(); abPaint(); }
});
abO.addEventListener('loadedmetadata', abPaint);
abC.addEventListener('loadedmetadata', abPaint);
abO.addEventListener('ended', () => {
  abTicking = false; abC.pause(); $('abState').textContent = '播放结束'; abPaint();
});

// ===== 频谱对比图 =====
$('specBtn').onclick = async ()=>{
  if(!jobId) return;
  $('spectrumBox').textContent='正在计算频谱…';
  try{
    const r=await fetch('/api/spectrum?job='+encodeURIComponent(jobId));
    const j=await r.json();
    if(!j.ok) throw new Error(j.error||'生成失败');
    const s=j.spectrum, a=s.original.bands, b=s.output.bands, freqs=s.freqs;
    const W=860,H=260,P=36;
    const lo=Math.min(...a,...b), hi=Math.max(...a,...b);
    const y=v=>P+(hi-v)/(hi-lo+1e-9)*(H-2*P);
    const x=i=>P+i/(a.length-1)*(W-2*P);
    const path=arr=>arr.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(1)).join(' ');
    const grid=[0,0.25,0.5,0.75,1].map(f=>{
      const gx=P+f*(W-2*P), label=freqs[Math.min(freqs.length-1,Math.round(f*(freqs.length-1)))];
      return `<line x1="${gx}" y1="${P}" x2="${gx}" y2="${H-P}" stroke="#e3e7f0"/><text x="${gx}" y="${H-P+16}" font-size="10" fill="#68718a" text-anchor="middle">${label>=1000?(label/1000).toFixed(1)+'k':Math.round(label)}</text>`;
    }).join('');
    $('spectrumBox').innerHTML=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:#fbfcff;border:1px solid var(--line);border-radius:10px">`+
      grid+
      `<path d="${path(a)}" fill="none" stroke="#9aa3b8" stroke-width="2" stroke-dasharray="5 4"/>`+
      `<path d="${path(b)}" fill="none" stroke="var(--accent)" stroke-width="2.5"/>`+
      `<text x="${W-P}" y="20" font-size="11" fill="#9aa3b8" text-anchor="end">- - 原版</text>`+
      `<text x="${W-P}" y="36" font-size="11" fill="var(--accent)" text-anchor="end">— 成品</text>`+
      `</svg>`;
  }catch(e){ $('spectrumBox').textContent='生成失败：'+e.message; }
};

// ===== 批量处理 =====
let batchFiles=[];
function addBatchFiles(files){
  for(const f of files) batchFiles.push(f);
  $('batchStart').disabled = batchFiles.length===0;
  $('batchMsg').textContent = `已选择 ${batchFiles.length} 个文件，点“开始批量转换”`;
}
$('batchDrop').addEventListener('click',()=>$('batchFiles').click());
$('batchDrop').addEventListener('dragover',e=>{e.preventDefault();$('batchDrop').classList.add('over');});
$('batchDrop').addEventListener('dragleave',()=>$('batchDrop').classList.remove('over'));
$('batchDrop').addEventListener('drop',e=>{e.preventDefault();$('batchDrop').classList.remove('over');addBatchFiles(e.dataTransfer.files);});
$('batchFiles').addEventListener('change',e=>{addBatchFiles(e.target.files);});
$('batchStart').onclick = async ()=>{
  if(!batchFiles.length) return;
  $('batchStart').disabled=true;
  const jobIds=[];
  for(let i=0;i<batchFiles.length;i++){
    const f=batchFiles[i];
    $('batchMsg').textContent=`上传中 ${i+1}/${batchFiles.length}：${f.name}`;
    try{
      const r=await fetch('/api/upload',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(f.name)},body:f});
      const j=await r.json();
      if(!j.ok) throw new Error(j.error||'上传失败');
      jobIds.push(j.job_id);
    }catch(e){ setMsg('上传失败：'+f.name+' '+e.message); }
  }
  if(!jobIds.length){ $('batchStart').disabled=false; return; }
  try{
    const body=Object.assign({job_ids:jobIds},currentParams());
    const r=await fetch('/api/batch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const j=await r.json();
    if(!j.ok) throw new Error(j.error||'提交失败');
    batchId=j.batch_id;
    $('batchMsg').textContent='批量处理已开始';
    pollBatch();
  }catch(e){ $('batchMsg').textContent='批量提交失败：'+e.message; $('batchStart').disabled=false; }
};
function pollBatch(){
  if(!batchId) return;
  fetch('/api/batch_status?id='+encodeURIComponent(batchId)).then(r=>r.json()).then(j=>{
    if(!j.ok){ $('batchMsg').textContent=j.error||'查询失败'; return; }
    const b=j.batch;
    $('batchBar').style.width=Math.round(b.done/b.total*100)+'%';
    $('batchMsg').textContent=`批量处理 ${b.done}/${b.total} · ${b.status==='done'?'完成':'进行中'}`;
    $('batchList').innerHTML=b.items.map(it=>{
      const badge=it.status==='done'?'<span class="badge ok">完成</span>':it.status==='warning'?'<span class="badge warn">警告</span>':it.status==='failed'?'<span class="badge err">失败</span>':'<span class="badge">'+((it.status||'')+' '+(it.progress||0)+'%')+'</span>';
      let dl='';
      if(it.outputs){ const base='/export/'+it.id+'/'; const names=it.export_files||{}; dl=` <a class="dl" href="${base}flac" title="${names.flac||''}">↓ FLAC</a><a class="dl" href="${base}wav" title="${names.wav||''}">↓ WAV</a>`; }
      return `<div class="stat" style="margin-bottom:8px">${badge} <b style="display:inline;font-size:13px">${it.input_name||it.id}</b>${it.error?' <span style="color:var(--err);font-size:12px">'+it.error+'</span>':''}${dl}</div>`;
    }).join('');
    if(b.status==='done'){ batchFiles=[]; $('batchStart').disabled=false; }
    else batchTimer=setTimeout(pollBatch,1000);
  }).catch(e=>{ $('batchMsg').textContent='查询失败：'+e.message; batchTimer=setTimeout(pollBatch,2000); });
}

// ===== 任务清理 =====
$('cleanupBtn').onclick = async () => {
  const days = Math.max(1, Math.min(365, parseInt($('keepDays').value, 10) || 14));
  $('cleanupBtn').disabled = true;
  $('cleanupMsg').textContent = '正在清理…';
  try{
    const r = await fetch('/api/cleanup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({days})});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '清理失败');
    $('cleanupMsg').textContent = '已删除 ' + j.removed_jobs + ' 个任务 / ' + j.removed_files + ' 个文件（保留 ' + j.keep_days + ' 天）';
  }catch(e){ $('cleanupMsg').textContent = '清理失败：' + e.message; }
  finally{ $('cleanupBtn').disabled = false; }
};
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "NightcoreTool/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj: dict, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _serve_audio(self, path: Path, ctype: str,
                     download_name: str | None = None) -> None:
        """支持 Range 请求的音频传输：206 分段，便于播放器拖动定位。

        download_name 非空时追加 Content-Disposition，固定浏览器另存为的文件名。
        """
        size = path.stat().st_size
        rng = self.headers.get("Range", "").strip()
        start, end = 0, size - 1
        status = 200
        extra = {"Accept-Ranges": "bytes"}
        if download_name:
            fallback = "download" + path.suffix
            extra["Content-Disposition"] = (
                f'attachment; filename="{fallback}"; '
                f"filename*=UTF-8''{quote(download_name)}"
            )
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng) if rng else None
        if m:
            g1, g2 = m.groups()
            if g1 and g2:
                start, end = int(g1), min(int(g2), size - 1)
            elif g1:
                start = int(g1)
            elif g2:
                start = max(0, size - int(g2))
            if start > end or start >= size:
                body = f"invalid range: bytes {start}-{end}/{size}".encode()
                self._send(416, body, "text/plain",
                           {"Content-Range": f"bytes */{size}", **extra})
                return
            status = 206
            extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self) -> None:
        u = urlparse(self.path)
        if u.path == "/":
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if u.path == "/api/status":
            job_id = parse_qs(u.query).get("job", [""])[0]
            with core.LOCK:
                job = core.JOBS.get(job_id)
            if not job:
                self._json({"error": "任务不存在"}, 404)
                return
            public = {
                k: job.get(k) for k in (
                    "id", "status", "progress", "message", "analysis", "speed",
                    "semitones", "tp_target", "flac_kbps", "flac_level", "output_duration",
                    "outputs", "report", "error", "qc_notes", "qc_pass", "match_result",
                    "loudness_mode", "lufs_target", "loudness_standard", "speed_standard",
                    "engine", "extra_semitones", "linked_semitones",
                    "export_dir", "export_files",
                ) if k in job
            }
            self._json(public)
            return
        if u.path == "/api/batch_status":
            batch_id = parse_qs(u.query).get("id", [""])[0]
            try:
                self._json({"ok": True, "batch": core.batch_status(batch_id)})
            except KeyError:
                self._json({"ok": False, "error": "批次不存在"}, 404)
            return
        if u.path == "/api/spectrum":
            job_id = parse_qs(u.query).get("job", [""])[0]
            try:
                data = core._spectrum_for_job(job_id)
                self._json({"ok": True, "spectrum": data})
            except KeyError as exc:
                self._json({"ok": False, "error": "任务不存在"}, 404)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
            return
        if u.path.startswith("/original/"):
            job_id = u.path.split("/")[2]
            if not re.fullmatch(r"[0-9a-f]{12}", job_id):
                self._send(404, b"not found", "text/plain")
                return
            with core.LOCK:
                job = core.JOBS.get(job_id)
            if not job or "input_path" not in job:
                self._send(404, b"not found", "text/plain")
                return
            path = Path(job["input_path"])
            if not path.exists():
                self._send(404, b"not found", "text/plain")
                return
            ctype = audio_ctype(path.name)
            self._serve_audio(path, ctype)
            return
        if u.path == "/api/audacity":
            job_id = parse_qs(u.query).get("job", [""])[0]
            try:
                exe = core.open_in_audacity(job_id)
                self._json({"ok": True, "path": exe})
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
            return
        if u.path.startswith("/export/"):
            parts = [unquote(x) for x in u.path.split("/")[2:]]
            if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{12}", parts[0]):
                self._send(404, b"not found", "text/plain")
                return
            job_id, kind = parts
            if kind not in {"wav", "flac", "mp3", "report"}:
                self._send(404, b"not found", "text/plain")
                return
            with core.LOCK:
                job = core.JOBS.get(job_id)
            if not job:
                self._send(404, b"not found", "text/plain")
                return
            files = job.get("export_files") or {}
            name = files.get(kind)
            if not name and kind == "flac":
                name = files.get("mp3")  # 旧任务只有 mp3，直接回退
            if not name:
                self._send(404, b"not found", "text/plain")
                return
            path = Path(job.get("export_dir") or core.EXPORT_DIR) / name
            if not path.exists():
                self._send(404, b"not found", "text/plain")
                return
            ctype = audio_ctype(name)
            self._serve_audio(path, ctype, download_name=name)
            return
        if u.path.startswith("/file/"):
            parts = [unquote(x) for x in u.path.split("/")[2:]]
            if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{12}", parts[0]):
                self._send(404, b"not found", "text/plain")
                return
            job_id, name = parts
            allowed = {"nightcore_version.wav", "nightcore_version.flac",
                       "nightcore_version.mp3", "nightcore_report.txt"}
            if name not in allowed:
                self._send(404, b"not found", "text/plain")
                return
            path = core.RESULTS / job_id / name
            if not path.exists():
                self._send(404, b"not found", "text/plain")
                return
            ctype = audio_ctype(name)
            self._serve_audio(path, ctype)
            return
        if u.path == "/api/exportdir":
            self._json({"ok": True, **core.export_dir_info()})
            return
        if u.path == "/api/fs/list":
            qs = parse_qs(u.query)
            raw = unquote((qs.get("path") or [""])[0]).strip()
            try:
                self._json({"ok": True, **core.list_dirs(raw or None)})
            except ValueError as exc:
                self._json({"ok": False, "error": str(esc)}, 400)
            return
        if u.path == "/ffmpeg-check":
            ver = subprocess.run([core.FFMPEG, "-version"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace")
            first = (ver.stdout.splitlines() or ["ffmpeg"])[0]
            self._json({"available": True, "version": first, "build": "nightcore-tool", "nvenc": False})
            return
        self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:
        u = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        if u.path == "/api/upload":
            raw_name = self.headers.get("X-File-Name", "input.mp3")
            name = unquote(raw_name)
            data = self.rfile.read(length)
            if not data:
                self._json({"ok": False, "error": "空文件"}, 400)
                return
            if len(data) > 300 * 1024 * 1024:
                self._json({"ok": False, "error": "文件超过 300 MB 限制"}, 400)
                return
            try:
                job_id = core.create_job(name, data)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
                return
            self._json({"ok": True, "job_id": job_id})
            return
        if u.path == "/api/reference":
            raw_name = self.headers.get("X-File-Name", "reference.mp3")
            name = unquote(raw_name)
            data = self.rfile.read(length)
            if not data:
                self._json({"ok": False, "error": "空文件"}, 400)
                return
            try:
                ref_id = core.create_reference(name, data)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
                return
            self._json({"ok": True, "ref_id": ref_id})
            return
        if u.path == "/api/batch":
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                job_ids = body.get("job_ids", [])
                if not isinstance(job_ids, list) or not job_ids:
                    self._json({"ok": False, "error": "没有待处理的文件"}, 400)
                    return
                params = {
                    "speed": body.get("speed", 1.15),
                    "pitch_link": body.get("pitch_link", True),
                    "normalize": body.get("normalize", True),
                    "two_pass": body.get("two_pass", True),
                    "limit": body.get("limit", True),
                    "tp_target": body.get("tp_target", -1.5),
                    "lufs_target": body.get("lufs_target", -16.0),
                    "engine": body.get("engine", "rubberband"),
                    "extra_semitones": body.get("extra_semitones", 0.0),
                    "flac_level": body.get("flac_level", 5),
                }
                batch_id = core.start_batch(job_ids, params)
                self._json({"ok": True, "batch_id": batch_id})
            except KeyError as exc:
                self._json({"ok": False, "error": "任务不存在：" + str(exc).strip("'")}, 404)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
            return
        if u.path == "/api/match":
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                result = core.run_match(body.get("job_id", ""), body.get("ref_id", ""))
                self._json({"ok": True, "result": result})
            except KeyError as exc:
                self._json({"ok": False, "error": str(exc).strip("'")}, 404)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
            return
        if u.path == "/api/process":
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                job_id = body.get("job_id", "")
                params = {
                    "speed": body.get("speed", 1.15),
                    "pitch_link": body.get("pitch_link", True),
                    "normalize": body.get("normalize", True),
                    "two_pass": body.get("two_pass", True),
                    "limit": body.get("limit", True),
                    "tp_target": body.get("tp_target", -1.5),
                    "lufs_target": body.get("lufs_target", -16.0),
                    "engine": body.get("engine", "rubberband"),
                    "extra_semitones": body.get("extra_semitones", 0.0),
                    "flac_level": body.get("flac_level", 5),
                }
                core.start_job(job_id, params)
                self._json({"ok": True, "job_id": job_id})
            except KeyError:
                self._json({"ok": False, "error": "任务不存在"}, 404)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 400)
            return
        if u.path == "/api/exportdir":
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                self._json({"ok": True, **core.set_export_dir(body.get("path", ""))})
            except ValueError as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 500)
            return
        if u.path == "/api/openfile":
            try:
                raw = self.rfile.read(length).decode("utf-8").strip()
                body = json.loads(raw) if raw else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._json({"ok": False, "error": "请求格式错误"}, 400)
                return
            try:
                self._json({"ok": True, **core.open_result_file(body.get("job", ""), body.get("kind", "flac"))})
            except ValueError as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 500)
            return
        if u.path == "/api/openfolder":
            try:
                raw = self.rfile.read(length).decode("utf-8").strip()
                body = json.loads(raw) if raw else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = {}
            try:
                self._json({"ok": True, **core.open_export_folder(body.get("path") or None)})
            except ValueError as exc:
                self._json({"ok": False, "error": str(exc)}, 400)
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 500)
            return
        if u.path == "/api/exportdir/browse":
            try:
                picked = core.pick_export_dir(core.export_dir_info()["path"])
                if not picked:
                    self._json({"ok": False, "error": "未选择文件夹"}, 400)
                    return
                self._json({"ok": True, "path": picked})
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "error": str(exc)}, 500)
            return
        if u.path == "/api/cleanup":
            try:
                raw = self.rfile.read(length).decode("utf-8").strip()
                body = json.loads(raw) if raw else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                body = {}
            try:
                days = max(1, min(365, int(body.get("days", 14))))
            except (TypeError, ValueError):
                days = 14
            self._json({"ok": True, **core.cleanup_old(days)})
            return
        self._send(404, b"not found", "text/plain")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Nightcore 转换工具已启动：{url}")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
