// Source and per-event trails share the editor, never the highlights list.
window.ballTrail = (() => {
  const panel = $("trailPanel"), controls = $("trailControls"), review = $("trailReview");
  const analyze = $("trailAnalyze"), mode = $("trailMode"), status = $("trailStatus");
  const detector = $("trailDetector");
  const sourceButton = $("trackSourceBtn");
  const detectorNames = { balltrack: "BallTrack", blurball: "BlurBall", tracknetv3: "TrackNetV3" };
  const progress = $("trailProgress"), strip = $("trailStrip"), player = els.player;
  const canvas = $("ballCanvas"), ctx = canvas.getContext("2d");
  const lime = {
    color: $("trailColor").defaultValue, outline: $("trailOutline").defaultChecked,
    ms: +$("trailMs").defaultValue, width: +$("trailWidth").defaultValue, opacity: +$("trailOpacity").defaultValue
  };
  const fields = { enabled: "Enabled", replay: "Replay", color: "Color", outline: "Outline",
                   ms: "Ms", width: "Width", opacity: "Opacity" };
  const units = { ms: " ms", width: " px", opacity: "%" };
  const tracks = new Map(), pending = new Map(), failures = new Map();
  let active = null, preferred = null, busy = false, jobId = "", drag = null;
  let painted = false;
  let region = null;
  let restored = null;
  let source = null;

  function syncSource() {
    // Use the same ffprobe duration as Export source, even if the browser's
    // container duration includes an extra fraction of a second of audio.
    const duration = probeCache[currentVideo]?.duration;
    if (!currentVideo || !(duration > 0)) {
      source = null;
    } else if (source?.video !== currentVideo || source.project !== sourceTrails || source.end !== duration) {
      source = {fullSource:true, project:sourceTrails, video:currentVideo, start:0, end:duration,
                trail:sourceTrails[currentVideo]};
    }
    if (!busy && active?.fullSource && active !== source) {
      active = null;
      panel.hidden = true;
    }
    const style = source?.trail;
    sourceButton.disabled = !source || pvMode;
    sourceButton.textContent = style ? "● Ball trail · Full source" : "Track ball · Full source";
    sourceButton.classList.toggle("tracked", !!style?.enabled);
    $("sourceTrailInfo").textContent = source
      ? [fmtClock(duration), style ? style.enabled ? "On" : "Off" : ""].filter(Boolean).join(" · ")
      : "";
    if (style?.enabled) load(style.key);
  }

  sourceButton.onclick = () => {
    if (!source) return;
    if (!busy) clearSingleClipPreview();
    open(source);
  };

  async function request(url, options) {
    const response = await fetch(url, options);
    const body = await response.json();
    if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Invalid tracking request");
    return body;
  }

  function load(key) {
    if (!key || tracks.has(key) || pending.has(key) || failures.has(key)) return;
    const promise = request("/api/ball/track/" + encodeURIComponent(key))
      .then(data => tracks.set(key, data))
      .catch(err => failures.set(key, err.message))
      .finally(() => {
        pending.delete(key);
        if (active?.trail?.key === key) {
          sync();
          if (!panel.hidden) panel.scrollIntoView({block:"end"});
        }
        draw(player.currentTime);
      });
    pending.set(key, promise);
  }

  function refresh() {
    syncSource();
    if (!active?.fullSource && !clips.includes(active) && !busy) {
      active = null;
      panel.hidden = true;
    }
    const keys = new Set(clips.map(c => c.trail?.key).filter(Boolean));
    if (source?.trail) keys.add(source.trail.key);
    for (const key of tracks.keys()) if (!keys.has(key)) tracks.delete(key);
    if (active && !panel.hidden) sync();
    draw(player.currentTime);
  }

  function open(clip) {
    if (busy && active !== clip) {
      panel.scrollIntoView({block:"nearest"});
      return;
    }
    if (active !== clip) {
      restored = null;
      region = null;
      mode.value = "auto";
      detector.value = "balltrack";
    }
    preferred = active = clip;
    panel.hidden = false;
    if (clip.trail) {
      failures.delete(clip.trail.key);
      load(clip.trail.key);
    }
    sync();
    panel.scrollIntoView({ block: "end", behavior: "instant" });
    draw(player.currentTime);
  }

  function sync() {
    if (!active) return;
    const style = active.trail, data = tracks.get(style?.key);
    if (data && restored !== style.key) {
      restored = style.key;
      region = data.region;
      mode.value = data.mode;
      detector.value = data.detector || "balltrack";
    }
    $("trailTitle").textContent = active.fullSource
      ? "Full source · " + fmtClock(active.end) : "Ball trail · Event " + (clips.indexOf(active) + 1);
    $("trailTitle").title = baseName(active.video);
    $("trailReplayLabel").hidden = !!active.fullSource;
    controls.hidden = !style;
    review.hidden = !data;
    progress.hidden = !busy;
    analyze.textContent = busy ? "Cancel" : style ? "Re-analyze" : active.fullSource ? "Track full source" : "Track ball";
    analyze.disabled = busy && !jobId;
    mode.disabled = busy;
    detector.disabled = busy;
    $("trailArea").disabled = busy;
    $("trailArea").hidden = mode.value !== "manual";
    $("trailClose").disabled = busy;
    $("trailPreview").textContent = style?.enabled && style.replay ? "▶ Preview replay" : "▶ Preview";
    if (style) {
      for (const [key, name] of Object.entries(fields)) {
        const input = $("trail" + name);
        if (input.type === "checkbox") input.checked = style[key];
        else input.value = style[key];
        if (units[key]) input.nextElementSibling.textContent = style[key] + units[key];
      }
    }
    if (busy) return;
    if (data) {
      const model = data.detector || "balltrack";
      const kind = (data.table ? "Qwen3-VL + " : data.region ? "Selected area + " : "") + detectorNames[model];
      status.textContent = kind + " · " + data.measured + " / " + data.frames + " frames detected · " +
        data.seconds.toFixed(1) + " s " + (data.note || "") +
        (data.cuts?.length ? " · Scene change detected. Check that the table stays in view." : "") +
        (style.replay ? active.slowmo === false ? " · Turn on SLO for this event or use Export + Replay." :
          " · Visible in slow-motion replays only." : "");
      drawStrip();
      if (model !== detector.value || mode.value !== data.mode ||
          (mode.value === "manual" && JSON.stringify(region) !== JSON.stringify(data.region))) {
        status.textContent = "Showing " + kind + ". Re-analyze to apply your new settings.";
      }
    } else {
      status.textContent = style ? failures.get(style.key) || "Loading saved track…" :
        active.fullSource ? "Analyze the entire source. Preview here and export the full video or a selected part. Highlights stay separate." :
        "Track this event locally. Use Full frame to skip table detection.";
    }
  }

  async function watch(id) {
    return new Promise((resolve, reject) => {
      const source = new EventSource("/api/progress/" + id);
      function update(data) {
        progress.value = data.percent;
        status.textContent = data.message;
        if (["done","cancelled","error"].includes(data.status)) {
          source.close();
          resolve(data);
          return true;
        }
        return false;
      }
      source.onmessage = event => update(JSON.parse(event.data));
      source.onerror = async () => {
        source.close();
        try {
          while (!update(await request("/api/job/" + id))) {
            await new Promise(r => setTimeout(r, 750));
          }
        } catch (err) { reject(err); }
      };
    });
  }

  analyze.onclick = async () => {
    if (busy) {
      if (jobId) {
        analyze.disabled = true;
        try { await request("/api/job/" + jobId + "/cancel", {method:"POST"}); }
        catch (err) { status.textContent = err.message; analyze.disabled = false; }
      }
      return;
    }
    if (mode.value === "manual" && !region) { chooseArea(); return; }
    const clip = active, {video, start, end} = clip;
    busy = true;
    progress.value = 0;
    sync();
    status.textContent = "Starting local tracking…";
    let message = "";
    try {
      const job = await request("/api/ball/track", { method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({video, start, end, mode:mode.value, detector:detector.value, region, force:!!clip.trail}) });
      jobId = job.job_id;
      analyze.disabled = false;
      const result = await watch(jobId);
      if (result.status !== "done") throw new Error(result.error || result.message);
      if (clip.fullSource && clip.project !== sourceTrails) {
        throw new Error("Project changed while tracking. The result is cached for the original source.");
      }
      if (!clip.fullSource && (!clips.includes(clip) || clip.video !== video || clip.start !== start || clip.end !== end)) {
        throw new Error("Event changed while tracking. Analyze the new range.");
      }
      if (!clip.fullSource) pushClipUndo();
      // Only new tracks get Lime. Keep the look of existing projects on re-analysis.
      clip.trail = {...(clip.trail || lime), replay:!!clip.trail?.replay, key:result.track_id, enabled:true};
      if (clip.fullSource) {
        clip.trail.replay = false;
        sourceTrails[video] = clip.trail;
        if (source?.video === video) source.trail = clip.trail;
        else flashTopMessage("Ball trail saved for " + baseName(video));
      }
      tracks.delete(result.track_id);
      failures.delete(result.track_id);
      load(result.track_id);
      saveState();
      if (clip.fullSource) updateExportSourceControl();
      else renderClipsTable();
    } catch (err) {
      message = err.message;
    } finally {
      busy = false;
      jobId = "";
      refresh();
      if (active) panel.scrollIntoView({block:"end"});
      if (message) {
        if (panel.hidden) flashTopMessage(message);
        else status.textContent = message;
      }
    }
  };

  const dialog = $("trailDialog"), image = $("trailImage"), help = $("trailHelp");
  const video = document.createElement("video");
  video.muted = true;
  let box, anchor;
  function areaImage() {
    const g = image.getContext("2d"), w=image.width, h=image.height;
    g.drawImage(video,0,0,w,h);
    if (box) {
      const [l,t,r,b] = box;
      g.fillStyle = "#0009";
      g.beginPath();
      g.rect(0,0,w,h);
      g.rect(l*w,t*h,(r-l)*w,(b-t)*h);
      g.fill("evenodd");
      g.strokeStyle = "#ffdc48";
      g.lineWidth = 2;
      g.strokeRect(l*w,t*h,(r-l)*w,(b-t)*h);
    }
    $("trailApply").disabled = !box || box[2]-box[0]<.05 || box[3]-box[1]<.05;
  }
  function chooseArea() {
    box = region;
    anchor = null;
    image.width = 960;
    help.textContent = "Reading source…";
    $("trailApply").disabled = true;
    video.onloadedmetadata = () => {
      image.height = Math.round(960*video.videoHeight/video.videoWidth);
      video.currentTime = (active.start+active.end)/2;
    };
    video.onseeked = () => { help.textContent = ""; areaImage(); };
    video.onerror = () => { help.textContent = "Could not read this frame."; };
    video.src = "/api/source-stream?path=" + encodeURIComponent(active.video);
    dialog.showModal();
  }
  function pointer(e) {
    const rect = image.getBoundingClientRect();
    return [(e.clientX-rect.left)/rect.width, (e.clientY-rect.top)/rect.height]
      .map(n => Math.max(0, Math.min(1,n)));
  }
  image.onpointerdown = e => {
    if (video.readyState<2 || video.seeking) return;
    anchor = pointer(e);
    image.setPointerCapture(e.pointerId);
  };
  image.onpointermove = e => {
    if (!anchor) return;
    const [x,y]=pointer(e), [a,b]=anchor;
    box = [Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)];
    areaImage();
  };
  image.onpointerup = image.onpointercancel = () => { anchor = null; };
  $("trailApply").onclick = () => { region = box; dialog.close(); };
  $("trailDismiss").onclick = () => dialog.close();
  dialog.onclose = () => {
    video.onloadedmetadata = video.onseeked = video.onerror = null;
    video.removeAttribute("src");
    video.load();
    if (!region) mode.value="full";
    sync();
  };
  $("trailArea").onclick = chooseArea;
  detector.onchange = sync;
  mode.onchange = () => {
    $("trailArea").hidden = mode.value !== "manual";
    if (mode.value === "manual") chooseArea();
    else sync();
  };

  function drawStrip() {
    const track = tracks.get(active.trail?.key);
    if (!track) return;
    const g = strip.getContext("2d"), duration = active.end-active.start;
    const x = t => (t-active.start)/duration*strip.width;
    g.fillStyle = "#273147";
    g.fillRect(0,0,strip.width,strip.height);
    g.fillStyle = "#edc661";
    for (const [t] of track.points) g.fillRect(x(t),3, Math.max(1,strip.width/track.frames),12);
    g.fillStyle = "#773541";
    const hidden = active.trail.hidden || [];
    for (const [a,b] of hidden) g.fillRect(x(a),0,x(b)-x(a),18);
    $("trailRestore").hidden = !hidden.length;
  }

  const stripTime = e => {
    const rect = strip.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX-rect.left)/rect.width));
    return active.start + ratio*(active.end-active.start);
  };
  strip.onpointerdown = e => {
    drag = {x:e.clientX, t:stripTime(e)};
    strip.setPointerCapture(e.pointerId);
  };
  strip.onpointermove = e => {
    if (!drag) return;
    drawStrip();
    const rect = strip.getBoundingClientRect(), g = strip.getContext("2d");
    g.fillStyle = "#d44455aa";
    g.fillRect((drag.x-rect.left)*strip.width/rect.width,0,(e.clientX-drag.x)*strip.width/rect.width,18);
  };
  strip.onpointercancel = () => { drag = null; drawStrip(); };
  strip.onpointerup = e => {
    if (!drag) return;
    const t = stripTime(e), from = drag;
    drag = null;
    if (Math.abs(e.clientX-from.x) > 4) {
      const hidden = active.trail.hidden || [];
      if (hidden.length < 128) {
        if (!active.fullSource) pushClipUndo();
        active.trail.hidden = [...hidden, [Math.min(t,from.t), Math.max(t,from.t)]];
        saveState();
      }
    } else {
      if (pvMode) pvExit();
      clearSingleClipPreview();
      const seek = () => { player.pause(); player.currentTime = t; };
      if (currentVideo !== active.video) { selectVideo(active.video); onSourceReady(seek); }
      else seek();
    }
    drawStrip();
    draw(player.currentTime);
  };
  $("trailRestore").onclick = () => {
    if (!active.fullSource) pushClipUndo();
    active.trail.hidden = [];
    saveState();
    refresh();
  };
  $("trailClose").onclick = () => { panel.hidden = true; active = null; draw(player.currentTime); };
  $("trailPreview").onclick = () => {
    if (!active?.trail?.enabled || !active.trail.replay) return previewClip(active);
    if (active.slowmo === false) {
      status.textContent = "Check SLO for this event to preview the replay, or switch off Replay only.";
      return;
    }
    if (pvMode) pvExit();
    pvEnter(active);
  };
  $("trailLime").onclick = () => {
    if (!active?.trail) return;
    Object.assign(active.trail, lime);
    sync();
    saveState();
    draw(player.currentTime);
  };
  for (const [key,name] of Object.entries(fields)) {
    const input = $("trail"+name);
    input.oninput = () => {
      if (!active?.trail) return;
      active.trail[key] = input.type === "checkbox" ? input.checked : units[key] ? +input.value : input.value;
      if (units[key]) input.nextElementSibling.textContent = input.value + units[key];
      if (input.type === "checkbox") {
        if (active.fullSource) { updateExportSourceControl(); sync(); }
        else renderClipsTable();
      }
      saveState();
      draw(player.currentTime);
    };
  }

  function draw(t) {
    if (painted) {
      ctx.clearRect(0,0,canvas.width,canvas.height);
      painted = false;
    }
    if (cropEditing || !currentVideo || !player.videoWidth) return;
    const seg = pvMode && pvPlan[pvPos];
    const contains = c => c?.video === currentVideo && t >= c.start-.0001 && t < c.end;
    // Output and single-event previews must match their respective exports.
    // During ordinary source playback use the whole-source trail if enabled.
    let clip;
    if (seg) clip = clips[seg.clipIdx];
    else if (_singleClipWatcher && contains(preferred)) clip = preferred;
    else if (contains(active)) clip = active;
    else if (source?.trail?.enabled && contains(source)) clip = source;
    else if (clips.includes(preferred) && contains(preferred)) clip = preferred;
    else clip = clips.find(c=>c.trail?.enabled && contains(c));
    const style = clip?.trail;
    if (!style?.enabled || !contains(clip) || (style.replay && seg?.kind !== "slow")) return;
    const data = tracks.get(style.key);
    if (!data) { load(style.key); return; }
    const wrap = player.parentElement;
    const dpr = window.devicePixelRatio || 1;
    const w = Math.round(wrap.clientWidth*dpr), h = Math.round(wrap.clientHeight*dpr);
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) { canvas.width=w; canvas.height=h; }
    const crop = getCrop(currentVideo);
    const region = crop || {x:0,y:0,w:1,h:1};
    const box = crop ? canvasFitRect() : videoContentRect();
    if (!box) return;
    const rect = fitRect(player.videoWidth*region.w, player.videoHeight*region.h, box.w,box.h,box.x,box.y);
    const points = data.points;
    // A hidden section or edit also clears the fading tail of earlier points.
    let earliest = t-style.ms/1000;
    for (const cut of data.cuts || []) {
      if (cut > t+.0001) break;
      earliest = Math.max(earliest, cut-.0001);
    }
    for (const [start,end] of style.hidden || []) {
      if (start <= t && t <= end) return;
      if (end < t) earliest = Math.max(earliest, end);
    }
    let lo=0, hi=points.length;
    while (lo<hi) {
      const mid=(lo+hi)>>1;
      if (points[mid][0] <= earliest) lo=mid+1;
      else hi=mid;
    }
    ctx.save();
    ctx.scale(dpr,dpr);
    ctx.beginPath();
    ctx.rect(rect.x,rect.y,rect.w,rect.h);
    ctx.clip();
    const xy = p => [rect.x+(p[1]-region.x)/region.w*rect.w, rect.y+(p[2]-region.y)/region.h*rect.h];
    const scale = box.h/1080;
    const links = [];
    for (let i=Math.max(lo,1); i<points.length && points[i][0]<=t+.0001; i++) {
      const a=points[i-1], b=points[i];
      if (a[4] !== b[4] || style.hidden?.some(([s,e])=>s<=b[0] && a[0]<=e)) continue;
      const [x,y]=xy(a), [u,v]=xy(b);
      const length = Math.hypot(u-x,v-y);
      if (length <= .3*scale) continue;
      const alpha = Math.min(1,1-(t-b[0])*1000/style.ms)*style.opacity/100;
      links.push({x,y,u,v,dx:(u-x)/length,dy:(v-y)/length,alpha});
    }
    // Match the two side strips in the ASS export. A full stroke under each
    // link would show through the translucent tail and darken the joints.
    ctx.lineCap = style.outline ? "butt" : "round";
    if (style.outline) {
      const offset = (style.width + 1.5)*scale/2;
      ctx.strokeStyle = "#101620";
      ctx.lineWidth = 1.5*scale;
      for (const {x,y,u,v,dx,dy,alpha} of links) {
        ctx.globalAlpha = .8*alpha;
        ctx.beginPath();
        for (const side of [-offset,offset]) {
          ctx.moveTo(x-dy*side-dx*.5*scale, y+dx*side-dy*.5*scale);
          ctx.lineTo(u-dy*side, v+dx*side);
        }
        ctx.stroke();
      }
    }
    const overlap = style.outline ? .35*scale : 0;
    ctx.strokeStyle = style.color;
    ctx.lineWidth = style.width*scale;
    for (const {x,y,u,v,dx,dy,alpha} of links) {
      ctx.globalAlpha = alpha;
      ctx.beginPath();
      ctx.moveTo(x-dx*overlap, y-dy*overlap);
      ctx.lineTo(u,v);
      ctx.stroke();
      painted = true;
    }
    ctx.restore();
  }

  if (player.requestVideoFrameCallback) {
    function frame(now, info) {
      player.requestVideoFrameCallback(frame);
      draw(info.mediaTime);
    }
    player.requestVideoFrameCallback(frame);
  } else {
    player.addEventListener("timeupdate", () => draw(player.currentTime));
  }
  new ResizeObserver(() => draw(player.currentTime)).observe(player.parentElement);
  new MutationObserver(() => draw(player.currentTime)).observe(player, {attributes:true,attributeFilter:["style","src"]});
  player.addEventListener("seeked", () => draw(player.currentTime));
  syncSource();
  return { open, refresh, syncSource, select(clip) { preferred=clip; } };
})();
