"""Nightcore Birth 本地 Web 服务（仅用 Python 标准库）。"""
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
<html lang="zh-CN" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#181818">
<meta name="color-scheme" content="dark light">
<title>Nightcore Birth</title>
<style>
:root{
  --bg:#f4f5f9;--surface:#fff;--surface-2:#f8f9fc;--surface-3:#eceef6;
  --ink:#151a24;--ink-2:#3c4356;--muted:#5d6679;--line:#e1e5ef;
  --brand:#5457d6;--brand-2:#6b3fd0;--brand-weak:#ecebff;
  --ok:#0b7d46;--ok-bg:#e6f7ee;--warn:#9a5405;--warn-bg:#fdf0dd;--err:#be1c1c;--err-bg:#fdeaea;
  --r-sm:8px;--r-md:12px;--r-lg:16px;
  --s-1:4px;--s-2:8px;--s-3:12px;--s-4:16px;--s-5:20px;--s-6:24px;--s-8:32px;
  --shadow-sm:0 1px 2px rgba(18,24,40,.05),0 4px 14px rgba(18,24,40,.05);
  --shadow-md:0 10px 32px rgba(18,24,40,.12);
  --font:-apple-system,BlinkMacSystemFont,"Segoe UI Variable Text","Segoe UI",Inter,Roboto,"Helvetica Neue",Arial,"Noto Sans SC","PingFang SC","Microsoft YaHei UI","Microsoft YaHei","Hiragino Sans GB",sans-serif;
  --mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 var(--font);-webkit-font-smoothing:antialiased}
.wrap{max-width:920px;margin:0 auto;padding:var(--s-8) var(--s-5) 64px;padding-left:max(var(--s-5),env(safe-area-inset-left));padding-right:max(var(--s-5),env(safe-area-inset-right))}
h1{font-size:clamp(22px,3.2vw,30px);line-height:1.25;margin:0 0 var(--s-1);letter-spacing:-.4px}
.sub{color:var(--muted);font-size:14px;margin:0 0 var(--s-6)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg);padding:var(--s-6);margin-bottom:var(--s-4);box-shadow:var(--shadow-sm)}
.card h2{font-size:16px;line-height:1.4;margin:0 0 var(--s-4);display:flex;align-items:center;gap:var(--s-2)}
.card h2 .num{flex:0 0 24px;width:24px;height:24px;border-radius:8px;background:var(--brand-weak);color:var(--brand);display:grid;place-items:center;font-size:12px;font-weight:700;font-variant-numeric:tabular-nums}
.drop{border:1.5px dashed #c6cddf;border-radius:var(--r-md);padding:var(--s-8) var(--s-4);text-align:center;cursor:pointer;background:#fbfcff;transition:border-color .15s,background .15s}
.drop:hover,.drop.over{border-color:var(--brand);background:#f4f3ff}
.drop input{display:none}.drop b{color:var(--brand)}
.row{display:flex;gap:var(--s-4);align-items:flex-end;flex-wrap:wrap}
label.field{display:flex;flex-direction:column;gap:6px;font-size:13px;color:var(--muted);min-width:0;flex:1 1 220px}
.params-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--s-4) var(--s-5);align-items:end}
.params-row + .params-row{margin-top:var(--s-4)}
.params-row-4{grid-template-columns:1.15fr .8fr 1fr 1fr}
.params-row .stat{min-height:0;padding:var(--s-3);justify-content:center}
.params-row .stat-plan{grid-column:span 2}
.field-dir{flex:2 1 320px}
.text-input{width:100%;font:13px/1.3 var(--font);color:var(--ink);padding:10px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--surface);transition:border-color .15s,box-shadow .15s}
.text-input:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(84,87,214,.14);outline:none}
.btn-sm{font-size:13px;padding:9px 14px}
.ref-row{display:flex;align-items:center;gap:var(--s-3);flex-wrap:wrap}
.file-native{display:none}
.match-result{display:flex;flex-direction:column;gap:6px}
.audio-block{margin-top:var(--s-4)}
.audio-label{font-size:13px;color:var(--muted);margin-bottom:5px}
.audio-label-2{margin-top:var(--s-3)}
input[type=range]{accent-color:var(--brand);width:100%;height:24px;cursor:pointer}
input[type=checkbox]{accent-color:var(--brand);width:16px;height:16px;cursor:pointer}
select{font:13px/1.3 var(--font);color:var(--ink);background-color:var(--surface);border:1px solid var(--line);border-radius:var(--r-sm);padding:9px 30px 9px 10px;width:100%;-webkit-appearance:none;appearance:none;background-image:linear-gradient(45deg,transparent 50%,var(--muted) 50%),linear-gradient(135deg,var(--muted) 50%,transparent 50%);background-position:calc(100% - 16px) 55%,calc(100% - 11px) 55%;background-size:5px 5px,5px 5px;background-repeat:no-repeat;transition:border-color .15s,box-shadow .15s}
select:focus,.text-input:focus,input[type=text]:focus{border-color:var(--brand);box-shadow:0 0 0 3px rgba(84,87,214,.14);outline:none}
.val{font-weight:700;color:var(--brand)}
.checks{display:flex;gap:var(--s-5);flex-wrap:wrap;margin-top:var(--s-4);font-size:14px}
.checks label{display:flex;gap:var(--s-2);align-items:center;cursor:pointer}
button{border:0;border-radius:10px;padding:10px 18px;font:600 14px/1.3 var(--font);cursor:pointer;background:linear-gradient(135deg,var(--brand),var(--brand-2));color:#fff;box-shadow:0 4px 14px rgba(84,87,214,.22);transition:filter .15s,transform .1s}
button:hover:not(:disabled){filter:brightness(1.06)}
button:active:not(:disabled){transform:translateY(1px)}
button:disabled{background:var(--surface-3);color:var(--muted);opacity:1;cursor:not-allowed;box-shadow:none;filter:none}
.ghost{background:var(--surface-3);color:var(--ink-2);box-shadow:none}
.ghost:hover:not(:disabled){background:#e3e6f2}
.progress{height:8px;border-radius:999px;background:var(--surface-3);overflow:hidden;margin:var(--s-4) 0 6px}
.bar{height:100%;width:0;background:linear-gradient(90deg,var(--brand),#22a06b);transition:width .35s}
.msg{font-size:13px;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:var(--s-3);align-items:stretch}
.stat{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-sm);padding:var(--s-3);font-size:13px;display:flex;flex-direction:column;justify-content:center;gap:2px;min-height:64px}
.stat b{display:block;color:var(--ink);font-size:15px;line-height:1.45;word-break:break-word}
.stat span{color:var(--muted)}
#downloads{margin-top:var(--s-4)}
#resultStats{margin-top:var(--s-4)}
audio{width:100%;height:40px;display:block}
.dl{display:inline-flex;align-items:center;gap:6px;text-decoration:none;background:var(--surface-3);color:var(--ink-2);border-radius:9px;padding:9px 13px;font-size:13px;font-weight:600;margin:4px 6px 0 0;transition:background .15s}
.dl:hover{background:#e3e6f2}
pre{white-space:pre-wrap;word-break:break-word;background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-sm);padding:var(--s-3);font:12px/1.7 var(--mono);color:var(--ink-2);max-height:320px;overflow:auto}
.badge{display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700;line-height:1.5;background:var(--surface-3);color:var(--ink-2)}
.ok{background:var(--ok-bg);color:var(--ok)}
.warn{background:var(--warn-bg);color:var(--warn)}
.err{background:var(--err-bg);color:var(--err)}
.abbar{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-md);padding:var(--s-3) var(--s-4)}
.abtime{display:flex;justify-content:space-between;gap:var(--s-3);font-size:12px;color:var(--muted);margin-top:6px;flex-wrap:wrap}
.ablegend{font-size:11px;color:var(--muted);margin-top:2px}
.ab-hidden{display:none}
.hide{display:none!important}
.modal{position:fixed;inset:0;background:rgba(16,22,38,.45);display:flex;align-items:center;justify-content:center;z-index:50;padding:var(--s-5)}
.modal-box{background:var(--surface);border-radius:var(--r-lg);width:min(560px,100%);max-height:86vh;display:flex;flex-direction:column;box-shadow:var(--shadow-md);overflow:hidden}
.modal-head{display:flex;align-items:center;justify-content:space-between;gap:var(--s-3);padding:var(--s-4) var(--s-4);border-bottom:1px solid var(--line)}
.dir-path{font:13px/1.5 var(--mono);color:var(--muted);padding:10px var(--s-4);word-break:break-all;background:var(--surface-2);border-bottom:1px solid var(--line)}
.dir-quick{display:flex;flex-wrap:wrap;gap:var(--s-2);padding:var(--s-3) var(--s-4);border-bottom:1px solid var(--line)}
.dir-list{overflow:auto;padding:6px 10px;flex:1;min-height:180px}
.dir-item{display:flex;gap:var(--s-2);align-items:center;padding:8px 10px;border-radius:9px;cursor:pointer;font-size:14px}
.dir-item:hover{background:var(--surface-2)}
.dir-item.on{background:var(--brand-weak);color:var(--brand);font-weight:600}
.modal-foot{display:flex;justify-content:space-between;gap:var(--s-3);padding:var(--s-3) var(--s-4);border-top:1px solid var(--line)}
.tabs{display:flex;gap:var(--s-1);padding:var(--s-1);background:var(--surface-3);border-radius:var(--r-md);width:max-content;max-width:100%;margin:0 0 var(--s-5);overflow-x:auto;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{border:0;background:transparent;color:var(--muted);font:600 14px/1.3 var(--font);padding:8px 16px;border-radius:9px;cursor:pointer;white-space:nowrap;box-shadow:none;transition:background .15s,color .15s}
.tab:hover{color:var(--ink);background:transparent;filter:none}
.tab.active{background:var(--surface);color:var(--ink);box-shadow:var(--shadow-sm);filter:none}
.tab.cond{display:none}
.wrap .card{display:none}
.wrap .card.on{display:block}
.wrap .card.on.hide{display:none}
:focus-visible{outline:2px solid var(--brand);outline-offset:2px;border-radius:var(--r-sm)}
@media(max-width:900px){.wrap{padding-top:var(--s-6)}}
@media(max-width:860px){.params-row,.params-row-4{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:720px){
  .wrap{padding:var(--s-5) var(--s-4) 48px}
  .card{padding:var(--s-4);border-radius:var(--r-md)}
  .tabs{width:100%}
  .tab{padding:8px 13px;font-size:13px}
  .row{gap:var(--s-3)}
  label.field{flex:1 1 100%}
  .grid{grid-template-columns:1fr}
  .stat{min-height:0}
  .row > .stat{flex:1 1 100%}
  .params-row,.params-row-4{grid-template-columns:1fr}
  .params-row .stat-plan{grid-column:auto}
  .tabs{flex-wrap:wrap}
  button{min-height:44px}
  audio{height:44px}
}
@media(max-width:420px){h1{font-size:20px}.card h2{font-size:15px}.wrap{padding:var(--s-4) var(--s-3) 40px}}
@media(hover:none){.dl,.dir-item,.tab{min-height:44px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.001ms!important;transition-duration:.001ms!important}}

/* VS Code Dark Modern / Light Modern theme overrides */
html[data-theme="dark"]{
  color-scheme:dark;
  --bg:#1f1f1f;--surface:#202020;--surface-2:#252526;--surface-3:#313131;
  --ink:#cccccc;--ink-2:#d4d4d4;--muted:#9d9d9d;--line:#3c3c3c;
  --brand:#0078d4;--brand-2:#0067b8;--brand-weak:rgba(0,120,212,.18);
  --ok:#3fb950;--ok-bg:rgba(63,185,80,.15);--warn:#d29922;--warn-bg:rgba(210,153,34,.15);--err:#f85149;--err-bg:rgba(248,81,73,.15);
  --shadow-sm:0 1px 2px rgba(0,0,0,.35),0 4px 14px rgba(0,0,0,.25);
  --shadow-md:0 10px 32px rgba(0,0,0,.5);
}
html[data-theme="light"]{
  color-scheme:light;
  --bg:#ffffff;--surface:#ffffff;--surface-2:#f8f8f8;--surface-3:#f3f3f3;
  --ink:#3b3b3b;--ink-2:#4b4b4b;--muted:#6f6f6f;--line:#d4d4d4;
  --brand:#005fb8;--brand-2:#0078d4;--brand-weak:rgba(0,95,184,.10);
  --ok:#388a34;--ok-bg:#e6f4ea;--warn:#bf8803;--warn-bg:#fdf3e1;--err:#e51400;--err-bg:#fdeaea;
  --shadow-sm:0 1px 2px rgba(0,0,0,.06),0 4px 14px rgba(0,0,0,.06);
  --shadow-md:0 10px 32px rgba(0,0,0,.14);
}
html[data-theme="dark"] .drop{background:var(--surface-2);border-color:var(--line)}
html[data-theme="dark"] .drop:hover,html[data-theme="dark"] .drop.over{background:var(--brand-weak)}
html[data-theme="dark"] .ghost:hover:not(:disabled),html[data-theme="dark"] .dl:hover{background:#3f3f46}
html[data-theme="light"] .drop{background:#f8f8f8;border-color:#c8c8c8}
html[data-theme="light"] .drop:hover,html[data-theme="light"] .drop.over{background:#eef5fc}
html[data-theme="light"] .ghost:hover:not(:disabled),html[data-theme="light"] .dl:hover{background:#e8e8e8}
.theme-toggle{position:fixed;top:14px;right:16px;z-index:60;padding:6px 12px;border-radius:6px;background:var(--surface-3);color:var(--ink-2);border:1px solid var(--line);box-shadow:none;font:600 13px/1.2 var(--font)}
.theme-toggle:hover:not(:disabled){background:var(--surface-2);filter:none}
</style>
</head>
<body>
<button id="themeToggle" class="theme-toggle" type="button" title="切换到浅色">浅</button>
<div class="wrap">
  <h1>Nightcore Birth</h1>
  <p class="sub">上传音频，变速变调后按内容量导出 FLAC 或 MP3</p>

  <div class="tabs" id="tabBar">
    <button class="tab active" data-pane="upload" type="button">转换</button>
    <button class="tab" data-pane="ref" type="button">参考匹配</button>
    <button class="tab" data-pane="params" type="button">转换参数</button>
    <button class="tab cond" data-pane="detail" type="button">分析与试听</button>
    <button class="tab" data-pane="batch" type="button">批量</button>
    <button class="tab" data-pane="cleanup" type="button">任务</button>
  </div>

  <div class="card on" data-pane="upload">
    <h2><span class="num">1</span>上传音频</h2>
    <div class="drop" id="drop">
      <input type="file" id="file" accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm">
      <div>点击选择文件，或把音频拖到这里</div>
      <div style="font-size:12px;color:var(--muted);margin-top:6px">支持 MP3 / WAV / FLAC / M4A / NCM（网易云音乐加密格式），原文件不会被修改</div>
    </div>
    <div id="fileInfo" class="file-chip hide"></div>

    <div class="row" style="margin-top:var(--s-4)">
      <label class="field field-dir">输出文件夹
        <input class="text-input" type="text" id="exportDirInput" spellcheck="false" placeholder="默认为下载文件夹">
      </label>
      <button class="ghost btn-sm" id="pickDirBtn">更改文件夹</button>
      <button class="ghost btn-sm" id="openDirBtn">打开文件夹</button>
    </div>
    <div class="msg" id="exportDirMsg" style="margin-top:6px">默认为下载文件夹；可直接输入完整路径，也可只写桌面或下载文件夹里已有的文件夹名（如 20261129），回车保存</div>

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
      <div class="msg" id="topMsg" style="margin:0">请先上传音频文件，选好文件后可在这里直接开始</div>
      <button class="ghost hide" id="openFileBtn" style="font-size:13px;font-weight:600;padding:7px 14px;white-space:nowrap">打开文件</button>
    </div>
  </div>

  <div class="card hide" id="resultCard" data-pane="upload">
    <h2><span class="num">2</span>转换结果 <span id="qcBadge"></span></h2>
    <div class="audio-block">
      <div class="audio-label audio-label-2" id="outLabel">成品试听</div><audio id="flacPlayer" controls preload="metadata"></audio>
    </div>
    <div id="downloads"></div>
    <div class="grid" id="resultStats"></div>
  </div>

  <div class="card" data-pane="ref">
    <h2><span class="num">3</span>参考音频匹配（可选）</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">上传别人做好的 Nightcore，自动反推它的速度倍率与音高变化，一键复刻。需先上传原版。</p>
    <div class="ref-row">
      <input type="file" id="refFile" class="file-native" accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm">
      <button class="ghost" id="refPick" type="button">选择参考音频</button>
      <div class="file-chip" id="refInfo">尚未选择</div>
      <button id="matchBtn" type="button">反推参数</button>
    </div>
    <div class="msg" id="refMsg" style="margin-top:var(--s-2)">需先在「转换」页上传原版，再选参考音频。</div>
    <div id="matchBox" class="stat hide" style="margin-top:var(--s-3)"></div>
  </div>

  <div class="card" id="paramsCard" data-pane="params">
    <h2><span class="num">4</span>转换参数<button class="ghost" id="resetParams" style="margin-left:auto;font-size:12px;font-weight:600;padding:5px 11px;border-radius:8px">恢复默认设置</button></h2>
    <div class="params-row">
      <label class="field">速度预设
        <select id="preset">
          <option value="modern">经典标准（1.35x，约 +5.2 半音）</option>
          <option value="original">原始模板（1.28x，约 +4.3 半音）</option>
          <option value="faded">褪色（1.20x，约 +3.16 半音）</option>
          <option value="classic">经典 Nightcore（1.18x，约 +2.87 半音）</option>
          <option value="soft" selected>柔和复刻（1.15x，约 +2.42 半音）</option>
          <option value="light">轻度加速（1.10x，约 +1.65 半音）</option>
          <option value="custom">自定义</option>
        </select>
      </label>
      <label class="field">速度倍率
        <input type="range" id="speed" min="1.05" max="1.5" step="0.01" value="1.15">
      </label>
      <div class="stat">当前速度 <b id="speedVal" class="val">1.15x</b><span id="pitchVal">约 +2.42 半音</span></div>
    </div>
    <div class="params-row">
      <label class="field">变速引擎
        <select id="engine">
          <option value="rubberband" selected>Rubber Band（高质量，推荐）</option>
          <option value="asetrate">FFmpeg asetrate（重采样，较粗糙）</option>
        </select>
      </label>
      <label class="field">音高微调（半音）
        <input type="range" id="extraPitch" min="-12" max="12" step="0.5" value="0">
      </label>
      <div class="stat">额外 <b id="extraPitchVal" class="val">0 半音</b><span id="totalPitch">总变化 +2.42 半音</span></div>
    </div>
    <div class="params-row params-row-4">
      <label class="field">真峰值目标（防爆音）
        <input type="range" id="tp" min="-6" max="-0.5" step="0.1" value="-1.5">
      </label>
      <div class="stat">目标 <b id="tpVal" class="val">-1.5 dBTP</b></div>
      <label class="field">响度标准
        <select id="lufs">
          <option value="-16" selected>Apple Music（−16 LUFS）</option>
          <option value="-14">Spotify / YouTube（−14）</option>
          <option value="-13">Amazon Music（−13）</option>
          <option value="-18">播客常用（−18）</option>
          <option value="-23">EBU R128 广播（−23）</option>
        </select>
      </label>
      <label class="field">FLAC 压缩级别
        <select id="flacLevel">
          <option value="5" selected>5（默认）</option>
          <option value="8">8（更小，稍慢）</option>
          <option value="12">12（最小，最慢）</option>
          <option value="0">0（最快，最大）</option>
        </select>
      </label>
    </div>
    <div class="params-row">
      <label class="field">导出格式
        <select id="exportFormat">
          <option value="auto" selected>自动（按源码率与带宽）</option>
          <option value="flac">仅 FLAC（无损）</option>
          <option value="mp3">仅 MP3（省空间）</option>
        </select>
      </label>
      <div class="stat stat-plan">导出建议 <b id="formatPlan" class="val" style="font-size:13px">上传后自动判断</b></div>
    </div>
    <div class="checks">
      <label><input type="checkbox" id="pitchLink" checked> 音高与速度联动（传统 Nightcore）</label>
      <label><input type="checkbox" id="normalize" checked> 响度标准化</label>
      <label><input type="checkbox" id="twoPass" checked> 两遍精准归一化（更准确，保留动态）</label>
      <label><input type="checkbox" id="limit" checked> 防爆音限制</label>
    </div>
    <div style="margin-top:18px"><button id="start" disabled>开始转换</button></div>
    <div class="progress"><div class="bar" id="bar"></div></div>
    <div class="msg" id="msg">请先上传音频文件</div>
  </div>

  <div class="card hide" id="analysisCard" data-pane="detail">
    <h2><span class="num">5</span>原始音频分析</h2>
    <div class="grid" id="analysisGrid"></div>
  </div>

  <div class="card hide" id="abCard" data-pane="detail">
    <h2 style="margin-top:0"><span class="num">6</span>A-B 同步试听对比</h2>
    <p class="sub" style="font-size:12px;margin:0 0 10px">两条轨道共用一条时间轴（以原版秒数为准），成品按速度倍率自动对齐。播放中只有漂移超过 0.15 秒才校正一次，不会反复跳转打断播放。</p>
    <div class="row" style="margin-bottom:10px">
      <button id="abPlay">▶ 同步播放</button>
      <button class="ghost" id="abPause">⏸ 暂停</button>
      <label class="checks" style="margin:0"><span><input type="checkbox" id="abBoth" checked> B 轨同时播放</span></label>
      <span class="msg" id="abState">未播放</span>
    </div>
    <div class="abbar">
      <input type="range" id="abSeek" min="0" max="1000" value="0" step="1">
      <div class="abtime"><span id="abNowA">A 0:00 / 0:00</span><span id="abNowB">B 0:00 / 0:00</span></div>
      <div class="ablegend">拖动滑杆可让两条轨道跳到同一音乐位置</div>
    </div>
    <audio id="origPlayer" preload="auto" class="ab-hidden"></audio>
    <audio id="compPlayer" preload="auto" class="ab-hidden"></audio>
  </div>

  <div class="card hide" id="specCard" data-pane="detail">
    <h2 style="margin-top:0"><span class="num">7</span>频谱对比</h2>
    <p class="sub" style="font-size:12px;margin:0 0 10px">横轴为频率（对数刻度，20 Hz–11 kHz），纵轴为相对能量（dB）。虚线为原版，实线为成品。</p>
    <div id="spectrumBox" style="min-height:40px;color:var(--muted);font-size:13px">点下方按钮生成频谱对比图</div>
    <button class="ghost" id="specBtn" style="margin-top:8px">生成频谱对比图</button>
  </div>

  <div class="card hide" id="reportCard" data-pane="detail">
    <h2 style="margin-top:0"><span class="num">8</span>处理报告</h2>
    <pre id="report"></pre>
  </div>

  <div class="card" data-pane="batch">
    <h2><span class="num">9</span>批量处理</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">一次选择多首，用上面同一组参数串行转换（避免资源争抢）。</p>
    <div class="drop" id="batchDrop">
      <input type="file" id="batchFiles" multiple accept="audio/*,.mp3,.wav,.flac,.m4a,.ncm">
      <div>点击选择多个文件，或把它们拖到这里</div>
      <div style="font-size:12px;color:var(--muted);margin-top:6px">沿用「转换参数」页的当前设置，逐首串行处理</div>
    </div>
    <div style="margin-top:12px"><button id="batchStart" disabled>开始批量转换</button></div>
    <div class="progress"><div class="bar" id="batchBar"></div></div>
    <div class="msg" id="batchMsg">请先选择文件</div>
    <div id="batchList" style="margin-top:12px"></div>
  </div>

  <div class="card" data-pane="cleanup">
    <h2><span class="num">10</span>任务与清理</h2>
    <p class="sub" style="margin:0 0 12px;font-size:13px">任务索引保存在 state.json，重启服务后历史成品仍可下载；上传的原文件与中间产物按保留天数清理。</p>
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
  flac_level: parseInt($('flacLevel').value, 10),
  export_format: $('exportFormat').value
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
$('speed').addEventListener('input', () => { updatePitchDisplay(); refreshPlan(); });
$('extraPitch').addEventListener('input', updatePitchDisplay);
$('pitchLink').addEventListener('change', updatePitchDisplay);
$('exportFormat').addEventListener('change', refreshPlan);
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
const PRESET_SPEED = {modern:1.35, original:1.28, faded:1.20, classic:1.18, soft:1.15, light:1.10};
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
    const ready = [...document.querySelectorAll('.wrap .card[data-pane="' + b.dataset.pane + '"]')]
      .some(c => !c.classList.contains('hide'));
    b.style.display = ready ? 'inline-block' : 'none';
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
    setMsg('就绪，点击“开始转换”');
    if(refId) setRefMsg('原版与原参考音频都已就绪，可以反推参数。');
  }catch(e){ setMsg('上传失败：' + e.message); }
}

const setRefMsg = txt => { $('refMsg').textContent = txt; };
$('refPick').onclick = () => $('refFile').click();
$('refFile').addEventListener('change', async e => {
  const f = e.target.files[0];
  if(!f) return;
  $('refInfo').textContent = f.name;
  setRefMsg('正在上传参考音频…');
  try{
    const r = await fetch('/api/reference', {method:'POST', headers:{'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(f.name)}, body:f});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '上传失败');
    refId = j.ref_id;
    setRefMsg(jobId ? '参考音频已就绪，点「反推参数」开始扫描。' : '参考音频已就绪；还需先把原版上传到「转换」页。');
  }catch(err){ setRefMsg('参考音频上传失败：' + err.message); }
});

$('matchBtn').addEventListener('click', async () => {
  if(!refId){ setRefMsg('先点「选择参考音频」，选一个别人做好的 Nightcore。'); return; }
  if(!jobId){ setRefMsg('原版还没上传。请在「转换」页上传这首歌的原版，再回来反推。'); return; }
  const btn = $('matchBtn');
  btn.disabled = true; btn.textContent = '反推中…';
  setRefMsg('正在反推（互相关扫描 1.00–1.50 倍，约需数十秒）…');
  try{
    const r = await fetch('/api/match', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({job_id:jobId,ref_id:refId})});
    const j = await r.json();
    if(!j.ok) throw new Error(j.error || '反推失败');
    const m = j.result;
    $('matchBox').innerHTML = `<span style="color:var(--muted)">反推结果</span><b>速度 ${m.speed.toFixed(2)}x · ${m.semitones>=0?'+':''}${m.semitones} 半音</b>` +
      `<span style="font-size:12px;color:var(--muted)">相关系数 ${m.correlation} · 可信度 ${m.confidence} · ${m.message}</span>` +
      `<button class="ghost" id="applyBtn" style="margin-top:8px">一键填入参数</button>`;
    $('matchBox').classList.remove('hide');
    setRefMsg('反推完成。结果可信度低时，多半是两首不是同一首歌。');
    $('applyBtn').onclick = () => {
      $('speed').value = m.speed;
      $('pitchLink').checked = true;
      $('extraPitch').value = '0';
      $('preset').value = 'custom';
      updatePitchDisplay();
      setRefMsg('已填入参数：' + m.speed.toFixed(2) + 'x / ' + m.semitones + ' 半音，可在「转换参数」页微调后开始转换。');
      setPane('params');
    };
  }catch(err){ setRefMsg('反推失败：' + err.message); }
  btn.disabled = false; btn.textContent = '反推参数';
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
let lastAnalysis = null;
function planText(a){
  if(!a) return '上传后自动判断';
  const speed = parseFloat($('speed').value) || 1.15;
  const codec = String(a.codec||'').toLowerCase();
  const bw = a.bandwidth_khz ? Number(a.bandwidth_khz) : null;
  const cliff = a.cliff_khz ? Number(a.cliff_khz) : null;
  const lossless = !!a.lossless || codec.startsWith('pcm_') || codec === 'flac' || codec === 'alac';
  const kbps = a.source_kbps ? Math.round(Number(a.source_kbps)) : null;
  if(lossless && !cliff && (bw === null || bw >= 17.5)) return '无损源 → 仅 FLAC，不损失细节';
  const after = bw ? Math.min(22.05, bw * speed) : null;
  const need = Math.max(256, after ? Math.min(320, Math.ceil(after * 8 / 32) * 32) : 256);
  const why = cliff
    ? (cliff.toFixed(1) + ' kHz 处陡降 ' + fmt(a.cliff_db,0) + ' dB，有损转存痕迹')
    : (bw ? '真实内容只到 ' + bw.toFixed(1) + ' kHz' : '高频上限未测');
  return why
    + (lossless ? '（无损容器里有损内容）' : (kbps ? ' · ' + kbps + ' kbps 有损' : ''))
    + (after ? ' · ' + speed.toFixed(2) + 'x 后约 ' + after.toFixed(1) + ' kHz' : '')
    + ' → 建议 MP3 ' + need + ' kbps，FLAC 无增益';
}
function refreshPlan(){ if(lastAnalysis) $('formatPlan').textContent = planText(lastAnalysis); }
function showAnalysis(a){
  if(!a) return;
  lastAnalysis = a;
  const bwTxt = a.bandwidth_khz ? fmt(a.bandwidth_khz,1) + ' kHz' : '未测';
  $('analysisGrid').innerHTML = [
    ['时长', fmt(a.duration,2)+' 秒'],['编码', a.codec||'—'],
    ['采样率', (a.sample_rate||'—')+' Hz'],['声道', a.channels||'—'],
    ['响度', fmt(a.loudness?.integrated_lufs)+' LUFS'],['真峰值', fmt(a.loudness?.true_peak_dbtp)+' dBTP'],
    ['削波', a.clipping?'检测到':'未检测到'],['节奏估计', a.tempo_estimate?fmt(a.tempo_estimate,1)+' BPM':'未检测'],
    ['源码率', a.source_kbps?Math.round(a.source_kbps)+' kbps':'—'],['真实高频上限', bwTxt],
    ['高频断崖', a.cliff_khz ? (fmt(a.cliff_khz,1)+' kHz 陡降 '+fmt(a.cliff_db,0)+' dB')
      : (a.cliff_db!=null ? ('无 · 最大 '+fmt(a.cliff_db,0)+' dB') : '未测')]
  ].map(([k,v])=>`<div class="stat"><span style="color:var(--muted)">${k}</span><b>${v}</b></div>`).join('');
  refreshPlan();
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
    ['输出时长', fmt(j.output_duration,2)+' 秒'],
    ['导出格式', j.export_format==='mp3' ? ('MP3 ' + (j.export_plan?.bitrate_kbps||'') + ' kbps') : 'FLAC（无损）'],
    ['成品大小', j.export_plan?.actual_mp3_mb ? (j.export_plan.actual_mp3_mb + ' MB')
      : (j.export_plan?.actual_flac_mb ? (j.export_plan.actual_flac_mb + ' MB') : '—')],
    ['格式依据', j.export_plan?.reason || '—'],
    ...(j.export_format==='mp3'
      ? [['二次编码误差', j.export_plan?.null_db != null ? (j.export_plan.null_db + ' dB（越负越透明）') : '—']]
      : []),
    ['响度模式', j.loudness_mode==='two_pass'?'两遍精准':(j.loudness_mode==='single_pass'?'单遍':(j.loudness_mode==='off'?'关闭':'—'))],
    ['BPM', j.analysis?.tempo_estimate?fmt(j.analysis.tempo_estimate,1)+' BPM':'未检测'],
    ['响度目标', j.lufs_target!=null?fmt(j.lufs_target,1)+' LUFS':'—'],
    ['响度标准', j.loudness_standard||'—'],
    ['速度定位', j.speed_standard||'—'],
    ['真峰值目标', j.tp_target!=null?fmt(j.tp_target,1)+' dBTP':'—'],['质检', (j.qc_notes||[]).join('；')||'—']
  ].map(([k,v])=>`<div class="stat"><span style="color:var(--muted)">${k}</span><b style="font-size:13px">${v}</b></div>`).join('');
  const base = '/file/' + j.id + '/';
  const isMp3 = j.export_format === 'mp3';
  const bitrate = j.export_plan?.bitrate_kbps;
  $('flacPlayer').src = base + (isMp3 ? j.outputs.mp3 : j.outputs.flac);
  const outLabel = document.getElementById('outLabel');
  if(outLabel) outLabel.textContent = isMp3 ? ('MP3 ' + (bitrate||'') + ' kbps（成品）') : 'FLAC（无损压缩，成品）';
  abLoad(j);
  $('spectrumBox').innerHTML = '点下方按钮生成频谱对比图';
  const ex = '/export/' + j.id + '/';
  const exNames = j.export_files || {};
  const mainName = isMp3 ? exNames.mp3 : exNames.flac;
  $('downloads').innerHTML =
    `<div style="font-size:12px;color:var(--muted);margin-bottom:6px">输出文件夹：${j.export_dir||'—'}<br>固定文件名：${mainName||'—'}</div>` +
    `<a class="dl" href="${ex}${isMp3?'mp3':'flac'}" title="${mainName||''}">↓ 下载 ${isMp3?'MP3':'FLAC'}</a>` +
    `<a class="dl" href="${ex}report" title="${exNames.report||''}">↓ 下载报告</a>`;
  $('report').textContent = j.report || j.error || '';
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
      setPane('upload');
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
    $('spectrumBox').innerHTML=`<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;background:var(--surface-2);border:1px solid var(--line);border-radius:10px">`+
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
      if(it.outputs){ const base='/export/'+it.id+'/'; const names=it.export_files||{};
        const mp3 = it.export_format==='mp3';
        dl = mp3
          ? ` <a class="dl" href="${base}mp3" title="${names.mp3||''}">↓ MP3</a>`
          : ` <a class="dl" href="${base}flac" title="${names.flac||''}">↓ FLAC</a>`;
      }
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
<script>
(function(){
  var root = document.documentElement;
  var btn = document.getElementById('themeToggle');
  function readTheme(){
    var m = document.cookie.match(/(?:^|;\s*)diandian_theme=(dark|light)/);
    if(m) return m[1];
    try{ var s = localStorage.getItem('diandian_theme'); if(s==='light'||s==='dark') return s; }catch(e){}
    return 'dark';
  }
  function applyTheme(theme){
    root.dataset.theme = theme;
    try{ localStorage.setItem('diandian_theme', theme); }catch(e){}
    document.cookie = 'diandian_theme=' + theme + '; path=/; max-age=31536000; SameSite=Lax';
    btn.textContent = theme === 'dark' ? '浅' : '深';
    btn.title = theme === 'dark' ? '切换到浅色' : '切换到深色';
  }
  applyTheme(readTheme());
  btn.addEventListener('click', function(){ applyTheme(root.dataset.theme === 'dark' ? 'light' : 'dark'); });
})();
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
                    "export_dir", "export_files", "export_plan", "export_format", "mp3_kbps",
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
                    "export_format": body.get("export_format", "auto"),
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
                    "export_format": body.get("export_format", "auto"),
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
    print(f"Nightcore Birth 已启动：{url}")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
