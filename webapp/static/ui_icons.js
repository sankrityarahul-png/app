/* Minimal monochrome SVG line icons (Lucide-style 1.85px stroke) — zero emojis across UI. */
(function () {
  const PATHS = {
    video: '<rect x="2.5" y="5" width="13.5" height="14" rx="2.2"/><path d="m16 10 5.5-3.2v10.4L16 14"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16H6.5A2.5 2.5 0 0 0 4 21.5V5.5Z"/><path d="M8 7h8M8 11h5"/>',
    clipboard: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4.5V3h6v1.5M9 10h6M9 14h6M9 18h3"/>',
    layers: '<path d="m12 3 9 4.8-9 4.8-9-4.8L12 3Z"/><path d="m3 12.2 9 4.8 9-4.8M3 16.5l9 4.8 9-4.8"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5Z"/>',
    film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4M3 12h18"/>',
    tag: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V4h9l8.6 8.6a2 2 0 0 1 0 2.8Z"/><circle cx="8" cy="8.5" r="1.2"/>',
    camera: '<path d="M4 8a2 2 0 0 1 2-2h2l1.5-2h5L16 6h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8Z"/><circle cx="12" cy="12.5" r="3.2"/>',
    file: '<path d="M6 3h8l4 4v14a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 5 21V4.5A1.5 1.5 0 0 1 6.5 3Z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.8 10.6c.7.6 1.1 1.4 1.2 2.4h5.2c.1-1 .5-1.8 1.2-2.4A6 6 0 0 0 12 3Z"/>',
    upload: '<path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M4 16v2.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V16"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    shield: '<path d="M12 3 5 6v6c0 4.6 3.1 7.9 7 9 3.9-1.1 7-4.4 7-9V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
    card: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/>',
    phone: '<rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18.5h2"/>',
    bank: '<path d="M3 9.5 12 4l9 5.5H3ZM5 9.5v8M9.5 9.5v8M14.5 9.5v8M19 9.5v8M3 20h18"/>',
    zap: '<path d="M13 2.5 4.5 13h6.5L10.5 21.5 19.5 11H13l0-8.5Z"/>',
    repeat: '<path d="m17 3 3.5 3.5L17 10M4 11V9a2.5 2.5 0 0 1 2.5-2.5h14M7 21l-3.5-3.5L7 14M20 13v2a2.5 2.5 0 0 1-2.5 2.5h-14"/>',
    chart: '<path d="M4 19V5M4 19h16M8.5 15v-4M13 15V8M17.5 15v-6"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.5 1.5M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.5-1.5"/>',
    flame: '<path d="M12 3c.5 3.2-2.2 4.8-2.2 7.5a2.2 2.2 0 0 0 4.4 0c0-1.4-.7-2.6-.7-2.6 2.8 1.5 4.5 4 4.5 7A6 6 0 1 1 6 14.9C6 10 9.5 6.8 12 3Z"/>',
    scale: '<path d="M12 4v16M7 20h10M4 8h16M6 8l-2.5 5.5h5L6 8ZM18 8l-2.5 5.5h5L18 8Z"/>',
    alert: '<path d="M12 4 3 19h18L12 4Z"/><path d="M12 10v4M12 17h.01"/>',
    headphones: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13" width="3.5" height="6" rx="1.5"/><rect x="17.5" y="13" width="3.5" height="6" rx="1.5"/>',
    play: '<path d="m7 5 12 7-12 7V5Z"/>',
    pause: '<path d="M8 5v14M16 5v14"/>',
    award: '<circle cx="12" cy="9" r="5.5"/><path d="m9 14-1.5 7L12 18.5 16.5 21 15 14"/>',
    arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    user: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    compass: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5 5-2Z"/>',
    grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="1.2"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.2"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.2"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.2"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.8-3.8"/>',
    chevronDown: '<path d="m6 9 6 6 6-6"/>',
    bell: '<path d="M18 8a6 6 0 1 0-12 0c0 7-3 8-3 8h18s-3-1-3-8Z"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/>',
    star: '<path d="m12 3.2 2.7 5.5 6.1.9-4.4 4.3 1 6.1L12 17.1 6.6 20l1-6.1-4.4-4.3 6.1-.9L12 3.2Z"/>',
    home: '<path d="m3 10.5 9-7.5 9 7.5"/><path d="M5 9.5V20h14V9.5"/>',
  };

  window.uiIcon = function (name, cls = "") {
    const body = PATHS[name] || PATHS.file;
    return `<svg class="ui-ico ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  };

  window.hydrateIcons = function (root = document) {
    root.querySelectorAll("i[data-ico]").forEach((el) => {
      const name = el.dataset.ico;
      const cls = el.dataset.icoCls || "";
      el.outerHTML = window.uiIcon(name, cls);
    });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => window.hydrateIcons());
  } else {
    window.hydrateIcons();
  }
})();
