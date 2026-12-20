/* MessMate Global Utilities: Theme Toggle, Toasts, Sidebar, Drawer, Confetti */

window.MessMate = (function () {
  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function showToast(message, type = "info", duration = 3800) {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }

    const icons = {
      success: "check-circle-2",
      danger: "alert-circle",
      warning: "alert-triangle",
      info: "sparkles",
    };

    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.innerHTML = `
      <i data-lucide="${icons[type] || "info"}" style="width:18px;height:18px;flex-shrink:0;margin-top:1px;"></i>
      <div style="flex:1;">${escapeHtml(message)}</div>
      <button type="button" aria-label="Dismiss" style="background:none;border:none;color:inherit;opacity:.6;cursor:pointer;padding:0;">✕</button>
    `;
    el.querySelector("button").addEventListener("click", () => el.remove());
    container.appendChild(el);
    if (window.lucide) window.lucide.createIcons({ attrs: {}, nameAttr: "data-lucide" });

    setTimeout(() => {
      el.style.transition = "opacity 220ms ease, transform 220ms ease";
      el.style.opacity = "0";
      el.style.transform = "translateY(8px)";
      setTimeout(() => el.remove(), 240);
    }, duration);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function initTheme() {
    const applyIcon = () => {
      const theme = document.documentElement.getAttribute("data-theme") || "dark";
      document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
        btn.setAttribute("title", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
        btn.innerHTML = `<i data-lucide="${theme === "dark" ? "sun" : "moon"}"></i>`;
      });
      if (window.lucide) window.lucide.createIcons();
    };

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") || "dark";
        const next = current === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("messmate-theme", next);
        applyIcon();
        window.dispatchEvent(new CustomEvent("messmate:theme-changed", { detail: { theme: next } }));
      });
    });

    applyIcon();
  }

  function initPasswordToggles() {
    document.querySelectorAll(".pw-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = btn.parentElement.querySelector("input");
        if (!input) return;
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.innerHTML = `<i data-lucide="${show ? "eye-off" : "eye"}" style="width:17px;height:17px;"></i>`;
        if (window.lucide) window.lucide.createIcons();
      });
    });
  }

  function initSidebarAndTabs() {
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebar-overlay");
    const menuBtn = document.getElementById("mobile-menu-btn");

    const closeSidebar = () => {
      sidebar?.classList.remove("open");
      overlay?.classList.remove("open");
    };

    menuBtn?.addEventListener("click", () => {
      sidebar?.classList.toggle("open");
      overlay?.classList.toggle("open");
    });
    overlay?.addEventListener("click", () => {
      closeSidebar();
      document.getElementById("notif-drawer")?.classList.remove("open");
    });

    // Tab switching
    const navButtons = document.querySelectorAll("[data-tab-target]");
    navButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-tab-target");
        navButtons.forEach((b) => b.classList.remove("active"));
        document.querySelectorAll(`[data-tab-target="${target}"]`).forEach((b) => b.classList.add("active"));
        document.querySelectorAll(".tab-pane").forEach((p) => {
          p.classList.toggle("active", p.id === `tab-${target}`);
        });
        const titleEl = document.getElementById("topbar-title");
        if (titleEl && btn.getAttribute("data-page-title")) {
          titleEl.textContent = btn.getAttribute("data-page-title");
        }
        closeSidebar();
        window.dispatchEvent(new CustomEvent("messmate:tab-changed", { detail: { tab: target } }));
      });
    });

    // Notification drawer
    const drawer = document.getElementById("notif-drawer");
    document.getElementById("open-notif-btn")?.addEventListener("click", () => {
      drawer?.classList.add("open");
      overlay?.classList.add("open");
    });
    document.getElementById("close-notif-btn")?.addEventListener("click", () => {
      drawer?.classList.remove("open");
      overlay?.classList.remove("open");
    });
  }

  function burstConfetti(originEl) {
    const colors = ["#7C5CFC", "#22D3EE", "#10B981", "#F59E0B", "#EC4899"];
    const rect = originEl ? originEl.getBoundingClientRect() : { left: window.innerWidth / 2, top: window.innerHeight / 2, width: 0, height: 0 };
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;

    for (let i = 0; i < 26; i++) {
      const p = document.createElement("span");
      p.className = "confetti-piece";
      p.style.left = `${cx}px`;
      p.style.top = `${cy}px`;
      p.style.background = colors[i % colors.length];
      const angle = (Math.PI * 2 * i) / 26 + (Math.random() - 0.5) * 0.4;
      const dist = 60 + Math.random() * 110;
      p.style.setProperty("--dx", `${Math.cos(angle) * dist}px`);
      p.style.setProperty("--dy", `${Math.sin(angle) * dist - 40}px`);
      document.body.appendChild(p);
      setTimeout(() => p.remove(), 1150);
    }
  }

  function starsText(rating) {
    const r = Math.max(0, Math.min(5, Number(rating) || 0));
    return "★".repeat(r) + "☆".repeat(5 - r);
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (window.lucide) window.lucide.createIcons();
    initTheme();
    initPasswordToggles();
    initSidebarAndTabs();

    // Render flashed Flask messages as sleek toasts
    const flashEl = document.getElementById("flask-flashes");
    if (flashEl) {
      try {
        const items = JSON.parse(flashEl.textContent || "[]");
        items.forEach(([cat, msg]) => showToast(msg, cat || "info"));
      } catch (_err) {
        // ignore parse errors
      }
    }
  });

  return {
    getCsrfToken,
    showToast,
    escapeHtml,
    burstConfetti,
    starsText,
  };
})();
