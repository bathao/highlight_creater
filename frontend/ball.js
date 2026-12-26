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
    color: $("trailColor").defaultValue,
    ms: +$("trailMs").defaultValue, width: +$("trailWidth").defaultValue, opacity: +$("trailOpacity").defaultValue
  };
  const fields = { enabled: "Enabled", replay: "Replay", color: "Color",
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
    sourceButton.classList.toggle("tracked", !!visible(style));
    $("sourceTrailInfo").textContent = source
      ? [fmtClock(duration), style ? visible(style) ? "On" : "Off" : ""].filter(Boolean).join(" · ")
      : "";
    if (visible(style)) load(style.key);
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
    $("speedControls").hidden = !data && !style?.speed;
    if (!data && style?.speed) {
      showSpeed.checked = true;
      showSpeed.disabled = busy;
      $("speedTable").disabled = true;
      speedInfo.textContent = "A saved track is required to calculate speed.";
    }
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
      syncSpeed(style, data);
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

  // Keep computed readings out of saved projects and out of the track cache.
  // Two edits of the same track may hide different sections or use different tables.
  const speeds = new WeakMap();
  const showSpeed = $("showSpeed"), speedInfo = $("speedInfo");
  const scene = $("speedScene"), frameTime = $("speedFrame");
  const visible = style => style?.enabled || style?.speed;
  let calibrating = false, corners = [], starts = [];

  function fetchSpeeds(style) {
    const old = speeds.get(style);
    if (old && old.hidden === style.hidden && old.tables === style.calibrations) return old;
    const state = {hidden:style.hidden, tables:style.calibrations};
    speeds.set(style, state);
    request("/api/ball/speed", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify(style)})
      .then(rows => { state.rows = rows; })
      .catch(err => { state.error = err.message; })
      .finally(() => {
        if (active?.trail === style) sync();
        draw(player.currentTime);
      });
    return state;
  }

  function syncSpeed(style, data) {
    showSpeed.checked = !!style.speed;
    showSpeed.disabled = $("speedTable").disabled = busy;
    const count = [data.start, ...(data.cuts || [])].filter(t =>
      style.calibrations?.some(c => c.start === t)).length;
    const state = style.speed && fetchSpeeds(style);
    speedInfo.textContent = state?.error || (state && !state.rows ? "Calculating…" :
      state?.rows?.length === 1 ? "No reliable readings. Check the calibration and tracking coverage." :
      (count ? count + "/" + (1+(data.cuts?.length || 0)) + " scenes calibrated" : "Mark four corners to start") +
      " · Estimated km/h · Best with a fixed side view");
  }

  function changeSpeed(enabled, tables) {
    if (!active.fullSource) pushClipUndo();
    active.trail.speed = enabled;
    if (tables) active.trail.calibrations = tables;
    saveState();
    if (active.fullSource) updateExportSourceControl();
    else renderClipsTable();
    refresh();
  }
  showSpeed.onchange = () => {
    if (showSpeed.checked && !active.trail.calibrations?.length) {
      showSpeed.checked = false;
      chooseArea(true);
    } else changeSpeed(showSpeed.checked);
  };
  $("speedTable").onclick = () => chooseArea(true);

  function selectScene(t) {
    const data = tracks.get(active.trail.key), i = scene.selectedIndex;
    const a = starts[i], b = starts[i+1] ?? data.end;
    corners = [...(active.trail.calibrations?.find(c => c.start === a)?.corners || [])];
    $("speedRemove").hidden = !corners.length;
    $("speedNext").hidden = i+1 >= starts.length;
    frameTime.min = a;
    frameTime.max = Math.max(a,b-.05);
    frameTime.value = t >= a && t < b ? t : (a+b)/2;
    help.textContent = "Reading source…";
    $("speedReset").disabled = true;
    video.currentTime = +frameTime.value;
    $("speedNext").disabled = $("trailApply").disabled = true;
  }
  scene.onchange = () => selectScene();
  frameTime.oninput = () => { video.currentTime = +frameTime.value; };
  $("speedReset").onclick = () => { corners = []; areaImage(); };

  function drawCorners(g,w,h) {
    g.lineWidth = 2;
    g.strokeStyle = "#d6ff4d";
    g.beginPath();
    for (const [x,y] of corners) g.lineTo(x*w,y*h);
    if (corners.length === 4) g.closePath();
    g.stroke();
    corners.forEach(([x,y],i) => {
      g.fillStyle = "#d6ff4d";
      g.beginPath();
      g.arc(x*w,y*h,8,0,Math.PI*2);
      g.fill();
      g.fillStyle = "#101a2e";
      g.font = "bold 12px Arial";
      g.textAlign = "center";
      g.fillText(i+1,x*w,y*h+4);
    });
    const valid = corners.length === 4 && [1,-1].some(sign =>
      corners.every(([x,y],i) => {
        const [u,v] = corners[(i+1)%4], [a,b] = corners[(i+2)%4];
        return sign*((u-x)*(b-v)-(v-y)*(a-u)) > .001;
      }));
    $("speedNext").disabled = $("trailApply").disabled = !valid;
    help.textContent = corners.length < 4 ? "Select corner " + (corners.length+1) + " of 4" :
      valid ? "Click again to start over." : "Invalid corners. Click again and follow the perimeter.";
  }

  const dialog = $("trailDialog"), image = $("trailImage"), help = $("trailHelp");
  const video = document.createElement("video");
  video.muted = true;
  let box, anchor;
  function areaImage() {
    const g = image.getContext("2d"), w=image.width, h=image.height;
    g.drawImage(video,0,0,w,h);
    if (calibrating) return drawCorners(g,w,h);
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
  function chooseArea(speed=false) {
    calibrating = speed;
    $("speedSetup").hidden = !speed;
    $("speedNext").hidden = true;
    $("areaInstructions").hidden = speed;
    $("trailDialogTitle").textContent = speed ? "Calibrate ball speed" : "Draw the playing area";
    $("trailApply").textContent = speed ? "Use table" : "Use area";
    if (speed) {
      player.pause();
      scene.disabled = frameTime.disabled = $("speedReset").disabled = true;
      $("speedRemove").hidden = true;
      const data = tracks.get(active.trail.key);
      starts = [data.start, ...(data.cuts || [])];
      scene.replaceChildren(...starts.map((t,i) => new Option(
        "Scene " + (i+1) + " · " + fmtClock(t) +
        (active.trail.calibrations?.some(c => c.start === t) ? " ✓" : ""), i)));
    }
    box = region;
    anchor = null;
    image.width = 960;
    help.textContent = "Reading source…";
    $("trailApply").disabled = true;
    video.onloadedmetadata = () => {
      image.height = Math.round(960*video.videoHeight/video.videoWidth);
      image.style.width = "min(80vw, 960px, " + (58*image.width/image.height) + "vh)";
      if (speed) {
        scene.disabled = frameTime.disabled = false;
        const t = currentVideo === active.video && player.currentTime >= active.start &&
          player.currentTime < active.end ? player.currentTime : active.start;
        scene.selectedIndex = starts.filter(s => s<=t+.0001).length-1;
        selectScene(t);
        return;
      }
      video.currentTime = (active.start+active.end)/2;
    };
    video.onseeked = () => {
      $("speedReset").disabled = false;
      help.textContent = "";
      areaImage();
    };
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
    if (calibrating) {
      if (corners.length === 4) corners = [];
      corners.push(pointer(e));
      areaImage();
      return;
    }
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
  function saveTable(remove=false) {
    const start = starts[scene.selectedIndex];
    const tables = (active.trail.calibrations || []).filter(c => c.start !== start);
    if (!remove) tables.push({start, corners});
    changeSpeed(tables.length > 0 && (!remove || active.trail.speed), tables);
  }
  $("speedNext").onclick = () => {
    saveTable();
    const option = scene.selectedOptions[0];
    if (!option.text.endsWith("✓")) option.text += " ✓";
    scene.selectedIndex++;
    selectScene();
  };
  $("speedRemove").onclick = () => { saveTable(true); dialog.close(); };
  $("trailApply").onclick = () => {
    if (calibrating) saveTable();
    else region = box;
    dialog.close();
  };
  $("trailDismiss").onclick = () => dialog.close();
  dialog.onclose = () => {
    video.onloadedmetadata = video.onseeked = video.onerror = null;
    video.removeAttribute("src");
    video.load();
    if (!calibrating && !region) mode.value="full";
    calibrating = false;
    sync();
  };
  $("trailArea").onclick = () => chooseArea();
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

  function drawSpeed(style, t, seg, box, dpr) {
    const rows = fetchSpeeds(style).rows;
    if (!rows) return;
    let lo = 0, hi = rows.length;
    while (lo < hi) {
      const mid = (lo+hi)>>1;
      if (rows[mid][0] <= t+.0001) lo = mid+1;
      else hi = mid;
    }
    const [,current,record] = rows[Math.max(0,lo-1)];
    let peak = record;
    // The edited output has one record across its clips, including replays.
    if (seg) {
      const count = seg.clipIdx + (seg.kind === "slow" ? 1 : 0);
      for (let i=0; i<count; i++) {
        const prior = clips[i].trail;
        if (!prior?.speed) continue;
        const best = fetchSpeeds(prior).rows?.at(-1)?.[2];
        if (best != null) peak = Math.max(peak ?? 0, best);
      }
    }
    const s = Math.min(box.w,box.h)/1080;
    ctx.save();
    ctx.scale(dpr,dpr);
    ctx.translate(box.x+box.w-496*s, box.y+32*s);
    ctx.scale(s,s);
    ctx.fillStyle = "rgba(8,13,16,.55)";
    ctx.fillRect(0,0,464,112);
    ctx.fillStyle = "rgba(255,255,255,.4)";
    ctx.fillRect(231,18,2,76);
    [current,peak].forEach((value,i) => {
      const x = 116+i*232;
      ctx.textAlign = "center";
      ctx.fillStyle = "#fff";
      ctx.font = "bold 21px Arial";
      ctx.fillText(i ? "FASTEST SPEED" : "CURRENT SPEED", x, 34);
      ctx.fillStyle = i ? "#d6ff4d" : "#fff";
      ctx.font = "bold 47px Arial";
      if (value == null) ctx.fillText("—", x, 87);
      else {
        const number = "≈"+value;
        const width = ctx.measureText(number).width;
        ctx.textAlign = "left";
        ctx.fillText(number, x-width/2-31, 87);
        ctx.font = "bold 23px Arial";
        ctx.fillText("km/h", x+width/2-24, 87);
      }
    });
    ctx.restore();
    painted = true;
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
    else if (visible(source?.trail) && contains(source)) clip = source;
    else if (clips.includes(preferred) && contains(preferred)) clip = preferred;
    else clip = clips.find(c=>visible(c.trail) && contains(c));
    const style = clip?.trail;
    if (!visible(style) || !contains(clip)) return;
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
    if (style.speed) drawSpeed(style, t, seg, seg ? canvasFitRect() || box : box, dpr);
    if (!style.enabled || (style.replay && seg?.kind !== "slow")) return;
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
    const overlap = .35*scale;
    ctx.strokeStyle = style.color;
    ctx.lineCap = "butt";
    ctx.lineWidth = style.width*scale;
    for (let i=Math.max(lo,1); i<points.length && points[i][0]<=t+.0001; i++) {
      const a=points[i-1], b=points[i];
      if (a[4] !== b[4] || style.hidden?.some(([s,e])=>s<=b[0] && a[0]<=e)) continue;
      const [x,y]=xy(a), [u,v]=xy(b);
      const length = Math.hypot(u-x,v-y);
      if (length <= .3*scale) continue;
      ctx.globalAlpha = Math.min(1,1-(t-b[0])*1000/style.ms)*style.opacity/100;
      ctx.beginPath();
      ctx.moveTo(x-(u-x)*overlap/length, y-(v-y)*overlap/length);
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
