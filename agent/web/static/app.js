const api = (path, options) => fetch(path, options).then((r) => r.json());

let state = { projectId: null, rootPath: null, taskId: null };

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
    el.textContent = `Ollama not reachable. Default model configured: ${data.default_model}`;
    return;
  }
  const names = data.models.map((m) => m.name).join(", ") || "(none pulled yet)";
  el.textContent = `Default: ${data.default_model} | Available: ${names}`;
}

document.getElementById("open-project").addEventListener("click", async () => {
  const root_path = document.getElementById("root-path").value.trim();
  if (!root_path) return;
  const data = await api("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ root_path }),
  });
  if (data.project_id) {
    state.projectId = data.project_id;
    state.rootPath = data.root_path;
    document.getElementById("project-info").textContent =
      `Project #${data.project_id} — indexed ${data.files_indexed} files.`;
  } else {
    document.getElementById("project-info").textContent = JSON.stringify(data);
  }
});

document.getElementById("run-task").addEventListener("click", async () => {
  if (!state.projectId) {
    alert("Open a project first.");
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
  logEl.textContent = `Running task #${state.taskId}...\n`;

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
    .join("\n\n");
});

document.getElementById("cancel-task").addEventListener("click", async () => {
  if (!state.taskId) return;
  await api(`/api/tasks/${state.taskId}/cancel`, { method: "POST" });
});

refreshResources();
refreshModels();
setInterval(refreshResources, 5000);
