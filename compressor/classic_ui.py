"""The old single-page HTML interface, served at /classic (and as a fallback when there is no React build)."""

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Convenient Compressor</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#120a1f;--card:#1c1030;--raise:#271845;--inset:#0d0716;--line:#3a2760;--tx:#f1ebfa;--mut:#a99bc4;--ac:#b79cff;--brand:#6d28d9;--brand2:#5b21b6;--ok:#4ade80;--wn:#fbbf24;--er:#fb7185;--sel:#2a1a4d;--okbg:#12281d;--wnbg:#2e2410;--erbg:#3a1520;color-scheme:dark}
[data-theme=light]{--bg:#f6f2fc;--card:#ffffff;--raise:#efe8fb;--inset:#ffffff;--line:#ddd0f2;--tx:#1d1030;--mut:#6b5b86;--ac:#5b21b6;--brand:#4c1d95;--brand2:#3b1578;--ok:#15803d;--wn:#a16207;--er:#be123c;--sel:#ece3fb;--okbg:#e6f6ec;--wnbg:#fbf1d9;--erbg:#fde4ea;color-scheme:light}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:20px}
header{display:flex;align-items:baseline;gap:12px;margin-bottom:14px}header h1{margin:0;font-size:22px}header span{color:var(--mut);flex:1}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px}
.card h2{margin:0 0 10px;font-size:15px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:8px 0}
button{background:var(--raise);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px 14px;font:inherit;cursor:pointer}
button:hover:not(:disabled){border-color:var(--ac)}button:disabled{opacity:.45;cursor:default}
button.primary{background:var(--ac);border-color:var(--ac);color:#fff}button.danger{background:var(--er);border-color:var(--er);color:#fff}
input[type=text]{background:var(--inset);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font:inherit;min-width:300px;flex:1}
.sub{font-weight:600;margin:4px 0}.chips{display:flex;flex-wrap:wrap;gap:6px}.chip{background:var(--inset);border:1px solid var(--line);border-radius:99px;padding:3px 6px 3px 12px;display:flex;gap:6px;align-items:center}
.chip b{cursor:pointer;color:var(--mut);padding:0 6px}.chip b:hover{color:var(--er)}
.presets{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px}
.preset{border:1px solid var(--line);border-radius:10px;padding:10px 12px;cursor:pointer;display:block}
.preset input{margin-right:6px}.preset small{display:block;color:var(--mut);margin-top:3px}
.preset:has(input:checked){border-color:var(--ac);background:var(--sel)}
.bar{flex:1;min-width:160px;height:10px;background:var(--inset);border-radius:9px;overflow:hidden;border:1px solid var(--line)}
#fill{height:100%;width:0;background:var(--ac);transition:width .3s}
.mut{color:var(--mut)}.big{font-size:16px}.ok{color:var(--ok)}.wn{color:var(--wn)}.er{color:var(--er)}
.tw{max-height:55vh;overflow:auto;border:1px solid var(--line);border-radius:8px}
table{width:100%;border-collapse:collapse}th,td{padding:6px 10px;text-align:right;white-space:nowrap}
th{position:sticky;top:0;background:var(--raise);font-weight:600;z-index:1}
th:nth-child(2),td:nth-child(2),th:nth-child(8),td:nth-child(8){text-align:left}
td:nth-child(2){max-width:340px;overflow:hidden;text-overflow:ellipsis}
tr+tr td{border-top:1px solid var(--raise)}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.75);display:flex;align-items:center;justify-content:center;z-index:10}
.modal[hidden]{display:none}.mbox{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;max-width:96vw;width:min(1100px,96vw)}
.mbox.sm{width:min(480px,96vw)}.mh{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px}
.stage{overflow:auto;max-height:68vh;background:#000;border-radius:8px}
.inner{position:relative;display:inline-block;line-height:0}.inner img{display:block}
#ib{position:absolute;left:0;top:0}#div{position:absolute;top:0;bottom:0;width:2px;background:#fff;box-shadow:0 0 6px #000;pointer-events:none}
.fit .inner{width:100%}.fit .inner img{width:100%;height:auto}.full .inner{width:max-content}.full .inner img{max-width:none;width:auto}
#sl{width:100%;margin:10px 0 4px}.lab{display:flex;justify-content:space-between;color:var(--mut)}
.tabs{display:flex;gap:6px;align-items:center;margin:-4px 0 14px;border-bottom:1px solid var(--line);padding-bottom:8px}
.tab{background:none;border:1px solid transparent;border-radius:8px}.tab.on{background:var(--card);border-color:var(--line);color:#fff;font-weight:600}
button.link{background:none;border:none;color:var(--mut);text-decoration:underline;padding:4px 8px}
.errbar{background:var(--erbg);border:1px solid var(--er);border-radius:8px;padding:8px 12px;margin-bottom:12px;display:flex;gap:10px;align-items:center}.errbar span{flex:1}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.stat{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--inset)}.stat span{display:block;color:var(--mut);font-size:12px}.stat b{font-size:20px}.stat small{display:block;color:var(--mut)}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(460px,1fr));gap:14px}
.chart{border:1px solid var(--line);border-radius:10px;padding:10px;background:var(--inset);min-width:0}.chart h3{margin:0 0 6px;font-size:13px;color:var(--mut);font-weight:600}
.cl{fill:var(--mut);font-size:12px}.cv{fill:var(--tx);font-size:12px}
.badge{display:inline-block;font-size:11px;border-radius:99px;padding:1px 8px;margin-left:6px;background:var(--sel);border:1px solid var(--ac);color:var(--ac)}
.dbgtext{background:var(--inset);border:1px solid var(--line);border-radius:8px;padding:10px;max-height:62vh;overflow:auto;white-space:pre-wrap;font:12px/1.4 Consolas,monospace;margin:0}
.rtbl th{cursor:pointer;user-select:none}.rtbl td,.rtbl th{text-align:left}.rtbl td.n,.rtbl th.n{text-align:right}
.etbl td,.etbl th{text-align:left}.etbl td.n,.etbl th.n{text-align:right}
select{background:var(--inset);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:7px 8px;font:inherit}
.bar>div{height:100%;width:0;background:var(--ac);transition:width .3s}
.note{color:var(--mut);margin:6px 0}.hl{border-color:var(--ac)!important}
input[type=number]{background:var(--inset);color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:7px 8px;font:inherit}
.row.nw{flex-wrap:nowrap;align-items:flex-start}.optbox{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:8px 0}.optbox summary{cursor:pointer}
.bc{border:1px solid var(--line);border-radius:10px;padding:8px 10px;margin:8px 0;background:var(--inset)}.bc .bh{font-weight:600;margin-bottom:6px}
.bg{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px}.bg figure{margin:0}.bg img{width:100%;border:1px solid var(--line);border-radius:6px;display:block}.bg figcaption{font-size:12px;color:var(--mut);margin-top:2px}
.btbl td,.btbl th{text-align:left}.btbl td.n,.btbl th.n{text-align:right}.mbar{height:6px;border-radius:4px;background:var(--ac);margin:3px 0 0 auto;min-width:2px}.btbl{font-size:13px}.btbl td,.btbl th{padding:6px 8px}.best{color:var(--ok);font-weight:600}
.dg{border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:6px 10px;background:var(--inset)}.dg .dh{font-weight:600;margin-bottom:2px}
.dg label{display:flex;gap:8px;align-items:center;padding:1px 0}.dg .dp{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
body{font-family:"Segoe UI Variable Text","Segoe UI",system-ui,Roboto,sans-serif}
button.primary,.primary{background:var(--brand);border-color:var(--brand);color:#fff}
button.primary:hover:not(:disabled){background:var(--brand2);border-color:var(--brand2)}
button:focus-visible,input:focus-visible,select:focus-visible,.e-opt:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
button.thm{padding:6px 10px;font-size:15px;line-height:1}
body.easy header,body.easy nav.tabs,body.easy #pane-c,body.easy #pane-r,body.easy #pane-b{display:none!important}
body:not(.easy) #easy{display:none}
#easy{max-width:780px;margin:0 auto;padding:4px 0 56px;font-feature-settings:"tnum"}
.e-top{display:flex;align-items:center;gap:12px;margin:14px 0 30px}
.e-logo{display:flex;align-items:center;gap:10px;flex:1;font-weight:700;font-size:16px;letter-spacing:-.01em}
.e-logo svg{width:28px;height:28px}
.e-top .link{background:none;border:0;color:var(--mut);cursor:pointer;font-size:13px;padding:6px}
.e-top .link:hover{color:var(--tx)}
.e-steps{display:flex;gap:0;margin-bottom:26px;font-size:13px;color:var(--mut)}
.e-steps span{flex:1;padding:0 0 10px;border-bottom:2px solid var(--line);font-weight:500}
.e-steps span.on{color:var(--tx);border-color:var(--ac);font-weight:700}
.e-steps span.dn{color:var(--ac);border-color:var(--ac)}
.e-steps span.dn::before{content:"✓ "}
.e-h{font-size:clamp(30px,5vw,46px);line-height:1.05;letter-spacing:-.03em;font-weight:800;margin:0 0 10px}
.e-lead{color:var(--mut);font-size:16px;margin:0 0 26px;max-width:52ch}
.e-card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:24px;margin-bottom:16px}
.e-card h2{font-size:20px;letter-spacing:-.02em;margin:0 0 4px}
.e-card .sub{color:var(--mut);margin:0 0 16px;font-weight:400}
.e-big{font-size:15px;padding:12px 22px;border-radius:10px;font-weight:600}
.e-drop{border:2px dashed var(--line);border-radius:14px;padding:34px 20px;background:var(--inset);display:flex;flex-direction:column;align-items:flex-start;gap:14px}
.e-drop .row{justify-content:flex-start!important}
.e-chips{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
.e-chip{background:var(--raise);border-radius:8px;padding:6px 6px 6px 12px;display:flex;gap:6px;align-items:center;max-width:100%}
.e-chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:440px}
.e-chip button{border:0;background:none;color:var(--mut);cursor:pointer;padding:0 6px;font-size:14px}
.e-act{display:flex;gap:10px;justify-content:space-between;align-items:center;margin-top:22px;flex-wrap:wrap}
.e-opts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.e-opt{border:1px solid var(--line);border-radius:10px;padding:13px 14px;cursor:pointer;background:var(--raise);position:relative;transition:background .15s,border-color .15s}
.e-opt:hover{border-color:var(--ac)}
.e-opt b{display:block;margin-bottom:3px}.e-opt small{color:var(--mut)}
.e-opt.on{background:var(--sel);border-color:var(--ac);box-shadow:inset 4px 0 0 var(--ac)}
.e-opt.on::after{content:"✓";position:absolute;top:10px;right:12px;color:var(--ac);font-weight:700}
.e-est{background:var(--okbg);border-radius:14px;padding:16px 18px;margin-bottom:18px}
.e-est .n{font-size:34px;font-weight:800;letter-spacing:-.03em;color:var(--ok);line-height:1.1}
.e-warn{background:var(--wnbg);border-radius:10px;padding:12px 14px;margin:12px 0}
.e-sec{margin:22px 0 10px;font-weight:700;font-size:15px}
.e-hero{font-size:clamp(72px,18vw,132px);font-weight:800;letter-spacing:-.06em;line-height:.95;color:var(--tx);margin:6px 0 2px;font-variant-numeric:tabular-nums}
.e-hero small{font-size:.32em;letter-spacing:-.02em;color:var(--ac);margin-left:.15em;font-weight:700}
.e-bar{height:8px;background:var(--raise);border-radius:4px;overflow:hidden;margin:14px 0 10px}
.e-bar div{height:100%;width:0;background:var(--ac);border-radius:4px;transition:width .5s ease}
.e-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:18px 0}
.e-tile{background:var(--raise);border-radius:12px;padding:14px 16px}.e-tile b{font-size:24px;display:block;letter-spacing:-.02em}.e-tile span{color:var(--mut);font-size:13px}
.e-tile.big{grid-column:1/-1;background:none;padding:0}.e-tile.big b{font-size:clamp(56px,13vw,104px);font-weight:800;letter-spacing:-.05em;line-height:1;color:var(--ac)}.e-tile.big span{font-size:15px}
.e-list{max-height:260px;overflow:auto;font-size:13px;background:var(--inset);border-radius:10px}
.e-list div{display:flex;gap:10px;padding:7px 12px;border-bottom:1px solid var(--line)}.e-list div:last-child{border:0}
.e-list .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.e-list .mut{white-space:nowrap}
.e-in{width:100%;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:var(--inset);color:var(--tx);font:inherit}
@media (prefers-reduced-motion:reduce){.e-bar div,.e-opt{transition:none}}
</style></head><body class="easy"><div class="wrap">
<div id="easy">
 <div class="e-top"><div class="e-logo"><svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--brand)"/><path d="M8 10h16M11 16h10M14 22h4" stroke="#fff" stroke-width="3" stroke-linecap="round"/></svg>Convenient Compressor</div>
  <button class="link" id="e-dbg">Help</button><button class="link" id="e-adv">Advanced</button><button class="thm" id="e-theme" title="Switch light / dark"><svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10 3a7 7 0 0 0 0 14z" fill="currentColor"/></svg></button><button id="e-quit">Quit</button></div>
 <div class="e-steps"><span id="e-s1">Choose</span><span id="e-s2">Options</span><span id="e-s3">Compress</span><span id="e-s4">Done</span></div>

 <div id="e-p1">
  <h1 class="e-h">Make your media smaller.</h1>
  <p class="e-lead">Screenshots, phone photos and videos shrink a lot with no visible loss. Your originals stay untouched until you choose to remove them.</p>
  <div class="e-card">
   <div class="e-drop"><div class="row"><button class="primary e-big" id="e-addf">Add a folder</button><button id="e-addimg">Add photos</button><button id="e-addvid">Add videos</button></div>
    <input class="e-in" id="e-paste" placeholder="Or paste a folder path and press Enter" style="max-width:480px"></div>
   <div class="e-chips" id="e-chips"></div>
   <label class="row nw"><input type="checkbox" id="e-rec" checked> Include folders inside folders</label>
   <div class="e-act"><span class="mut" id="e-p1msg"></span><button class="primary e-big" id="e-go1" disabled>Continue</button></div>
  </div>
 </div>

 <div id="e-p2" hidden>
  <h1 class="e-h" id="e-found">Found your files</h1><p class="e-lead" id="e-found2"></p>
  <div class="e-card">
   <div class="e-est" id="e-est"><span class="mut">Working out how much you'd save…</span></div>
   <div id="e-imgopts"><div class="e-sec" style="margin-top:0">Photos and screenshots</div>
    <div class="e-opts" id="e-pre"></div></div>
   <div id="e-vidopts"><div class="e-sec">Video size</div>
    <div class="e-opts" id="e-vsize"></div>
    <div class="e-sec">Video speed</div>
    <div class="e-opts" id="e-vspeed"></div>
    <div id="e-ffbox"></div></div>
   <div class="e-sec">Save the smaller copies</div>
   <div class="e-opts" id="e-out"></div>
   <div class="row" id="e-outrow" hidden style="margin-top:8px"><input class="e-in" id="e-outdir" style="flex:1" placeholder="Folder for the smaller copies"><button id="e-outpick">Choose</button></div>
   <label class="row nw" style="margin-top:18px"><input type="checkbox" id="e-prot" checked> <span>Leave special phone photos and HDR videos alone <small class="mut">Keeps Ultra HDR, Motion Photos and Dolby Vision intact.</small></span></label>
   <div class="e-act"><button id="e-back2">Back</button><span><button id="e-more" style="background:none;border:0;color:var(--mut);text-decoration:underline">More settings</button> <button class="primary e-big" id="e-start">Start compressing</button></span></div>
  </div>
 </div>

 <div id="e-p3" hidden>
  <div class="e-hero" id="e-ppct">0<small>%</small></div>
  <p class="e-lead" id="e-pcur" style="margin-bottom:6px">Starting…</p>
  <div class="e-bar"><div id="e-fill"></div></div>
  <div class="row" style="justify-content:space-between"><span id="e-pnum" class="mut"></span><span id="e-peta" class="mut"></span></div>
  <div class="e-card" style="margin-top:22px"><div class="e-tiles" style="margin:0"><div class="e-tile"><b id="e-psaved">0 B</b><span>saved so far</span></div></div>
   <div class="e-act"><span class="mut" id="e-ptitle">Nothing is deleted. You can leave this running.</span><span><button id="e-pause">Pause</button> <button id="e-cancel">Stop</button></span></div>
  </div>
 </div>

 <div id="e-p4" hidden>
  <h1 class="e-h" id="e-dtitle">All done</h1><p class="e-lead" id="e-dsub"></p>
  <div class="e-card"><div class="e-tiles" id="e-tiles" style="margin-top:0"></div>
   <details><summary class="mut" style="cursor:pointer">Show every file</summary><div class="e-list" id="e-dlist" style="margin-top:8px"></div></details>
   <div class="e-act"><button id="e-open">Open the folder</button><button class="primary e-big" id="e-new">Compress more</button></div>
  </div>
  <div class="e-card" id="e-delcard"><h2>Free up the space</h2><p class="sub" id="e-deltxt"></p>
   <div class="e-warn" id="e-delmsg" hidden></div>
   <div class="e-act"><span class="mut">Each original is checked against its smaller copy first. They go to the Recycle Bin, so you can restore them.</span><button id="e-del">Move originals to Recycle Bin</button></div>
  </div>
 </div>
</div>
<header><h1>Convenient Compressor</h1><span>Shrink screenshots for cloud upload. Originals are only removed after you confirm.</span><button id="e-simple">Simple view</button><button class="thm" id="e-theme2" title="Switch light / dark"><svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true"><circle cx="10" cy="10" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M10 3a7 7 0 0 0 0 14z" fill="currentColor"/></svg></button><button id="quit">Quit</button></header>

<nav class="tabs"><button id="tab-c" class="tab on">Compress</button><button id="tab-r" class="tab">Report</button><button id="tab-b" class="tab">Benchmark</button><span style="flex:1"></span><button id="dbg-open" class="link">Debug / help</button></nav>
<div id="errbar" class="errbar" hidden><span id="errtext"></span><button id="err-dbg">Details</button><button id="err-x">✕</button></div>
<div id="shutbar" class="errbar" hidden><span>Finished. The PC will shut down in about 90 seconds.</span><button id="shut-abort">Cancel shutdown</button></div>

<div id="pane-c">
<section class="card hl" id="resume" hidden><h2>Resume your last run?</h2><div id="resume-text" class="mut"></div>
 <div class="row"><button id="resume-go" class="primary">Resume</button><button id="resume-no">No thanks</button></div></section>
<section class="card" id="card-prof"><h2>Profiles</h2>
 <div class="row"><select id="prof-sel"></select><button id="prof-load">Load</button><button id="prof-run" class="primary">▶ Run (new files only)</button><button id="prof-save">Save current settings as…</button><button id="prof-del">Delete</button></div>
 <div class="note" id="prof-note">A profile remembers your folders, settings and options. “Run” scans and compresses; files that are already finished are skipped automatically. “(template)” profiles have no folders yet: load one, add your folders, then save it under your own name.</div>
</section>
<section class="card" id="card-image"></section>
<section class="card" id="card-video"></section>

<section class="card" id="card-go"><h2 id="gotitle">3. Compress</h2>
 <div id="opt-empty" class="mut">Scan some images or videos above first.</div>
 <div id="opt-image" hidden>
  <div class="sub">Images → WebP</div>
  <div class="presets" id="presets">
   <label class="preset"><input type="radio" name="p" value="balanced" checked><b>Balanced</b> (recommended)<small>WebP q90. Looks identical, typically 80–90% smaller. Any image that drops below 38 dB gets higher quality automatically.</small></label>
   <label class="preset"><input type="radio" name="p" value="high"><b>High quality</b><small>WebP q95. Typically 70–80% smaller. For favourite shots.</small></label>
   <label class="preset"><input type="radio" name="p" value="archive"><b>Lossless</b><small>Pixel-identical WebP, typically 25–45% smaller. Verified pixel by pixel.</small></label>
   <label class="preset"><input type="radio" name="p" value="max"><b>Max savings</b><small>WebP q80. Typically 90%+ smaller; slight softening on fine detail.</small></label>
  </div>
 </div>
 <div id="opt-video" hidden>
  <div class="sub">Videos → MP4 (HandBrake preset)</div>
  <div class="presets" id="vpresets">
   <label class="preset"><input type="radio" name="vp" value="gameplay" checked><b>Gameplay 480p</b> (smallest)<small>“Very Fast 480p30”. Big savings, noticeably lower resolution. Good for gameplay clips.</small></label>
   <label class="preset"><input type="radio" name="vp" value="balanced"><b>Balanced HD</b><small>“Fast 1080p30”. H.264, up to 1080p and 30 fps. HandBrake's general-purpose default. Good compromise for everyday videos.</small></label>
   <label class="preset"><input type="radio" name="vp" value="high"><b>High quality HD</b><small>“HQ 1080p30 Surround”. Slower, higher quality, larger files; keeps surround audio.</small></label>
   <label class="preset"><input type="radio" name="vp" value="keep4k"><b>Keep resolution (H.265)</b><small>“Fast 2160p60 4K HEVC”. Keeps up to 4K and 60 fps at a smaller size, but encodes slowly.</small></label>
   <label class="preset"><input type="radio" name="vp" value="custom"><b>Other preset</b><small>Type any official HandBrake preset name:<br><input type="text" id="vcustom" placeholder="e.g. Fast 720p30" style="min-width:0;width:100%;margin-top:4px"></small></label>
  </div>
  <div class="mut" style="margin-top:6px">Videos are encoded one at a time and can take a while. If a video is already well compressed and the result would be bigger, the original is kept automatically. Files are saved as <code>name_480p.mp4</code>, <code>name_1080p.mp4</code>, etc.</div>
  <div id="hbwarn" class="wn" style="margin-top:6px"></div>
 </div>
 <div id="common" hidden>
  <details id="optbox" class="optbox"><summary><b>Options</b> <span class="mut" id="optsum"></span></summary>
   <label class="row nw"><input type="checkbox" id="o-protect" checked> <span><b>Protect phone photos and videos</b> <span class="mut">– skip Ultra HDR photos, Motion Photos and HDR / Dolby Vision videos, which would lose something. RAW/DNG files are never touched.</span></span></label>
   <div class="row"><span>Skip images smaller than</span><input type="number" id="o-minkb" min="0" step="10" value="0" style="width:90px"><span>KB</span><span class="mut">(0 = off)</span></div>
   <div class="row"><span>Skip videos below</span><input type="number" id="o-minmbps" min="0" step="0.5" value="0" style="width:90px"><span>Mbps</span><span class="mut">(0 = off; those are already small)</span><label><input type="checkbox" id="o-skiphevc"> also skip videos already in H.265 / AV1</label></div>
   <div class="row"><span>Photo metadata:</span><select id="o-meta"><option value="keep">keep everything</option><option value="gps">remove location (GPS) only</option><option value="all">remove everything except the date</option></select></div>
   <div class="row"><span>Image compression effort:</span><select id="o-effort"><option value="6">Smallest files (slowest)</option><option value="5" selected>Default</option><option value="4">Faster</option><option value="2">Fastest (files can be bigger)</option></select>
    <span>Workers:</span><select id="o-workers"><option value="0" selected>Automatic</option><option>1</option><option>2</option><option>3</option><option>4</option><option>6</option><option>8</option><option>12</option><option>16</option></select>
    <span class="mut">The Benchmark tab measures what is best on your PC.</span></div>
   <div class="row"><span>Video quality (CPU):</span><select id="o-vslow"><option value="cpu">Smaller files (medium speed)</option><option value="slow">Smallest files (slow)</option></select><span class="mut">Used when the graphics card is off.</span></div>
   <label class="row nw"><input type="checkbox" id="o-gpu"> <span><b>Use the NVIDIA graphics card for videos</b> <span class="mut">– much faster, files a bit larger. If HandBrake can't use it, the program falls back to the CPU and tells you.</span></span></label>
   <div class="row"><span>When finished:</span><select id="o-after"><option value="none">do nothing</option><option value="sleep">put the PC to sleep</option><option value="shutdown">shut down (90 s warning)</option></select><span class="mut">Windows only. It happens right after compressing, so the “delete originals” step won't run.</span></div>
  </details>
  <div class="row"><b>Save to:</b>
   <label><input type="radio" name="o" value="same" checked> next to each original</label>
   <label><input type="radio" name="o" value="folder"> one folder:</label>
   <input type="text" id="outdir" placeholder="paste a path or click Browse" disabled><button id="outpick" disabled>Browse…</button></div>
  <label class="row"><input type="checkbox" id="deleteopt"> <span><b>Delete originals after compressing</b> <span class="mut">– off = originals are never touched. On = you get a confirmation first, and they go to the Recycle Bin.</span></span></label>
  <div class="row"><button id="go" class="primary" disabled>Compress</button><button id="pause" hidden>Pause</button><button id="cancel" hidden>Cancel</button>
  <div class="bar"><div id="fill"></div></div><span id="prog" class="mut"></span></div>
  <div class="mut">Nothing is deleted in this step. Images become <code>.webp</code>.</div>
 </div>
</section>

<section class="card" id="s3" hidden><h2>4. Review results</h2>
 <div id="summary" class="big"></div><div id="outnote" class="mut" style="margin:4px 0 8px"></div>
 <div id="reportbar" class="row" hidden><span id="reportpath" class="mut"></span><button id="rep-open">Open report</button><button id="rep-csv">Download CSV</button><button id="rep-folder">Open reports folder</button></div>
 <div class="tw"><table><thead><tr><th><input type="checkbox" id="all"></th><th>File</th><th>Original</th><th>New</th><th>Saved</th><th>PSNR</th><th>Quality</th><th>Status</th><th></th></tr></thead><tbody id="tb"></tbody></table></div>
 <div class="mut" style="margin-top:6px">PSNR: 99 = pixel-identical, 45+ = indistinguishable, 38+ = looks the same. Use <b>Compare</b> to check any file.</div>
 <div class="row" id="delrow" hidden><button id="del" class="danger" disabled>Delete originals…</button><span id="delinfo" class="mut"></span></div>
</section>
</div>

<div id="pane-b" hidden>
 <section class="card"><h2>Benchmark</h2>
  <div class="note">Measures how fast compression really is on this PC, and how small the files get. It only reads your files: test copies go to a temporary folder that is deleted afterwards, and nothing is marked as done. Close other heavy programs and don't start a compression while it runs.</div>
  <div class="sub">Sample images (3–4 is enough; pick different kinds: dark, bright, busy)</div>
  <div class="row"><button id="b-imgfolder">Pick 4 from a folder…</button><button id="b-imgfiles">Choose files…</button><button id="b-clear">Clear all</button><span id="b-pinfo" class="mut"></span></div>
  <div class="chips" id="b-img-chips"></div>
  <div class="sub">Sample video (optional, 1–2 files)</div>
  <div class="row"><button id="b-vidfiles">Choose a video…</button></div>
  <div class="chips" id="b-vid-chips"></div>
  <div class="sub">What to test</div>
  <div class="row"><label><input type="checkbox" id="b-t-img" checked> Image settings (speed, size, quality)</label>
   <label><input type="checkbox" id="b-t-wk" checked> Best number of workers</label>
   <label><input type="checkbox" id="b-t-vid" checked> Video speed</label></div>
  <div class="row"><label>Image preset <select id="b-preset"><option value="balanced">Balanced</option><option value="high">High quality</option><option value="archive">Lossless</option><option value="max">Max savings</option></select></label>
   <label>Video preset <select id="b-vkey"><option value="gameplay">Gameplay 480p</option><option value="balanced">Balanced 1080p</option><option value="high">High quality 1080p</option><option value="keep4k">Keep 4K (HEVC)</option></select></label>
   <label>Clip length <input type="number" id="b-vsec" value="20" min="5" max="120" style="width:70px"> s</label>
   <label><input type="checkbox" id="b-vgpu" checked> also test the NVIDIA GPU</label></div>
  <div class="row"><button id="b-go" class="primary" disabled>Run benchmark</button><button id="b-cancel" hidden>Cancel</button><div class="bar"><div id="b-fill"></div></div><span id="b-info" class="mut"></span></div>
 </section>
 <div id="b-results" hidden>
  <section class="card"><h2>Results</h2><div id="b-env" class="note"></div><div id="b-tables"></div>
   <div class="row"><button id="b-copy" class="primary">Copy summary for Claude</button><span id="b-copyinfo" class="mut">A short text digest to paste into the chat.</span></div>
   <textarea id="b-sum" readonly hidden style="width:100%;height:170px;background:#0e1013;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px;font:12px/1.4 Consolas,monospace"></textarea></section>
  <section class="card" id="b-estcard" hidden><h2>How long would my library take?</h2>
   <div class="note">A rough guess from your samples. Real files differ, so treat it as a ballpark.</div>
   <div class="row"><label>Number of images <input type="number" id="b-n" value="1000" min="1" style="width:110px"></label><label>Setting <select id="b-estvar"></select></label></div>
   <div id="b-est" class="big"></div></section>
  <section class="card" id="b-cropcard" hidden><h2>Look closely</h2>
   <div class="note">The middle of each sample (320×200 pixels), original next to each setting. Zoom your browser in (Ctrl and +) to check for banding or blur.</div><div id="b-crops"></div></section>
 </div>
</div>
<div id="pane-r" hidden>
 <section class="card"><h2>File scan report</h2>
  <div class="note">Looks through folders and all their subfolders and lists every image and video with its details. It only reads files; nothing is changed or deleted.</div>
  <div class="row"><button id="r-addf">+ Add folder…</button><input type="text" id="r-manual" placeholder="…or paste a folder path and press Enter"><label><input type="checkbox" id="r-rec" checked> include subfolders</label></div>
  <div class="chips" id="r-chips"></div>
  <div class="row"><b>Compressed copies are in:</b><input type="text" id="r-out" placeholder="leave empty if they are next to the originals, or click Browse"><button id="r-outpick">Browse…</button><button id="r-outclear" title="Clear">✕</button></div>
  <div class="note">The output folder is only used to recognise files that were already compressed.</div>
  <div class="row"><button id="r-scan" class="primary" disabled>Scan all files</button><button id="r-cancel" hidden>Cancel</button><div class="bar"><div id="r-fill"></div></div><span id="r-info" class="mut"></span></div>
 </section>
 <div id="r-results" hidden>
  <section class="card"><h2>Summary</h2><div class="stats" id="r-stats"></div>
   <div class="row"><button id="r-copy" class="primary">Copy summary for Claude</button><span id="r-copyinfo" class="mut">A short text digest (no file-by-file list) to paste into the chat.</span></div>
   <textarea id="r-sum" readonly hidden style="width:100%;height:190px;background:#0e1013;color:var(--tx);border:1px solid var(--line);border-radius:8px;padding:8px;font:12px/1.4 Consolas,monospace"></textarea></section>
  <section class="card"><h2>Estimated savings</h2>
   <div class="note">Compresses a small random sample of your images in memory with every setting and measures the real result, then scales it up to all files that are not compressed yet. Nothing is written to your folders.</div>
   <div class="row"><b>Sample:</b><select id="e-n"><option value="24">Quick (24 images)</option><option value="40" selected>Normal (40 images)</option><option value="80">Thorough (80 images)</option></select>
    <button id="e-go" class="primary">Estimate savings</button><button id="e-cancel" hidden>Cancel</button><div class="bar"><div id="e-fill"></div></div><span id="e-info" class="mut"></span></div>
   <label class="row"><input type="checkbox" id="e-vtest"> <span>Also test-encode a few sample videos with HandBrake (slow, more accurate). Without this, video numbers are rough guesses.</span></label>
   <div id="e-vpick" class="row" hidden><span class="mut">Test these video settings:</span>
    <label><input type="checkbox" name="evp" value="gameplay" checked> Gameplay 480p</label><label><input type="checkbox" name="evp" value="balanced" checked> Balanced HD</label>
    <label><input type="checkbox" name="evp" value="high"> High quality HD</label><label><input type="checkbox" name="evp" value="keep4k"> Keep resolution (H.265)</label></div>
   <div id="e-out"></div>
  </section>
  <section class="card"><h2>Suggested groups – what to compress first</h2>
   <div class="note" id="g-note"></div>
   <div id="g-out"></div>
  </section>
  <section class="card"><h2>Exact duplicates</h2>
   <div class="note">Finds files that are byte-for-byte identical (the same picture saved in several places). Nothing changes until you remove copies yourself; removed copies go to the Recycle Bin and at least one copy of each always stays.</div>
   <div class="row"><button id="d-go" class="primary">Find duplicates</button><button id="d-cancel" hidden>Cancel</button><div class="bar"><div id="d-fill"></div></div><span id="d-info" class="mut"></span></div>
   <div id="d-out"></div>
  </section>
  <section class="card"><h2>Graphs</h2><div class="charts" id="r-charts"></div></section>
  <section class="card"><h2>All files</h2>
   <div class="row"><input type="text" id="t-q" placeholder="filter by name or folder…" style="min-width:220px">
    <select id="t-k"><option value="all">Images + videos</option><option value="i">Images only</option><option value="v">Videos only</option></select>
    <select id="t-s"><option value="all">Any status</option><option value="todo">Not compressed yet</option><option value="done">Already compressed</option><option value="kept">Left alone</option><option value="out">Compressed copies</option></select>
    <button id="t-csv">Export CSV</button><span id="t-info" class="mut"></span></div>
   <div class="tw"><table class="rtbl"><thead><tr><th data-k="name">File</th><th data-k="p">Folder</th><th data-k="e">Type</th><th data-k="s" class="n">Size</th><th data-k="dim" class="n">Dimensions</th><th data-k="b">Details</th><th data-k="m">Modified</th><th data-k="st">Status</th></tr></thead><tbody id="t-body"></tbody></table></div>
   <div class="row"><button id="t-prev">◀ Previous</button><button id="t-next">Next ▶</button><span id="t-page" class="mut"></span></div>
  </section>
 </div>
</div>
</div>

<div class="modal" id="dbg" hidden><div class="mbox">
 <div class="mh"><b>Debug / help</b><span><button id="dbg-test">Run self-test</button> <button id="dbg-copy">Copy everything</button> <button id="dbg-logs">Open log folder</button> <button id="dbg-x">✕ Close</button></span></div>
 <div class="note">If something goes wrong, press “Copy everything” and send me the text. Errors are also saved in logs/squeezer.log next to the program.</div>
 <pre id="dbg-text" class="dbgtext">Loading…</pre>
</div></div>

<div class="modal" id="cmp" hidden><div class="mbox">
 <div class="mh"><b id="cname"></b><span><button id="zoom">View 100%</button> <button id="cclose">✕ Close</button></span></div>
 <div class="stage fit" id="stage"><div class="inner"><img id="ia"><img id="ib"><div id="div"></div></div></div>
 <input type="range" id="sl" min="0" max="100" value="50">
 <div class="lab"><span id="la">◀ Original</span><span id="lb">Compressed ▶</span></div>
</div></div>

<div class="modal" id="cf" hidden><div class="mbox sm">
 <div class="mh"><b>Delete originals?</b></div>
 <p id="cftext"></p>
 <label><input type="checkbox" id="perm"> Delete permanently instead (cannot be undone)</label>
 <div class="row" style="justify-content:flex-end"><button id="cfno">Cancel</button><button id="cfyes" class="danger">Yes, delete</button></div>
</div></div>

<script>
const TOKEN="__TOKEN__";
const $=s=>document.querySelector(s);
function showErr(m){$("#errtext").textContent=m;$("#errbar").hidden=false;}
async function api(p,b={}){
  let r;
  try{r=await fetch(p,{method:"POST",headers:{"X-Token":TOKEN,"Content-Type":"application/json"},body:JSON.stringify(b)});}
  catch(e){showErr("Can't reach the program ("+e.message+"). Is the black window still open?");return {error:"Can't reach the program."};}
  try{return await r.json();}catch(e){showErr("The program sent a bad reply (HTTP "+r.status+"). See Details.");return {error:"Bad reply from the program."};}
}
function logClient(msg,stack){fetch("/api/clientlog",{method:"POST",headers:{"X-Token":TOKEN,"Content-Type":"application/json"},body:JSON.stringify({msg:String(msg),stack:String(stack||"")})}).catch(()=>{});}
window.addEventListener("error",e=>{showErr("Something went wrong in the page: "+e.message);logClient(e.message,e.error&&e.error.stack);});
window.addEventListener("unhandledrejection",e=>{const m=(e.reason&&e.reason.message)||String(e.reason);showErr("Something went wrong: "+m);logClient(m,e.reason&&e.reason.stack);});
const fmt=n=>{if(n==null)return "–";const u=["B","KB","MB","GB"];let i=0;while(n>=1024&&i<3){n/=1024;i++;}return (i?n.toFixed(i>=2?2:1):n)+" "+u[i];};
let items=new Map(),since=0,delOn=false,running=false,hbFound=false;
setInterval(()=>fetch("/api/ping",{method:"POST",headers:{"X-Token":TOKEN,"Content-Type":"application/json"},body:"{}"}).catch(()=>{}),5000);
api("/api/allowdelete",{on:false});

/* ---------- source cards (images, videos) ---------- */
const SRC={image:{folders:[],files:[],label:""},video:{folders:[],files:[],label:""}};
const NOUN={image:"images",video:"videos"};
const MEDIA=/\.(png|jpe?g|bmp|tiff?|mp4|mov|mkv|avi|wmv|m4v|webm|ts|mts|m2ts|flv)$/i;
function buildCard(kind){
  const n=NOUN[kind];
  $("#card-"+kind).innerHTML=`<h2>${kind==="image"?"1. Images":"2. Videos"}</h2>
  <div class="row"><button id="${kind}-addf">+ Add folder…</button><button id="${kind}-addfiles">+ Add ${n}…</button>
  <input type="text" id="${kind}-manual" placeholder="…or paste a folder or file path and press Enter">
  <label><input type="checkbox" id="${kind}-rec" checked> include subfolders</label></div>
  <div class="chips" id="${kind}-chips"></div>
  <div class="row"><button id="${kind}-scan" class="primary" disabled>Scan ${n}</button><span id="${kind}-info" class="mut"></span></div>`
  +(kind==="video"?`<div class="row"><span id="hbstat" class="mut"></span><button id="hbinstall" hidden>Download HandBrakeCLI</button></div>
  <div class="row"><input type="text" id="hbpath" placeholder="path to HandBrakeCLI.exe (only if it isn't found automatically)"></div>`:"");
  $(`#${kind}-addf`).onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else addSrc(kind,r.path);};
  $(`#${kind}-addfiles`).onclick=async()=>{const r=await api("/api/pickfiles",{kind});if(r.error)alert(r.error);else(r.paths||[]).forEach(p=>addSrc(kind,p));};
  $(`#${kind}-manual`).onkeydown=e=>{if(e.key==="Enter"){addSrc(kind,e.target.value);e.target.value="";}};
  $(`#${kind}-scan`).onclick=()=>scan(kind);
}
function addSrc(kind,p){
  p=(p||"").trim().replace(/^"|"$/g,"");if(!p)return;
  const list=MEDIA.test(p)?SRC[kind].files:SRC[kind].folders;
  if(!list.includes(p))list.push(p);renderChips(kind);
}
function renderChips(kind){
  const c=$(`#${kind}-chips`);c.innerHTML="";
  const mk=(txt,onx)=>{const d=document.createElement("div");d.className="chip";const sp=document.createElement("span");sp.textContent=txt;
    const x=document.createElement("b");x.textContent="✕";x.onclick=()=>{if(running)return;onx();dropScanned(kind);renderChips(kind);};d.append(sp,x);c.append(d);};
  SRC[kind].folders.forEach((f,i)=>mk("📁 "+f,()=>SRC[kind].folders.splice(i,1)));
  if(SRC[kind].label&&SRC[kind].files.length)mk(`📋 ${SRC[kind].label} (${SRC[kind].files.length.toLocaleString()} files)`,()=>{SRC[kind].files=[];SRC[kind].label="";});
  else SRC[kind].files.forEach((f,i)=>mk("📄 "+f,()=>SRC[kind].files.splice(i,1)));
  syncScan();
}
function dropScanned(kind){
  for(const [id,it] of [...items])if(it.kind===kind)items.delete(id);
  $(`#${kind}-info`).textContent="List changed. Click Scan to refresh.";
  $("#s3").hidden=true;$("#tb").innerHTML="";rows.clear();since=0;
  refreshGo();
}
function syncScan(){for(const k of ["image","video"])$(`#${k}-scan`).disabled=running||!(SRC[k].folders.length||SRC[k].files.length);}
async function scan(kind){
  $(`#${kind}-info`).textContent="Scanning…";
  const r=await api("/api/scan",{kind,folders:SRC[kind].folders,files:SRC[kind].files,recursive:$(`#${kind}-rec`).checked});
  if(r.error){$(`#${kind}-info`).textContent=r.error;return;}
  for(const [id,it] of [...items])if(it.kind===kind)items.delete(id);
  for(const i of r.items)items.set(i.id,Object.assign({status:"pending",new_size:null,psnr:null,q:"",msg:""},i));
  const tot=r.items.reduce((a,b)=>a+b.size,0);
  $(`#${kind}-info`).textContent=r.items.length?`${r.items.length} ${kind} file${r.items.length>1?"s":""} found, ${fmt(tot)} total`:`No ${NOUN[kind]} found.`;
  $("#s3").hidden=true;$("#tb").innerHTML="";rows.clear();since=0;$("#fill").style.width="0";$("#prog").textContent="";
  refreshGo();
}

/* ---------- HandBrake ---------- */
async function hb(p){
  const r=await api("/api/handbrake",{path:p}),f=await api("/api/ffinfo",{});
  hbFound=!!(r.path||f.path);
  $("#hbstat").textContent=f.path?"FFmpeg found: "+f.path+(f.version?" (version "+f.version+")":""):r.path?"HandBrakeCLI found: "+r.path+" (FFmpeg is faster and gives smaller files – use the download button)":"No video tool found – needed for videos.";
  $("#hbinstall").hidden=!!f.path;$("#hbinstall").textContent="Download FFmpeg (about 90 MB, once)";refreshGo();
}
function hbBind(){
  $("#hbpath").onchange=e=>hb(e.target.value);
  $("#hbinstall").onclick=async()=>{
    $("#hbinstall").disabled=true;$("#hbstat").textContent="Starting the download…";
    await api("/api/ffinstall");
    for(;;){await new Promise(r=>setTimeout(r,800));const s=await api("/api/ffstatus");$("#hbstat").textContent=s.msg||"Downloading…";
      if(s.state==="error"){alert("Could not download FFmpeg: "+s.error+"\nYou can also install it yourself: open a terminal and run  winget install Gyan.FFmpeg");break;}
      if(s.state==="done")break;}
    $("#hbinstall").disabled=false;hb(null);};
}

/* ---------- compress card adapts to what was scanned ---------- */
function refreshGo(){
  const arr=[...items.values()],ni=arr.filter(i=>i.kind==="image").length,nv=arr.filter(i=>i.kind==="video").length;
  $("#opt-image").hidden=!ni;$("#opt-video").hidden=!nv;$("#opt-empty").hidden=!!(ni||nv);$("#common").hidden=!(ni||nv);
  const what=ni&&nv?"images + videos":nv?"videos":"images";
  $("#gotitle").textContent="3. Compress "+(ni||nv?what:"");
  $("#go").textContent="Compress "+what;
  $("#go").disabled=running||!arr.some(i=>i.status==="pending"||i.status==="cancelled");
  $("#hbwarn").textContent=nv&&!hbFound?"No video tool found – videos will be skipped. Use “Download FFmpeg” in the Videos card above.":"";
}

/* ---------- results table ---------- */
const rows=new Map();
function stText(it){return({pending:"waiting",ok:"✓ done"+(it.msg?" – "+it.msg:""),warn:"⚠ below quality target",kept:"kept original – no gain",skipped:it.msg||"skipped",error:"error: "+(it.msg||""),cancelled:"cancelled",deleted:"original removed",done:"✓ already done"})[it.status]||it.status;}
function eligible(it){return it.status==="ok"||it.status==="warn"||it.status==="done";}
function upsert(it){
  let tr=rows.get(it.id);if(!tr){tr=document.createElement("tr");rows.set(it.id,tr);$("#tb").append(tr);}
  tr.innerHTML="";
  const cell=(t,cls)=>{const td=document.createElement("td");td.textContent=t;if(cls)td.className=cls;tr.append(td);return td;};
  const c0=document.createElement("td");if(eligible(it)&&delOn){const cb=document.createElement("input");cb.type="checkbox";cb.checked=!!it.sel;cb.onchange=()=>{it.sel=cb.checked;refreshDel();};c0.append(cb);}tr.append(c0);
  const n=cell((it.kind==="video"?"🎬 ":"")+it.name);n.title=it.path;
  cell(fmt(it.size));cell(it.new_size!=null?fmt(it.new_size):"");
  const has=it.new_size!=null;cell(has?Math.round(100*(1-it.new_size/it.size))+"%":"",has?"ok":"");
  cell(it.psnr!=null?String(it.psnr):"",it.status==="warn"?"wn":"");cell(it.q||"");
  cell(stText(it),it.status==="error"?"er":it.status==="warn"?"wn":it.status==="ok"||it.status==="deleted"?"ok":"mut");
  const c8=document.createElement("td");if(it.kind!=="video"&&(has&&it.status!=="deleted"||it.status==="deleted")){const b=document.createElement("button");b.textContent="Compare";b.onclick=()=>compare(it);if(it.status==="deleted")b.disabled=true;c8.append(b);}tr.append(c8);
}
function summary(){
  let a=0,b=0,n=0,k=0,e=0,dn=0;for(const it of items.values()){if(it.new_size!=null){a+=it.size;b+=it.new_size;n++;if(it.status==="done"||it.msg==="already compressed earlier")dn++;}else if(it.status==="kept"||it.status==="skipped")k++;else if(it.status==="error")e++;}
  $("#summary").innerHTML=`${n} compressed: <b>${fmt(a)}</b> → <b>${fmt(b)}</b> <span class="ok">(saves ${fmt(a-b)}${a?", "+Math.round(100*(1-b/a))+"%":""})</span>`+(dn?` <span class="mut">· ${dn} of them were already done earlier</span>`:"")+(k||e?` <span class="mut">· ${k} left alone, ${e} errors</span>`:"");
}
function refreshDel(){let c=0,f=0;for(const it of items.values())if(eligible(it)&&it.sel){c++;f+=it.size-it.new_size;}
  $("#del").disabled=!c;$("#del").textContent=c?`Delete ${c} original${c>1?"s":""}…`:"Delete originals…";$("#delinfo").textContent=c?`frees ${fmt(f)}`:"";summary();}

document.querySelectorAll("input[name=o]").forEach(r=>r.onchange=()=>{const f=document.querySelector("input[name=o]:checked").value==="folder";$("#outdir").disabled=!f;$("#outpick").disabled=!f;});
$("#r-outpick").onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else if(r.path)$("#r-out").value=r.path;};
$("#r-outclear").onclick=()=>{$("#r-out").value="";};
$("#outpick").onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else if(r.path)$("#outdir").value=r.path;};

$("#go").onclick=async()=>{
  const preset=document.querySelector("input[name=p]:checked").value;
  const toFolder=document.querySelector("input[name=o]:checked").value==="folder";const outdir=toFolder?$("#outdir").value.trim():"";
  if(toFolder&&!outdir){alert("Choose an output folder first, or select 'next to each original'.");return;}
  const vpreset=document.querySelector("input[name=vp]:checked").value;
  const body={preset,outdir,vpreset,vcustom:$("#vcustom").value,ids:[...items.values()].map(i=>i.id),settings:curSettings(),opts:curOpts()};
  let r=await api("/api/start",body);
  if(r.confirm){if(!confirm("Low disk space:\n\n"+r.confirm+"\n\nStart anyway?"))return;r=await api("/api/start",Object.assign(body,{force:true}));}
  if(r.error){alert(r.error);return;}
  $("#tb").innerHTML="";rows.clear();since=0;$("#reportbar").hidden=true;for(const it of items.values())upsert(it);$("#s3").hidden=false;
  $("#outnote").textContent=outdir?"Saving to: "+outdir:"Saving next to each original.";
  document.title="Convenient Compressor";$("#shutbar").hidden=true;
  running=true;$("#cancel").hidden=false;$("#pause").hidden=false;$("#pause").textContent="Pause";refreshGo();syncScan();poll();
};
$("#pause").onclick=async()=>{const r=await api("/api/pause");$("#pause").textContent=r.paused?"Resume":"Pause";};
$("#shut-abort").onclick=async()=>{await api("/api/abortshutdown");$("#shutbar").hidden=true;};
$("#cancel").onclick=()=>api("/api/cancel");
async function poll(){
  const r=await api("/api/status",{since});since+=r.results.length;
  for(const u of r.results){const it=items.get(u.id);Object.assign(it,u);if(it.sel===undefined)it.sel=it.status==="ok"||it.status==="done";upsert(it);}
  $("#fill").style.width=(r.total?100*r.done/r.total:100)+"%";$("#prog").textContent=`${r.done} / ${r.total}`+(r.already?` · ${r.already} already done`:"")+(r.paused?" · paused (after the current files)":"")+(r.cur?` · encoding ${r.cur.name} ${Math.round(r.cur.pct)}%`:"");refreshDel();
  $("#pause").textContent=r.paused?"Resume":"Pause";
  if(r.running)setTimeout(poll,600);else{running=false;showReport(r);$("#cancel").hidden=true;$("#pause").hidden=true;refreshGo();syncScan();$("#prog").textContent=`finished – ${r.done} / ${r.total}`+(r.already?` · ${r.already} already done`:"");document.title="✓ Convenient Compressor – finished";if(r.shutdown)$("#shutbar").hidden=false;if(delOn&&[...items.values()].some(i=>eligible(i)&&i.sel))openConfirm();}
}
$("#deleteopt").onchange=async e=>{delOn=e.target.checked;await api("/api/allowdelete",{on:delOn});$("#delrow").hidden=!delOn;$("#all").hidden=!delOn;for(const it of items.values())upsert(it);refreshDel();};
$("#all").hidden=true;
$("#all").onchange=e=>{for(const it of items.values())if(eligible(it)){it.sel=e.target.checked;upsert(it);}refreshDel();};

/* ---------- report ---------- */
let lastRun=0;
function showReport(r){lastRun=r.run;$("#reportbar").hidden=!r.report;$("#reportpath").textContent=r.report?"Report saved: "+r.report:"";}
$("#rep-open").onclick=()=>window.open(`/report?run=${lastRun}&t=${TOKEN}`,"_blank");
$("#rep-csv").onclick=()=>{location.href=`/report.csv?run=${lastRun}&t=${TOKEN}`;};
$("#rep-folder").onclick=async()=>{const r=await api("/api/openreports");if(r.path&&!navigator.userAgent.includes("Windows"))alert("Reports are in: "+r.path);};

/* ---------- compare (images) ---------- */
let full=false;
function compare(it){
  $("#cname").textContent=it.name;$("#ia").src=`/img?id=${it.id}&w=orig&t=${TOKEN}`;$("#ib").src=`/img?id=${it.id}&w=new&t=${TOKEN}`;
  $("#la").textContent=`◀ Original (${fmt(it.size)})`;$("#lb").textContent=`Compressed ${it.q} (${fmt(it.new_size)}) ▶`;
  full=false;$("#stage").className="stage fit";$("#zoom").textContent="View 100%";$("#sl").value=50;slide();$("#cmp").hidden=false;
}
function slide(){const v=$("#sl").value;$("#ib").style.clipPath=`inset(0 0 0 ${v}%)`;$("#div").style.left=v+"%";}
$("#sl").oninput=slide;$("#cclose").onclick=()=>{$("#cmp").hidden=true;$("#ia").src=$("#ib").src="";};
$("#zoom").onclick=()=>{full=!full;$("#stage").className="stage "+(full?"full":"fit");$("#zoom").textContent=full?"Fit to window":"View 100%";};

/* ---------- delete originals ---------- */
function openConfirm(){
  const sel=[...items.values()].filter(i=>eligible(i)&&i.sel);const f=sel.reduce((a,i)=>a+i.size-i.new_size,0);
  $("#cftext").textContent=`${sel.length} original file${sel.length>1?"s":""} will be moved to the Recycle Bin, freeing ${fmt(f)}. The compressed copies stay where they are.`+(sel.some(i=>i.status==="warn")?" Some selected files are below the quality target.":"");
  $("#perm").checked=false;$("#cf").hidden=false;
}
$("#del").onclick=openConfirm;
$("#cfno").onclick=()=>$("#cf").hidden=true;
$("#cfyes").onclick=async()=>{
  $("#cf").hidden=true;const ids=[...items.values()].filter(i=>eligible(i)&&i.sel).map(i=>i.id);
  const r=await api("/api/delete",{ids,permanent:$("#perm").checked});if(r.error){alert(r.error);return;}
  let ok=0,bad=[];for(const x of r.results){const it=items.get(x.id);if(x.ok){it.status="deleted";it.sel=false;ok++;}else{it.msg=x.msg;bad.push(it.name+": "+x.msg);}upsert(it);}
  refreshDel();$("#delinfo").textContent=`${ok} original${ok===1?"":"s"} removed`+(bad.length?`, ${bad.length} failed`:"");if(bad.length)alert(bad.join("\n"));
};
$("#quit").onclick=async()=>{await api("/api/quit");document.body.innerHTML="<p style='padding:40px'>Convenient Compressor has stopped. You can close this tab.</p>";};

/* ---------- tabs, errors, debug ---------- */
function showTab(t){
  const r=t==="r";for(const k of ["c","r","b"]){$("#pane-"+k).hidden=k!==t;$("#tab-"+k).classList.toggle("on",k===t);}
  if(r&&!$("#r-out").value){const o=document.querySelector("input[name=o]:checked").value==="folder"?$("#outdir").value.trim():"";if(o)$("#r-out").value=o;}
}
$("#tab-c").onclick=()=>showTab("c");$("#tab-r").onclick=()=>showTab("r");$("#tab-b").onclick=()=>showTab("b");
let dbgData=null,dbgTests=null;
async function openDebug(){$("#dbg").hidden=false;$("#dbg-text").textContent="Loading…";dbgData=await api("/api/debug");renderDebug();}
function renderDebug(){
  const d=dbgData;if(!d||d.error){$("#dbg-text").textContent=d?d.error:"";return;}
  const L=[`Convenient Compressor ${d.version}`,`Python:    ${d.python}`,`System:    ${d.platform} (${d.cpus} CPUs)`,`Pillow:    ${d.pillow}   WebP: ${d.webp}   tkinter: ${d.tkinter}`,`HandBrake: ${d.handbrake}`,
   `Program folder: ${d.program_folder}`,`Database:  ${d.database}   rows: ${JSON.stringify(d.database_rows)}`,`Log file:  ${d.log_file}`,`Reports:   ${d.reports_folder}`,`Browser:   ${navigator.userAgent}`];
  if(dbgTests){L.push("","Self-test:");for(const c of dbgTests)L.push(`  [${c.ok?"OK":"FAIL"}] ${c.name} - ${c.detail}`);}
  L.push("","Last log lines:",...(d.log_tail||[]));$("#dbg-text").textContent=L.join("\n");
}
$("#dbg-test").onclick=async()=>{$("#dbg-text").textContent="Running self-test…";const r=await api("/api/selftest");dbgTests=r.checks||[];renderDebug();};
$("#dbg-copy").onclick=async()=>{
  const t=$("#dbg-text").textContent;
  try{await navigator.clipboard.writeText(t);$("#dbg-copy").textContent="Copied ✓";}
  catch(e){const r=document.createRange();r.selectNodeContents($("#dbg-text"));const s=getSelection();s.removeAllRanges();s.addRange(r);$("#dbg-copy").textContent="Now press Ctrl+C";}
  setTimeout(()=>$("#dbg-copy").textContent="Copy everything",2500);
};
$("#dbg-logs").onclick=async()=>{const r=await api("/api/openlogs");if(r.path&&!navigator.userAgent.includes("Windows"))alert("Logs are in: "+r.path);};
$("#dbg-x").onclick=()=>$("#dbg").hidden=true;$("#dbg-open").onclick=openDebug;$("#err-dbg").onclick=openDebug;$("#err-x").onclick=()=>$("#errbar").hidden=true;

/* ---------- resume ---------- */
function curOpts(){
  return {protect:$("#o-protect").checked,min_img_kb:+$("#o-minkb").value||0,skip_hevc:$("#o-skiphevc").checked,min_vmbps:+$("#o-minmbps").value||0,
    meta:$("#o-meta").value,gpu:$("#o-gpu").checked,vmode:$("#o-gpu").checked?"gpu":$("#o-vslow").value,after:$("#o-after").value,effort:+$("#o-effort").value||5,workers:+$("#o-workers").value||0};
}
function setOpts(o){
  o=o||{};$("#o-protect").checked=o.protect!==false;$("#o-minkb").value=o.min_img_kb||0;$("#o-skiphevc").checked=!!o.skip_hevc;
  $("#o-minmbps").value=o.min_vmbps||0;$("#o-meta").value=o.meta||"keep";$("#o-gpu").checked=!!o.gpu||o.vmode==="gpu";$("#o-vslow").value=o.vmode==="slow"?"slow":"cpu";$("#o-after").value="none";$("#o-effort").value=String(o.effort||5);$("#o-workers").value=String(o.workers||0);optSum();
}
function optSum(){
  const o=curOpts(),a=[];if(o.protect)a.push("protection on");if(o.gpu)a.push("GPU videos");if(o.min_img_kb)a.push("skip images under "+o.min_img_kb+" KB");
  if(o.min_vmbps)a.push("skip videos under "+o.min_vmbps+" Mbps");if(o.skip_hevc)a.push("skip HEVC");if(o.meta!=="keep")a.push(o.meta==="gps"?"no GPS":"minimal metadata");
  if(o.effort&&o.effort!==5)a.push("effort "+o.effort);if(o.workers)a.push(o.workers+" workers");if(o.after!=="none")a.push(o.after==="sleep"?"sleep after":"shut down after");$("#optsum").textContent="– "+(a.join(", ")||"no extras");
}
document.querySelectorAll("#optbox input,#optbox select").forEach(e=>e.onchange=optSum);
function curSettings(){
  const s={preset:document.querySelector("input[name=p]:checked").value,vpreset:document.querySelector("input[name=vp]:checked").value,vcustom:$("#vcustom").value,
    outdir:document.querySelector("input[name=o]:checked").value==="folder"?$("#outdir").value.trim():"",opts:Object.assign(curOpts(),{after:"none"})};
  for(const k of ["image","video"]){const has=[...items.values()].some(i=>i.kind===k);s[k]=has?{folders:SRC[k].folders.slice(),files:SRC[k].files.slice(),rec:$(`#${k}-rec`).checked,label:SRC[k].label}:null;}
  return s;
}
function profSettings(){  // for saving a profile: whatever sources are set, scanned or not
  const s=curSettings();
  for(const k of ["image","video"]){const has=SRC[k].folders.length||SRC[k].files.length;
    s[k]=has?{folders:SRC[k].folders.slice(),files:SRC[k].label?[]:SRC[k].files.slice(),rec:$(`#${k}-rec`).checked,label:""}:null;}
  return s;
}
async function checkResume(){
  const r=await api("/api/lastrun");const run=r&&r.run;if(!run)return;
  $("#resume-text").textContent=`Your last run (${run.when}) ${run.status==="cancelled"?"was cancelled":"was interrupted"}: ${run.done} of ${run.total} files were finished and ${run.left} are left. Files that are already finished are skipped automatically. Deleting originals stays off until you tick it again.`;
  $("#resume").hidden=false;
  $("#resume-go").onclick=()=>resumeRun(run);
  $("#resume-no").onclick=async()=>{await api("/api/dismissrun",{id:run.id});$("#resume").hidden=true;};
}
function applySettings(s){
  const setRadio=(n,v)=>{const el=document.querySelector(`input[name=${n}][value="${v}"]`);if(el)el.checked=true;};
  if(s.preset)setRadio("p",s.preset);if(s.vpreset)setRadio("vp",s.vpreset);$("#vcustom").value=s.vcustom||"";
  if(s.outdir){setRadio("o","folder");$("#outdir").value=s.outdir;$("#outdir").disabled=false;$("#outpick").disabled=false;}else{setRadio("o","same");$("#outdir").disabled=true;$("#outpick").disabled=true;}
  setOpts(s.opts);
  const kinds=[];
  for(const k of ["image","video"]){
    const v=s[k];SRC[k].folders=v?(v.folders||[]).slice():[];SRC[k].files=v?(v.files||[]).slice():[];SRC[k].label=v?(v.label||""):"";
    if(v)$(`#${k}-rec`).checked=v.rec!==false;renderChips(k);
    if(SRC[k].folders.length||SRC[k].files.length)kinds.push(k);else dropScanned(k);
  }
  return kinds;
}
async function resumeRun(run){
  const s=run.settings||{};$("#resume").hidden=true;
  const kinds=applySettings(s);
  if(!kinds.length){alert("The folders of that run weren't saved. Add them again and press Compress; finished files are skipped.");return;}
  for(const k of kinds)await scan(k);
  if(!$("#go").disabled)$("#go").click();
}

/* ---------- profiles ---------- */
let PROF={profiles:{},builtin:[],saved:[]};
async function profRefresh(sel){
  const r=await api("/api/profiles");if(r.error)return;PROF=r;const el=$("#prof-sel");el.innerHTML="";
  Object.keys(r.profiles).forEach(n=>{const o=document.createElement("option");o.value=n;o.textContent=n+(r.saved.includes(n)?"":" (template)");el.append(o);});
  if(sel&&r.profiles[sel])el.value=sel;
}
async function profLoad(run){
  if(running)return;const name=$("#prof-sel").value,s=PROF.profiles[name];if(!s)return;
  const kinds=applySettings(s);
  if(!kinds.length){$("#prof-note").textContent=`“${name}” has no folders yet. Add your folders below, then press “Save current settings as…”.`;return;}
  for(const k of kinds)await scan(k);
  if(run){if(!$("#go").disabled)$("#go").click();}
}
$("#prof-load").onclick=()=>profLoad(false);
$("#prof-run").onclick=()=>profLoad(true);
$("#prof-save").onclick=async()=>{
  const cur=$("#prof-sel").value.replace(/ \(template\)$/,"");const name=(prompt("Name for this profile:",cur)||"").trim();if(!name)return;
  const r=await api("/api/profilesave",{name,settings:profSettings()});if(r.error){alert(r.error);return;}
  await profRefresh(name);$("#prof-note").textContent=`Saved “${name}”.`;
};
$("#prof-del").onclick=async()=>{
  const name=$("#prof-sel").value;if(!name||!PROF.saved.includes(name)){alert("Templates can't be deleted. Save a profile under your own name instead.");return;}
  if(!confirm(`Delete the profile “${name}”?`))return;await api("/api/profiledelete",{name});await profRefresh();
};

/* ---------- Report tab ---------- */
const R={folders:[],rows:[],sort:{k:"s",d:-1},page:0,est:null,outdir:"",rec:true};
const PG=200;let rBusy=false,rFiltered=[];
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const baseName=p=>p.slice(Math.max(p.lastIndexOf("/"),p.lastIndexOf("\\"))+1);
const dirName=p=>p.slice(0,Math.max(0,Math.max(p.lastIndexOf("/"),p.lastIndexOf("\\"))));
const shortPath=p=>{const a=p.split(/[\\/]/).filter(Boolean);return a.length>3?"…/"+a.slice(-3).join("/"):p;};
const fmtDur=s=>{s=Math.round(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;return (h?h+":"+String(m).padStart(2,"0"):m)+":"+String(x).padStart(2,"0");};
function rChips(){
  const c=$("#r-chips");c.innerHTML="";
  R.folders.forEach((f,i)=>{const d=document.createElement("div");d.className="chip";const s=document.createElement("span");s.textContent="📁 "+f;const x=document.createElement("b");x.textContent="✕";x.onclick=()=>{if(rBusy)return;R.folders.splice(i,1);rChips();};d.append(s,x);c.append(d);});
  $("#r-scan").disabled=rBusy||!R.folders.length;
}
function addR(p){p=(p||"").trim().replace(/^"|"$/g,"");if(p&&!R.folders.includes(p)){R.folders.push(p);rChips();}}
$("#r-addf").onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else if(r.path)addR(r.path);};
$("#r-manual").onkeydown=e=>{if(e.key==="Enter"){addR(e.target.value);e.target.value="";}};
$("#r-scan").onclick=async()=>{
  const r=await api("/api/rscan",{folders:R.folders,recursive:$("#r-rec").checked,outdir:$("#r-out").value.trim()});
  if(r.error){alert(r.error);return;}
  R.outdir=$("#r-out").value.trim();R.rec=$("#r-rec").checked;
  rBusy=true;$("#r-scan").disabled=true;$("#r-cancel").hidden=false;$("#r-results").hidden=true;rPoll();
};
$("#r-cancel").onclick=()=>api("/api/rcancel");
async function rPoll(){
  const s=await api("/api/rstatus");
  if(s.error&&!s.state){rBusy=false;rChips();return;}
  if(s.state==="scanning"){
    $("#r-fill").style.width=(s.total?100*s.done/s.total:5)+"%";
    $("#r-info").textContent=s.total?`Reading details… ${s.done.toLocaleString()} / ${s.total.toLocaleString()}`:`Listing files… ${s.found.toLocaleString()} found`;
    setTimeout(rPoll,500);return;
  }
  rBusy=false;$("#r-cancel").hidden=true;rChips();
  if(s.state==="done"){
    $("#r-fill").style.width="100%";$("#r-info").textContent=`Done: ${s.count.toLocaleString()} files.`;
    const d=await api("/api/rdata");if(d.error)return;R.rows=d.rows;R.est=null;rRender();
  }else if(s.state==="cancelled"){$("#r-info").textContent="Cancelled.";}
  else if(s.state==="error"){$("#r-info").textContent="Error: "+s.error;}
}
function rRender(){$("#r-results").hidden=false;$("#e-out").innerHTML="";$("#e-info").textContent="";rStats();rCharts();rFilter();rGroups();$("#r-sum").hidden=true;$("#r-copyinfo").textContent="A short text digest (no file-by-file list) to paste into the chat.";R.dup=null;$("#d-out").innerHTML="";$("#d-info").textContent="";$("#d-fill").style.width="0";}
function rStats(){
  const T={n:0,b:0},I={n:0,b:0},V={n:0,b:0},D={n:0,b:0,s:0},O={n:0,b:0},K={n:0},TD={n:0,b:0};
  for(const r of R.rows){T.n++;T.b+=r.s;if(r.k==="i"){I.n++;I.b+=r.s;}else{V.n++;V.b+=r.s;}
    if(r.st==="done"){D.n++;D.b+=r.s;D.s+=r.s-r.ns;}else if(r.st==="out"){O.n++;O.b+=r.s;}else if(r.st==="kept")K.n++;else{TD.n++;TD.b+=r.s;}}
  const card=(t,v,sub)=>`<div class="stat"><span>${t}</span><b>${v}</b><small>${sub||"&nbsp;"}</small></div>`;
  $("#r-stats").innerHTML=card("All files",T.n.toLocaleString(),fmt(T.b))+card("Images",I.n.toLocaleString(),fmt(I.b))+card("Videos",V.n.toLocaleString(),fmt(V.b))
   +card("Not compressed yet",TD.n.toLocaleString(),fmt(TD.b))+card("Already compressed",D.n.toLocaleString(),"saved "+fmt(D.s))
   +card("Compressed copies found",O.n.toLocaleString(),fmt(O.b))+(K.n?card("Left alone (no gain)",K.n.toLocaleString(),""):"")+(R.rows.some(r=>r.pr)?card("Protected",R.rows.filter(r=>r.pr).length.toLocaleString(),"HDR / Motion Photo – skipped"):"");
}
/* graphs: plain SVG, no libraries */
function svgBars(data,fv){
  if(!data.length)return '<div class="mut">Nothing to show.</div>';
  const rowH=22,lab=150,w=250,h=data.length*rowH+6,max=Math.max(1,...data.map(d=>d.v));
  let s=`<svg viewBox="0 0 ${lab+w+85} ${h}" width="100%" role="img">`;
  data.forEach((d,i)=>{const y=i*rowH+3,bw=Math.max(1,d.v/max*w);
    s+=`<g><title>${esc(d.t||d.l)}</title><text x="${lab-6}" y="${y+14}" text-anchor="end" class="cl">${esc(d.l.length>24?"…"+d.l.slice(-23):d.l)}</text><rect x="${lab}" y="${y+2}" width="${bw}" height="${rowH-8}" rx="3" fill="${d.c||"var(--ac)"}"/><text x="${lab+bw+6}" y="${y+14}" class="cv">${fv(d.v)}</text></g>`;});
  return s+"</svg>";
}
function svgCols(data,fv){
  if(!data.length)return '<div class="mut">Nothing to show.</div>';
  const n=data.length,W=Math.max(420,n*30),H=200,top=18,bot=50,max=Math.max(1,...data.map(d=>d.v)),slot=(W-20)/n,bw=Math.max(6,Math.min(26,slot-6));
  let s=`<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-height:240px" role="img">`;
  data.forEach((d,i)=>{const x=10+i*slot,h=(H-top-bot)*d.v/max,y=H-bot-h;
    s+=`<g><title>${esc(d.l)}: ${fv(d.v)}</title><rect x="${x}" y="${y}" width="${bw}" height="${Math.max(1,h)}" rx="2" fill="${d.c||"var(--ac)"}"/><text x="${x+bw/2}" y="${y-4}" text-anchor="middle" class="cv" style="font-size:10px">${d.v?fv(d.v):""}</text><text transform="translate(${x+bw/2},${H-bot+12}) rotate(40)" class="cl" style="font-size:10px">${esc(d.l)}</text></g>`;});
  return s+"</svg>";
}
function rCharts(){
  const byF=new Map(),byE=new Map(),byM=new Map(),res=new Map();
  const buckets=[[0,102400,"<100 KB"],[102400,512000,"100–500 KB"],[512000,1048576,"0.5–1 MB"],[1048576,2097152,"1–2 MB"],[2097152,5242880,"2–5 MB"],[5242880,10485760,"5–10 MB"],[10485760,52428800,"10–50 MB"],[52428800,209715200,"50–200 MB"],[209715200,Infinity,"200 MB+"]].map(b=>({l:b[2],lo:b[0],hi:b[1],v:0}));
  for(const r of R.rows){
    const f=dirName(r.p);byF.set(f,(byF.get(f)||0)+r.s);
    const e=r.e===".jpeg"?".jpg":r.e;const o=byE.get(e)||{v:0,c:r.k==="v"?"#f5a524":"var(--ac)"};o.v+=r.s;byE.set(e,o);
    const d=new Date(r.m*1000),key=d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0");byM.set(key,(byM.get(key)||0)+1);
    for(const b of buckets)if(r.s>=b.lo&&r.s<b.hi){b.v++;break;}
    if(r.w&&r.h){const k=r.w+"×"+r.h;res.set(k,(res.get(k)||0)+1);}
  }
  const folders=[...byF].sort((a,b)=>b[1]-a[1]).slice(0,15).map(([l,v])=>({l:shortPath(l),t:l+" – "+fmt(v),v}));
  const types=[...byE].sort((a,b)=>b[1].v-a[1].v).map(([l,o])=>({l:l.slice(1).toUpperCase(),v:o.v,c:o.c}));
  let months=[...byM].sort((a,b)=>a[0]<b[0]?-1:1);
  if(months.length>36){const y=new Map();for(const [k,v] of months)y.set(k.slice(0,4),(y.get(k.slice(0,4))||0)+v);months=[...y];}
  const resol=[...res].sort((a,b)=>b[1]-a[1]).slice(0,8).map(([l,v])=>({l,v,c:"var(--ok)"}));
  const ch=(t,svg)=>`<div class="chart"><h3>${t}</h3>${svg}</div>`;
  $("#r-charts").innerHTML=ch("Space used by folder (top 15)",svgBars(folders,fmt))+ch("Space used by file type",svgBars(types,fmt))
   +ch("Files by date modified",svgCols(months.map(([l,v])=>({l,v})),n=>n.toLocaleString()))+ch("File size spread (number of files)",svgCols(buckets,n=>n.toLocaleString()))
   +ch("Most common dimensions (number of files)",svgBars(resol,n=>n.toLocaleString()));
}
/* table */
const ST_TEXT={todo:"not compressed yet",kept:"left alone (no gain)",out:"compressed copy"};
function rDetails(r){
  if(r.k==="i")return r.c==="unreadable"?"unreadable":[r.c,r.x].filter(Boolean).join(" ")+(r.pr?" · ⚠ "+r.pr:"");
  const a=[];if(r.pr)a.push("⚠ "+r.pr);if(r.c)a.push(r.c);if(r.f)a.push(Math.round(r.f)+" fps");if(r.b)a.push((r.b/1e6).toFixed(1)+" Mbps");if(r.d)a.push(fmtDur(r.d));return a.join(" · ");
}
function rFilter(){
  const q=$("#t-q").value.trim().toLowerCase(),k=$("#t-k").value,st=$("#t-s").value;
  rFiltered=R.rows.filter(r=>(!q||r.p.toLowerCase().includes(q))&&(k==="all"||r.k===k)&&(st==="all"||r.st===st));
  rSort();R.page=0;rTable();
}
function rSort(){
  const {k,d}=R.sort;
  const get=r=>k==="p"?dirName(r.p).toLowerCase():k==="name"?baseName(r.p).toLowerCase():k==="dim"?(r.w||0)*(r.h||0):k==="b"?(r.b||0):(r[k]==null?0:r[k]);
  rFiltered.sort((a,b)=>{const x=get(a),y=get(b);return (x<y?-1:x>y?1:0)*d;});
}
function rTable(){
  const tot=rFiltered.length,pages=Math.max(1,Math.ceil(tot/PG));R.page=Math.min(R.page,pages-1);
  const slice=rFiltered.slice(R.page*PG,R.page*PG+PG);
  $("#t-body").innerHTML=slice.map(r=>{
    const st=r.st==="done"?`already compressed (saved ${Math.round(100*(1-r.ns/r.s))}%)`:ST_TEXT[r.st]||r.st;
    return `<tr><td title="${esc(r.p)}">${r.k==="v"?"🎬 ":""}${esc(baseName(r.p))}</td><td title="${esc(dirName(r.p))}">${esc(shortPath(dirName(r.p)))}</td><td>${esc(r.e.slice(1).toUpperCase())}</td><td class="n">${fmt(r.s)}</td><td class="n">${r.w?r.w+"×"+r.h:""}</td><td>${esc(rDetails(r))}</td><td>${new Date(r.m*1000).toISOString().slice(0,10)}</td><td>${esc(st)}</td></tr>`;}).join("");
  $("#t-info").textContent=`${tot.toLocaleString()} file${tot===1?"":"s"} match`;
  $("#t-page").textContent=tot?`${R.page*PG+1}–${Math.min(tot,R.page*PG+PG)} of ${tot.toLocaleString()}`:"";
  $("#t-prev").disabled=R.page<=0;$("#t-next").disabled=R.page>=pages-1;
}
$("#t-q").oninput=rFilter;$("#t-k").onchange=rFilter;$("#t-s").onchange=rFilter;
$("#t-prev").onclick=()=>{R.page--;rTable();};$("#t-next").onclick=()=>{R.page++;rTable();};
document.querySelectorAll(".rtbl th").forEach(th=>th.onclick=()=>{const k=th.dataset.k;R.sort=R.sort.k===k?{k,d:-R.sort.d}:{k,d:(k==="s"||k==="dim"||k==="m"||k==="b")?-1:1};rSort();R.page=0;rTable();});
$("#t-csv").onclick=()=>{
  const head=["path","type","extension","size_bytes","width","height","codec_or_format","duration_s","fps","bitrate_kbps","modified","status","compressed_size_bytes"];
  const q=v=>{v=v==null?"":String(v);return /[",\n]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v;};
  const lines=[head.join(",")];
  for(const r of rFiltered)lines.push([r.p,r.k==="v"?"video":"image",r.e,r.s,r.w,r.h,r.c,r.d?r.d.toFixed(1):"",r.f,r.b?Math.round(r.b/1000):"",new Date(r.m*1000).toISOString(),r.st,r.ns].map(q).join(","));
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\ufeff"+lines.join("\r\n")],{type:"text/csv"}));a.download="ShotSqueezer-scan.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
/* estimates */
const IMG_NAME={balanced:"Balanced (q90)",high:"High quality (q95)",archive:"Lossless",max:"Max savings (q80)"};
const VID_NAME={gameplay:"Gameplay 480p",balanced:"Balanced HD (1080p)",high:"High quality HD",keep4k:"Keep resolution (H.265)"};
$("#e-vtest").onchange=e=>$("#e-vpick").hidden=!e.target.checked;
$("#e-go").onclick=async()=>{
  const vp=[...document.querySelectorAll("input[name=evp]:checked")].map(x=>x.value);
  const r=await api("/api/restimate",{sample:+$("#e-n").value,images:true,videos:true,vtest:$("#e-vtest").checked,vpresets:vp});
  if(r.error){alert(r.error);return;}
  $("#e-go").disabled=true;$("#e-cancel").hidden=false;$("#e-out").innerHTML="";ePoll();
};
$("#e-cancel").onclick=()=>api("/api/ecancel");
async function ePoll(){
  const s=await api("/api/rstatus");const e=s.est;if(!e){$("#e-go").disabled=false;return;}
  $("#e-fill").style.width=(e.total?100*e.done/e.total:3)+"%";
  if(e.state==="running"){$("#e-info").textContent=(e.msg||"working…")+(e.total?` (${e.done}/${e.total})`:"");setTimeout(ePoll,700);return;}
  $("#e-go").disabled=false;$("#e-cancel").hidden=true;
  if(e.state==="done"){$("#e-info").textContent="";R.est=e.result;eRender();rGroups();}
  else $("#e-info").textContent=e.state==="error"?"Error: "+e.error:"Cancelled.";
}
function eRender(){
  const res=R.est||{};let h="";
  if(res.images)h+=eTable("image",res.images);
  if(res.videos)h+=eTable("video",res.videos);
  if(!res.images&&!res.videos)h='<div class="note">Nothing left to estimate: every file is already compressed or left alone.</div>';
  $("#e-out").innerHTML=h;
  $("#e-out").querySelectorAll("button[data-use]").forEach(b=>b.onclick=()=>useSetting(b.dataset.kind,b.dataset.use));
}
function eTable(kind,d){
  const names=kind==="image"?IMG_NAME:VID_NAME,P=d.presets,keys=Object.keys(P),pct=v=>d.todo_bytes?Math.round(100*v/d.todo_bytes):0;
  const best=(ks,f)=>ks.length?ks.reduce((a,k)=>f(P[k])>f(P[a])?k:a,ks[0]):null;
  let small,bal,qual;
  if(kind==="image"){
    small=best(keys,p=>p.saved);bal=best(keys.filter(k=>P[k].psnr_avg!=null&&P[k].psnr_avg>=38),p=>p.saved);
    qual=best(keys.filter(k=>P[k].psnr_avg!=null&&P[k].saved>0),p=>p.psnr_avg*1e12+p.saved);
  }else{
    const v=R.rows.filter(r=>r.k==="v"&&r.st==="todo"),k4=v.filter(r=>r.w>=3000).length;
    small="gameplay";bal="balanced";qual=k4>v.length/3?"keep4k":"high";
  }
  const rows=keys.map(k=>{
    const p=P[k],badges=[small===k?"Smallest":"",bal===k?"Best balance":"",qual===k?"Best quality":""].filter(Boolean).map(b=>`<span class="badge">${b}</span>`).join("");
    const range=p.saved_low!=null?`${fmt(p.saved_low)} – ${fmt(p.saved_high)}`:"rough guess";
    const qual_=kind==="image"?(k==="archive"?"pixel-identical":`${p.psnr_avg} dB avg, ${p.psnr_min} dB min`+(p.below_target?` · ${p.below_target}% of samples below target`:"")):(d.mode==="test"&&!p.guess?"measured on sample clips":"rough guess");
    return `<tr><td>${names[k]||k}${badges}</td><td class="n">${fmt(p.after)}</td><td class="n">${fmt(p.saved)} (${pct(p.saved)}%)</td><td>${range}</td><td>${qual_}</td><td><button data-kind="${kind}" data-use="${k}">Use this</button></td></tr>`;}).join("");
  let notes="";
  if(kind==="image"&&d.groups)for(const [e,g] of Object.entries(d.groups)){const sv=Math.round(100*(1-g.ratio));if(sv<25&&g.files>5)notes+=`<div class="note">${e.slice(1).toUpperCase()} files (${g.files.toLocaleString()}, ${fmt(g.bytes)}) only shrink about ${sv}% – they are already small. You may want to leave them alone.</div>`;}
  if(kind==="video"&&d.unknown)notes+=`<div class="note">${d.unknown} video(s) have no readable header; they are assumed to shrink by 50%.</div>`;
  const color=kind==="image"?"var(--ac)":"#f5a524";
  const chart=svgBars([{l:"Now",v:d.todo_bytes,c:"#6b7280"},...keys.map(k=>({l:names[k]||k,v:P[k].after,c:color}))],fmt);
  const head=kind==="image"?`Images not compressed yet: ${d.todo_files.toLocaleString()} files, ${fmt(d.todo_bytes)} (estimated from ${d.sample} sample images)`
    :`Videos not compressed yet: ${d.todo_files.toLocaleString()} files, ${fmt(d.todo_bytes)} (${d.mode==="test"?"test-encoded "+(d.sampled||[]).length+" sample videos":"rough guess from bitrate and resolution"})`;
  return `<h3 style="margin:14px 0 6px;font-size:14px">${head}</h3><div class="tw"><table class="etbl"><thead><tr><th>Setting</th><th class="n">Size after</th><th class="n">Space saved</th><th>Likely range</th><th>Quality</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>${notes}<div class="chart" style="margin-top:8px"><h3>Size of the not-yet-compressed ${kind}s: now vs after</h3>${chart}</div>`;
}
async function useSetting(kind,key){
  for(const f of R.folders)if(!SRC[kind].folders.includes(f))SRC[kind].folders.push(f);
  $(`#${kind}-rec`).checked=R.rec;renderChips(kind);
  const el=document.querySelector(`input[name=${kind==="image"?"p":"vp"}][value="${key}"]`);if(el)el.checked=true;
  if(R.outdir){const o=document.querySelector("input[name=o][value=folder]");o.checked=true;$("#outdir").value=R.outdir;$("#outdir").disabled=false;$("#outpick").disabled=false;}
  await scan(kind);showTab("c");window.scrollTo(0,0);
}

/* ---------- suggested groups ---------- */
const VREF={gameplay:[1.6,854,480,30],balanced:[6,1920,1080,30],high:[10,1920,1080,30],keep4k:[18,3840,2160,60]};
const IMG_RATIO_DEFAULT={".png":0.2,".bmp":0.1,".tif":0.3,".tiff":0.3,".jpg":0.8,".jpeg":0.8};
function curVideoKey(){const v=document.querySelector("input[name=vp]:checked");return v&&VREF[v.value]?v.value:"balanced";}
function estSaveImage(r){
  const e=r.e===".jpeg"?".jpg":r.e,g=R.est&&R.est.images&&R.est.images.groups&&R.est.images.groups[e];
  const ratio=g?g.ratio:(IMG_RATIO_DEFAULT[e]!=null?IMG_RATIO_DEFAULT[e]:0.5);return Math.max(0,r.s*(1-ratio));
}
function estSaveVideo(r,k){
  const v=R.est&&R.est.videos;
  if(v&&v.mode==="test"&&v.presets[k]&&!v.presets[k].guess&&v.todo_bytes)return Math.max(0,r.s*(v.presets[k].saved/v.todo_bytes));
  const [br,rw,rh,rf]=VREF[k];if(!(r.w&&r.h&&r.d&&r.b))return r.s*0.5;
  const fps=Math.min(r.f||rf,rf),sc=Math.min(1,(Math.min(r.w,rw)*Math.min(r.h,rh)*fps)/(rw*rh*rf));
  return Math.max(0,r.s-Math.min(r.s,br*1e6*sc*r.d/8));
}
function rGroups(){
  const todo=R.rows.filter(r=>r.st==="todo"&&r.c!=="unreadable"&&!(r.pr&&$("#o-protect").checked)),vk=curVideoKey();
  const sv=r=>r.k==="v"?estSaveVideo(r,vk):estSaveImage(r);
  const G=[],sum=(a,f)=>a.reduce((x,r)=>x+f(r),0);
  const add=(title,why,rows,skip)=>{if(rows.length)G.push({title,why,rows,skip,size:sum(rows,r=>r.s),save:sum(rows,sv)});};
  $("#g-note").textContent=(R.est?"Savings use your sample measurements. ":"Savings are rough guesses – press “Estimate savings” above for measured numbers. ")+"“Compress these” uses the settings chosen on the Compress tab and lets you review before anything runs.";
  if(!todo.length){$("#g-out").innerHTML='<div class="note">Nothing left to compress: every file is already done.</div>';R.groups=[];return;}
  const worth=r=>sv(r)>=0.25*r.s,good=todo.filter(worth),weak=todo.filter(r=>!worth(r));
  // 1. biggest wins: the fewest files that hold 80% of the possible saving
  const imgs=good.filter(r=>r.k==="i").sort((a,b)=>sv(b)-sv(a)),tot=sum(imgs,sv);let acc=0,cut=0;
  while(cut<imgs.length&&acc<0.8*tot){acc+=sv(imgs[cut]);cut++;}
  if(imgs.length>1&&cut<imgs.length)add(`Biggest wins – ${cut.toLocaleString()} images`,"The fewest images that hold 80% of all the space you can save from images. Best value for the time spent.",imgs.slice(0,cut));
  // 2. heaviest folders
  const byF=new Map();for(const r of good){const f=dirName(r.p);if(!byF.has(f))byF.set(f,[]);byF.get(f).push(r);}
  [...byF].sort((a,b)=>sum(b[1],x=>x.s)-sum(a[1],x=>x.s)).slice(0,5).forEach(([f,rows])=>add("Folder: "+shortPath(f),"One of your heaviest folders ("+f+"). Does everything worth compressing in it.",rows));
  // 3. videos by metric
  const vids=good.filter(r=>r.k==="v");
  add("Videos: high bitrate (8 Mbps and up)","Large per second of video, so HandBrake can shrink them a lot.",vids.filter(r=>r.b>=8e6));
  add("Videos: 4K (3000 px wide or more)","Very large files; consider the “Keep resolution (H.265)” setting for these.",vids.filter(r=>r.w>=3000));
  add("Videos: longer than 5 minutes","Long videos take the longest to encode but usually hold the most space.",vids.filter(r=>r.d>300));
  // 4. oldest first / by year
  const byY=new Map();for(const r of good){const y=new Date(r.m*1000).getFullYear();if(!byY.has(y))byY.set(y,[]);byY.get(y).push(r);}
  if(byY.size>1)[...byY].sort((a,b)=>sum(b[1],x=>x.s)-sum(a[1],x=>x.s)).slice(0,4).forEach(([y,rows])=>add("From "+y,"Everything worth compressing that was last modified in "+y+". Handy for archiving in stages.",rows));
  // 5. not worth it
  add("Not worth it (saves under 25%)","Already small or already efficient. Leave these alone – compressing them gains little and can lose quality.",weak,true);
  R.groups=G;
  const pct=g=>g.size?Math.round(100*g.save/g.size):0;
  $("#g-out").innerHTML=`<div class="tw"><table class="etbl"><thead><tr><th>Group</th><th class="n">Files</th><th class="n">Size now</th><th class="n">Est. saving</th><th></th></tr></thead><tbody>`
   +G.map((g,i)=>`<tr><td><b>${esc(g.title)}</b><div class="mut">${esc(g.why)}</div></td><td class="n">${g.rows.length.toLocaleString()}</td><td class="n">${fmt(g.size)}</td><td class="n">${fmt(g.save)} (${pct(g)}%)</td><td>${g.skip?'<span class="mut">skip these</span>':`<button data-g="${i}">Compress these</button>`}</td></tr>`).join("")+`</tbody></table></div>`;
  $("#g-out").querySelectorAll("button[data-g]").forEach(b=>b.onclick=()=>compressGroup(R.groups[+b.dataset.g]));
}
async function compressGroup(g){
  const has={image:g.rows.some(r=>r.k==="i"),video:g.rows.some(r=>r.k==="v")};
  for(const k of ["image","video"]){
    SRC[k].folders=[];SRC[k].files=has[k]?g.rows.filter(r=>r.k===(k==="image"?"i":"v")).map(r=>r.p):[];SRC[k].label=has[k]?g.title:"";
    renderChips(k);if(!has[k])dropScanned(k);
  }
  if(R.outdir){const o=document.querySelector("input[name=o][value=folder]");o.checked=true;$("#outdir").value=R.outdir;$("#outdir").disabled=false;$("#outpick").disabled=false;}
  for(const k of ["image","video"])if(has[k])await scan(k);
  showTab("c");window.scrollTo(0,0);
}

/* ---------- compact summary to paste to Claude ---------- */
function rSummaryText(){
  const c=n=>fmt(n).replace(" ",""),rows=R.rows,L=[];
  const agg=f=>{const m=new Map();for(const r of rows){const k=f(r);if(k==null)continue;const o=m.get(k)||{n:0,b:0};o.n++;o.b+=r.s;m.set(k,o);}return m;};
  const top=(m,n,f)=>[...m].sort((a,b)=>b[1].b-a[1].b).slice(0,n).map(([k,o])=>f(k,o)).join(", ");
  const sumb=a=>a.reduce((x,r)=>x+r.s,0),I=rows.filter(r=>r.k==="i"),V=rows.filter(r=>r.k==="v");
  L.push(`SHOT SQUEEZER REPORT | scanned: ${R.folders.join("; ")} | subfolders: ${R.rec?"yes":"no"} | output folder: ${R.outdir||"next to originals"}`);
  L.push(`FILES ${rows.length} (${c(sumb(rows))}) | images ${I.length} (${c(sumb(I))}) | videos ${V.length} (${c(sumb(V))})`);
  const st={};for(const r of rows){const o=st[r.st]||(st[r.st]={n:0,b:0,s:0});o.n++;o.b+=r.s;if(r.st==="done")o.s+=r.s-r.ns;}
  L.push("STATUS "+["todo","done","kept","out"].filter(k=>st[k]).map(k=>`${({todo:"not compressed",done:"already compressed",kept:"left alone",out:"compressed copies"})[k]} ${st[k].n} (${c(st[k].b)}${k==="done"?", saved "+c(st[k].s):""})`).join(" | "));
  L.push("TYPES "+top(agg(r=>r.e===".jpeg"?"jpg":r.e.slice(1)),8,(k,o)=>`${k} ${o.n}/${c(o.b)}`));
  L.push("TOP FOLDERS "+top(agg(r=>dirName(r.p)),8,(k,o)=>`${shortPath(k)} ${o.n}/${c(o.b)}`));
  const bk=[[1e5,"<100KB"],[5e5,"<500KB"],[1e6,"<1MB"],[2e6,"<2MB"],[5e6,"<5MB"],[1e7,"<10MB"],[5e7,"<50MB"],[2e8,"<200MB"],[Infinity,"200MB+"]],cnt=bk.map(()=>0);
  for(const r of rows){const i=bk.findIndex(b=>r.s<b[0]);cnt[i]++;}
  L.push("SIZE SPREAD "+bk.map((b,i)=>cnt[i]?`${b[1]}:${cnt[i]}`:"").filter(Boolean).join(" "));
  const dims=agg(r=>r.k==="i"&&r.w?r.w+"x"+r.h:null);if(dims.size)L.push("IMAGE DIMENSIONS "+[...dims].sort((a,b)=>b[1].n-a[1].n).slice(0,6).map(([k,o])=>`${k}:${o.n}`).join(" "));
  L.push("BY YEAR "+[...agg(r=>new Date(r.m*1000).getFullYear())].sort((a,b)=>a[0]-b[0]).map(([k,o])=>`${k}:${o.n}`).join(" "));
  if(V.length){
    const codec=agg(r=>r.k==="v"?(r.c||"?"):null),res=agg(r=>r.k==="v"?(!r.h?"?":r.h>=2000?"4K":r.h>=1400?"1440p":r.h>=1000?"1080p":r.h>=700?"720p":"<=480p"):null);
    const dur=V.reduce((a,r)=>a+(r.d||0),0),bits=V.reduce((a,r)=>a+(r.d?r.s*8:0),0);
    L.push(`VIDEOS codecs ${[...codec].map(([k,o])=>k+":"+o.n).join(" ")} | resolution ${[...res].map(([k,o])=>k+":"+o.n).join(" ")} | total length ${(dur/3600).toFixed(1)}h${dur?` | avg bitrate ${(bits/dur/1e6).toFixed(1)}Mbps`:""}`);
  }
  if(R.est){
    const e=R.est;
    if(e.images)L.push(`ESTIMATE images (${e.images.todo_files} files, ${c(e.images.todo_bytes)}, sample ${e.images.sample}) `+Object.entries(e.images.presets).map(([k,p])=>`${k}: saves ${c(p.saved)}${p.saved_low!=null?` (${c(p.saved_low)}-${c(p.saved_high)})`:""}, PSNR ${p.psnr_avg}/${p.psnr_min}`).join(" | "));
    if(e.videos)L.push(`ESTIMATE videos (${e.videos.todo_files} files, ${c(e.videos.todo_bytes)}, ${e.videos.mode==="test"?"test-encoded":"rough guess"}) `+Object.entries(e.videos.presets).map(([k,p])=>`${k}: saves ${c(p.saved)}`).join(" | "));
  }else L.push("ESTIMATE not run");
  if(R.groups&&R.groups.length)L.push("GROUPS "+R.groups.map(g=>`[${g.title}${g.skip?" (skip)":""}: ${g.rows.length} files, ${c(g.size)}, saves ~${c(g.save)}]`).join(" "));
  const pr=agg(r=>r.pr||null);if(pr.size)L.push("PROTECTED (skipped by default) "+[...pr].map(([k,o])=>`${k}:${o.n}/${c(o.b)}`).join(", "));
  if(R.dup)L.push(`DUPLICATES ${R.dup.ngroups} groups of identical files, ${R.dup.files} files, ${c(R.dup.wasted)} could be freed`);
  L.push("LARGEST FILES "+[...rows].sort((a,b)=>b.s-a.s).slice(0,10).map(r=>`${baseName(r.p)} ${c(r.s)}`).join(", "));
  return L.join("\n");
}
$("#r-copy").onclick=async()=>{
  const t=rSummaryText(),ta=$("#r-sum");ta.value=t;ta.hidden=false;
  const tok=Math.round(t.length/4);
  try{await navigator.clipboard.writeText(t);$("#r-copyinfo").textContent=`Copied ✓ (about ${tok} tokens). Paste it into the chat.`;}
  catch(e){ta.select();$("#r-copyinfo").textContent=`Select the text below and press Ctrl+C (about ${tok} tokens).`;}
};


/* ---------- benchmark ---------- */
const BN={imgs:[],vids:[],res:null};
const fmtT=s=>{s=Math.round(s);if(s<60)return s+" s";const m=Math.round(s/60);if(m<60)return m+" min";const h=Math.floor(m/60);return h+" h "+(m%60)+" min";};
function bChips(){
  for(const [k,arr] of [["img",BN.imgs],["vid",BN.vids]]){
    const c=$("#b-"+k+"-chips");c.innerHTML="";
    arr.forEach((p,i)=>{const d=document.createElement("div");d.className="chip";const sp=document.createElement("span");sp.textContent=p.split(/[\\/]/).pop();sp.title=p;
      const x=document.createElement("b");x.textContent="✕";x.onclick=()=>{arr.splice(i,1);bChips();};d.append(sp,x);c.append(d);});
  }
  $("#b-go").disabled=!BN.imgs.length&&!BN.vids.length;
}
$("#b-imgfolder").onclick=async()=>{
  const f=await api("/api/pick");if(f.error){alert(f.error);return;}if(!f.path)return;
  const r=await api("/api/benchpick",{folder:f.path,kind:"image",n:4});if(r.error){alert(r.error);return;}
  BN.imgs=r.files;$("#b-pinfo").textContent=r.files.length?`${r.found} images found; picked ${r.files.length} of different sizes.`:"No images found in that folder.";bChips();
};
$("#b-imgfiles").onclick=async()=>{const r=await api("/api/pickfiles",{kind:"image"});if(r.error){alert(r.error);return;}
  for(const p of r.paths||[])if(!BN.imgs.includes(p)&&BN.imgs.length<12)BN.imgs.push(p);bChips();};
$("#b-vidfiles").onclick=async()=>{const r=await api("/api/pickfiles",{kind:"video"});if(r.error){alert(r.error);return;}
  for(const p of r.paths||[])if(!BN.vids.includes(p)&&BN.vids.length<2)BN.vids.push(p);bChips();};
$("#b-clear").onclick=()=>{BN.imgs=[];BN.vids=[];$("#b-pinfo").textContent="";bChips();};
$("#b-go").onclick=async()=>{
  const tests={images:$("#b-t-img").checked&&BN.imgs.length>0,workers:$("#b-t-wk").checked&&BN.imgs.length>0,video:$("#b-t-vid").checked&&BN.vids.length>0};
  if(!tests.images&&!tests.workers&&!tests.video){$("#b-info").textContent="Choose sample files and tick at least one test.";return;}
  const r=await api("/api/benchstart",{images:BN.imgs,videos:BN.vids,preset:$("#b-preset").value,vkey:$("#b-vkey").value,tests,vseconds:+$("#b-vsec").value||20,vgpu:$("#b-vgpu").checked,effort:curOpts().effort});
  if(r.error){$("#b-info").textContent=r.error;return;}
  $("#b-go").disabled=true;$("#b-cancel").hidden=false;$("#b-results").hidden=true;$("#b-info").textContent="Starting…";bPoll();
};
$("#b-cancel").onclick=()=>api("/api/benchcancel");
async function bPoll(){
  const r=await api("/api/benchstatus");
  $("#b-fill").style.width=(r.total?100*r.done/r.total:0)+"%";
  if(r.state==="running"){$("#b-info").textContent=`${r.text} (${r.done}/${r.total})`;setTimeout(bPoll,700);return;}
  $("#b-go").disabled=!BN.imgs.length&&!BN.vids.length;$("#b-cancel").hidden=true;
  if(r.state==="error"){$("#b-info").textContent="Failed: "+r.error;return;}
  if(r.state==="cancelled"){$("#b-info").textContent="Cancelled.";return;}
  $("#b-info").textContent="Done.";BN.res=r.result;bRender();
}
function bRender(){
  const R=BN.res;if(!R)return;const e=R.env;
  $("#b-results").hidden=false;$("#b-sum").hidden=true;$("#b-copyinfo").textContent="A short text digest to paste into the chat.";
  $("#b-env").textContent=`${e.cpus} CPU threads · ${e.os} · Python ${e.python} · Pillow ${e.pillow} · GPU: ${e.gpu||"none found"}`;
  let h="";const I=R.images;
  if(I){
    const base=I.variants[0],fast=Math.min(...I.variants.map(v=>v.mean));
    h+=`<div class="sub">Images (${I.n} sample${I.n===1?"":"s"}, average ${fmt(I.avg_orig)}, ${I.dims}). “Effort” is how hard the encoder searches: lower is faster.</div>
    <div class="tw"><table class="btbl"><thead><tr><th>Setting</th><th class="n">Time per image</th><th class="n">Speed vs current</th><th class="n">Total size</th><th class="n">Size vs current</th><th class="n">Lowest quality</th><th>Quality steps used</th><th>Where the time goes (decode / encode / check / compare)</th></tr></thead><tbody>`;
    for(const v of I.variants){
      const sp=base.mean/v.mean,ds=(v.size/base.size-1)*100;
      h+=`<tr><td>${esc(v.label)}</td><td class="n${v.mean===fast?" best":""}">${v.mean.toFixed(2)} s<div class="mbar" style="width:${100*v.mean/base.mean*0.6}px"></div></td>
      <td class="n">${v===base?"–":sp.toFixed(2)+"×"}</td><td class="n">${fmt(v.size)} (${(100*v.ratio).toFixed(1)}%)</td>
      <td class="n">${v===base?"–":(ds>=0?"+":"")+ds.toFixed(1)+"%"}</td><td class="n">${v.minpsnr>=99?"identical":v.minpsnr.toFixed(1)+" dB"}</td>
      <td class="mut">${v.rungs.map(r=>r==="lossless"?"lossless":"q"+r).join(", ")}</td><td class="mut">${["decode","encode","check","psnr"].map(k=>v.phases[k].toFixed(2)).join(" / ")} s</td></tr>`;
    }
    h+=`</tbody></table></div><div class="note">Quality is measured in dB (higher is better; 38+ looks identical to the eye in normal viewing). Percentages are the compressed size compared with the originals.</div>`;
  }
  const W=R.workers;
  if(W){
    const one=W.rows.find(r=>r.w===1)||W.rows[0],best=W.rows.reduce((a,b)=>b.ipm>a.ipm?b:a);
    h+=`<div class="sub">Speed by number of workers (${W.tasks} images per run, effort ${W.method}). The program currently uses ${W.default}.</div>
    <div class="tw"><table class="btbl"><thead><tr><th class="n">Workers</th><th class="n">Images per minute</th><th class="n">vs 1 worker</th></tr></thead><tbody>`;
    for(const r of W.rows)h+=`<tr><td class="n">${r.w}${r.w===W.default?" (current)":""}</td><td class="n${r===best?" best":""}">${r.ipm.toFixed(0)}<div class="mbar" style="width:${100*r.ipm/best.ipm*0.6}px"></div></td><td class="n">${(r.ipm/one.ipm).toFixed(2)}×</td></tr>`;
    h+=`</tbody></table></div><div class="row"><button id="b-usew">Use ${best.w} worker${best.w===1?"":"s"}</button><span id="b-usewinfo" class="mut">Sets “Workers” in the Compress tab's Options (a saved profile keeps it).</span></div>`;
    BN.bestw=best.w;
  }
  const V=R.video;
  if(V){
    if(V.error)h+=`<div class="sub">Video</div><div class="note">${esc(V.error)}</div>`;
    else{
      h+=`<div class="sub">Video (first seconds of each clip)</div><div class="tw"><table class="btbl"><thead><tr><th>File</th><th>Setting</th><th class="n">Speed</th><th class="n">Output rate</th><th class="n">Whole video would take</th></tr></thead><tbody>`;
      for(const r of V.rows)h+=r.ok?`<tr><td>${esc(r.file)}</td><td>${esc(r.label)}</td><td class="n">${r.speed.toFixed(1)}× real time</td><td class="n">${r.mbps.toFixed(1)} Mbps</td><td class="n">${r.dur&&r.speed?fmtT(r.dur/r.speed):"–"}</td></tr>`
        :`<tr><td>${esc(r.file)}</td><td>${esc(r.label)}</td><td colspan="3" class="mut">failed: ${esc(r.err)}</td></tr>`;
      h+=`</tbody></table></div><div class="note">“2× real time” means a 10-minute video takes about 5 minutes.</div>`;
    }
  }
  $("#b-tables").innerHTML=h;
  $("#b-estcard").hidden=!I;
  if(I){const s=$("#b-estvar");s.innerHTML=I.variants.map(v=>`<option value="${v.key}">${esc(v.label)}</option>`).join("");bEst();}
  $("#b-cropcard").hidden=!I;
  if(I)$("#b-crops").innerHTML=I.rows.map(r=>`<div class="bc"><div class="bh">${esc(r.name)} · ${r.dims[0]}×${r.dims[1]} · ${fmt(r.orig)}</div><div class="bg"><figure><img src="data:image/png;base64,${r.crop_o}"><figcaption>Original</figcaption></figure>`
    +I.variants.map(v=>`<figure><img src="data:image/png;base64,${r.v[v.key].crop}"><figcaption>${esc(v.label)} · ${fmt(r.v[v.key].size)} · ${r.v[v.key].psnr>=99?"identical":r.v[v.key].psnr+" dB"}</figcaption></figure>`).join("")+`</div></div>`).join("");
}
function bEst(){
  const R=BN.res;if(!R||!R.images)return;const I=R.images,W=R.workers;
  const v=I.variants.find(x=>x.key===$("#b-estvar").value)||I.variants[0],n=Math.max(1,+$("#b-n").value||1);
  let ipm,how;
  if(W){const wb=I.variants.find(x=>x.method===W.method)||I.variants[0],best=W.rows.reduce((a,b)=>b.ipm>a.ipm?b:a);ipm=best.ipm*wb.mean/v.mean;how=`${best.w} workers`;}
  else{ipm=60/v.mean;how="1 worker (run the workers test for a better estimate)";}
  const orig=n*I.avg_orig,saved=orig*(1-v.ratio);
  $("#b-est").innerHTML=`About <b>${fmtT(n/ipm*60)}</b> for ${n.toLocaleString()} images with ${how} (${ipm.toFixed(0)} per minute), saving roughly <b>${fmt(saved)}</b> of ${fmt(orig)}.`;
}
$("#b-tables").addEventListener("click",e=>{if(e.target.id==="b-usew"){$("#o-workers").value=String(BN.bestw);optSum();$("#b-usewinfo").textContent=`Done: Workers is now ${BN.bestw}. Save your profile to keep it.`;}});
$("#b-n").oninput=bEst;$("#b-estvar").onchange=bEst;
$("#b-copy").onclick=async()=>{
  if(!BN.res)return;const t=BN.res.summary,ta=$("#b-sum");ta.value=t;ta.hidden=false;
  try{await navigator.clipboard.writeText(t);$("#b-copyinfo").textContent="Copied ✓. Paste it into the chat.";}
  catch(e){ta.select();$("#b-copyinfo").textContent="Select the text below and press Ctrl+C.";}
};

/* ---------- exact duplicates ---------- */
const DUPS={groups:[],sel:new Set()};
$("#d-go").onclick=async()=>{
  const r=await api("/api/dscan");if(r.error){$("#d-info").textContent=r.error;return;}
  $("#d-go").disabled=true;$("#d-cancel").hidden=false;$("#d-out").innerHTML="";dPoll();
};
$("#d-cancel").onclick=()=>api("/api/dcancel");
async function dPoll(){
  const r=await api("/api/dstatus");
  $("#d-fill").style.width=(r.total?100*r.done/r.total:0)+"%";$("#d-info").textContent=r.state==="running"?`${r.phase} ${r.done} / ${r.total}`:"";
  if(r.state==="running"){setTimeout(dPoll,700);return;}
  $("#d-go").disabled=false;$("#d-cancel").hidden=true;
  if(r.state==="error"){$("#d-info").textContent=r.error;return;}
  if(r.state==="cancelled"){$("#d-info").textContent="Cancelled.";return;}
  R.dup={ngroups:r.ngroups,files:r.files,wasted:r.wasted};DUPS.groups=r.groups;DUPS.sel=new Set();
  for(const g of r.groups)g.files.forEach((f,i)=>{if(i>0)DUPS.sel.add(g.id+":"+i);});  // keep the oldest copy of each by default
  dRender();
}
function dRender(){
  const out=$("#d-out");const gs=DUPS.groups;
  if(!gs.length){out.innerHTML='<div class="note">No exact duplicates found.</div>';return;}
  let n=0,b=0;for(const g of gs)g.files.forEach((f,i)=>{if(!f.gone&&DUPS.sel.has(g.id+":"+i)){n++;b+=g.size;}});
  const shown=gs.slice(0,100);
  out.innerHTML=`<div class="big">${R.dup.ngroups.toLocaleString()} groups of identical files · ${R.dup.files.toLocaleString()} files · <b>${fmt(R.dup.wasted)}</b> could be freed</div>
  <div class="note">Ticked files are the extra copies (the oldest copy of each group is kept). Untick any you want to keep. At least one copy always stays.</div>
  <div class="row"><button id="d-all">Tick all extras</button><button id="d-none">Untick all</button><button id="d-del" class="danger" ${n?"":"disabled"}>Move ${n} ticked file${n===1?"":"s"} to the Recycle Bin (frees ${fmt(b)})…</button></div>`
  +shown.map(g=>`<div class="dg"><div class="dh">${fmt(g.size)} × ${g.files.length}</div>`+g.files.map((f,i)=>
    `<label><input type="checkbox" data-k="${g.id}:${i}" ${f.gone?"disabled":""} ${DUPS.sel.has(g.id+":"+i)&&!f.gone?"checked":""}><span class="dp" title="${esc(f.p)}">${f.gone?"✓ removed – ":""}${esc(f.p)}</span></label>`).join("")+"</div>").join("")
  +(gs.length>shown.length?`<div class="note">Showing the ${shown.length} biggest groups of ${R.dup.ngroups.toLocaleString()}.</div>`:"");
  out.querySelectorAll("input[data-k]").forEach(cb=>cb.onchange=()=>{if(cb.checked)DUPS.sel.add(cb.dataset.k);else DUPS.sel.delete(cb.dataset.k);dRender();});
  $("#d-all").onclick=()=>{for(const g of gs)g.files.forEach((f,i)=>{if(i>0&&!f.gone)DUPS.sel.add(g.id+":"+i);});dRender();};
  $("#d-none").onclick=()=>{DUPS.sel.clear();dRender();};
  $("#d-del").onclick=async()=>{
    const remove=[...DUPS.sel].map(k=>k.split(":").map(Number));
    if(!confirm(`Move ${n} duplicate file${n===1?"":"s"} to the Recycle Bin?\n\nOne copy of each stays where it is.`))return;
    const r=await api("/api/ddelete",{remove});if(r.error){alert(r.error);return;}
    let ok=0,bad=[];for(const x of r.results){if(x.ok){ok++;const g=DUPS.groups[x.group];if(g&&g.files[x.idx])g.files[x.idx].gone=true;DUPS.sel.delete(x.group+":"+x.idx);}else bad.push(x.msg);}
    dRender();$("#d-info").textContent=`${ok} file${ok===1?"":"s"} moved to the Recycle Bin`+(bad.length?`, ${bad.length} not removed`:"");if(bad.length)alert([...new Set(bad)].join("\n"));
  };
}

/* ---------- start ---------- */
bChips();
buildCard("image");buildCard("video");hbBind();hb(null);refreshGo();rChips();optSum();profRefresh();checkResume();
/* ================= Easy mode ================= */
const E={src:{folders:[],files:[]},items:new Map(),pre:"balanced",vsize:"balanced",vspeed:"cpu",out:"same",ff:null,gpuOk:false,since:0,res:[],t0:0,total:0,bytes:0,qe:0};
const ePRE=[["balanced","Recommended","Looks identical, much smaller"],["max","Smallest","Tiny files, tiny quality drop"],["high","Best quality","Extra safe, bigger files"],["archive","Lossless","Pixel-perfect copy"]];
const eVS=[["gameplay","Small (480p)","Gameplay clips, quick to upload"],["balanced","Standard (1080p)","Good for most videos"],["high","High quality (1080p)","Sharper, bigger"],["keep4k","Keep 4K","Only shrinks the file"]];
const eSP=[["gpu","Fast","NVIDIA graphics card"],["cpu","Smaller files","Processor – medium speed"],["slow","Smallest files","Processor – slow, best for archiving"]];
function eShow(n){for(let i=1;i<=4;i++){$("#e-p"+i).hidden=i!==n;$("#e-s"+i).className=i<n?"dn":i===n?"on":"";}}
function eMode(on){document.body.classList.toggle("easy",on);try{localStorage.setItem("cc_mode",on?"easy":"adv");}catch(e){}}
function eName(p){return p.split(/[\\/]/).filter(Boolean).pop()||p;}
function eChips(){
  const el=$("#e-chips");el.innerHTML="";
  const add=(p,list,folder)=>{const c=document.createElement("div");c.className="e-chip";c.title=p;
    c.innerHTML="<span></span><button title='Remove'>✕</button>";c.firstChild.textContent=(folder?"📁 ":"")+eName(p);
    c.lastChild.onclick=()=>{list.splice(list.indexOf(p),1);eChips();};el.append(c);};
  E.src.folders.forEach(p=>add(p,E.src.folders,true));E.src.files.forEach(p=>add(p,E.src.files,false));
  const n=E.src.folders.length+E.src.files.length;$("#e-go1").disabled=!n;$("#e-p1msg").textContent=n?"":"Add something to continue.";
}
function eAddFolder(p){p=(p||"").trim().replace(/^"|"$/g,"");if(p&&!E.src.folders.includes(p))E.src.folders.push(p);eChips();}
function eCards(el,list,key){
  el.innerHTML="";
  for(const [k,t,d] of list){const c=document.createElement("div");c.className="e-opt"+(E[key]===k?" on":"");c.innerHTML="<b></b><small></small>";
    c.firstChild.textContent=t;c.lastChild.textContent=d;
    if(k==="gpu"&&!E.gpuOk){c.style.opacity=".45";c.lastChild.textContent="Needs an NVIDIA card (not found)";}
    c.onclick=()=>{if(k==="gpu"&&!E.gpuOk)return;E[key]=k;eRender();eEstSoon();};el.append(c);}
}
function eRender(){
  eCards($("#e-pre"),ePRE,"pre");eCards($("#e-vsize"),eVS,"vsize");eCards($("#e-vspeed"),eSP,"vspeed");
  eCards($("#e-out"),[["same","Next to the originals","Easy to find"],["other","A folder I pick","Keep things tidy"]],"out");
  $("#e-outrow").hidden=E.out!=="other";
}
async function eScan(){
  $("#e-go1").disabled=true;$("#e-p1msg").textContent="Looking…";
  const rec=$("#e-rec").checked;E.items.clear();
  for(const kind of ["image","video"]){
    const r=await api("/api/scan",{kind,folders:E.src.folders,files:E.src.files,recursive:rec});
    if(r.error){$("#e-p1msg").textContent=r.error;$("#e-go1").disabled=false;return;}
    for(const i of r.items)E.items.set(i.id,Object.assign({status:"pending"},i));
  }
  const arr=[...E.items.values()],im=arr.filter(i=>i.kind==="image"),vi=arr.filter(i=>i.kind==="video");
  if(!arr.length){$("#e-p1msg").textContent="No photos or videos found there.";$("#e-go1").disabled=false;return;}
  const sz=a=>a.reduce((s,i)=>s+i.size,0);
  $("#e-found").textContent=`Found ${arr.length} file${arr.length>1?"s":""} (${fmt(sz(arr))})`;
  $("#e-found2").textContent=[im.length?`${im.length} photo${im.length>1?"s":""} – ${fmt(sz(im))}`:"",vi.length?`${vi.length} video${vi.length>1?"s":""} – ${fmt(sz(vi))}`:""].filter(Boolean).join("  ·  ");
  $("#e-imgopts").hidden=!im.length;$("#e-vidopts").hidden=!vi.length;
  E.bytes=sz(arr);eShow(2);eRender();
  if(vi.length)await eFF();
  eEstSoon(true);
}
async function eFF(){
  const f=await api("/api/ffinfo",{gpu:true});E.ff=f;E.gpuOk=!!f.gpu;
  if(E.gpuOk&&E.vspeed==="cpu"&&!E._spPicked){E.vspeed="gpu";}
  if(!E.gpuOk&&E.vspeed==="gpu")E.vspeed="cpu";
  eRender();const b=$("#e-ffbox");b.innerHTML="";
  if(!f.path){
    const w=document.createElement("div");w.className="e-warn";
    w.innerHTML="<b>One-time download needed for videos.</b> FFmpeg is a free, trusted video tool (about 90 MB). "+(f.handbrake?"HandBrake was found and can be used instead, but FFmpeg is faster. ":"")+"<div style='margin-top:8px'><button class='primary' id='e-ffget'>Download FFmpeg</button> <span id='e-ffmsg' class='mut'></span></div>";
    b.append(w);
    $("#e-ffget").onclick=async()=>{
      $("#e-ffget").disabled=true;await api("/api/ffinstall");
      for(;;){await new Promise(r=>setTimeout(r,800));const s=await api("/api/ffstatus");$("#e-ffmsg").textContent=s.msg||"";
        if(s.state==="error"){$("#e-ffmsg").textContent="Failed: "+s.error+". You can also install it yourself with:  winget install Gyan.FFmpeg";$("#e-ffget").disabled=false;return;}
        if(s.state==="done"){await eFF();eEstSoon();return;}}};
  }
}
function eEstSoon(now){clearTimeout(E.qt);E.qt=setTimeout(eEst,now?0:700);}
async function eEst(){
  const my=++E.qe;await api("/api/qecancel");
  for(let i=0;i<30;i++){const s=await api("/api/qestatus");if(s.state!=="running")break;await new Promise(r=>setTimeout(r,100));}
  if(my!==E.qe)return;
  const el=$("#e-est");el.innerHTML="<span class='mut'>Working out how much you'd save…</span>";
  const ids=[...E.items.keys()];
  await api("/api/qestart",{ids,preset:E.pre,vpreset:E.vsize,vmode:E.vspeed});
  for(;;){
    await new Promise(r=>setTimeout(r,500));if(my!==E.qe)return;
    const s=await api("/api/qestatus");
    if(s.state==="running"){el.innerHTML="<span class='mut'>"+(s.text||"Working")+"…</span>";continue;}
    if(s.state!=="done"){el.innerHTML="<span class='mut'>Couldn't estimate – you can still go ahead.</span>";return;}
    const r=s.result,parts=[];let b=0,a=0;
    for(const k of ["images","videos"]){const x=r[k];if(!x)continue;b+=x.bytes;a+=x.after;}
    // images only sampled; scale handled server-side
    const pct=b?Math.round((1-a/b)*100):0;
    el.innerHTML=`<div>You'd save roughly</div><div class="n">${fmt(Math.max(0,b-a))} <span style="font-size:15px">(about ${Math.max(0,pct)}%)</span></div><div class="mut">${fmt(b)} → about ${fmt(a)}. A guess from a few samples${r.videos&&r.videos.how==="guess"?" (videos: rough guess)":""}.</div>`;
    return;
  }
}
async function eStart(force){
  const ids=[...E.items.keys()];
  const o=Object.assign(curOpts(),{protect:$("#e-prot").checked,vmode:E.vspeed,gpu:E.vspeed==="gpu"});
  const outdir=E.out==="other"?$("#e-outdir").value.trim():"";
  if(E.out==="other"&&!outdir){alert("Choose a folder for the smaller copies first.");return;}
  $("#e-start").disabled=true;
  const r=await api("/api/start",{preset:E.pre,outdir,vpreset:E.vsize,ids,settings:{},opts:o,force:!!force});
  $("#e-start").disabled=false;
  if(r.error){alert(r.error);return;}
  if(r.confirm){if(confirm(r.confirm+"\n\nGo ahead anyway?"))return eStart(true);return;}
  E.since=0;E.res=[];E.total=r.total;E.t0=Date.now();E.outdir=outdir;
  $("#e-pause").textContent="Pause";eShow(3);ePoll();
}
function eSaved(){let s=0;for(const x of E.res)if((x.status==="ok"||x.status==="warn")&&x.new_size!=null)s+=x.size-x.new_size;return s;}
async function ePoll(){
  for(;;){
    const s=await api("/api/status",{since:E.since});
    if(s.error){await new Promise(r=>setTimeout(r,1500));continue;}
    for(const x of s.results){E.res.push(x);E.items.set(x.id,Object.assign(E.items.get(x.id)||{},x));}
    E.since=s.done;
    const total=s.total||E.total,done=s.done,cur=s.cur;
    let doneBytes=0,allBytes=0;for(const it of E.items.values())allBytes+=it.size;
    for(const x of E.res)doneBytes+=x.size;
    const curSz=cur&&E.items.get(cur.id)?E.items.get(cur.id).size*(cur.pct||0)/100:0;
    const f=allBytes?Math.min(1,(doneBytes+curSz)/allBytes):done/Math.max(1,total);
    $("#e-fill").style.width=(f*100).toFixed(1)+"%";
    $("#e-ppct").innerHTML=Math.round(f*100)+"<small>%</small>";$("#e-pnum").textContent=`${done} of ${total} files`+(cur&&cur.pct?` · current ${Math.round(cur.pct)}%`:"");
    $("#e-pcur").textContent=s.paused?"Paused":cur?cur.name:done>=total?"Finishing…":"Working…";
    $("#e-psaved").textContent=fmt(Math.max(0,eSaved()));
    const el=(Date.now()-E.t0)/1000;$("#e-peta").textContent=f>0.03&&el>5?"about "+eDur(el*(1-f)/f)+" left":"";
    $("#e-pause").textContent=s.paused?"Resume":"Pause";
    if(!s.running)break;
    await new Promise(r=>setTimeout(r,700));
  }
  eDone();
}
function eDur(s){s=Math.round(s);if(s<60)return s+" s";const m=Math.round(s/60);if(m<60)return m+" min";return Math.floor(m/60)+" h "+(m%60)+" min";}
function eDone(){
  eShow(4);const ok=E.res.filter(x=>x.status==="ok"||x.status==="warn"||x.status==="done");
  const saved=eSaved(),before=ok.filter(x=>x.new_size!=null).reduce((s,x)=>s+x.size,0);
  const other=E.res.filter(x=>!(x.status==="ok"||x.status==="warn"||x.status==="done"));
  const canc=E.res.some(x=>x.status==="cancelled");
  $("#e-dtitle").textContent=canc?"Stopped":"All done";
  $("#e-dsub").textContent=canc?"You can run it again later – finished files are remembered and skipped.":"Your smaller copies are ready.";
  const t=(b,s)=>`<div class="e-tile"><b>${b}</b><span>${s}</span></div>`;
  $("#e-tiles").innerHTML=`<div class="e-tile big"><b>${fmt(Math.max(0,saved))}</b><span>saved</span></div>`+t(before?Math.round(saved/before*100)+"%":"–","smaller")+t(ok.length,"files compressed")+(other.length?t(other.length,"skipped or kept"):"");
  const l=$("#e-dlist");l.innerHTML="";
  for(const x of E.res){const d=document.createElement("div");d.innerHTML="<span class='nm'></span><span class='mut'></span>";d.firstChild.textContent=x.name;
    d.lastChild.textContent=x.new_size!=null&&(x.status==="ok"||x.status==="warn")?fmt(x.size)+" → "+fmt(x.new_size):stText(x).replace(/^✓ /,"");l.append(d);}
  const del=E.res.filter(x=>(x.status==="ok"||x.status==="warn"||x.status==="done")&&x.new_path);
  E.del=del.map(x=>x.id);$("#e-delcard").hidden=!del.length;
  $("#e-deltxt").textContent=`${del.length} original${del.length>1?"s":""} (${fmt(del.reduce((s,x)=>s+x.size,0))}) can be removed now that the smaller copies exist. Nothing is deleted unless you press the button.`;
  $("#e-delmsg").hidden=true;$("#e-del").disabled=false;
}
function eTheme(t){document.documentElement.dataset.theme=t;try{localStorage.setItem("cc_theme",t);}catch(e){}}
function eInit(){
  let th=null;try{th=localStorage.getItem("cc_theme");}catch(e){}
  eTheme(th||(window.matchMedia&&matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"));
  const flip=()=>eTheme(document.documentElement.dataset.theme==="light"?"dark":"light");$("#e-theme").onclick=flip;$("#e-theme2").onclick=flip;
  const on=(()=>{try{return localStorage.getItem("cc_mode")!=="adv";}catch(e){return true;}})();
  eMode(on);eChips();eShow(1);
  $("#e-adv").onclick=()=>eMode(false);$("#e-more").onclick=()=>eMode(false);
  $("#e-dbg").onclick=()=>$("#dbg-open").click();$("#e-quit").onclick=()=>$("#quit").click();
  $("#e-simple").onclick=()=>eMode(true);
  $("#e-addf").onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else eAddFolder(r.path);};
  for(const [id,k] of [["#e-addimg","image"],["#e-addvid","video"]])$(id).onclick=async()=>{const r=await api("/api/pickfiles",{kind:k});if(r.error)alert(r.error);else(r.paths||[]).forEach(p=>{if(!E.src.files.includes(p))E.src.files.push(p);});eChips();};
  $("#e-paste").onkeydown=e=>{if(e.key==="Enter"){eAddFolder(e.target.value);e.target.value="";}};
  $("#e-go1").onclick=eScan;$("#e-back2").onclick=()=>{E.qe++;api("/api/qecancel");eShow(1);$("#e-go1").disabled=false;$("#e-p1msg").textContent="";};
  $("#e-outpick").onclick=async()=>{const r=await api("/api/pick");if(r.error)alert(r.error);else if(r.path)$("#e-outdir").value=r.path;};
  $("#e-start").onclick=()=>{E.qe++;api("/api/qecancel");eStart(false);};
  $("#e-pause").onclick=()=>api("/api/pause");
  $("#e-cancel").onclick=async()=>{if(confirm("Stop compressing? Finished files are kept."))await api("/api/cancel");};
  $("#e-open").onclick=async()=>{const p=E.outdir||((E.res.find(x=>x.new_path)||{}).new_path)||"";if(p){const r=await api("/api/reveal",{path:p});if(r.error)alert(r.error);else if(r.path&&navigator.platform&&!/Win/.test(navigator.platform))alert("Folder: "+r.path);}};
  $("#e-new").onclick=()=>{E.src={folders:[],files:[]};E.items.clear();E.res=[];eChips();eShow(1);};
  $("#e-del").onclick=async()=>{
    if(!confirm(`Move ${E.del.length} original file(s) to the Recycle Bin?`))return;
    $("#e-del").disabled=true;await api("/api/allowdelete",{on:true});
    const r=await api("/api/delete",{ids:E.del,permanent:false});await api("/api/allowdelete",{on:false});
    const m=$("#e-delmsg");m.hidden=false;
    if(r.error){m.textContent=r.error;$("#e-del").disabled=false;return;}
    const okn=r.results.filter(x=>x.ok).length,bad=r.results.filter(x=>!x.ok);
    m.textContent=`${okn} original${okn!==1?"s":""} moved to the Recycle Bin.`+(bad.length?` ${bad.length} kept because the check failed: ${bad.slice(0,2).map(x=>x.msg||x.error||"").join("; ")}`:"");
  };
}
eInit();
</script></body></html>
"""
