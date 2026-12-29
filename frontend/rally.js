// Auto Rally setup is independent of the active clip list and source trim.
window.autoRally = (() => {
  const dialog=$("rallyDialog"), open=$("rallyOpen"), start=$("rallyStart");
  const canvas=$("rallyCanvas"), ctx=canvas.getContext("2d"), seek=$("rallyTime");
  const help=$("rallyHelp"), run=$("rallyRun"), status=$("rallyStatus");
  const threshold=$("rallyThreshold"), highlightOnly=$("rallyHighlightOnly");
  const resultExport=$("rallyResultExport");
  const detection=$("rallySegmentation"), detectionKey="auto-rally-segmentation-v1";
  const skipLets=$("rallySkipLets"), skipKey="auto-rally-skip-lets-v1";
  const openAll=$("rallyOpenAll");
  // This preference applies to new analyses only. Re-export keeps the original cuts.
  detection.value=localStorage.getItem(detectionKey)==="classic" ? "classic" : "experimental";
  skipLets.checked=localStorage.getItem(skipKey)!=="false";
  skipLets.onchange=()=>localStorage.setItem(skipKey,String(skipLets.checked));
  function updateDetectionNote() {
    $("rallyLetOption").hidden=detection.value!=="experimental";
    $("rallyDetectionNote").textContent=detection.value==="experimental" ? "Review cuts carefully." : "Original rules.";
  }
  detection.onchange=()=>{
    localStorage.setItem(detectionKey,detection.value);
    updateDetectionNote();
    if (dialog.open) guide();
  };
  updateDetectionNote();
  const tools=[...$("rallyTools").querySelectorAll("[data-tool]")];
  const video=document.createElement("video");
  video.muted=true;
  const jobKey="auto-rally-job", draftKey="auto-rally-setup", quickKey="auto-rally-highlight-job";
  const startedKey="auto-rally-started";
  const snapshotKey="auto-rally-quick-project";
  let id=localStorage.getItem(jobKey), submitting=false, tool="area";
  let cfg, anchor, ghost, ready=false, duration=0, frame=1/50, setupContext;

  function refresh() {
    open.disabled=!!id || submitting || !currentVideo || pvMode || !(probeCache[currentVideo]?.duration>0);
  }
  function valid() {
    return ready && threshold.validity.valid && Number.isFinite(cfg.start) && cfg.start>=0 && cfg.start+.5<=duration &&
      cfg.setup_frame>=cfg.start && cfg.setup_frame<duration &&
      cfg.area && cfg.corners.length===4 && cfg.players.length!==1;
  }
  function measuredRallies() {
    return clips.filter(c=>c.video===cfg.video && Number.isFinite(c.rally?.duration));
  }
  function highlightClips(source,seconds) {
    return source.filter(c=>Number.isFinite(c.rally?.duration) && c.rally.duration>seconds);
  }
  function guide() {
    const count={area:cfg.area?1:0,corners:cfg.corners.length,players:cfg.players.length};
    for (const btn of tools) {
      const name=btn.dataset.tool;
      btn.setAttribute("aria-pressed",String(name===tool));
      btn.classList.toggle("marked",count[name]==={area:1,corners:4,players:2}[name]);
    }
    run.disabled=!valid() || submitting;
    const rallies=measuredRallies();
    const total=rallies.length, selected=highlightClips(rallies,threshold.valueAsNumber).length;
    highlightOnly.hidden=!total;
    highlightOnly.disabled=submitting || !threshold.validity.valid || !selected;
    $("rallyThresholdHint").textContent=!threshold.validity.valid ? "Enter zero or more seconds." :
      total ? `Current project · ${selected} of ${total} qualify by play time.` : "Play time excludes padding.";
    help.textContent=!ready ? "Reading frame…" :
      !Number.isFinite(cfg.start) || cfg.start<0 || cfg.start+.5>duration ? "Enter the game start as mm:ss or seconds." :
      cfg.setup_frame<cfg.start ? "Use a frame at or after game 1 start." :
      tool==="area" ? "Drag around the table and both players. Leave space for movement." :
      tool==="corners" && cfg.corners.length<4 ?
        "Click both ends of a long edge first, then continue around the table. "+count.corners+"/4" :
      cfg.players.length===1 ? "Frame the other player from head to feet, or clear Players for automatic assignment." :
      tool==="players" && cfg.players.length<2 ?
        "Optional · Frame each player from head to feet. Avoid including seated officials." :
      !cfg.area ? "Choose Area and drag around both players." :
      cfg.corners.length!==4 ? "Mark four tabletop corners, starting with a long edge." :
      cfg.players.length===2 && detection.value==="experimental" ?
        "Ready · Keep both players in their boxes on this frame to sample shirt colors." :
      "Ready · "+(cfg.players.length===2?"Two player zones selected.":"Players will be assigned automatically.");
  }
  function paint() {
    if (!ready) return;
    const w=canvas.width,h=canvas.height;
    ctx.drawImage(video,0,0,w,h);
    ctx.lineWidth=2;
    function box([l,t,r,b],colour) {
      ctx.strokeStyle=colour;
      ctx.strokeRect(l*w,t*h,(r-l)*w,(b-t)*h);
    }
    if (cfg.area) {
      const [l,t,r,b]=cfg.area;
      ctx.fillStyle="#03071288";
      ctx.beginPath();
      ctx.rect(0,0,w,h);
      ctx.rect(l*w,t*h,(r-l)*w,(b-t)*h);
      ctx.fill("evenodd");
      box(cfg.area,"#68ecdb");
    }
    for (const rect of cfg.players) box(rect,"#ffbc65");
    if (ghost) box(ghost,tool==="area"?"#68ecdb":"#ffbc65");
    ctx.strokeStyle="#d6ff4d";
    ctx.beginPath();
    for (const [x,y] of cfg.corners) ctx.lineTo(x*w,y*h);
    if (cfg.corners.length===4) ctx.closePath();
    ctx.stroke();
    cfg.corners.forEach(([x,y],i)=>{
      ctx.fillStyle="#d6ff4d";
      ctx.beginPath(); ctx.arc(x*w,y*h,9,0,Math.PI*2); ctx.fill();
      ctx.fillStyle="#0c1222"; ctx.font="bold 12px Arial"; ctx.textAlign="center";
      ctx.fillText(i+1,x*w,y*h+4);
    });
  }
  function saveDraft() {
    if (Number.isFinite(cfg.start)) localStorage.setItem(draftKey,JSON.stringify({...cfg,setupContext}));
  }
  function redraw() {
    guide();
    paint();
    saveDraft();
  }
  function at(time) {
    const t=Math.max(0,Math.min(time,duration-frame));
    cfg.setup_frame=t;
    seek.value=t;
    $("rallyClock").textContent=fmt(t);
    ready=false;
    guide();
    video.currentTime=t;
  }
  open.onclick=()=>{
    els.player.pause();
    const info=probeCache[currentVideo];
    duration=info.duration;
    frame=1/(info.fps||50);
    const now=Math.min(els.player.currentTime,duration-frame);
    let old;
    try { old=JSON.parse(localStorage.getItem(draftKey)); } catch {}
    // A cancelled run may have different settings from the loaded project.
    const loaded=rallySetup?.video===currentVideo ? rallySetup : null;
    setupContext=JSON.stringify(loaded);
    const saved=old?.video===currentVideo && old.setupContext===setupContext ? old : loaded;
    const trail=sourceTrails[currentVideo];
    const table=trail?.calibrations?.length===1 && trail.calibrations[0].start===0 ?
      trail.calibrations[0].corners : [];
    cfg={video:currentVideo,start:saved?.start??now,setup_frame:saved?.setup_frame??now,
         area:saved?.area||null,corners:[...(saved?.corners||table)],players:[...(saved?.players||[])],
         track_key:trail?.key||null,out_height:saved?.out_height??0,
         ball_track:saved?.ball_track??null,
         highlight_seconds:saved?.highlight_seconds??8};
    tool=cfg.area?"corners":"area";
    ready=false; anchor=ghost=null;
    $("rallyFile").textContent=baseName(currentVideo);
    $("rallyHeight").value=String(cfg.out_height);
    threshold.value=String(cfg.highlight_seconds);
    start.value=fmt(cfg.start);
    seek.max=duration;
    canvas.width=960;
    video.onloadedmetadata=()=>{
      canvas.height=Math.round(canvas.width*video.videoHeight/video.videoWidth);
      canvas.style.width="min(100%, "+(50*canvas.width/canvas.height)+"vh)";
      at(cfg.setup_frame);
    };
    video.onseeked=()=>{ ready=true; redraw(); };
    video.onerror=()=>{ help.textContent="Unable to decode the source video."; };
    video.src="/api/source-stream?path="+encodeURIComponent(currentVideo);
    guide();
    dialog.showModal();
    start.focus();
  };
  dialog.onclose=()=>{
    video.onloadedmetadata=video.onseeked=video.onerror=null;
    video.removeAttribute("src"); video.load();
  };
  dialog.onkeydown=e=>{
    if (e.key==="Enter" && e.target===start) { e.preventDefault(); start.blur(); }
  };
  $("rallyClose").onclick=()=>dialog.close();
  threshold.oninput=()=>{
    if (threshold.validity.valid) {
      cfg.highlight_seconds=threshold.valueAsNumber;
      saveDraft();
    }
    guide();
  };
  seek.oninput=()=>at(+seek.value);
  $("rallyPrev").onclick=()=>at(cfg.setup_frame-frame);
  $("rallyNext").onclick=()=>at(cfg.setup_frame+frame);
  $("rallyMark").onclick=()=>{ cfg.start=cfg.setup_frame; start.value=fmt(cfg.start); redraw(); };
  start.onchange=()=>{
    const val=start.value.trim();
    const s=/^(?:\d+:){0,2}\d+(?:\.\d+)?$/.test(val)?parseTime(val):NaN;
    cfg.start=s;
    if (Number.isFinite(s) && s+.5<=duration) {
      start.value=fmt(s);
      at(s);
    } else guide();
  };
  tools.forEach(btn=>btn.onclick=()=>{tool=btn.dataset.tool;guide();});
  $("rallyClear").onclick=()=>{ cfg[tool]=tool==="area"?null:[]; redraw(); };
  const position=e=>{
    const rect=canvas.getBoundingClientRect();
    return [(e.clientX-rect.left)/rect.width,(e.clientY-rect.top)/rect.height]
      .map(v=>Math.max(0,Math.min(1,v)));
  };
  canvas.onpointerdown=e=>{
    if (!ready || submitting || !e.isPrimary) return;
    if (tool==="corners") {
      if (cfg.corners.length===4) cfg.corners=[];
      cfg.corners.push(position(e));
      redraw(); return;
    }
    anchor=position(e); canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove=e=>{
    if (!anchor) return;
    const [x,y]=position(e),[a,b]=anchor;
    ghost=[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)];
    paint();
  };
  canvas.onpointercancel=()=>{anchor=ghost=null;paint();};
  canvas.onpointerup=e=>{
    if (!anchor) return;
    canvas.onpointermove(e);
    if (ghost[2]-ghost[0]>=.04 && ghost[3]-ghost[1]>=.04) {
      if (tool==="area") { cfg.area=ghost; tool="corners"; }
      else {
        if (cfg.players.length===2) cfg.players=[];
        cfg.players.push(ghost);
      }
    }
    anchor=ghost=null; redraw();
  };

  async function api(url,options) {
    const res=await fetch(url,options), data=await res.json();
    if (!res.ok) {
      const error=new Error(typeof data.detail==="string"?data.detail:"Check the Auto Rally settings.");
      error.status=res.status;
      throw error;
    }
    return data;
  }
  run.onclick=()=>submit(false);
  highlightOnly.onclick=()=>submit(true);
  async function submit(quick) {
    if (id || submitting) return;
    submitting=true;
    guide();
    let error;
    try {
      const segmentation=detection.value;
      const choice=await chooseHighlightExport(
        quick ? "Uses existing rally cuts. To change detection, choose Analyze & Export." :
          `${detection.selectedOptions[0].textContent} detection · Highlights include only rallies over ${threshold.valueAsNumber}s.`,
        "BallTrack uses the playing area and table marked in Auto Rally.", !quick);
      if (choice==="cancel" || !dialog.open) return;
      if (["tracked","both"].includes(choice) && (!cfg.area || cfg.corners.length!==4)) {
        throw new Error("Select the playing area and four table corners for BallTrack.");
      }
      if (brightnessAuto && !sourceMode[cfg.video]) {
        help.textContent="Measuring source brightness…";
        await ensureAutoLevel(cfg.video);
        if (!dialog.open) return;
        if (!sourceMode[cfg.video]) {
          throw new Error("Could not measure brightness. Use Auto on a visible frame or set the slider manually.");
        }
      }
      if (!threshold.validity.valid || (!quick && !valid())) return;
      const all=quick ? measuredRallies() : [];
      const chosen=highlightClips(all,threshold.valueAsNumber);
      if (quick && !chosen.length) return;
      cfg.out_height=+$("rallyHeight").value;
      cfg.highlight_seconds=threshold.valueAsNumber;
      const tracking=highlightTracking(choice,cfg);
      cfg.ball_track=tracking?.ball_track??null;
      const seconds=cfg.highlight_seconds;
      const stem=baseName(cfg.video).replace(/\.[^.]+$/,"").slice(0,32);
      const look=exportBrightness(cfg.video);
      const stats=sourceStats[cfg.video], mode=sourceMode[cfg.video];
      // Highlight-only renders don't create a server project. Keep the exact edit
      // used at submission, even if the user changes clips while it renders.
      const snapshot=quick ? {
        video:cfg.video, auto_rally:{...cfg,segmentation:rallySetup?.video===cfg.video ? rallySetup.segmentation : undefined},
        intro_seconds:0, slow_percent:50,
        brightness_all:brightnessAll, brightness_auto:brightnessAuto,
        source_stats:stats ? {[cfg.video]:stats} : {},
        source_modes:mode ? {[cfg.video]:mode} : {},
        clips:all.map(({video,start,end,rally})=>({video,start,end,rally,slowmo:false,...look}))
      } : null;
      const payload=quick ? {
        video:cfg.video, out_height:cfg.out_height, intro_seconds:0,
        tournament:`Highlight_over_${String(seconds).replace(".","p")}s_${stem}`,
        rally_tracking:tracking,
        clips:chosen.map(({start,end})=>({start,end,slowmo:false,...look}))
      } : {
        ...cfg, segmentation, skip_lets:segmentation==="experimental" && skipLets.checked,
        output_mode:choice, look:{...look,brightness_all:brightnessAll,brightness_auto:brightnessAuto,
                      frame_stats:stats,source_mode:mode}
      };
      const data=await api(quick?"/api/render":"/api/auto-rally",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify(payload)});
      id=data.job_id;
      localStorage.setItem(startedKey,String(Date.now()));
      localStorage.setItem(jobKey,id);
      if (quick) {
        localStorage.setItem(quickKey,id);
        snapshot.name=`Rally_${stem.replace(/[^a-zA-Z0-9_-]/g,"_")}_${id}`;
        try { sessionStorage.setItem(snapshotKey,JSON.stringify(snapshot)); } catch {}
        if (rallySetup?.video===cfg.video) {
          rallySetup.highlight_seconds=seconds;
          if (tracking) {
            rallySetup.area=cfg.area;
            rallySetup.corners=cfg.corners;
            rallySetup.ball_track=cfg.ball_track;
          }
          setupContext=JSON.stringify(rallySetup);
          saveState();
        }
      }
      saveDraft();
      dialog.close(); watch(snapshot);
    } catch(err) {
      error=err.message;
    } finally {
      submitting=false;
      if (dialog.open) {
        guide();
        if (error) help.textContent=error;
      }
      refresh();
    }
  }
  $("rallyCancel").onclick=async()=>{
    if (!id) return;
    try { await api("/api/job/"+id+"/cancel",{method:"POST"}); }
    catch(err) { status.textContent=err.message; }
  };
  const openFolder=$("rallyOpenFolder");
  openFolder.addEventListener("click",openOutputFolder);

  let displayedProject=null;
  function clearProjects() {
    displayedProject=null;
    resultExport.hidden=true;
    resultExport.onclick=null;
    $("rallyProjects").hidden=true;
    $("rallyLoad").onclick=$("rallyLoadHighlight").onclick=openAll.onclick=null;
    if (!id) $("rallyJob").hidden=true;
  }
  function showProjects(name,total,selected,snapshot=null,fresh=false,recovery=null) {
    if (displayedProject && displayedProject!==name) $("rallyJob").hidden=true;
    displayedProject=name;
    $("rallyFullCount").textContent=total;
    $("rallyHighlightCount").textContent=selected;
    $("rallyLoad").onclick=()=>loadProject(name,{snapshot});
    openAll.hidden=!(recovery?.project && recovery.count>0);
    $("rallyLetCount").textContent=openAll.hidden ? "" : "+"+recovery.count;
    openAll.onclick=openAll.hidden ? null : ()=>loadProject(recovery.project);
    const highlight=$("rallyLoadHighlight");
    highlight.disabled=!selected;
    highlight.title=selected ? "Open the qualifying rallies as a separate edit" : "No rallies exceed the selected play time";
    highlight.onclick=()=>loadProject(name,{highlightOnly:true,snapshot});
    // A completed analysis has not replaced the current edit. Export its
    // measured selection directly until the user opens a project in the editor.
    resultExport.hidden=!fresh || !selected;
    resultExport.onclick=async()=>{
      if (renderBusy) return;
      const choice=await chooseHighlightExport(
        `${selected} qualifying rallies · Auto Rally result`,
        "BallTrack uses the saved Auto Rally playing area and table.");
      if (choice==="cancel") return;
      try {
        const project=snapshot || await api("/api/projects/"+encodeURIComponent(name));
        const setup=project.auto_rally, seconds=setup.highlight_seconds??8;
        const stem=baseName(setup.video).replace(/\.[^.]+$/,"").slice(0,32);
        const chosen=highlightClips(project.clips,seconds);
        await submitHighlight({
          video:setup.video, out_height:setup.out_height||0, intro_seconds:0,
          tournament:`Highlight_over_${String(seconds).replace(".","p")}s_${stem}`,
          rally_tracking:highlightTracking(choice,setup),
          clips:chosen.map(({start,end,brightness,color})=>({start,end,brightness,color,slowmo:false})),
        });
      } catch(err) { status.textContent=err.message; }
    };
    $("rallyProjects").hidden=false;
  }
  function projectChoices(project,snapshot=null) {
    if (!project.name?.startsWith("Rally_") || !project.auto_rally || !project.clips?.length) {
      clearProjects();
      return [];
    }
    // Match the original export, even if the dialog threshold has since changed.
    const selected=highlightClips(project.clips,project.auto_rally.highlight_seconds??8);
    if (!id) showProjects(project.name,project.clips.length,selected.length,snapshot,false,project.auto_rally.let_recovery);
    return selected;
  }

  function startTimer() {
    const started=Number(localStorage.getItem(startedKey)) || Date.now();
    const remaining=$("rallyRemaining");
    let baseline=null, lastPercent=0, finishAt=0;
    function tick() {
      const now=Date.now();
      $("rallyElapsed").textContent=fmtClock(Math.floor((now-started)/1000));
      remaining.textContent=finishAt>now ? `~${fmtClock(Math.ceil((finishAt-now)/1000))} left` : "Estimating…";
    }
    remaining.hidden=false;
    tick();
    const timer=setInterval(tick,1000);
    return {
      update(phase,percent) {
        const now=Date.now();
        // Measure export separately: cached analysis can jump ahead in seconds.
        if (!baseline || phase!==baseline.phase || percent<lastPercent) {
          baseline={phase,percent,time:now};
          finishAt=0;
        } else if (percent>lastPercent) {
          // Only update the projected finish on real progress, not identical polls.
          const elapsed=now-baseline.time;
          if (elapsed>=5000) finishAt=now+elapsed*(100-percent)/(percent-baseline.percent);
        }
        lastPercent=percent;
        tick();
      },
      stop() {
        clearInterval(timer);
        tick();
        remaining.hidden=true;
        localStorage.removeItem(startedKey);
      }
    };
  }

  function watch(snapshot=null) {
    const quick=localStorage.getItem(quickKey)===id;
    if (quick && !snapshot) {
      try {
        const saved=JSON.parse(sessionStorage.getItem(snapshotKey));
        if (saved?.name.endsWith("_"+id)) snapshot=saved;
      } catch {}
    }
    const timer=startTimer();
    $("rallyJob").hidden=false;
    openFolder.hidden=true;
    clearProjects();
    $("rallyCancel").hidden=$("rallyProgressRow").hidden=false;
    $("rallyProgress").value=0;
    $("rallyPercent").textContent="0%";
    status.textContent=quick?"Exporting Highlight…":"Starting Auto Rally…";
    async function poll() {
      let result;
      try { result=await api("/api/job/"+id); }
      catch(err) {
        if (err.status!==404) {
          status.textContent="Reconnecting…";
          setTimeout(poll,2500); return;
        }
        result={status:"error",message:"Job no longer active. Reopen Auto Rally to resume the scan."};
      }
      const percent=result.percent||0;
      $("rallyProgress").value=percent;
      $("rallyPercent").textContent=percent.toFixed(1)+"%";
      status.textContent=quick && result.status==="done" && !result.tracked_highlight_file ? "Highlight exported" :
        result.error||result.message||result.stage;
      if (!["cancelled","done","error"].includes(result.status)) {
        timer.update(quick && !["tracking","tracked_export"].includes(result.stage) ? "export" : result.stage,percent);
        setTimeout(poll,1000); return;
      }
      timer.stop();
      id=null; localStorage.removeItem(jobKey); localStorage.removeItem(quickKey);
      refresh();
      $("rallyCancel").hidden=$("rallyProgressRow").hidden=true;
      openFolder.hidden=!(result.output_file || result.highlight_file || result.tracked_highlight_file);
      if (result.rally_project) {
        showProjects(result.rally_project,result.rally_count,result.highlight_count,null,true,result.let_recovery);
        await loadProjectList();
      } else if (quick && snapshot) {
        try { sessionStorage.removeItem(snapshotKey); } catch {}
        if (result.status==="done" || result.output_file) {
          const selected=highlightClips(snapshot.clips,snapshot.auto_rally.highlight_seconds);
          showProjects(snapshot.name,snapshot.clips.length,selected.length,snapshot,true);
        }
      }
    }
    poll();
  }
  refresh();
  if (id) watch();
  return {refresh,clearProjects,projectChoices};
})();
