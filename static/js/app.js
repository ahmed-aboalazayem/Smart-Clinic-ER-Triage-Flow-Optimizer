/* Front-end logic for all pages. Data always comes from the Flask API (SQLite). */
const page = document.body.dataset.page;
const $ = (id) => document.getElementById(id);
let state = null;   // last data received from /api/state
let chart = null;

// Escape text typed by users before putting it into HTML.
const esc = (value) => String(value ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const badge = (key, label) => `<span class="priority priority-${key}">${esc(label)}</span>`;
const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const waitText = (minutes) => minutes === null ? "No doctor on duty" : `~${minutes} min`;
const STATUS = { waiting: "Waiting", in_treatment: "Being treated", completed: "Completed" };

function showMessage(text, type = "danger") {
  $("message").innerHTML = text ? `<div class="alert alert-${type}">${esc(text)}</div>` : "";
}

// Call the API. With a body it sends a POST, otherwise a GET.
async function api(url, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "The server could not complete the request.");
  return data;
}

// Run a button action, show any error, then reload the screen.
async function act(url, body, success) {
  try {
    await api(url, body);
    showMessage(success, "success");
  } catch (error) {
    showMessage(error.message);
  }
  await refresh();
}

async function refresh() {
  if (page === "register") return;
  try {
    state = await api("/api/state");
  } catch (error) {
    showMessage("Cannot reach the server. Is app.py still running?");
    return;
  }
  renderCriticalAlert();
  if (page === "dashboard") renderDashboard();
  if (page === "queue") renderQueue();
  if (page === "doctors") renderDoctors();
}

function renderCriticalAlert() {
  const box = $("critical-alert");
  if (!box) return;
  const critical = state.waiting.filter((p) => p.priority === "red");
  if (!critical.length) { box.innerHTML = ""; return; }
  const noDoctor = state.stats.available_doctors === 0
    ? " No doctor is marked available: escalate to medical staff immediately." : "";
  box.innerHTML = `<div class="alert alert-danger"><strong>Critical patient waiting:</strong>
    ${critical.map((p) => esc(p.name)).join(", ")}.${noDoctor}</div>`;
}

/* ---------- Dashboard ---------- */
function renderDashboard() {
  const s = state.stats;
  for (const key of ["total", "waiting", "critical", "treating"]) $(`stat-${key}`).textContent = s[key];
  $("stat-average_wait").textContent = s.average_wait === null ? "–" : `${s.average_wait} min`;

  const counts = ["red", "orange", "yellow", "green", "blue"].map((k) => s.by_priority[k]);
  if (chart) {
    chart.data.datasets[0].data = counts;
    chart.update();
  } else {
    chart = new Chart($("priority-chart"), {
      type: "bar",
      data: {
        labels: ["Red", "Orange", "Yellow", "Green", "Blue"],
        datasets: [{ label: "Patients", data: counts,
          backgroundColor: ["#c62828", "#ff9800", "#ffd600", "#2e7d32", "#1565c0"] }],
      },
      options: { maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    });
  }

  $("next-list").innerHTML = state.waiting.slice(0, 5).map((p) => `
    <li class="list-group-item px-0 d-flex justify-content-between align-items-center gap-2">
      <span>${esc(p.name)}<br><small class="text-secondary">${waitText(p.estimated_wait)}</small></span>
      ${badge(p.priority, p.priority_label)}</li>`).join("")
    || '<li class="list-group-item px-0 text-secondary">Nobody is waiting.</li>';
}

/* ---------- Queue ---------- */
function patientRow(p) {
  let action = "";
  if (p.status === "waiting") {
    const why = state.stats.available_doctors ? "A more urgent patient must be seen first" : "No doctor is available";
    action = `<button class="btn btn-sm btn-primary" data-action="assign" data-id="${p.id}"
      ${p.can_start ? "" : `disabled title="${why}"`}>Start treatment</button>`;
  } else if (p.status === "in_treatment") {
    action = `<button class="btn btn-sm btn-success" data-action="complete" data-id="${p.id}">Complete</button>`;
  }
  const doctor = p.doctor_name ? `<br><small class="text-secondary">${esc(p.doctor_name)}</small>` : "";
  return `<tr data-name="${esc(p.name)}">
    <td>${esc(p.name)}</td><td class="symptoms">${esc(p.symptoms)}</td>
    <td>${badge(p.priority, p.priority_label)}</td><td>${clock(p.arrival_time)}</td>
    <td>${p.status === "waiting" ? waitText(p.estimated_wait) : "–"}</td>
    <td>${STATUS[p.status]}${doctor}</td>
    <td class="text-nowrap">${action}
      <button class="btn btn-sm btn-outline-secondary" data-action="details" data-id="${p.id}">Details</button></td></tr>`;
}

function renderQueue() {
  for (const key of ["waiting", "treating", "completed"]) {
    $(`count-${key}`).textContent = state[key].length;
    $(`table-${key}`).innerHTML = state[key].map(patientRow).join("")
      || '<tr><td colspan="7" class="text-secondary">No patients.</td></tr>';
  }
}

const findPatient = (id) => [...state.waiting, ...state.treating, ...state.completed].find((p) => p.id === id);

function showDetails(p) {
  const rows = [
    ["Age / gender", `${p.age} / ${p.gender}`], ["Symptoms", p.symptoms], ["Pain level", `${p.pain_level}/10`],
    ["Temperature", `${p.temperature} °C`], ["Heart rate", `${p.heart_rate} bpm`], ["SpO2", `${p.spo2}%`],
    ["Arrived", new Date(p.arrival_time).toLocaleString()], ["Status", STATUS[p.status]],
    ["Doctor", p.doctor_name || "Not assigned"],
  ];
  const options = ["red", "orange", "yellow", "green", "blue"].map((k) =>
    `<option value="${k}" ${k === p.priority ? "selected" : ""}>${k[0].toUpperCase() + k.slice(1)}</option>`).join("");
  $("details-title").textContent = p.name;
  $("details-body").innerHTML = `
    <dl class="row">${rows.map(([k, v]) => `<dt class="col-4">${k}</dt><dd class="col-8">${esc(v)}</dd>`).join("")}</dl>
    <p class="mb-1">Suggested by the rules: ${badge(p.suggested_priority, p.suggested_label)}</p>
    <p>${esc(p.explanation)}</p>
    <p>Current priority: ${badge(p.priority, p.priority_label)}
      <span class="small">${p.reviewed ? "(reviewed by staff)" : "(not yet reviewed)"}</span></p>
    ${p.status === "completed" ? "" : `
    <div class="alert alert-warning small">Medical staff must review this result.</div>
    <label class="form-label" for="review-priority">Staff review: confirm or change priority</label>
    <div class="input-group"><select class="form-select" id="review-priority">${options}</select>
      <button class="btn btn-primary" id="review-save" data-id="${p.id}">Save review</button></div>`}`;
  bootstrap.Modal.getOrCreateInstance($("details-modal")).show();
}

function showAssign(p) {
  const free = state.doctors.filter((d) => d.available);
  $("assign-patient").innerHTML = `${esc(p.name)} ${badge(p.priority, p.priority_label)}`;
  $("assign-doctor").innerHTML = free.map((d) =>
    `<option value="${d.id}" ${d.id === p.suggested_doctor_id ? "selected" : ""}>
     ${esc(d.name)} - ${esc(d.specialty)}${d.id === p.suggested_doctor_id ? " (suggested)" : ""}</option>`).join("");
  $("assign-confirm").dataset.id = p.id;
  bootstrap.Modal.getOrCreateInstance($("assign-modal")).show();
}

const closeModal = (id) => bootstrap.Modal.getInstance($(id)).hide();

// One click handler for every button in the tables and pop-ups.
document.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button || button.disabled) return;
  const id = Number(button.dataset.id);
  if (button.dataset.action === "details") showDetails(findPatient(id));
  if (button.dataset.action === "assign") showAssign(findPatient(id));
  if (button.dataset.action === "complete") await act(`/api/patients/${id}/complete`, {}, "Treatment completed.");
  if (button.id === "assign-confirm") {
    button.disabled = true;
    const doctorId = Number($("assign-doctor").value);
    closeModal("assign-modal");
    await act(`/api/patients/${id}/start`, { doctor_id: doctorId }, "Treatment started.");
    button.disabled = false;
  }
  if (button.id === "review-save") {
    const priority = $("review-priority").value;
    closeModal("details-modal");
    await act(`/api/patients/${id}/review`, { priority }, "Staff review saved.");
  }
  if (button.dataset.action === "availability") {
    await act(`/api/doctors/${id}/availability`, { available: button.dataset.value === "true" }, "Availability updated.");
  }
});

/* ---------- Doctors ---------- */
function renderDoctors() {
  $("doctor-table").innerHTML = state.doctors.map((d) => `
    <tr data-name="${esc(d.name)}"><td>${esc(d.name)}</td><td>${esc(d.specialty)}</td>
      <td><span class="badge ${d.available ? "text-bg-success" : "text-bg-secondary"}">${d.available ? "Available" : "Busy"}</span></td>
      <td>${esc(d.current_patient || "–")}</td>
      <td><button class="btn btn-sm btn-outline-primary" data-action="availability" data-id="${d.id}"
        data-value="${!d.available}" ${d.current_patient ? 'disabled title="Complete the treatment first"' : ""}>
        Mark ${d.available ? "busy" : "available"}</button></td></tr>`).join("");
}

/* ---------- Registration ---------- */
function setupRegistration() {
  const form = $("register-form");
  const tick = () => { $("arrival").value = new Date().toLocaleString(); };
  tick();
  setInterval(tick, 1000);
  form.pain_level.addEventListener("input", () => { $("pain-value").textContent = form.pain_level.value; });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;   // prevents double registration
    const data = Object.fromEntries(new FormData(form));
    try {
      const r = await api("/api/patients", data);
      showMessage(`${data.name} was registered and added to the queue.`, "success");
      $("result").innerHTML = `<div class="card-body">
        <h2 class="h5">Suggested priority</h2>
        <p class="fs-5">${badge(r.priority, r.priority_label)}</p>
        <p>${esc(r.explanation)}</p>
        <p class="small text-secondary">${esc(r.engine)}</p>
        <div class="alert alert-warning">This suggestion must be reviewed by medical staff.</div>
        ${r.priority === "red" ? '<div class="alert alert-danger">Critical: alert medical staff now.</div>' : ""}
        <a class="btn btn-primary" href="/queue">Go to waiting queue</a></div>`;
      form.reset();
      $("pain-value").textContent = form.pain_level.value;
      tick();
      $("result").focus();
    } catch (error) {
      showMessage(error.message);
      window.scrollTo(0, 0);
    }
    button.disabled = false;
  });
}

if (page === "register") {
  setupRegistration();
} else {
  refresh();
  // Keep waiting times current (skipped while a pop-up is open).
  setInterval(() => { if (!document.querySelector(".modal.show")) refresh(); }, 30000);
}
