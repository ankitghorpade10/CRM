/**
 * WorkPulse: Pure Vanilla JavaScript Application (ES6+)
 * Connects directly to the Python (Flask) REST API with MySQL backend
 */

let appState = {
  users: [],
  computedEmployees: [],
  tasks: [],
  taskEvents: [],
  currentUser: null,
  isSimulatingIdle: false,
};

let shiftTimerInterval = null;

// ==================== INITIALIZATION ====================

document.addEventListener("DOMContentLoaded", () => {
  initLucideIcons();
  startLiveClock();
  setupEventListeners();
  loadState().then(() => {
    // Start 60-second heartbeat ping loop
    startHeartbeatLoop();
    // Start 15-second background sync loop
    setInterval(loadState, 15000);
  });
});

function initLucideIcons() {
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

function startLiveClock() {
  const clockEl = document.getElementById("liveClock");
  setInterval(() => {
    const now = new Date();
    if (clockEl) {
      clockEl.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    }
  }, 1000);
}

// ==================== STATE MANAGEMENT ====================

async function loadState() {
  try {
    const res = await fetch("/api/state");
    if (!res.ok) throw new Error("Failed to fetch state");
    const data = await res.json();

    appState.users = data.users || [];
    appState.computedEmployees = data.computedEmployees || [];
    appState.tasks = data.tasks || [];
    appState.taskEvents = data.taskEvents || [];

    // Default to first employee if not set
    if (!appState.currentUser && appState.users.length > 0) {
      appState.currentUser = appState.users.find(u => u.role === "employee") || appState.users[0];
    }

    renderAll();
  } catch (err) {
    console.error("Error loading state from Python backend:", err);
  }
}

function renderAll() {
  renderPersonaHeader();
  renderEmployeeTab();
  renderManagerTab();
  renderReportsTab();
  initLucideIcons();
}

// ==================== PERSONA SWITCHER ====================

function renderPersonaHeader() {
  const user = appState.currentUser;
  if (!user) return;

  document.getElementById("currentAvatar").src = user.avatar || "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150";
  document.getElementById("currentName").textContent = user.name;
  document.getElementById("currentTitle").textContent = user.title;

  const listEl = document.getElementById("personaList");
  listEl.innerHTML = appState.users.map(u => `
    <div class="persona-item ${u.id === user.id ? 'active' : ''}" onclick="switchPersona('${u.id}')">
      <img src="${u.avatar}" class="avatar-sm" alt="${u.name}">
      <div>
        <div style="font-weight:600; font-size:0.8rem;">${u.name} ${u.role === 'manager' ? '<span class="badge badge-accent">Manager</span>' : ''}</div>
        <div style="font-size:0.7rem; color:#64748b;">${u.title}</div>
      </div>
    </div>
  `).join("");
}

window.switchPersona = function(userId) {
  const u = appState.users.find(x => x.id === userId);
  if (u) {
    appState.currentUser = u;
    document.getElementById("personaMenu").classList.add("hidden");
    renderAll();
    sendHeartbeat();
  }
};

// ==================== HEARTBEAT ENGINE ====================

function startHeartbeatLoop() {
  sendHeartbeat();
  setInterval(sendHeartbeat, 60000);
}

async function sendHeartbeat() {
  if (!appState.currentUser || appState.isSimulatingIdle) return;

  const activeTask = appState.tasks.find(
    t => t.assigned_to === appState.currentUser.id && t.status === "In Progress"
  );

  try {
    await fetch("/api/heartbeat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        userId: appState.currentUser.id,
        taskInProgressId: activeTask ? activeTask.id : null,
      }),
    });
  } catch (e) {
    console.warn("Heartbeat ping failed:", e);
  }
}

// ==================== TAB 1: EMPLOYEE VIEW ====================

function renderEmployeeTab() {
  const user = appState.currentUser;
  if (!user) return;

  const empState = appState.computedEmployees.find(e => e.user.id === user.id);
  const session = empState ? empState.activeSession : null;
  const activeTask = empState ? empState.activeTask : null;

  // Header info
  document.getElementById("empHeroAvatar").src = user.avatar;
  document.getElementById("empHeroName").textContent = user.name;
  document.getElementById("empHeroDept").textContent = user.department;
  document.getElementById("empHeroDetails").textContent = `${user.title} • Expected Shift: ${user.expected_start_time || '09:00'} - 17:30`;

  // Late badge
  const lateBadge = document.getElementById("empHeroLate");
  if (session && session.is_late) {
    lateBadge.classList.remove("hidden");
    lateBadge.textContent = `Late (+${session.late_minutes}m)`;
  } else {
    lateBadge.classList.add("hidden");
  }

  // Punch in/out buttons
  const punchInBtn = document.getElementById("punchInBtn");
  const activeSessionControls = document.getElementById("activeSessionControls");
  const breakBtn = document.getElementById("breakBtn");

  if (!session) {
    punchInBtn.classList.remove("hidden");
    activeSessionControls.classList.add("hidden");
  } else {
    punchInBtn.classList.add("hidden");
    activeSessionControls.classList.remove("hidden");

    if (empState.activeBreak) {
      breakBtn.className = "btn btn-warning";
      breakBtn.innerHTML = '<i data-lucide="coffee"></i> End Break';
      breakBtn.onclick = endBreak;
    } else {
      breakBtn.className = "btn btn-secondary";
      breakBtn.innerHTML = '<i data-lucide="coffee"></i> Take Break';
      breakBtn.onclick = startBreak;
    }
  }

  // Attendance metrics
  document.getElementById("empProductiveHours").textContent = `${empState ? empState.todayProductiveHours : 0.0}h`;
  document.getElementById("empBreakMinutes").textContent = `${empState ? empState.todayBreakMinutes : 0} min`;
  document.getElementById("empPunctuality").textContent = session ? (session.is_late ? `Late (${session.late_minutes}m)` : "On Time ✓") : "Offline";

  // Shift timer
  if (shiftTimerInterval) clearInterval(shiftTimerInterval);
  if (session && !session.logout_time) {
    const startMs = new Date(session.login_time).getTime();
    shiftTimerInterval = setInterval(() => {
      const diff = Math.max(0, Math.floor((Date.now() - startMs) / 1000));
      const h = String(Math.floor(diff / 3600)).padStart(2, "0");
      const m = String(Math.floor((diff % 3600) / 60)).padStart(2, "0");
      const s = String(diff % 60).padStart(2, "0");
      document.getElementById("shiftTimer").textContent = `${h}:${m}:${s}`;
    }, 1000);
  } else {
    document.getElementById("shiftTimer").textContent = "00:00:00";
  }

  // Active task spotlight
  const spotlightEl = document.getElementById("activeTaskContent");
  const badgeEl = document.getElementById("activeTaskBadge");

  if (activeTask) {
    badgeEl.classList.remove("hidden");
    spotlightEl.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:start; gap:16px;">
        <div>
          <span class="badge ${activeTask.priority === 'Critical' ? 'badge-danger' : 'badge-accent'}">${activeTask.priority} Priority</span>
          <h4 style="font-size:1.1rem; font-weight:700; margin-top:6px;">${activeTask.title}</h4>
          <p class="text-muted" style="font-size:0.85rem; margin-top:4px;">${activeTask.description || ''}</p>
        </div>
        <div style="display:flex; gap:8px;">
          <button class="btn btn-sm btn-secondary" onclick="pauseTask('${activeTask.id}')"><i data-lucide="pause"></i> Pause</button>
          <button class="btn btn-sm btn-success" onclick="completeTask('${activeTask.id}')"><i data-lucide="check"></i> Done</button>
        </div>
      </div>
      <div style="margin-top:16px;">
        <div style="display:flex; justify-content:space-between; font-size:0.75rem; color:#64748b; margin-bottom:4px;">
          <span>Progress</span>
          <span style="font-weight:700;">${activeTask.progress}%</span>
        </div>
        <input type="range" min="0" max="100" value="${activeTask.progress}" onchange="updateTaskProgress('${activeTask.id}', this.value)" style="width:100%;">
      </div>
    `;
  } else {
    badgeEl.classList.add("hidden");
    spotlightEl.innerHTML = `
      <div style="text-align:center; padding:24px; color:#64748b; font-size:0.85rem;">
        No task is currently marked "In Progress". Pick an assigned task below to start focus time.
      </div>
    `;
  }

  // My Tasks list
  const myTasks = appState.tasks.filter(t => t.assigned_to === user.id);
  const myTasksEl = document.getElementById("myTasksList");
  if (myTasks.length === 0) {
    myTasksEl.innerHTML = `<div style="text-align:center; padding:20px; color:#94a3b8;">No tasks assigned yet.</div>`;
  } else {
    myTasksEl.innerHTML = myTasks.map(t => `
      <div class="card" style="padding:14px; margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; align-items:start;">
          <div>
            <div style="display:flex; gap:6px; margin-bottom:4px;">
              <span class="badge ${t.priority === 'Critical' ? 'badge-danger' : 'badge-accent'}">${t.priority}</span>
              <span class="status-pill status-${t.status === 'In Progress' ? 'working' : (t.status === 'Blocked' ? 'break' : 'available')}">${t.status}</span>
            </div>
            <h4 style="font-weight:700; font-size:0.95rem;">${t.title}</h4>
            <p class="text-muted" style="font-size:0.8rem;">${t.description || ''}</p>
          </div>
          <div>
            ${t.status !== 'In Progress' && t.status !== 'Done' ? `
              <button class="btn btn-sm btn-primary" onclick="startTask('${t.id}')"><i data-lucide="play"></i> Start Work</button>
            ` : ''}
          </div>
        </div>
      </div>
    `).join("");
  }
}

// ==================== TAB 2: MANAGER VIEW ====================

function renderManagerTab() {
  const emps = appState.computedEmployees;
  if (!emps) return;

  const working = emps.filter(e => e.computedStatus === "Working").length;
  const onBreak = emps.filter(e => e.computedStatus === "On Break").length;
  const idle = emps.filter(e => e.computedStatus === "Idle").length;
  const available = emps.filter(e => e.computedStatus === "Available").length;
  const offline = emps.filter(e => e.computedStatus === "Offline").length;

  document.getElementById("kpiActiveCount").textContent = `${working + onBreak + idle + available} / ${emps.length}`;
  document.getElementById("kpiWorkingCount").textContent = `${working} working on tasks`;
  document.getElementById("kpiBreakCount").textContent = onBreak;
  document.getElementById("kpiIdleCount").textContent = `${idle} currently idle`;

  const totalProd = emps.reduce((acc, e) => acc + (e.todayProductiveHours || 0), 0);
  document.getElementById("kpiProductiveHours").textContent = `${Math.round(totalProd * 10) / 10}h`;

  const blocked = appState.tasks.filter(t => t.status === "Blocked").length;
  document.getElementById("kpiBlockedCount").textContent = blocked;

  // Counts on filter pills
  document.getElementById("countAll").textContent = emps.length;
  document.getElementById("countWorking").textContent = working;
  document.getElementById("countAvailable").textContent = available;
  document.getElementById("countBreak").textContent = onBreak;
  document.getElementById("countIdle").textContent = idle;
  document.getElementById("countOffline").textContent = offline;

  // Render cards
  const gridEl = document.getElementById("teamCardsGrid");
  gridEl.innerHTML = emps.map(emp => `
    <div class="team-card">
      <div class="team-card-header">
        <div class="team-member-info">
          <img src="${emp.user.avatar}" class="avatar-sm" alt="${emp.user.name}">
          <div>
            <div style="font-weight:700; font-size:0.9rem;">${emp.user.name}</div>
            <div style="font-size:0.75rem; color:#64748b;">${emp.user.title}</div>
          </div>
        </div>
        <span class="status-pill status-${emp.computedStatus === 'Working' ? 'working' : (emp.computedStatus === 'On Break' ? 'break' : (emp.computedStatus === 'Idle' ? 'idle' : 'available'))}">
          ${emp.computedStatus}
        </span>
      </div>
      <div class="team-card-focus">
        <strong>Current Focus:</strong> ${emp.activeTask ? emp.activeTask.title : (emp.computedStatus === 'On Break' ? 'Taking Break' : 'No active task')}
      </div>
      <div style="display:flex; justify-content:space-between; font-size:0.75rem; color:#64748b; border-top:1px solid #f1f5f9; padding-top:8px;">
        <span>Shift: ${emp.todayHours}h</span>
        <span>Productive: <strong class="text-success">${emp.todayProductiveHours}h</strong></span>
        <span>Breaks: ${emp.todayBreakMinutes}m</span>
      </div>
    </div>
  `).join("");
}

// ==================== TAB 4: REPORTS VIEW ====================

function renderReportsTab() {
  const tbody = document.getElementById("reportsTableBody");
  if (!tbody) return;

  tbody.innerHTML = appState.computedEmployees.map(e => `
    <tr>
      <td><strong>${e.user.name}</strong><br><span style="font-size:0.75rem; color:#64748b;">${e.user.department}</span></td>
      <td>${e.user.title}</td>
      <td><span class="status-pill status-${e.computedStatus === 'Working' ? 'working' : 'available'}">${e.computedStatus}</span></td>
      <td>${e.todayHours}h</td>
      <td><strong class="text-success">${e.todayProductiveHours}h</strong></td>
      <td>${e.todayBreakMinutes} min</td>
      <td>${e.todayIdleMinutes} min</td>
      <td>${e.activeTask ? e.activeTask.title : '<span style="color:#94a3b8;">None</span>'}</td>
    </tr>
  `).join("");
}

// ==================== ACTIONS ====================

document.getElementById("punchInBtn").onclick = async () => {
  if (!appState.currentUser) return;
  await fetch("/api/attendance/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userId: appState.currentUser.id }),
  });
  loadState();
};

document.getElementById("punchOutBtn").onclick = async () => {
  if (!appState.currentUser) return;
  await fetch("/api/attendance/logout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userId: appState.currentUser.id }),
  });
  loadState();
};

async function startBreak() {
  if (!appState.currentUser) return;
  await fetch("/api/attendance/break/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userId: appState.currentUser.id, type: "Coffee Break" }),
  });
  loadState();
}

async function endBreak() {
  if (!appState.currentUser) return;
  await fetch("/api/attendance/break/end", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ userId: appState.currentUser.id }),
  });
  loadState();
}

window.startTask = async function(taskId) {
  await fetch(`/api/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "In Progress" }),
  });
  loadState();
};

window.pauseTask = async function(taskId) {
  await fetch(`/api/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "To Do" }),
  });
  loadState();
};

window.completeTask = async function(taskId) {
  await fetch(`/api/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: "Done", progress: 100 }),
  });
  loadState();
};

window.updateTaskProgress = async function(taskId, val) {
  await fetch(`/api/tasks/${taskId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ progress: Number(val) }),
  });
};

// ==================== EVENT LISTENERS & MODALS ====================

function setupEventListeners() {
  // Navigation tabs
  document.querySelectorAll(".nav-tab").forEach(tab => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".nav-tab").forEach(t => t.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
      tab.classList.add("active");
      const target = document.getElementById(`tab-${tab.dataset.tab}`);
      if (target) target.classList.add("active");
    });
  });

  // Persona dropdown toggle
  const personaBtn = document.getElementById("personaDropdownBtn");
  const personaMenu = document.getElementById("personaMenu");
  personaBtn.onclick = (e) => {
    e.stopPropagation();
    personaMenu.classList.toggle("hidden");
  };
  document.addEventListener("click", () => personaMenu.classList.add("hidden"));

  // Idle Simulator toggle
  const toggleIdleBtn = document.getElementById("toggleIdleBtn");
  const heartbeatStatus = document.getElementById("heartbeatStatus");
  const heartbeatLabel = document.getElementById("heartbeatLabel");

  toggleIdleBtn.onclick = () => {
    appState.isSimulatingIdle = !appState.isSimulatingIdle;
    if (appState.isSimulatingIdle) {
      heartbeatStatus.classList.add("paused");
      heartbeatLabel.textContent = "Pings Paused (Simulated Idle)";
      toggleIdleBtn.textContent = "Resume Ping";
    } else {
      heartbeatStatus.classList.remove("paused");
      heartbeatLabel.textContent = "Heartbeat Active (60s)";
      toggleIdleBtn.textContent = "Simulate Idle";
      sendHeartbeat();
    }
  };

  // AI report trigger
  document.getElementById("generateAiReportBtn").onclick = async () => {
    const out = document.getElementById("aiSummaryOutput");
    out.innerHTML = `<div style="text-align:center; padding:30px;"><p>Synthesizing task logs and attendance velocity with Gemini...</p></div>`;
    try {
      const res = await fetch("/api/gemini/daily-summary", { method: "POST" });
      const data = await res.json();
      out.innerHTML = `
        <div style="background:#eef2ff; padding:14px; border-radius:10px; margin-bottom:14px;">
          <h4 style="color:#1e1b4b; font-weight:700;">${data.headline}</h4>
        </div>
        <p style="font-size:0.9rem; line-height:1.6; color:#334155; margin-bottom:16px;">${data.executiveSummary}</p>
        <div style="display:grid; grid-template-columns:1fr 1fr; gap:14px;">
          <div style="background:#f0fdf4; padding:12px; border-radius:8px; border:1px solid #bbf7d0;">
            <strong style="color:#166534; font-size:0.8rem; text-transform:uppercase;">Team Highlights:</strong>
            <ul style="font-size:0.8rem; margin-top:6px; padding-left:16px; color:#14532d;">
              ${(data.teamHighlights || []).map(h => `<li>${h}</li>`).join("")}
            </ul>
          </div>
          <div style="background:#fffbeb; padding:12px; border-radius:8px; border:1px solid #fde68a;">
            <strong style="color:#92400e; font-size:0.8rem; text-transform:uppercase;">Blockers & Actions:</strong>
            <ul style="font-size:0.8rem; margin-top:6px; padding-left:16px; color:#78350f;">
              ${(data.blockersAndRisks || []).map(b => `<li>${b}</li>`).join("")}
            </ul>
          </div>
        </div>
      `;
    } catch (e) {
      out.innerHTML = `<p class="text-danger">Failed to generate AI report.</p>`;
    }
  };

  // Task Modal setup
  const taskModal = document.getElementById("taskModal");
  const openNewTaskBtn = document.getElementById("openNewTaskBtn");
  const managerAssignTaskBtn = document.getElementById("managerAssignTaskBtn");
  const closeTaskModalBtn = document.getElementById("closeTaskModalBtn");
  const cancelTaskBtn = document.getElementById("cancelTaskBtn");

  const openModal = () => {
    const sel = document.getElementById("taskAssignee");
    sel.innerHTML = appState.users.map(u => `<option value="${u.id}">${u.name} (${u.department})</option>`).join("");
    taskModal.classList.remove("hidden");
  };

  if (openNewTaskBtn) openNewTaskBtn.onclick = openModal;
  if (managerAssignTaskBtn) managerAssignTaskBtn.onclick = openModal;
  closeTaskModalBtn.onclick = () => taskModal.classList.add("hidden");
  cancelTaskBtn.onclick = () => taskModal.classList.add("hidden");

  // Create Task form submit
  document.getElementById("createTaskForm").onsubmit = async (e) => {
    e.preventDefault();
    const title = document.getElementById("taskTitle").value;
    const desc = document.getElementById("taskDesc").value;
    const assignedTo = document.getElementById("taskAssignee").value;
    const priority = document.getElementById("taskPriority").value;
    const estHours = document.getElementById("taskEstHours").value;

    await fetch("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        description: desc,
        assignedTo,
        priority,
        estimatedHours: estHours,
      }),
    });

    taskModal.classList.add("hidden");
    loadState();
  };
}
