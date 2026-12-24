const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let state = {}, stream = null;

async function api(url, opt) {
  const r = await fetch(url, opt);
  const j = await r.json().catch(() => ({ok:false, error:"Server error"}));
  if (!r.ok && j.ok !== false) j.ok = false;
  return j;
}
const post = (u, b) => api(u, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(b)});
function say(el, text, kind="") { el.className = "msg " + kind; el.textContent = text; }

/* ---------- tabs ---------- */
function openTab(id) {
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === id));
  $$(".panel").forEach(p => p.classList.toggle("active", p.id === id));
  if (id === "t3") loadResults();
  if (id !== "t2") stopCam();
}
$$(".tab").forEach(t => t.onclick = () => openTab(t.dataset.tab));

/* ---------- status ---------- */
async function refresh() {
  state = await api("/api/status");
  const bar = $("#statusbar");
  const mode = state.mode === "custom" ? `Custom DB${state.file ? ": " + esc(state.file) + " (" + state.rows + " rows)" : " (no file yet)"}`
             : state.mode === "real" ? "Real-world mode" : "No database chosen";
  bar.innerHTML = `<span class="pill ${state.mode ? "ok" : ""}">${mode}</span>` +
    `<span class="pill ${state.yolo ? "ok" : ""}">${state.yolo ? "YOLO plate model" : "No YOLO weights - fallback detector"}</span>`;
  $$(".choice").forEach(c => c.classList.toggle("sel", c.querySelector("input").value === state.mode));
  $("#custom-box").hidden = state.mode !== "custom";
  $("#real-box").hidden = state.mode !== "real";
  $("#real-msg").textContent = state.real_api
    ? "A licensed provider is configured (VEHICLE_API_URL). Detected plates from any state will be looked up through it."
    : "Any state's plate will be detected and decoded (state + RTO). No provider is configured, so owner / vehicle details will show as unavailable. Set VEHICLE_API_URL (README) or switch to Custom database.";
  const b = $("#badge"); b.hidden = !state.results; b.textContent = state.results;
}

/* ---------- tab 1 ---------- */
$$("input[name=mode]").forEach(r => r.onchange = async () => { await post("/api/db/mode", {mode:r.value}); refresh(); });
$("#btn-upload").onclick = async () => {
  const f = $("#dbfile").files[0];
  if (!f) return say($("#db-msg"), "Choose a file first.", "warn");
  const fd = new FormData(); fd.append("file", f);
  const j = await api("/api/db/upload", {method:"POST", body:fd});
  if (!j.ok) return say($("#db-msg"), j.error, "bad");
  $("#colsel").innerHTML = j.columns.map(c => `<option ${c === j.guess ? "selected" : ""}>${esc(c)}</option>`).join("");
  $("#preview").innerHTML = "<tr>" + j.columns.map(c => `<th>${esc(c)}</th>`).join("") + "</tr>" +
    j.preview.map(r => "<tr>" + r.map(v => `<td>${esc(v)}</td>`).join("") + "</tr>").join("");
  $("#mapper").hidden = false;
  say($("#db-msg"), `Read ${j.rows} rows. Confirm the plate column, then click Load database.`, "ok");
};
$("#btn-load").onclick = async () => {
  const j = await post("/api/db/load", {column:$("#colsel").value});
  if (!j.ok) return say($("#db-msg"), j.error, "bad");
  say($("#db-msg"), `Database loaded: ${j.plates} unique plates. Go to tab 2.`, "ok"); refresh();
};
$("#btn-sample").onclick = async () => {
  const j = await post("/api/db/use-sample", {});
  say($("#db-msg"), j.ok ? `Sample database loaded (${j.rows} fictional KA51 vehicles).` : j.error, j.ok ? "ok" : "bad"); refresh();
};

/* ---------- tab 2 ---------- */
$$(".segbtn").forEach(b => b.onclick = () => {
  $$(".segbtn").forEach(x => x.classList.toggle("active", x === b));
  $("#src-upload").hidden = b.dataset.src !== "upload";
  $("#src-camera").hidden = b.dataset.src !== "camera";
  if (b.dataset.src !== "camera") stopCam();
});
const drop = $("#drop"), imgfile = $("#imgfile");
drop.onclick = () => imgfile.click();
drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); processFiles([...e.dataTransfer.files]); };
imgfile.onchange = () => { processFiles([...imgfile.files]); imgfile.value = ""; };

async function processFiles(files) {
  for (const f of files.filter(f => f.type.startsWith("image/"))) await sendImage(f, f.name);
}
async function sendImage(blob, name) {
  const row = document.createElement("div"); row.className = "qi";
  row.innerHTML = `<span>${esc(name)}</span><span>Detecting…</span>`; $("#queue").prepend(row);
  const fd = new FormData(); fd.append("image", blob, name);
  const j = await api("/api/detect", {method:"POST", body:fd});
  const st = row.lastChild;
  if (!j.ok) { st.textContent = "Failed"; return say($("#det-msg"), j.error, "bad"); }
  const n = j.result.detections.length;
  st.innerHTML = n ? `${n} plate${n > 1 ? "s" : ""} found · <a href="#" class="link">view</a>` : "No plate found";
  const a = st.querySelector("a"); if (a) a.onclick = e => { e.preventDefault(); openTab("t3"); openResult(j.result); };
  say($("#det-msg"), n ? `Done. Open tab 3 to view the processed image and details.` : "No Indian plate could be read. Try a sharper, front-facing photo.", n ? "ok" : "warn");
  refresh();
}
async function startCam() {
  try {
    stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment", width:{ideal:1920}}});
    $("#video").srcObject = stream; $("#btn-snap").disabled = false; $("#btn-cam").textContent = "Stop camera";
  } catch (e) { say($("#det-msg"), "Camera unavailable: " + e.message + ". Allow camera permission in the browser.", "bad"); }
}
function stopCam() {
  if (stream) stream.getTracks().forEach(t => t.stop());
  stream = null; $("#video").srcObject = null; $("#btn-snap").disabled = true; $("#btn-cam").textContent = "Start camera";
}
$("#btn-cam").onclick = () => stream ? stopCam() : startCam();
$("#btn-snap").onclick = () => {
  const v = $("#video"), c = $("#canvas");
  c.width = v.videoWidth; c.height = v.videoHeight; c.getContext("2d").drawImage(v, 0, 0);
  c.toBlob(b => sendImage(b, "camera-" + new Date().toLocaleTimeString() + ".jpg"), "image/jpeg", 0.92);
};

/* ---------- tab 3 ---------- */
let cache = [];
async function loadResults() {
  cache = await api("/api/results");
  const g = $("#gallery");
  $("#empty").hidden = cache.length > 0;
  g.innerHTML = cache.map((r, i) => `<button class="thumb" data-i="${i}">
    <img src="${r.marked}" alt="Processed image">
    <div class="cap"><b>${r.detections.map(d => esc(d.formatted)).join(" · ") || "No plate"}</b><br>
    <span class="muted">${esc(r.source)} · ${r.time}</span></div></button>`).join("");
  $$(".thumb").forEach(t => t.onclick = () => openResult(cache[t.dataset.i]));
}
$("#btn-clear").onclick = async () => { await api("/api/results", {method:"DELETE"}); loadResults(); refresh(); };

function rows(obj) {
  const e = Object.entries(obj || {}); if (!e.length) return "";
  return `<div class="tablewrap"><table>${e.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")}</table></div>`;
}
function openResult(r) {
  const body = r.detections.map(d => {
    const L = d.lookup || {}, rec = (L.records || []);
    const tag = L.match === "exact" ? `<span class="tag">Exact match</span>`
      : L.match === "approximate" ? `<span class="tag warn">Approximate match</span>`
      : L.match === "api" ? `<span class="tag">Provider record</span>` : `<span class="tag bad">No record</span>`;
    return `<div class="det">
      <span class="plate">${esc(d.formatted)}</span>${tag}
      <div class="muted">OCR confidence ${(d.ocr_conf * 100).toFixed(0)}% · raw read “${esc(d.raw)}”</div>
      <div class="cols">
        <div><h3>Owner &amp; vehicle details</h3>
          ${rec.length ? rec.map(x => rows(x)).join("") : `<p class="muted">${esc(L.note) || "No details available."}</p>`}
          ${rec.length && L.note ? `<p class="msg warn">${esc(L.note)}</p>` : ""}</div>
        <div><h3>Plate information</h3>${rows(L.decoded)}
          <img src="${d.crop}" alt="Plate crop" style="max-width:100%;margin-top:8px;border-radius:6px;border:1px solid var(--line)"></div>
      </div></div>`;
  }).join("") || `<p class="muted">No plate was detected in this image.</p>`;
  $("#modal-body").innerHTML = `<h2>Result</h2>
    <p class="muted">${esc(r.source)} · ${r.seconds}s · ${esc(r.engine.detector)} + ${esc(r.engine.ocr)}</p>
    <img class="big" src="${r.marked}" alt="Image with detected plate marked in green">${body}`;
  $("#modal").hidden = false;
}
const closeModal = () => $("#modal").hidden = true;
$("#modal-x").onclick = closeModal;
$("#modal").onclick = e => { if (e.target.id === "modal") closeModal(); };
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

refresh();
