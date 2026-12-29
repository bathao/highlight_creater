// Editor export requests and progress UI. Editor state is read only on invocation.
const videoExport = (() => {
  let currentJobId = null;
  let busy = false;

  async function exportSingleClip(clip, includeSlowmo) {
    const clipVideo = clip.video || currentVideo;
    if (!clipVideo) {
      alert("Pick a source video first");
      return;
    }
    if (!(clip.end > clip.start)) {
      alert("Invalid clip");
      return;
    }
    await ensureAllAutoLevels();
    const idx = clips.findIndex(c => c.id === clip.id) + 1;
    const modeLabel = includeSlowmo ? "Real + Slow-mo" : "Real-speed";
    return submit("/api/export-clip", {
      video: clipVideo,
      start: clip.start,
      end: clip.end,
      include_slowmo: !!includeSlowmo,
      trail: clip.trail,
      slow_percent: parseInt(els.slowSlider.value, 10),
      label: `clip${idx}`,
      out_height: outHeight || 0,
      ...exportBrightness(clipVideo),
      crop: getCrop(clipVideo),
    }, `Exporting clip ${idx} (${modeLabel})…`);
  }

  async function exportFullSource() {
    const video = currentVideo;
    if (!video) { flashTopMessage("Pick a source video first"); return; }
    await ensureAllAutoLevels();
    if (video !== currentVideo) return;
    const b = getBrightness(video);
    const look = [b ? `brightness ${b > 0 ? "+" : ""}${b}%` : "", getCrop(video) ? "crop" : "",
                  sourceTrails[video]?.enabled ? "ball trail" : "",
                  sourceTrails[video]?.speed ? "ball speed" : ""]
      .filter(Boolean).join(" + ");
    const trim = getTrim(video);   // null = the whole video
    const what = trim
      ? `part ${fmtClock(trim.start)} → ${trim.end !== null ? fmtClock(trim.end) : "end"}`
      : "full source";
    return submit("/api/export-source", {
      video,
      out_height: outHeight || 0,
      ...exportBrightness(video),
      crop: getCrop(video),
      trail: sourceTrails[video],
      start: trim?.start ?? null,
      end: trim?.end ?? null,
    }, `Exporting ${what}${look ? ` (${look})` : ""}…`, baseName(video));
  }

  function chooseHighlightExport(info, trackingInfo, analyze = false) {
    const dialog = $("highlightExport");
    $("highlightExportTitle").textContent = analyze ? "Analyze & Export" : "Export highlight video";
    $("highlightExportInfo").textContent = info;
    $("highlightTrackInfo").textContent = trackingInfo;
    const full = dialog.querySelector('[value="full"]');
    const clean = dialog.querySelector('[value="clean"]');
    full.hidden = !analyze;
    clean.hidden = analyze;
    const first = analyze ? full : clean;
    dialog.returnValue = "";
    return new Promise(resolve => {
      dialog.addEventListener("close", () => {
        const choice = dialog.returnValue;
        resolve([first.value,"tracked","both"].includes(choice) ? choice : "cancel");
      }, {once:true});
      dialog.showModal();
      first.focus();
    });
  }

  function highlightTracking(choice, setup) {
    if (choice === "clean" || choice === "full") return undefined;
    const {color, width, opacity, ms} = setup?.ball_track || {};
    return {
      video: setup?.video, area: setup?.area, corners: setup?.corners,
      ball_track: {color, width, opacity, ms}, tracked_only: choice === "tracked",
    };
  }

  async function startRender() {
    if (!clips.length) return;
    // Validate clips
    for (const c of clips) {
      if (!(c.end > c.start)) {
        alert("Invalid clip — check Start/End.");
        return;
      }
      if (!c.video) {
        alert("An event has no source video — delete it and mark again.");
        return;
      }
    }
    const setup = rallySetup?.area && rallySetup.corners?.length === 4 &&
      clips.some(c => c.video === rallySetup.video) ? rallySetup : null;
    const choice = await chooseHighlightExport(
      `${clips.length} events · ${resShortLabel(outHeight)} · Current edit`,
      setup ? "BallTrack uses the area and table saved in Auto Rally." :
        "BallTrack uses the full frame for events without a saved trail.");
    if (choice === "cancel") return;
    await ensureAllAutoLevels();
    await submitHighlight({
      video: currentVideo || clips[0]?.video || "",
      clips: clips.map(c => ({
        start: c.start, end: c.end, slowmo: c.slowmo !== false, video: c.video,
        trail: choice !== "clean" ? c.trail : c.trail?.speed ? {...c.trail, enabled:false} : undefined,
        ...exportBrightness(c.video), crop: getCrop(c.video),
      })),
      rally_tracking: highlightTracking(choice, setup),
      slow_percent: parseInt(els.slowSlider.value, 10),
      intro_seconds: parseFloat(els.introSeconds.value || "0"),
      tournament: els.tournament.value,
      player1: els.player1.value,
      player2: els.player2.value,
      out_height: outHeight || 0,
      texts: textsPayload(),
      music: musicPayload(),
    });
  }

  function submitHighlight(body) {
    return submit("/api/render", body);
  }

  function showProgress(job) {
    els.progressFill.style.width = `${job.percent}%`;
    els.progressPct.textContent = `${job.percent.toFixed(1)}%`;
    els.progressStage.textContent = job.stage || job.status;
    els.progressMsg.textContent = job.message || "";
  }

  // One progress panel and one cancel button belong to exactly one editor export.
  async function submit(url, body, stage = "Initializing…", message = "") {
    if (busy) {
      flashTopMessage("An export is already running — wait or cancel it first");
      return;
    }
    busy = true;
    els.renderBtn.disabled = true;
    els.cancelBtn.disabled = true;
    els.progressBox.classList.remove("hidden");
    els.resultBox.classList.add("hidden");
    els.progressFill.style.background = "";
    showProgress({percent: 0, stage, message});
    if (url !== "/api/render") els.progressBox.scrollIntoView({block: "nearest"});
    try {
      const job = await jobs.submit(url, body);
      currentJobId = job.job_id;
      els.cancelBtn.disabled = false;
      const result = await jobs.watch(currentJobId, showProgress);
      if (result.status === "done") {
        showResult(result);
      } else if (result.status === "cancelled") {
        els.progressBox.classList.add("hidden");
        flashTopMessage("Export cancelled.");
      } else {
        throw new Error(result.error || result.message || "Render failed");
      }
    } catch (error) {
      els.progressStage.textContent = "Export failed";
      els.progressMsg.textContent = error.message || String(error);
      els.progressFill.style.background = "linear-gradient(90deg, #d83a3a 0%, #ff7a4a 100%)";
    } finally {
      busy = false;
      currentJobId = null;
      els.cancelBtn.disabled = true;
      refreshRenderSummary();
    }
  }

  function showResult(result) {
    els.progressBox.classList.add("hidden");
    els.resultBox.classList.remove("hidden");
    const files = new Set([result.output_file, result.tracked_highlight_file].filter(Boolean));
    els.resultFilename.replaceChildren(...Array.from(files, filename => {
      const line = document.createElement("code");
      line.textContent = filename;
      return line;
    }));
    $("resultTitle").textContent = result.tracked_highlight_file ? result.message : "Done";
  }

  async function openOutputFolder() {
    try {
      const res = await fetch("/api/open-folder/output", { method: "POST" });
      if (!res.ok) throw new Error(await res.text());
    } catch (e) {
      alert(`Cannot open folder: ${e.message || e}`);
    }
  }

  async function cancelRender() {
    const id = currentJobId;
    if (!id) return;
    els.cancelBtn.disabled = true;
    els.progressStage.textContent = "Cancelling…";
    try {
      await jobs.request("/api/job/" + id + "/cancel", {method: "POST"});
    } catch (error) {
      if (currentJobId !== id) return;
      els.cancelBtn.disabled = false;
      flashTopMessage("Could not cancel the export. Try again.");
    }
  }

  return {
    get busy() { return busy; },
    exportSingleClip, exportFullSource, startRender, cancelRender, openOutputFolder,
    chooseHighlightExport, highlightTracking, submitHighlight,
  };
})();
