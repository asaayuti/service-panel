const state = {
  services: [],
  filter: "all",
  query: "",
  systemActions: false,
  updatedAt: null,
  pending: new Set(),
  loading: false,
};

const els = {
  userList: document.getElementById("user-list"),
  systemList: document.getElementById("system-list"),
  systemSection: document.getElementById("system-section"),
  systemNote: document.getElementById("system-note"),
  userCount: document.getElementById("user-count"),
  systemCount: document.getElementById("system-count"),
  statTotal: document.getElementById("stat-total"),
  statActive: document.getElementById("stat-active"),
  statEnabled: document.getElementById("stat-enabled"),
  updated: document.getElementById("updated"),
  refresh: document.getElementById("refresh"),
  search: document.getElementById("search"),
  filters: document.querySelector(".filters"),
  toast: document.getElementById("toast"),
};

let toastTimer = null;

function esc(value) {
  return String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function unitKey(service) {
  return `${service.scope}:${service.name}`;
}

function showToast(message, tone = "info") {
  els.toast.textContent = message;
  els.toast.className = `toast is-visible ${tone === "error" ? "is-error" : tone === "success" ? "is-success" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    els.toast.classList.remove("is-visible");
  }, tone === "error" ? 6500 : 3200);
}

function filtered(services) {
  const query = state.query.trim().toLowerCase();
  return services.filter((service) => {
    if (state.filter === "active" && !service.active) return false;
    if (state.filter === "inactive" && service.active) return false;
    if (state.filter === "autostart" && !service.enabled) return false;
    if (!query) return true;
    return service.name.toLowerCase().includes(query)
      || service.description.toLowerCase().includes(query);
  });
}

function renderRow(service) {
  const key = unitKey(service);
  const busy = state.pending.has(key);
  const canAct = Boolean(service.actions_enabled);
  const statusLabel = service.active ? "Aktif" : "Berhenti";
  const powerLabel = busy ? "Memproses…" : service.active ? "Hentikan" : "Aktifkan";
  const powerClass = service.active ? "btn-stop" : "btn-activate";
  const powerAction = service.active ? "down" : "up";

  let autostartControl;
  if (service.enableable && canAct) {
    autostartControl = `
      <label class="switch-wrap" title="${service.enabled ? "Autostart aktif — klik untuk melepas" : "Autostart mati — klik untuk mengaktifkan"}">
        <input class="switch-input" type="checkbox" data-role="autostart" data-scope="${esc(service.scope)}" data-name="${esc(service.name)}" ${service.enabled ? "checked" : ""} ${busy ? "disabled" : ""}>
        <span class="track" aria-hidden="true"></span>
        <span class="switch-label">Autostart</span>
      </label>`;
  } else {
    const label = service.enableable ? "Autostart" : "Tanpa autostart";
    autostartControl = `
      <span class="switch-fixed" title="${service.enableable ? "Butuh akses sudo" : "Unit static tidak mendukung enable"}">
        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"></rect><path d="M8 11V8a4 4 0 0 1 8 0v3"></path></svg>
        <span>${label}</span>
      </span>`;
  }

  const actionControl = canAct
    ? `<button class="btn ${powerClass}" type="button" data-action="${powerAction}" data-scope="${esc(service.scope)}" data-name="${esc(service.name)}" ${busy ? "disabled" : ""}>${powerLabel}</button>`
    : `<span class="readonly-note" title="Service sistem butuh sudo tanpa password">
        <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="9" rx="2"></rect><path d="M8 11V8a4 4 0 0 1 8 0v3"></path></svg>
        Butuh sudo
      </span>`;

  return `
    <article class="row ${busy ? "is-busy" : ""}" data-scope="${esc(service.scope)}" data-name="${esc(service.name)}">
      <div class="row-main">
        <span class="status-dot ${service.active ? "is-active" : ""}" aria-hidden="true"></span>
        <div class="row-text">
          <div class="unit-line">
            <h3 class="unit-name" title="${esc(service.name)}">${esc(service.name)}</h3>
            ${service.type === "timer" ? '<span class="type-badge">timer</span>' : ""}
          </div>
          <p class="desc" title="${esc(service.description)}">${esc(service.description)}</p>
        </div>
      </div>
      <div class="row-state">
        <span class="status-pill ${service.active ? "is-active" : ""}">${statusLabel}</span>
        ${autostartControl}
      </div>
      <div class="row-actions">${actionControl}</div>
    </article>`;
}

function renderList(container, services, emptyTitle, emptyBody) {
  if (!services.length) {
    container.innerHTML = `<div class="empty"><strong>${emptyTitle}</strong>${emptyBody}</div>`;
    return;
  }
  container.innerHTML = services.map(renderRow).join("");
}

function render() {
  const userServices = state.services.filter((service) => service.scope === "user");
  const systemServices = state.services.filter((service) => service.scope === "system");
  const shownUser = filtered(userServices);
  const shownSystem = filtered(systemServices);

  els.statTotal.textContent = state.services.length;
  els.statActive.textContent = state.services.filter((service) => service.active).length;
  els.statEnabled.textContent = state.services.filter((service) => service.enabled).length;

  els.userCount.textContent = shownUser.length === userServices.length
    ? String(userServices.length)
    : `${shownUser.length}/${userServices.length}`;
  els.systemCount.textContent = shownSystem.length === systemServices.length
    ? String(systemServices.length)
    : `${shownSystem.length}/${systemServices.length}`;

  const hasQuery = state.query.trim() !== "" || state.filter !== "all";
  renderList(
    els.userList,
    shownUser,
    hasQuery ? "Tidak ada yang cocok" : "Belum ada service buatanmu",
    hasQuery ? "Coba kata kunci atau filter lain." : `Letakkan unit di ~/.config/systemd/user/ lalu klik Segarkan.`
  );

  els.systemSection.hidden = systemServices.length === 0;
  if (systemServices.length) {
    els.systemNote.innerHTML = state.systemActions
      ? "Unit di <code>/etc/systemd/system/</code> — aksi sistem tersedia lewat sudo."
      : "Unit di <code>/etc/systemd/system/</code> — hanya bisa dilihat; butuh sudo tanpa password untuk mengubah.";
    renderList(
      els.systemList,
      shownSystem,
      hasQuery ? "Tidak ada yang cocok" : "Tidak ada service sistem buatanmu",
      hasQuery ? "Coba kata kunci atau filter lain." : ""
    );
  }

  if (state.updatedAt) {
    const time = new Date(state.updatedAt);
    els.updated.textContent = `Diperbarui ${time.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;
  }
}

async function fetchServices({ silent = false } = {}) {
  if (state.loading) return;
  state.loading = true;
  if (!silent) els.refresh.classList.add("is-spinning");
  try {
    const response = await fetch("/api/services", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    state.services = Array.isArray(data.services) ? data.services : [];
    state.systemActions = Boolean(data.system_actions);
    state.updatedAt = data.updated_at || new Date().toISOString();
    render();
  } catch (error) {
    if (!silent) showToast(`Gagal memuat daftar service: ${error.message}`, "error");
  } finally {
    state.loading = false;
    els.refresh.classList.remove("is-spinning");
  }
}

async function runAction(scope, name, action) {
  const key = `${scope}:${name}`;
  if (state.pending.has(key)) return;
  state.pending.add(key);
  render();
  try {
    const response = await fetch("/api/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scope, name, action }),
    });
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      data = { ok: false, message: `HTTP ${response.status}` };
    }
    if (!response.ok || !data.ok) {
      throw new Error(data.message || `HTTP ${response.status}`);
    }
    const doneLabel = {
      up: "diaktifkan",
      down: "dihentikan",
      enable: "autostart-nya diaktifkan",
      disable: "autostart-nya dilepas",
      start: "dijalankan",
      stop: "dihentikan",
    }[action] || "diperbarui";
    showToast(`${name} ${doneLabel}.`, "success");
  } catch (error) {
    showToast(error.message || "Aksi gagal.", "error");
  } finally {
    state.pending.delete(key);
    await fetchServices({ silent: true });
    render();
  }
}

els.refresh.addEventListener("click", () => fetchServices());

els.filters.addEventListener("click", (event) => {
  const button = event.target.closest(".filter");
  if (!button) return;
  state.filter = button.dataset.filter || "all";
  els.filters.querySelectorAll(".filter").forEach((item) => {
    const isActive = item === button;
    item.classList.toggle("is-active", isActive);
    item.setAttribute("aria-selected", isActive ? "true" : "false");
  });
  render();
});

els.search.addEventListener("input", () => {
  state.query = els.search.value;
  render();
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action][data-scope][data-name]");
  if (!button || button.disabled) return;
  runAction(button.dataset.scope, button.dataset.name, button.dataset.action);
});

document.addEventListener("change", (event) => {
  const input = event.target.closest('[data-role="autostart"]');
  if (!input) return;
  runAction(input.dataset.scope, input.dataset.name, input.checked ? "enable" : "disable");
});

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) fetchServices({ silent: true });
});

setInterval(() => {
  if (!document.hidden && state.pending.size === 0) fetchServices({ silent: true });
}, 15000);

fetchServices();
