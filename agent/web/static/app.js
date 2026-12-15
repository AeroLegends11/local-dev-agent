const api = (path, options) => fetch(path, options).then((r) => r.json());

let state = { projectId: null, rootPath: null, taskId: null };

function showWizard() {
  document.getElementById("setup-wizard").classList.remove("hidden");
}
function hideWizard() {
  document.getElementById("setup-wizard").classList.add("hidden");
  document.getElementById("main-app").classList.remove("hidden");
}

async function refreshResources() {
  const data = await api("/api/resources");
  const gpu = data.gpu?.available
    ? `${data.gpu.name} (${data.gpu.vram_free_mb}/${data.gpu.vram_total_mb} MB free)`
    : "No GPU detected";
  const cpu = data.cpu_percent != null ? `${data.cpu_percent.toFixed(0)}% CPU` : "";
  const ram = data.ram_percent != null ? `${data.ram_percent.toFixed(0)}% RAM` : "";
  document.getElementById("resource-bar").textContent = `${gpu} · ${cpu} · ${ram}`;
}

async function refreshModels() {
  const data = await api("/api/models");
  const el = document.getElementById("model-info");
  if (!data.available) {
    el.textContent = `AI engine not reachable yet. Click "Setup" above to finish setup. Planned model: ${data.default_model}`;
    return;
  }
  const names = data.models.map((m) => m.name).join(", ") || "(none installed yet)";
  el.textContent = `Using: ${data.default_model} | Installed: ${names}`;
}

function renderModelChoices(setup) {
  const container = document.getElementById("model-choices");
  container.innerHTML = "";
  for (const choice of setup.curated_models) {
    const isRecommended = choice.tag === setup.recommendation.model;
    const installed = setup.pulled_models.includes(choice.tag);
    const row = document.createElement("div");
    row.className = "model-choice" + (isRecommended ? " recommended" : "");
    row.innerHTML = `
      <div>
        <div><strong>${choice.tag}</strong>${isRecommended ? " ⭐ recommended for your PC" : ""}</div>
        <div class="muted">${choice.label} · ~${choice.approx_download_gb}GB download</div>
      </div>
      <div></div>
    `;
    const actionCell = row.querySelector("div:last-child");
    if (installed) {
      const useBtn = document.createElement("button");
      useBtn.textContent = setup.current_default_model === choice.tag ? "Selected" : "Use this model";
      useBtn.className = "secondary";
      useBtn.disabled = setup.current_default_model === choice.tag;
      useBtn.addEventListener("click", async () => {
        await api("/api/models/select", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ tag: choice.tag }),
        });
        await refreshSetup();
        await refreshModels();
      });
      actionCell.appendChild(useBtn);
    } else {
      const installBtn = document.createElement("button");
      installBtn.textContent = "Download & install";
      installBtn.className = "primary";
      installBtn.addEventListener("click", () => startModelPull(choice.tag));
      actionCell.appendChild(installBtn);
    }
    container.appendChild(row);
  }
}

async function startModelPull(tag) {
  await api("/api/models/pull", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tag }),
  });
  document.getElementById("pull-progress").classList.remove("hidden");
  const logEl = document.getElementById("pull-log");

  const poll = async () => {
    const status = await api(`/api/models/pull/status?tag=${encodeURIComponent(tag)}`);
    logEl.textContent = (status.log_tail || []).join("\n");
    if (status.status === "running") {
      setTimeout(poll, 1500);
    } else if (status.status === "done") {
      logEl.textContent += "\n\nDone! Selecting this model...";
      await api("/api/models/select", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tag }),
      });
      await refreshSetup();
      await refreshModels();
    } else if (status.status === "error") {
      logEl.textContent += `\n\nError: ${status.error}`;
    }
  };
  poll();
}

async function refreshSetup() {
  const setup = await api("/api/setup/status");

  const ollamaEl = document.getElementById("ollama-status");
  if (!setup.ollama_installed) {
    ollamaEl.textContent = "❌ Not detected. Please install it (see link below).";
  } else if (!setup.ollama_running) {
    ollamaEl.textContent = "⚠️ Installed but not running yet. Start the Ollama app, then check again.";
  } else {
    ollamaEl.textContent = "✅ Ollama is running.";
  }

  const gpuNote = setup.gpu.available
    ? `Detected GPU: ${setup.gpu.name} (${setup.gpu.vram_total_mb}MB VRAM). ${setup.recommendation.note}`
    : `No GPU detected. ${setup.recommendation.note}`;
  document.getElementById("hardware-note").textContent = gpuNote;

  renderModelChoices(setup);

  const closeBtn = document.getElementById("close-wizard");
  if (setup.ready_to_chat) {
    closeBtn.classList.remove("hidden");
  } else {
    closeBtn.classList.add("hidden");
  }
  return setup;
}

document.getElementById("recheck-ollama").addEventListener("click", refreshSetup);
document.getElementById("open-setup").addEventListener("click", () => {
  showWizard();
  refreshSetup();
});
document.getElementById("close-wizard").addEventListener("click", hideWizard);

async function refreshRouting() {
  const data = await api("/api/routing/status");
  const choicesEl = document.getElementById("routing-mode-choices");
  const dashEl = document.getElementById("routing-dashboard");
  const zeroCostControls = document.getElementById("routing-zero-cost-controls");

  if (!data.enabled) {
    choicesEl.innerHTML = `<p class="muted">Routing is currently off — the agent is using your local model only (Private mode). To enable it, set <code>provider: routing</code> in config.yaml.</p>`;
    dashEl.textContent = "";
    zeroCostControls.classList.add("hidden");
    return;
  }

  choicesEl.innerHTML = "";
  for (const mode of data.available_modes) {
    const row = document.createElement("label");
    row.style.display = "block";
    row.style.marginBottom = "6px";
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "routing-mode";
    input.value = mode;
    input.checked = mode === data.mode;
    input.addEventListener("change", async () => {
      await api("/api/routing/mode", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode }),
      });
      await refreshRouting();
    });
    row.appendChild(input);
    row.append(" " + (data.mode_descriptions[mode] || mode));
    choicesEl.appendChild(row);
  }

  const activeModel = data.active_model ? `${data.active_provider}:${data.active_model}` : "(none yet)";
  dashEl.innerHTML = `
    Active model: <strong>${activeModel}</strong><br/>
    Free models discovered: ${data.free_models_count} · Paid models discovered: ${data.paid_models_count}<br/>
    Total cost so far: <strong>$${(data.total_cost_usd || 0).toFixed(4)}</strong>
    ${data.zero_cost_mode ? "(zero-cost mode is ON — this should always read $0.0000)" : "⚠️ zero-cost mode is OFF"}
  `;

  if (data.mode === "paid_performance") {
    zeroCostControls.classList.remove("hidden");
    const toggle = document.getElementById("zero-cost-toggle");
    toggle.checked = data.zero_cost_mode;
    toggle.onchange = async () => {
      const turnOff = !toggle.checked;
      if (turnOff && !confirm("This can allow billable API requests to a paid model. Are you sure?")) {
        toggle.checked = true;
        return;
      }
      await api("/api/routing/zero-cost", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ zero_cost_mode: !turnOff, paid_authorized: turnOff }),
      });
      await refreshRouting();
    };
  } else {
    zeroCostControls.classList.add("hidden");
  }
}

async function openProject(rootPath, infoElId) {
  if (!rootPath) return;
  const data = await api("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ root_path: rootPath }),
  });
  const infoEl = document.getElementById(infoElId);
  if (data.project_id) {
    state.projectId = data.project_id;
    state.rootPath = data.root_path;
    const msg = `✅ Opened "${data.name}" — indexed ${data.files_indexed} files.`;
    infoEl.textContent = msg;
    document.getElementById("project-info").textContent = msg;
  } else {
    infoEl.textContent = `Could not open that folder: ${data.detail || JSON.stringify(data)}`;
  }
}

document.getElementById("open-project-wizard").addEventListener("click", () => {
  openProject(document.getElementById("root-path-wizard").value.trim(), "project-info-wizard");
});

document.getElementById("run-task").addEventListener("click", async () => {
  if (!state.projectId) {
    alert('Please finish Setup and pick a project folder first (click "Setup" above).');
    showWizard();
    return;
  }
  const title = document.getElementById("task-title").value || "Untitled task";
  const goal = document.getElementById("task-goal").value;
  const autoApprove = document.getElementById("auto-approve").checked;

  const created = await api("/api/tasks", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: state.projectId, root_path: state.rootPath, title }),
  });
  state.taskId = created.task_id;

  const logEl = document.getElementById("log-output");
  logEl.textContent = `Working on task #${state.taskId}...\n`;

  const result = await api("/api/tasks/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      task_id: state.taskId,
      root_path: state.rootPath,
      goal,
      auto_approve_destructive: autoApprove,
    }),
  });

  logEl.textContent = (result.log || [])
    .map((entry) => `[step ${entry.step_index}] ${entry.action}: ${entry.detail}`)
    .join("\n\n") || "No steps were taken.";
});

document.getElementById("cancel-task").addEventListener("click", async () => {
  if (!state.taskId) return;
  await api(`/api/tasks/${state.taskId}/cancel`, { method: "POST" });
});

(async function init() {
  refreshResources();
  refreshModels();
  refreshRouting();
  setInterval(refreshResources, 5000);
  setInterval(refreshRouting, 10000);
  const setup = await refreshSetup();
  if (setup.ready_to_chat) {
    hideWizard();
  } else {
    showWizard();
  }
})();
