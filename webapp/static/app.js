const state = {
  activeView: "home",
  activeTab: "image",
  targetSeconds: 60,
  imageFile: null,
  questionSourceId: null,
  config: null,
  authConfig: { google_enabled: false, google_client_id: "" },
  user: null,
  plansData: null,
  billingCycle: "yearly",
  authMode: "login",
  entryAuthMode: "signup",
  pendingBuyPlan: null,
  pendingDemoOrder: null,
  toastTimer: null,
  yearsByExam: {},
  topicsCatalog: [],
  currentJobId: null,
  currentSpec: null,
  pollTimer: null,
  indexTimer: null,
  rawMode: false,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

async function fetchJson(url, opts = {}) {
  const res = await fetch(url, { credentials: "same-origin", ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function showMsg(elId, text, isErr = false) {
  const el = $(elId);
  if (!el) return showToast(text, isErr);
  el.textContent = text;
  el.classList.remove("hidden", "err");
  if (isErr) el.classList.add("err");
}

function showToast(text, isErr = false, ms = 4500) {
  const t = $("appToast");
  if (!t) return;
  t.textContent = text;
  t.classList.remove("hidden", "err");
  if (isErr) t.classList.add("err");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => t.classList.add("hidden"), ms);
}

function switchView(name) {
  if (!name || !$(`view-${name}`)) return;
  state.activeView = name;
  const resourceViews = new Set(["hub", "imp", "pyq", "qgen", "library"]);
  document.querySelectorAll(".main-nav .nav-btn[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  const resBtn = $("btnNavResources");
  if (resBtn) resBtn.classList.toggle("active", resourceViews.has(name));
  const resMenu = $("navResourcesMenu");
  if (resMenu) resMenu.classList.add("hidden");
  if (resBtn) resBtn.setAttribute("aria-expanded", "false");
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
  if (name === "home" && window.loadPricingRoadmap) { window.loadPricingRoadmap(); }
  if (name === "pyq") { loadArchive(); loadPyqQuestions(); }
  if (name === "hub" && window.loadStudyHub) { window.loadStudyHub(); }
  if (name === "imp" && window.loadImpGuides) { window.loadImpGuides(); }
  if (name === "mock" && window.loadMockHub) { window.loadMockHub(); }
  if (name === "qgen") { refreshGenTopics(); loadGeneratedBank(); }
  if (name === "library") { loadLibrary(); }
  if (name === "pricing") { loadPlans(); loadBillingHistory(); if (window.loadPricingRoadmap) window.loadPricingRoadmap(); }
}

// ---------- AUTHENTICATION, PLANS & RAZORPAY ----------

function openAuthModal(mode = "login", notice = "") {
  state.authMode = mode;
  $("authModal").classList.remove("hidden");
  $("authTabLogin").classList.toggle("active", mode === "login");
  $("authTabSignup").classList.toggle("active", mode === "signup");
  $("authNameWrap").classList.toggle("hidden", mode !== "signup");
  $("authExtraWrap").classList.toggle("hidden", mode !== "signup");
  $("authModalTitle").textContent = mode === "signup" ? "Create Your Free Account" : "Sign In to StudyVideo";
  $("authSubmitBtn").textContent = mode === "signup" ? "Create Free Account" : "Sign In";
  if ($("btnGoogleLabel")) $("btnGoogleLabel").textContent = mode === "signup" ? "Sign up with Google" : "Sign in with Google";
  if ($("googleSetupNote")) $("googleSetupNote").classList.add("hidden");
  renderGoogleButtons();
  if (notice) showMsg("authMessage", notice);
  else $("authMessage").classList.add("hidden");
}

let _gsiInitializedFor = "";
function renderGoogleButtons() {
  const cfg = state.authConfig || {};
  const enabled = Boolean(cfg.google_enabled && cfg.google_client_id && window.google && window.google.accounts && window.google.accounts.id);
  const modalHost = $("googleSignInHost");
  const modalFallback = $("btnGoogleFallback");
  const guestHost = $("guestGoogleHost");
  const guestFallback = $("btnGuestGoogleFallback");

  if (!enabled) {
    if (modalHost) { modalHost.classList.add("hidden"); modalHost.innerHTML = ""; }
    if (modalFallback) modalFallback.classList.remove("hidden");
    if (guestHost) { guestHost.classList.add("hidden"); guestHost.innerHTML = ""; }
    if (guestFallback) guestFallback.classList.remove("hidden");
    return;
  }

  if (_gsiInitializedFor !== cfg.google_client_id) {
    window.google.accounts.id.initialize({
      client_id: cfg.google_client_id,
      callback: handleGoogleCredential,
      auto_select: false,
      cancel_on_tap_outside: true,
    });
    _gsiInitializedFor = cfg.google_client_id;
  }

  if (modalHost) {
    modalHost.innerHTML = "";
    window.google.accounts.id.renderButton(modalHost, {
      theme: "outline",
      size: "large",
      shape: "rectangular",
      text: state.authMode === "signup" ? "signup_with" : "signin_with",
      width: 340,
      logo_alignment: "center",
    });
    modalHost.classList.remove("hidden");
    if (modalFallback) modalFallback.classList.add("hidden");
  }

  if (guestHost && !state.user) {
    guestHost.innerHTML = "";
    window.google.accounts.id.renderButton(guestHost, {
      theme: "outline",
      size: "medium",
      shape: "pill",
      text: "continue_with",
      width: 210,
    });
    guestHost.classList.remove("hidden");
    if (guestFallback) guestFallback.classList.add("hidden");
  }
}

async function loadAuthConfig() {
  try {
    state.authConfig = await fetchJson("/api/auth/config");
  } catch {
    state.authConfig = { google_enabled: false, google_client_id: "" };
  }
  renderGoogleButtons();
  // Retry briefly if GIS async script finishes slightly after DOM init
  if (state.authConfig.google_enabled && !(window.google && window.google.accounts && window.google.accounts.id)) {
    let tries = 0;
    const timer = setInterval(() => {
      tries += 1;
      if (window.google && window.google.accounts && window.google.accounts.id) {
        clearInterval(timer);
        renderGoogleButtons();
      } else if (tries >= 20) {
        clearInterval(timer);
      }
    }, 250);
  }
}

async function handleGoogleCredential(response) {
  if (!response || !response.credential) return showToast("Google sign-in was cancelled.", true);
  try {
    const res = await fetchJson("/api/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        credential: response.credential,
        exam_target: ($("authExam") && $("authExam").value) || "JEE",
      }),
    });
    state.user = res.user;
    updateAuthUI();
    $("authModal").classList.add("hidden");
    const msg = res.is_new
      ? `Account created with Google. Welcome, ${res.user.name}.`
      : `Signed in with Google as ${res.user.name}.`;
    showToast(msg);
    if (state.pendingBuyPlan) {
      const targetPlan = state.pendingBuyPlan;
      state.pendingBuyPlan = null;
      switchView("pricing");
      await loadBillingHistory();
      renderPlans();
      setTimeout(() => startCheckout(targetPlan), 150);
    } else if (state.activeView === "pricing") {
      loadBillingHistory();
      renderPlans();
    }
  } catch (e) {
    showMsg("authMessage", e.message, true);
    showToast(e.message, true);
  }
}

function onGoogleFallbackClick(fromGuestBar = false) {
  const cfg = state.authConfig || {};
  if (cfg.google_enabled && window.google && window.google.accounts && window.google.accounts.id) {
    renderGoogleButtons();
    window.google.accounts.id.prompt();
    return;
  }
  if (fromGuestBar) openAuthModal(state.authMode || "signin");
  const note = $("googleSetupNote");
  if (note) {
    note.innerHTML = `<b>Google Sign-In setup needed:</b> Add your Google OAuth Web Client ID (<code>GOOGLE_CLIENT_ID</code>) with authorized JavaScript origin <code>${escapeHtml(window.location.origin)}</code>. You can continue instantly with email below.`;
    note.classList.remove("hidden");
  }
}

function updateAuthUI() {
  const u = state.user;
  $("authGuestBar").classList.toggle("hidden", Boolean(u));
  $("authUserBar").classList.toggle("hidden", !u);
  const gqb = $("guestQuickBar");
  if (gqb) gqb.classList.toggle("hidden", Boolean(u));
  const dealsBtn = $("btnOpenDeals");
  if (dealsBtn) dealsBtn.classList.toggle("hidden", Boolean(u && u.is_unlimited));
  if (u) {
    const av = $("userAvatar");
    if (u.avatar_url && /^https:\/\//i.test(u.avatar_url)) {
      av.innerHTML = `<img src="${escapeHtml(u.avatar_url)}" alt="" class="user-avatar-img" referrerpolicy="no-referrer" />`;
    } else {
      av.textContent = (u.name || "S").trim().charAt(0).toUpperCase();
    }
    $("userName").textContent = u.name || u.email;
    $("userPlanTag").textContent = u.is_unlimited
      ? "UNLIMITED • Full access"
      : `${String(u.plan_name || "FREE").toUpperCase()} • ${u.videos_used_month}/${u.videos_limit} explainers`;
  } else {
    renderGoogleButtons();
  }
  if (state.plansData) {
    renderPlans();
    renderEntryDeals();
  }
}

function openEntryDealModal(force = false) {
  const modal = $("entryDealModal");
  if (!modal) return;
  if (!force && state.user && state.user.plan && state.user.plan !== "free") return;
  if (state.plansData) renderEntryDeals();
  modal.classList.remove("hidden");
  sessionStorage.setItem("sv_entry_deal_seen", "1");
}

function closeEntryDealModal() {
  const modal = $("entryDealModal");
  if (modal) modal.classList.add("hidden");
}

function syncCycleToggles() {
  document.querySelectorAll(".cycle-btn[data-cycle]").forEach((b) => {
    b.classList.toggle("active", b.dataset.cycle === state.billingCycle);
  });
}

function dealStats(p) {
  const full = Number(p.annual_full_inr || (p.monthly_inr * 12));
  const save = Number(p.annual_savings_inr || Math.max(0, full - p.yearly_inr));
  const pct = Number(p.annual_discount_pct || (full > 0 ? Math.round((save / full) * 100) : 0));
  const effMo = Number(p.effective_monthly_inr || Math.round((p.yearly_inr || 0) / 12));
  return { full, save, pct, effMo };
}

function renderEntryDeals() {
  const data = state.plansData;
  if (!data) return;
  const yearly = state.billingCycle === "yearly";
  const paid = (data.plans || []).filter((p) => p.id !== "free");
  syncCycleToggles();

  const modalGrid = $("dealModalPlanGrid");
  if (modalGrid) {
    modalGrid.innerHTML = paid.map((p) => {
      const ds = dealStats(p);
      const price = yearly ? p.yearly_inr : p.monthly_inr;
      const topTag = p.popular
        ? `<span class="deal-popular-pill">MOST POPULAR</span>`
        : (yearly && ds.pct > 0 ? `<span class="deal-save-tag">${ds.pct}% OFF</span>` : "");
      return `
        <div class="deal-pkg-card ${p.popular ? "featured" : ""}">
          <div class="deal-pkg-top">
            <strong>${escapeHtml(p.name)}</strong>
            ${topTag}
          </div>
          <div class="deal-pkg-tagline">${escapeHtml(p.tagline)}</div>
          <div class="deal-pkg-price-row">
            <span class="deal-amt">₹${price.toLocaleString("en-IN")}</span>
            <span class="deal-per">${yearly ? "/ exam year" : "/ month"}</span>
          </div>
          ${yearly && ds.save > 0
            ? `<div class="deal-savings-line"><span class="price-strike">₹${ds.full.toLocaleString("en-IN")}</span> <span class="deal-save-inline">Save ₹${ds.save.toLocaleString("en-IN")}</span> • <b>₹${ds.effMo}/mo</b></div>`
            : `<div class="deal-savings-line">Switch to Exam Year to save ₹${ds.save.toLocaleString("en-IN")}</div>`}
          <ul class="deal-pkg-feats">
            ${(p.features || []).slice(0, 4).map((f) => `<li>${window.uiIcon ? window.uiIcon("check") : ""}<span>${escapeHtml(f)}</span></li>`).join("")}
          </ul>
          <button type="button" class="btn ${p.popular ? "btn-primary" : "btn-secondary"} btn-block" data-deal-buy="${p.id}">
            ${p.popular ? `Get Pro — Best Value` : `Choose ${escapeHtml(p.name)}`}
          </button>
        </div>`;
    }).join("");
    modalGrid.querySelectorAll("[data-deal-buy]").forEach((btn) => {
      btn.addEventListener("click", () => {
        closeEntryDealModal();
        startCheckout(btn.dataset.dealBuy);
      });
    });
  }

  const entryGrid = $("entryPlanGrid");
  if (entryGrid) {
    entryGrid.innerHTML = paid.map((p) => {
      const ds = dealStats(p);
      const price = yearly ? p.yearly_inr : p.monthly_inr;
      return `
        <div class="entry-pkg-card ${p.popular ? "featured" : ""}">
          <div class="deal-pkg-top">
            <strong>${escapeHtml(p.name)}</strong>
            ${p.popular ? `<span class="deal-popular-pill">BEST VALUE</span>` : (yearly ? `<span class="deal-save-tag">${ds.pct}% OFF</span>` : "")}
          </div>
          <div class="entry-pkg-price">
            <b>₹${price.toLocaleString("en-IN")}</b>
            <span>${yearly ? "/ yr" : "/ mo"}</span>
          </div>
          ${yearly && ds.save > 0
            ? `<div class="deal-savings-line"><span class="price-strike">₹${ds.full.toLocaleString("en-IN")}</span> <span class="deal-save-inline">₹${ds.effMo}/mo</span></div>`
            : `<div class="deal-savings-line">${escapeHtml(p.videos_per_month)} explainers • ${escapeHtml(p.mock_tests_per_month)} mocks</div>`}
          <ul class="entry-pkg-feats">
            <li>${escapeHtml(p.videos_per_month.toLocaleString("en-IN"))} explainers / mo</li>
            <li>${escapeHtml(p.questions_per_month.toLocaleString("en-IN"))} practice Qs / mo</li>
            <li>${escapeHtml(p.mock_tests_per_month)} mock tests (30 Qs)</li>
          </ul>
          <button type="button" class="btn ${p.popular ? "btn-primary" : "btn-secondary"} btn-sm btn-block" data-entry-buy="${p.id}">
            Buy ${escapeHtml(p.name)}
          </button>
        </div>`;
    }).join("");
    entryGrid.querySelectorAll("[data-entry-buy]").forEach((btn) => {
      btn.addEventListener("click", () => startCheckout(btn.dataset.entryBuy));
    });
  }
}

function setEntryAuthMode(mode) {
  state.entryAuthMode = mode;
  $("entryTabSignup").classList.toggle("active", mode === "signup");
  $("entryTabLogin").classList.toggle("active", mode === "login");
  $("entryNameWrap").classList.toggle("hidden", mode !== "signup");
  $("entryExamWrap").classList.toggle("hidden", mode !== "signup");
  $("entryAuthSubmitBtn").textContent = mode === "signup" ? "Create Free Account" : "Sign In";
  $("entryAuthMsg").classList.add("hidden");
}

async function submitEntryAuthForm(ev) {
  ev.preventDefault();
  const btn = $("entryAuthSubmitBtn");
  btn.disabled = true;
  $("entryAuthMsg").classList.add("hidden");
  try {
    const res = state.entryAuthMode === "signup"
      ? await fetchJson("/api/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: $("entryName").value.trim(),
            email: $("entryEmail").value.trim(),
            password: $("entryPassword").value,
            phone: $("entryPhone").value.trim(),
            exam_target: $("entryExam").value,
          }),
        })
      : await fetchJson("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            email: $("entryEmail").value.trim(),
            password: $("entryPassword").value,
          }),
        });
    state.user = res.user;
    $("entryPassword").value = "";
    updateAuthUI();
    showMsg("genMessage", `Welcome, ${res.user.name}. Your ${res.user.plan_name} plan is ready.`);
  } catch (e) {
    showMsg("entryAuthMsg", e.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function loadCurrentUser() {
  try {
    const res = await fetchJson("/api/auth/me");
    state.user = res.authenticated ? res.user : null;
  } catch {
    state.user = null;
  }
  updateAuthUI();
}

async function submitAuthForm(ev) {
  ev.preventDefault();
  const btn = $("authSubmitBtn");
  btn.disabled = true;
  $("authMessage").classList.add("hidden");
  try {
    let res;
    if (state.authMode === "signup") {
      res = await fetchJson("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("authName").value.trim(),
          email: $("authEmail").value.trim(),
          password: $("authPassword").value,
          phone: $("authPhone").value.trim(),
          exam_target: $("authExam").value,
        }),
      });
    } else {
      res = await fetchJson("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: $("authEmail").value.trim(),
          password: $("authPassword").value,
        }),
      });
    }
    state.user = res.user;
    updateAuthUI();
    $("authPassword").value = "";
    $("authModal").classList.add("hidden");
    showMsg(
      "genMessage",
      res.user.is_unlimited
        ? `Welcome, ${res.user.name}. Your Unlimited testing access is active (unlimited explainers, practice questions & mock tests).`
        : `Welcome, ${res.user.name}. You're on the ${res.user.plan_name} plan (${res.user.videos_used_month}/${res.user.videos_limit} explainers used).`
    );
    if (state.pendingBuyPlan) {
      const targetPlan = state.pendingBuyPlan;
      state.pendingBuyPlan = null;
      switchView("pricing");
      await loadBillingHistory();
      renderPlans();
      setTimeout(() => startCheckout(targetPlan), 150);
    } else if (state.activeView === "pricing") {
      loadBillingHistory();
      renderPlans();
    }
  } catch (e) {
    showMsg("authMessage", e.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function doLogout() {
  await fetchJson("/api/auth/logout", { method: "POST" });
  state.user = null;
  updateAuthUI();
  $("billingHistoryCard").classList.add("hidden");
  $("accountPlanBanner").classList.add("hidden");
  showMsg("genMessage", "You have signed out.");
}

async function loadPlans() {
  try {
    state.plansData = await fetchJson("/api/plans");
    renderPlans();
    renderEntryDeals();
  } catch (e) {
    showMsg("pricingMessage", e.message, true);
  }
}

function renderPlans() {
  const data = state.plansData;
  if (!data) return;
  const notice = $("razorpayModeNotice");
  if (!data.razorpay_configured) {
    notice.textContent = "Local Test Mode: Live Razorpay keys are not set yet — clicking Upgrade opens a safe test checkout (no real money charged).";
    notice.classList.remove("hidden", "err");
  } else if (data.razorpay_mode === "live") {
    notice.textContent = "Razorpay Live Mode Active — payments use real INR via UPI, Cards, Netbanking & Wallets.";
    notice.classList.remove("hidden", "err");
  } else {
    notice.textContent = "Razorpay Test Mode Active — use Razorpay test cards/UPI (no real money charged).";
    notice.classList.remove("hidden", "err");
  }

  const u = state.user;
  const banner = $("accountPlanBanner");
  if (u) {
    const pct = u.is_unlimited ? 100 : Math.min(100, Math.round((u.videos_used_month / Math.max(1, u.videos_limit)) * 100));
    const expTxt = u.plan_expires_at ? ` • Valid until ${new Date(u.plan_expires_at * 1000).toLocaleDateString()}` : "";
    const vLim = u.is_unlimited ? "∞" : u.videos_limit;
    const qLim = u.is_unlimited ? "∞" : u.questions_limit;
    const mLim = u.is_unlimited ? "∞" : (u.mock_tests_limit ?? 3);
    banner.innerHTML = `
      <div>
        <strong>Current Plan: ${escapeHtml(u.plan_name)}</strong>${escapeHtml(expTxt)}<br/>
        <span class="muted-sm">${u.videos_used_month} / ${vLim} voiced explainers • ${u.questions_used_month} / ${qLim} practice questions • ${u.mock_tests_used_month ?? 0} / ${mLim} mock tests (30 Qs)</span>
      </div>
      <div class="quota-bar-wrap">
        <div class="progress-track"><div class="progress-fill" style="width:${pct}%"></div></div>
      </div>`;
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }

  const yearly = state.billingCycle === "yearly";
  syncCycleToggles();
  const cardsHtml = (data.plans || []).map((p) => {
    const ds = dealStats(p);
    const price = yearly ? p.yearly_inr : p.monthly_inr;
    const isCurrent = u && u.plan === p.id;
    const perLabel = p.id === "free" ? "forever" : (yearly ? "/ exam year" : "/ month");
    const btnText = p.id === "free"
      ? (isCurrent ? "Current Plan" : (u ? "Included" : "Get Started Free"))
      : (isCurrent ? "Renew / Extend" : `Upgrade to ${p.name}`);
    const dealRow = p.id !== "free" && yearly && ds.save > 0
      ? `<div class="deal-savings-line"><span class="price-strike">₹${ds.full.toLocaleString("en-IN")}</span> <span class="deal-save-inline">Save ₹${ds.save.toLocaleString("en-IN")} (${ds.pct}% off)</span> • ₹${ds.effMo}/mo</div>`
      : (p.id !== "free" ? `<div class="deal-savings-line">Exam Year Pass saves ₹${ds.save.toLocaleString("en-IN")} (${ds.pct}% off)</div>` : `<div class="deal-savings-line">No credit card required</div>`);
    return `
      <div class="plan-card ${p.popular ? "popular" : ""} ${isCurrent ? "current" : ""}">
        ${p.popular ? `<span class="popular-badge">MOST POPULAR</span>` : (p.id !== "free" && yearly ? `<span class="deal-card-badge">${ds.pct}% OFF</span>` : "")}
        <h3 class="plan-name">${escapeHtml(p.name)}</h3>
        <p class="plan-tagline">${escapeHtml(p.tagline)}</p>
        <div class="plan-price">
          <span class="amt">₹${price.toLocaleString("en-IN")}</span>
          <span class="per">${perLabel}</span>
        </div>
        ${dealRow}
        <ul class="plan-features">${(p.features || []).map((f) => `<li>${window.uiIcon ? window.uiIcon("check") : ""}<span>${escapeHtml(f)}</span></li>`).join("")}</ul>
        <button type="button" class="btn ${p.popular ? "btn-primary" : "btn-secondary"} btn-block" data-buy-plan="${p.id}" ${p.id === "free" && isCurrent ? "disabled" : ""}>${btnText}</button>
      </div>`;
  }).join("");

  ["pricingGrid", "homePricingGrid"].forEach((gid) => {
    const gridEl = $(gid);
    if (!gridEl) return;
    gridEl.innerHTML = cardsHtml;
    gridEl.querySelectorAll("[data-buy-plan]").forEach((btn) => {
      btn.addEventListener("click", () => startCheckout(btn.dataset.buyPlan, btn));
    });
  });
}

let _rzpLoadPromise = null;
function ensureRazorpayLoaded() {
  if (window.Razorpay) return Promise.resolve(true);
  if (_rzpLoadPromise) return _rzpLoadPromise;
  _rzpLoadPromise = new Promise((resolve) => {
    const sc = document.createElement("script");
    sc.src = "https://checkout.razorpay.com/v1/checkout.js";
    sc.async = true;
    sc.onload = () => resolve(Boolean(window.Razorpay));
    sc.onerror = () => { _rzpLoadPromise = null; resolve(false); };
    document.head.appendChild(sc);
  });
  return _rzpLoadPromise;
}

async function startCheckout(planId, triggerBtn = null) {
  if ($("pricingMessage")) $("pricingMessage").classList.add("hidden");
  if (!state.user) {
    state.pendingBuyPlan = planId !== "free" ? planId : null;
    const target = state.plansData?.plans?.find((x) => x.id === planId);
    const label = target && planId !== "free"
      ? `${target.name} (₹${(state.billingCycle === "yearly" ? target.yearly_inr : target.monthly_inr).toLocaleString("en-IN")}${state.billingCycle === "yearly" ? "/exam year" : "/month"})`
      : "your free account";
    return openAuthModal("signup", `Create your free account (or sign in) to continue to Razorpay checkout for ${label}.`);
  }
  if (planId === "free") {
    return showToast("You already have access to the Free plan.");
  }

  const origLabel = triggerBtn ? triggerBtn.textContent : "";
  if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.textContent = "Opening Razorpay..."; }
  try {
    const order = await fetchJson("/api/billing/create-order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan: planId, billing_cycle: state.billingCycle }),
    });
    if (order.mode === "razorpay") {
      const okScript = await ensureRazorpayLoaded();
      if (!okScript) {
        const msg = "Could not load Razorpay Checkout (check internet connection or ad-blocker and retry).";
        showMsg("pricingMessage", msg, true);
        showToast(msg, true, 6500);
        return;
      }
      const rzp = new window.Razorpay({
        key: order.razorpay_key_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: "StudyVideo Studio",
        description: `${order.plan_name} Plan (${order.billing_cycle})`,
        order_id: order.order_id,
        prefill: order.prefill,
        retry: { enabled: true, max_count: 3 },
        theme: { color: "#059669" },
        modal: {
          ondismiss: () => {
            showToast("Checkout closed — no payment was charged.");
          },
        },
        handler: async (resp) => {
          showToast("Verifying payment with Razorpay...");
          try {
            const ver = await fetchJson("/api/billing/verify-payment", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                razorpay_order_id: resp.razorpay_order_id,
                razorpay_payment_id: resp.razorpay_payment_id,
                razorpay_signature: resp.razorpay_signature,
              }),
            });
            state.user = ver.user;
            updateAuthUI();
            switchView("pricing");
            await loadBillingHistory();
            const msg = `Payment verified! Your ${ver.user.plan_name} plan is now active.`;
            showMsg("pricingMessage", msg);
            showToast(msg, false, 6000);
          } catch (ve) {
            showMsg("pricingMessage", ve.message, true);
            showToast(ve.message, true, 7000);
          }
        },
      });
      rzp.on("payment.failed", (resp) => {
        const err = (resp && resp.error) || {};
        const msg = `Payment failed: ${err.description || err.reason || "Transaction declined by bank/UPI"}. No plan was charged.`;
        showMsg("pricingMessage", msg, true);
        showToast(msg, true, 7500);
      });
      rzp.open();
    } else {
      state.pendingDemoOrder = order;
      $("demoOrderSummary").innerHTML = `
        <b>Plan:</b> ${escapeHtml(order.plan_name)} (${escapeHtml(order.billing_cycle)})<br/>
        <b>Amount:</b> ₹${order.amount_inr} INR<br/>
        <b>Order ID:</b> <code>${escapeHtml(order.order_id)}</code><br/>
        <b>Account:</b> ${escapeHtml(state.user.email)}`;
      $("demoPayModal").classList.remove("hidden");
    }
  } catch (e) {
    showMsg("pricingMessage", e.message, true);
    showToast(e.message, true, 6500);
  } finally {
    if (triggerBtn) { triggerBtn.disabled = false; triggerBtn.textContent = origLabel; }
  }
}

async function confirmDemoPayment() {
  const order = state.pendingDemoOrder;
  if (!order) return;
  $("btnConfirmDemoPay").disabled = true;
  try {
    const ver = await fetchJson("/api/billing/verify-payment", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ razorpay_order_id: order.order_id }),
    });
    state.user = ver.user;
    state.pendingDemoOrder = null;
    $("demoPayModal").classList.add("hidden");
    updateAuthUI();
    loadBillingHistory();
    showMsg("pricingMessage", `Test payment complete! Your ${ver.user.plan_name} plan is now active.`);
  } catch (e) {
    showMsg("pricingMessage", e.message, true);
  } finally {
    $("btnConfirmDemoPay").disabled = false;
  }
}

async function loadBillingHistory() {
  if (!state.user) { $("billingHistoryCard").classList.add("hidden"); return; }
  try {
    const res = await fetchJson("/api/billing/history");
    const list = res.payments || [];
    $("billingHistoryCard").classList.toggle("hidden", list.length === 0);
    $("billingHistoryBody").innerHTML = list.map((p) => `
      <tr>
        <td>${new Date(p.created_at * 1000).toLocaleDateString()}</td>
        <td><b>${escapeHtml(p.plan_name)}</b></td>
        <td>${escapeHtml(p.billing_cycle)}</td>
        <td>₹${p.amount_inr}</td>
        <td><span class="tag ${p.status === "paid" ? "green" : p.status === "failed" ? "red" : "amber"}">${escapeHtml(p.status.toUpperCase())}${p.mode === "demo" ? " (TEST)" : ""}</span></td>
        <td class="muted-sm">${escapeHtml(p.payment_id || p.order_id)}</td>
      </tr>`).join("");
  } catch {
    $("billingHistoryCard").classList.add("hidden");
  }
}

function switchTab(name) {
  if (!name || !$(`panel-${name}`)) return;
  state.activeTab = name;
  document.querySelectorAll("#sourceTabs .tab[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${name}`));
}

function sendQuestionToVideoStudio(text, answerHint = "", sourceId = null) {
  switchView("studio");
  switchTab("text");
  $("questionText").value = text;
  $("textAnswerHint").value = answerHint;
  state.questionSourceId = sourceId ? Number(sourceId) : null;
  if ($("attachedQImgBanner")) {
    $("attachedQImgBanner").classList.toggle("hidden", !state.questionSourceId);
  }
  showMsg("genMessage", state.questionSourceId ? "Question + original diagram loaded! Click 'Create Explainer Video' below." : "Question loaded! Click 'Create Explainer Video' below.");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function openPdfViewer(relPath, title, page = 1) {
  const url = `/api/papers/pdf?rel_path=${encodeURIComponent(relPath)}#page=${page}`;
  $("pdfModalTitle").textContent = title || relPath;
  $("pdfModalDownload").href = `/api/papers/pdf?rel_path=${encodeURIComponent(relPath)}&download=true`;
  $("pdfFrame").src = url;
  $("pdfModal").classList.remove("hidden");
}

// ---------- CONFIG & STATS ----------

async function loadConfig() {
  const cfg = await fetchJson("/api/config");
  state.config = cfg;
  if ($("cbExportMp4Wrap")) {
    $("cbExportMp4Wrap").classList.toggle("hidden", !cfg.mp4_export_available);
  }
}

async function loadStats() {
  const s = await fetchJson("/api/stats");
  if ($("kpiVideos")) $("kpiVideos").textContent = Number(s.total_videos || 0).toLocaleString("en-IN");
  if (s.archive) {
    const pp = Number(s.archive.total_unique_papers || 0).toLocaleString("en-IN");
    const qq = Number(s.archive.total_indexed_questions || 0).toLocaleString("en-IN");
    if ($("kpiPapers")) $("kpiPapers").textContent = pp;
    if ($("kpiQs")) $("kpiQs").textContent = qq;
    if ($("homeHeroQs")) $("homeHeroQs").textContent = qq;
    renderExamCards(s.archive);
  }
}

function renderExamCards(arch) {
  const notes = {
    JEE: "2016–2026 • Physics, Chemistry, Maths",
    "AP EAMCET": "2016–2026 • 2026 raw portal PDFs",
    "TS EAMCET": "2016–2025 • Misfiled copies deduplicated",
    NEET: "2014–2026 • Botany, Zoology, Physics & Chemistry",
  };
  $("examSummaryCards").innerHTML = (arch.exams || [])
    .map(
      (e) => `
      <div class="exam-card" data-pick-exam="${e.exam}">
        <h3>${escapeHtml(e.exam)}</h3>
        <div class="big-num">${e.unique_papers} <span style="font-size:13px;color:var(--muted)">unique papers</span></div>
        <div class="sub-meta">
          <b>${e.indexed_papers}</b> indexed (${e.indexed_questions} Qs) • ${e.duplicates} duplicates hidden<br/>
          ${escapeHtml(notes[e.exam] || "")}
        </div>
      </div>`
    )
    .join("");
  $("examSummaryCards").querySelectorAll("[data-pick-exam]").forEach((card) => {
    card.addEventListener("click", () => {
      $("archExam").value = card.dataset.pickExam;
      $("qFilterExam").value = card.dataset.pickExam;
      loadArchive();
      loadPyqQuestions();
    });
  });
}

// ---------- PYQ ARCHIVE ----------

async function loadArchive() {
  const exam = $("archExam").value;
  const year = $("archYear").value;
  const search = $("archSearch").value.trim();
  const incDup = $("chkShowDups").checked;
  const qs = new URLSearchParams({ exam, year, search, include_duplicates: String(incDup) });
  const data = await fetchJson(`/api/papers?${qs}`);
  state.yearsByExam = data.years_by_exam || {};

  // Populate years dropdown cleanly
  const ys = exam ? (state.yearsByExam[exam] || []) : [...new Set(Object.values(state.yearsByExam).flat())].sort().reverse();
  const curY = $("archYear").value;
  $("archYear").innerHTML = `<option value="">All Years</option>` + ys.map((y) => `<option value="${y}" ${y === curY ? "selected" : ""}>${y}</option>`).join("");

  $("papersTableBody").innerHTML = data.papers
    .map(
      (p) => `
      <tr>
        <td><span class="tag cyan">${escapeHtml(p.exam)}</span></td>
        <td><b>${escapeHtml(p.year)}</b></td>
        <td>
          ${escapeHtml(p.shift)}
          ${p.note ? `<div class="note-line">${window.uiIcon ? window.uiIcon('alert') : ''} ${escapeHtml(p.note)}</div>` : ""}
        </td>
        <td>
          ${p.is_duplicate ? `<span class="tag red">Duplicate</span>` : p.indexed ? `<span class="tag green">${p.question_count} Qs indexed</span>` : p.is_portal_pdf ? `<span class="tag amber">Portal PDF</span>` : `<span class="tag">Not indexed</span>`}
        </td>
        <td>${(p.size_bytes / (1024 * 1024)).toFixed(2)} MB</td>
        <td>
          <div class="mini-actions">
            <button class="btn btn-ghost btn-sm" data-view-pdf="${escapeHtml(p.rel_path)}" data-title="${escapeHtml(p.title)}">View PDF</button>
            ${!p.is_portal_pdf && !p.is_duplicate ? `<button class="btn btn-secondary btn-sm" data-index-id="${p.id}">${p.indexed ? "Re-index" : "Index Qs"}</button>` : ""}
          </div>
        </td>
      </tr>`
    )
    .join("");

  $("papersTableBody").querySelectorAll("[data-view-pdf]").forEach((b) => {
    b.addEventListener("click", () => openPdfViewer(b.dataset.viewPdf, b.dataset.title, 1));
  });
  $("papersTableBody").querySelectorAll("[data-index-id]").forEach((b) => {
    b.addEventListener("click", async () => {
      b.disabled = true; b.textContent = "Indexing...";
      try {
        await fetchJson(`/api/papers/${b.dataset.indexId}/index`, { method: "POST" });
        await loadStats();
        await loadArchive();
        await loadTopicsCatalog();
        await loadPyqQuestions();
      } catch (e) {
        alert(e.message);
        b.disabled = false;
        b.textContent = "Retry";
      }
    });
  });
}

async function startBatchIndex() {
  const exam = $("archExam").value;
  await fetchJson("/api/papers/index-batch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ exam, limit: 20 }),
  });
  $("indexProgressBox").classList.remove("hidden");
  if (state.indexTimer) clearInterval(state.indexTimer);
  state.indexTimer = setInterval(async () => {
    const st = await fetchJson("/api/papers/index-status");
    const pct = st.total ? Math.round((st.done / st.total) * 100) : 0;
    $("indexProgressLabel").textContent = st.running ? `Indexing: ${st.current}` : "Batch indexing complete!";
    $("indexProgressPct").textContent = `${st.done}/${st.total}`;
    $("indexProgressFill").style.width = `${st.running ? pct : 100}%`;
    if (!st.running) {
      clearInterval(state.indexTimer);
      await loadStats();
      await loadArchive();
      await loadTopicsCatalog();
      await loadPyqQuestions();
    }
  }, 1500);
}

async function loadTopicsCatalog() {
  const data = await fetchJson("/api/pyq/topics");
  state.topicsCatalog = data.topics || [];
  updatePyqTopicDropdown();
  refreshGenTopics();
}

function updatePyqTopicDropdown() {
  const exam = $("qFilterExam").value;
  const subj = $("qFilterSubject").value;
  const counts = {};
  state.topicsCatalog.forEach((t) => {
    if ((!exam || t.exam === exam) && (!subj || t.subject === subj)) {
      counts[t.topic] = (counts[t.topic] || 0) + t.count;
    }
  });
  const sorted = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const prev = $("qFilterTopic").value;
  $("qFilterTopic").innerHTML = `<option value="">All Topics</option>` + sorted.map(([tp, cnt]) => `<option value="${escapeHtml(tp)}" ${tp === prev ? "selected" : ""}>${escapeHtml(tp)} (${cnt})</option>`).join("");
}

async function loadPyqQuestions() {
  updatePyqTopicDropdown();
  const qs = new URLSearchParams({
    exam: $("qFilterExam").value,
    subject: $("qFilterSubject").value,
    topic: $("qFilterTopic").value,
    q: $("qFilterText").value.trim(),
    limit: "30",
  });
  const data = await fetchJson(`/api/pyq/questions?${qs}`);
  $("qSearchCount").textContent = `Showing ${data.questions.length} of ${data.total} indexed PYQs`;
  $("pyqQuestionsGrid").innerHTML = data.questions.length
    ? data.questions
        .map(
          (q) => `
          <div class="q-card">
            <div class="q-card-top">
              <div class="q-badges">
                <span class="tag cyan">${escapeHtml(q.exam)} ${escapeHtml(q.year)}</span>
                <span class="tag violet">${escapeHtml(q.subject)}</span>
                <span class="tag amber">${escapeHtml(q.topic)}</span>
                <span class="tag">${escapeHtml(q.shift)} • Q${q.q_num}</span>
                ${q.answer_key ? `<span class="tag green">Key: ${escapeHtml(q.answer_key)}</span>` : ""}
              </div>
              <div class="mini-actions">
                <button class="btn btn-ghost btn-sm" data-open-page="${escapeHtml(q.rel_path)}" data-pg="${q.page_num}" data-title="${escapeHtml(q.paper_title)} (Page ${q.page_num})">PDF p.${q.page_num}</button>
                <button class="btn btn-secondary btn-sm" data-similar-exam="${escapeHtml(q.exam)}" data-similar-subj="${escapeHtml(q.subject)}" data-similar-topic="${escapeHtml(q.topic)}">Make Similar</button>
                <button class="btn btn-primary btn-sm" data-to-video="${q.id}">Make ≤30s Video</button>
              </div>
            </div>
            <div class="q-text">${escapeHtml(q.text)}</div>
          </div>`
        )
        .join("")
    : `<div class="muted-sm">No indexed questions match this filter yet. Click "Index Qs" on a paper above or click "Index Next 20 Papers".</div>`;

  $("pyqQuestionsGrid").querySelectorAll("[data-open-page]").forEach((b) => {
    b.addEventListener("click", () => openPdfViewer(b.dataset.openPage, b.dataset.title, Number(b.dataset.pg)));
  });
  $("pyqQuestionsGrid").querySelectorAll("[data-similar-topic]").forEach((b) => {
    b.addEventListener("click", () => {
      switchView("qgen");
      $("genExam").value = b.dataset.similarExam;
      $("genSubject").value = b.dataset.similarSubj;
      refreshGenTopics(b.dataset.similarTopic);
    });
  });
  $("pyqQuestionsGrid").querySelectorAll("[data-to-video]").forEach((b) => {
    const qObj = data.questions.find((x) => String(x.id) === b.dataset.toVideo);
    b.addEventListener("click", () => sendQuestionToVideoStudio(`Q${qObj.q_num}. ${qObj.text}`, qObj.answer_key || "", qObj.id));
  });
}

// ---------- QUESTION GENERATOR ----------

function refreshGenTopics(selectTopic = "") {
  const exam = $("genExam").value;
  const subj = $("genSubject").value;
  const baseTopics = (state.config && state.config.syllabus_topics && state.config.syllabus_topics[subj]) || [];
  const counts = {};
  state.topicsCatalog.forEach((t) => {
    if (t.subject === subj && t.exam === exam) counts[t.topic] = (counts[t.topic] || 0) + t.count;
  });
  const merged = [...new Set([...Object.keys(counts).sort((a, b) => counts[b] - counts[a]), ...baseTopics])];
  $("genTopic").innerHTML = merged
    .map((tp) => `<option value="${escapeHtml(tp)}" ${tp === selectTopic ? "selected" : ""}>${escapeHtml(tp)}${counts[tp] ? ` (${counts[tp]} PYQs)` : ""}</option>`)
    .join("");
  loadReferencePreview();
}

async function loadReferencePreview() {
  const exam = $("genExam").value;
  const subject = $("genSubject").value;
  const topic = $("genTopic").value;
  if (!topic) return;
  const data = await fetchJson(`/api/pyq/references?${new URLSearchParams({ exam, subject, topic })}`);
  const refs = data.references || [];
  $("refPreview").innerHTML = refs.length
    ? refs
        .map(
          (r) => `
          <div class="ref-item">
            <strong>[${escapeHtml(r.exam)} ${escapeHtml(r.year)} • ${escapeHtml(r.shift)} • Q${r.q_num}]</strong>
            ${escapeHtml(r.text.slice(0, 170))}...
          </div>`
        )
        .join("")
    : `<div class="muted-sm">No indexed PYQs yet for this exact topic — questions will still follow ${escapeHtml(exam)} syllabus style!</div>`;
}

async function runQuestionGenerator() {
  const btn = $("btnGenQuestions");
  btn.disabled = true;
  btn.textContent = "Creating questions...";
  $("qgenMessage").classList.add("hidden");
  try {
    const res = await fetchJson("/api/questions/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        exam: $("genExam").value,
        subject: $("genSubject").value,
        topic: $("genTopic").value,
        difficulty: $("genDifficulty").value,
        count: Number($("genCount").value),
      }),
    });
    if (res.user) { state.user = res.user; updateAuthUI(); }
    showMsg("qgenMessage", `Created ${res.questions.length} original ${$("genExam").value} practice questions!`);
    await loadGeneratedBank();
  } catch (e) {
    if (e.status === 401) openAuthModal("login", "Sign in (or create a free account) to generate practice questions.");
    else if (e.status === 402) { switchView("pricing"); showMsg("pricingMessage", e.message, true); }
    else showMsg("qgenMessage", e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate Practice Questions";
  }
}

async function loadGeneratedBank() {
  const data = await fetchJson("/api/questions/generated?limit=40");
  const list = data.questions || [];
  $("generatedList").innerHTML = list.length
    ? list
        .map(
          (q) => `
          <div class="q-card">
            <div class="q-card-top">
              <div class="q-badges">
                <span class="tag cyan">${escapeHtml(q.exam)}</span>
                <span class="tag violet">${escapeHtml(q.subject)}</span>
                <span class="tag amber">${escapeHtml(q.topic)}</span>
                <span class="tag">${escapeHtml(q.difficulty)}</span>
              </div>
              <div class="mini-actions">
                <button class="btn btn-primary btn-sm" data-gen-video="${q.id}">Solve Step-by-Step</button>
                <button class="btn btn-quiet-del btn-sm" data-gen-del="${q.id}">Remove</button>
              </div>
            </div>
            <div class="q-text">${escapeHtml(q.question_text)}</div>
            <div class="q-options">
              ${(q.options || []).map((o, i) => `<div class="q-opt ${i + 1 === q.correct_option_number ? "correct" : ""}">${escapeHtml(o)}</div>`).join("")}
            </div>
            <div class="q-explain">
              <b>Rule:</b> ${escapeHtml(q.golden_rule)}<br/>
              <b>Solution:</b> ${escapeHtml(q.explanation)}
            </div>
            ${q.reference_sources && q.reference_sources.length ? `<div class="muted-sm">Inspired by: ${q.reference_sources.map((r) => `${r.exam} ${r.year} Q${r.q_num}`).join(" • ")}</div>` : ""}
          </div>`
        )
        .join("")
    : `<div class="muted-sm">Pick an exam, subject &amp; topic on the left and click <b>Generate Questions</b> to build fresh practice MCQs grounded in your PYQ papers.</div>`;

  $("generatedList").querySelectorAll("[data-gen-video]").forEach((b) => {
    const q = list.find((x) => String(x.id) === b.dataset.genVideo);
    b.addEventListener("click", () => {
      const full = `${q.question_text}\n${(q.options || []).join("\n")}`;
      sendQuestionToVideoStudio(full, `(${q.correct_option_number}) ${q.correct_answer}`);
    });
  });
  $("generatedList").querySelectorAll("[data-gen-del]").forEach((b) => {
    b.addEventListener("click", async () => {
      await fetchJson(`/api/questions/generated/${b.dataset.genDel}`, { method: "DELETE" });
      loadGeneratedBank();
    });
  });
}

// ---------- VIDEO STUDIO ----------

function updateWordCount() {
  if (!state.currentSpec) return;
  const words = (state.currentSpec.scenes || []).reduce(
    (acc, sc) => acc + String(sc.narration || "").trim().split(/\s+/).filter(Boolean).length, 0
  );
  const el = $("wordCountBadge");
  el.textContent = words === 0 ? "0 words (regenerate!)" : `${words} words ${words <= 140 ? "OK" : "(trim for 60s)"}`;
  el.classList.toggle("warn", words === 0 || words > 140);
}

function renderCostReceipt(u) {
  const strip = $("costReceipt"), badge = $("costReceiptBadge");
  if (!strip || !badge) return;
  if (!u || u.total_cost_usd === undefined) { strip.classList.add("hidden"); badge.classList.add("hidden"); return; }
  const p1k = u.projected_per_1000_usd !== undefined ? Number(u.projected_per_1000_usd) : Number(u.total_cost_usd) * 1000;
  const batch1k = u.per_1000_batch_usd !== undefined ? Number(u.per_1000_batch_usd) : p1k * 0.5;
  const ok = p1k <= 1.0;
  badge.textContent = `$${Number(u.total_cost_usd).toFixed(6)} / vid`;
  badge.classList.remove("hidden");
  strip.classList.remove("hidden");
  strip.innerHTML = `
    <span class="cost-chip">Model: <b>${escapeHtml(u.model || "gpt-6-luna")}</b>${u.reasoning_effort ? ` (${escapeHtml(u.reasoning_effort)})` : ""}</span>
    <span class="cost-chip">In: <b>${u.prompt_tokens ?? 0}</b> · Out: <b>${u.completion_tokens ?? 0}</b>${u.reasoning_tokens ? ` (r:${u.reasoning_tokens})` : ""}</span>
    <span class="cost-chip">Cost: <b>$${Number(u.total_cost_usd).toFixed(6)}</b></span>
    <span class="cost-chip">Per 1K Std: <b>$${p1k.toFixed(2)}</b></span>
    <span class="cost-chip ${ok ? "ok" : ""}">Batch: <b>$${batch1k.toFixed(2)}/1K</b></span>`;
}

function stripMathDelims(s) {
  return String(s ?? "").replace(/\$([^$]+)\$/g, "$1").replace(/\*\*([^*]+)\*\*/g, "$1");
}

function renderDetailedSolution(spec) {
  const box = $("detailedSolutionCard");
  if (!box) return;
  const esc = escapeHtml;

  // New Chalkboard step-based spec format
  if (spec && Array.isArray(spec.steps) && spec.steps.length) {
    const steps = spec.steps;
    const plainLines = [spec.title || "Chalkboard Solution"];
    let html = `<div class="sol-head">
      <h3>${spec.engine_label ? `${esc(spec.engine_label)} — ` : ""}Step-by-Step Breakdown</h3>
      <button type="button" class="btn btn-secondary btn-sm" id="btnCopySolution">Copy Steps</button>
    </div><div class="sol-steps">`;
    steps.forEach((sc, i) => {
      const heading = sc.heading || `Step ${i + 1}`;
      plainLines.push(`\nStep ${i + 1}: ${heading}`);
      html += `<div class="sol-step">
        <div class="sol-step-head">
          <span class="sol-step-title">${esc(sc.badge || `Step ${i + 1}`)}: ${esc(stripMathDelims(heading))}</span>
        </div>`;
      const list = sc.items || sc.blocks || [];
      list.forEach((it) => {
        const kind = it.kind || it.type || "text";
        const raw = stripMathDelims(it.tex || it.html || "");
        if (!raw) return;
        plainLines.push(`  ${raw}`);
        if (kind === "eq" || kind === "box") {
          html += `<div class="sol-eq-row"><div class="sol-eq">${esc(raw)}</div></div>`;
        } else if (kind === "note") {
          html += `<div class="sol-why">${esc(raw)}</div>`;
        } else {
          html += `<div class="sol-why" style="color:#0f241a;">${esc(raw)}</div>`;
        }
      });
      html += `</div>`;
    });
    html += `</div>`;
    if (Array.isArray(spec.options) && spec.options.length && typeof spec.answer_index === "number") {
      const ans = spec.options[spec.answer_index] || "";
      plainLines.push(`\nFinal Answer: (${spec.answer_index + 1}) ${ans}`);
      html += `<div class="sol-answer-bar"><div>Correct Answer: (${spec.answer_index + 1}) ${esc(stripMathDelims(ans))}</div></div>`;
    }
    box.innerHTML = html;
    box.classList.remove("hidden");
    const copyBtn = $("btnCopySolution");
    if (copyBtn) {
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(plainLines.join("\n"));
          copyBtn.textContent = "Copied";
          setTimeout(() => (copyBtn.textContent = "Copy Steps"), 1600);
        } catch (_) {
          copyBtn.textContent = "Press Ctrl+C";
        }
      });
    }
    return;
  }

  if (!spec || !Array.isArray(spec.scenes) || !spec.scenes.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const isQ = spec.mode === "question";
  const q = spec.question || {};
  const c = spec.concept || {};
  const scenes = spec.scenes || [];
  const plainLines = [];

  let html = `<div class="sol-head">
    <h3>${isQ ? "Detailed Step-by-Step Answer &amp; Formulas" : "Complete Written Notes &amp; Formulas"}</h3>
    <button type="button" class="btn btn-secondary btn-sm" id="btnCopySolution">Copy Solution</button>
  </div>`;

  if (isQ) {
    const given = Array.isArray(q.given_terms) && q.given_terms.length ? q.given_terms : (q.short_prompt ? [q.short_prompt] : []);
    const fBox = String(q.formula_box || "").trim();
    const fTerms = Array.isArray(q.formula_terms) ? q.formula_terms.filter(Boolean) : [];
    plainLines.push(`${spec.title || "Solution"}`);
    if (given.length) plainLines.push(`Given: ${given.join(" | ")}`);
    if (fBox) plainLines.push(`Formula: ${fBox}`);
    html += `<div class="sol-meta-grid">
      <div class="sol-box">
        <div class="sol-label">Given Values &amp; Target</div>
        <div class="sol-pills">${given.map((g) => `<span class="sol-pill ${/^find\b|\?/i.test(String(g)) ? "find" : ""}">${esc(g)}</span>`).join("")}</div>
      </div>
      <div class="sol-box formula">
        <div class="sol-label">Main Formula &amp; Symbols</div>
        <div class="sol-formula-main">${esc(fBox || "See step formulas below")}</div>
        ${fTerms.length ? `<div class="sol-terms">${fTerms.map((t) => `• ${esc(t)}`).join("<br/>")}</div>` : ""}
      </div>
    </div><div class="sol-steps">`;

    scenes.forEach((sc, i) => {
      const f = String(sc.formula || "").trim();
      const eqs = Array.isArray(sc.eqs) ? sc.eqs : [];
      const res = String(sc.result || "").trim();
      plainLines.push(`\nStep ${i + 1}: ${sc.heading || ""}${f ? ` [${f}]` : ""}`);
      html += `<div class="sol-step">
        <div class="sol-step-head">
          <span class="sol-step-title">Step ${i + 1}: ${esc(sc.heading || `Step ${i + 1}`)}</span>
          ${f ? `<span class="sol-step-formula">Formula: ${esc(f)}</span>` : ""}
        </div>`;
      if (eqs.length) {
        eqs.forEach((it) => {
          const eq = typeof it === "string" ? it : String(it.eq || it.step || "");
          const why = typeof it === "object" ? String(it.why || it.note || "") : "";
          plainLines.push(`  ${eq}${why ? `  (${why})` : ""}`);
          html += `<div class="sol-eq-row"><div class="sol-eq">${esc(eq)}</div>${why ? `<div class="sol-why">Why: ${esc(why)}</div>` : ""}</div>`;
        });
      } else {
        const exp = String(sc.narration || "");
        plainLines.push(`  ${exp}`);
        html += `<div class="sol-why">${esc(exp)}</div>`;
      }
      if (res) {
        plainLines.push(`  => ${res}`);
        html += `<div class="sol-result">⇒ ${esc(res)}</div>`;
      }
      html += `</div>`;
    });
    html += `</div>`;
    if (q.correct_answer || q.concept_rule) {
      if (q.correct_answer) plainLines.push(`\nFinal Answer: ${q.correct_answer}`);
      if (q.concept_rule) plainLines.push(`Key Rule: ${q.concept_rule}`);
      html += `<div class="sol-answer-bar">
        <div>${q.correct_answer ? `Final Answer: ${esc(q.correct_answer)}` : "Solution Complete"}</div>
        ${q.concept_rule ? `<span>Rule: ${esc(q.concept_rule)}</span>` : ""}
      </div>`;
    }
  } else {
    const fBox = String(c.formula_box || "").trim();
    const summary = String(c.summary || c.analogy || spec.title || "");
    plainLines.push(`${spec.title || "Notes"}\n${summary}`);
    if (fBox) plainLines.push(`Formula/Rule: ${fBox}`);
    html += `<div class="sol-meta-grid">
      <div class="sol-box"><div class="sol-label">Core Idea</div><div class="sol-why" style="margin:0;color:#0f241a;font-size:13.5px;">${esc(summary)}</div></div>
      <div class="sol-box formula"><div class="sol-label">Key Formula / Rule</div><div class="sol-formula-main">${esc(fBox || c.golden_rule || "Concept Summary")}</div></div>
    </div><div class="sol-steps">`;
    scenes.forEach((sc, i) => {
      const exp = String(sc.explanation || sc.narration || "");
      const pts = Array.isArray(sc.points) ? sc.points : (Array.isArray(sc.details) ? sc.details : []);
      const ex = String(sc.example || "");
      const f = String(sc.formula || "");
      plainLines.push(`\nPart ${i + 1}: ${sc.heading || ""}\n  ${exp}`);
      html += `<div class="sol-step">
        <div class="sol-step-head">
          <span class="sol-step-title">Part ${i + 1}: ${esc(sc.heading || `Part ${i + 1}`)}</span>
          ${f ? `<span class="sol-step-formula">${esc(f)}</span>` : ""}
        </div>
        <div class="sol-why" style="color:#0f241a;">${esc(exp)}</div>
        ${pts.length ? `<ul class="sol-points">${pts.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
        ${ex ? `<div class="sol-result" style="color:#047857;">Example: ${esc(ex)}</div>` : ""}
      </div>`;
    });
    html += `</div>`;
    if (c.golden_rule) {
      plainLines.push(`\nRemember: ${c.golden_rule}`);
      html += `<div class="sol-answer-bar"><div>Remember: ${esc(c.golden_rule)}</div></div>`;
    }
  }

  box.innerHTML = html;
  box.classList.remove("hidden");
  const copyBtn = $("btnCopySolution");
  if (copyBtn) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(plainLines.join("\n"));
        copyBtn.textContent = "Copied";
        setTimeout(() => (copyBtn.textContent = "Copy Solution"), 1600);
      } catch (_) {
        copyBtn.textContent = "Press Ctrl+C";
      }
    });
  }
}

const CB_TEMPLATE_MAP = {
  generic: "player.html",
  dc_motor_3d: "motor.html",
  ac_generator_3d: "ac_template.html",
  ac_home_split_3d: "ac_home_template.html",
  darwin_natural_selection: "evolution_template.html",
  bike_4stroke_engine_3d: "bike_engine_template.html",
};

const _cbTemplateCache = {};

async function buildChalkboardHtmlClient(spec) {
  const engine = String((spec && spec.engine) || "generic");
  const tmpl = CB_TEMPLATE_MAP[engine] || "player.html";
  if (!_cbTemplateCache[tmpl]) {
    const res = await fetch(`/static/chalkboard/${tmpl}`, { cache: "no-cache" });
    if (!res.ok) throw new Error(`Template ${tmpl} HTTP ${res.status}`);
    _cbTemplateCache[tmpl] = await res.text();
  }
  const vurl = "/static/chalkboard/vendor";
  let html = _cbTemplateCache[tmpl]
    .replaceAll('href="vendor/', `href="${vurl}/`)
    .replaceAll('src="vendor/', `src="${vurl}/`);
  const safeJson = JSON.stringify(spec).replace(/<\//g, "<\\/");
  const inject = `<script>window.__SPEC = ${safeJson};</script>\n`;
  const mThree = `<script src="${vurl}/three.min.js">`;
  const mKatex = `<script src="${vurl}/katex/katex.min.js">`;
  if (html.includes(mThree)) return html.replace(mThree, inject + mThree);
  if (html.includes(mKatex)) return html.replace(mKatex, inject + mKatex);
  return html.replace("</head>", inject + "</head>");
}

function _applyFrameHtml(frame, html, jobId) {
  frame.removeAttribute("src");
  frame.srcdoc = html;
  frame.dataset.job = jobId || "";
  frame.dataset.src = "";
}

function setChalkboardViewMode(mode, jobId, hasVideo, spec = null, playerHtml = null) {
  const frame = $("chalkboardFrame");
  const vid = $("chalkboardVideo");
  const tabHtml = $("cbTabHtml");
  const tabMp4 = $("cbTabMp4");
  if (tabHtml) tabHtml.classList.toggle("active", mode === "html");
  if (tabMp4) tabMp4.classList.toggle("active", mode === "mp4");
  if (mode === "mp4" && hasVideo) {
    frame.classList.add("hidden");
    frame.removeAttribute("srcdoc");
    frame.src = "about:blank";
    frame.dataset.src = "";
    vid.classList.remove("hidden");
    const vUrl = `/api/videos/${encodeURIComponent(jobId)}/stream`;
    if (vid.dataset.src !== vUrl) {
      vid.src = vUrl;
      vid.dataset.src = vUrl;
      vid.load();
    }
    return;
  }
  vid.pause();
  vid.classList.add("hidden");
  frame.classList.remove("hidden");

  const htmlReady = playerHtml || (state.currentJobId === jobId ? state.currentPlayerHtml : null);
  if (htmlReady) {
    _applyFrameHtml(frame, htmlReady, jobId);
    return;
  }
  const activeSpec = spec || (state.currentJobId === jobId ? state.currentSpec : null);
  if (activeSpec && Array.isArray(activeSpec.steps) && activeSpec.steps.length > 0) {
    buildChalkboardHtmlClient(activeSpec)
      .then((built) => {
        if (state.currentJobId === jobId) {
          state.currentPlayerHtml = built;
          _applyFrameHtml(frame, built, jobId);
        }
      })
      .catch(() => {
        frame.removeAttribute("srcdoc");
        const pUrl = `/api/videos/${encodeURIComponent(jobId)}/player?v=${Date.now()}`;
        frame.src = pUrl;
        frame.dataset.job = jobId;
        frame.dataset.src = pUrl;
      });
    return;
  }
  frame.removeAttribute("srcdoc");
  const pUrl = `/api/videos/${encodeURIComponent(jobId)}/player?v=${Date.now()}`;
  if (!frame.dataset.job || frame.dataset.job !== jobId) {
    frame.src = pUrl;
    frame.dataset.job = jobId;
    frame.dataset.src = pUrl;
  } else if (frame.src === "about:blank") {
    frame.src = frame.dataset.src || pUrl;
  }
}

async function exportCurrentChalkboardMp4(jobId) {
  const btn = $("btnExportCbMp4");
  if (!jobId) return;
  if (btn) { btn.disabled = true; btn.textContent = "Encoding MP4..."; }
  setProgress("Rendering 1280×720 H.264 MP4 on local GPU...", 55);
  try {
    const res = await fetchJson(`/api/videos/${encodeURIComponent(jobId)}/render-mp4`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fps: 24 }),
    });
    $("renderProgress").classList.add("hidden");
    const meta = res.meta || {};
    state.currentMeta = meta;
    $("btnDownload").href = res.download_url;
    $("btnDownload").classList.remove("hidden");
    if ($("cbTabMp4")) $("cbTabMp4").disabled = false;
    if (btn) btn.classList.add("hidden");
    setChalkboardViewMode("mp4", jobId, true);
    showMsg("genMessage", `MP4 ready (${Math.round((meta.render?.size_bytes || 0) / 1024)} KB, ${meta.render?.render_sec || ""}s)!`);
    loadStats(); loadLibrary();
  } catch (e) {
    $("renderProgress").classList.add("hidden");
    showMsg("genMessage", `MP4 export failed: ${e.message}`, true);
    if (btn) { btn.disabled = false; btn.textContent = "Export MP4"; }
  }
}

async function showPlayer(jobId, meta, specOverride = null, playerHtmlOverride = null) {
  state.currentJobId = jobId;
  state.currentMeta = meta || {};
  state.currentPlayerHtml = playerHtmlOverride || null;
  $("workspaceEmpty").classList.add("hidden");
  $("workspaceActive").classList.remove("hidden");
  $("playerWrap").classList.remove("hidden");
  $("playerTitle").textContent = (meta && meta.title) || "Your Video";
  const r = (meta && meta.render) || {};
  const dur = r.duration_seconds ? `${Math.round(Number(r.duration_seconds))}s` : "";
  try {
    const spec = specOverride || await fetchJson(`/api/videos/${encodeURIComponent(jobId)}/spec`);
    state.currentSpec = spec;
    const isCb = (meta && meta.renderer === "chalkboard") || (spec && Array.isArray(spec.steps) && spec.steps.length > 0);
    renderCostReceipt((meta && meta.openai_usage) || null);

    if (isCb) {
      if (state.player) state.player.pause();
      $("liveCanvas").classList.add("hidden");
      $("legacyControls").classList.add("hidden");
      $("liveDownloadBtn").classList.add("hidden");
      const engLbl = spec.engine_label || (meta && meta.engine_label) || "Chalkboard";
      $("playerMeta").textContent = ` • ${engLbl}${dur ? ` • ${dur}` : ""} • Interactive 3D/2D`;
      const hasVid = Boolean(meta && meta.has_video);
      $("cbModeTabs").classList.remove("hidden");
      $("cbTabMp4").disabled = !hasVid;
      $("btnOpenCbFullscreen").href = `/api/videos/${encodeURIComponent(jobId)}/player`;
      $("btnOpenCbFullscreen").classList.remove("hidden");
      const canMp4 = Boolean(state.config && state.config.mp4_export_available);
      $("btnExportCbMp4").classList.toggle("hidden", !canMp4 || hasVid);
      $("btnExportCbMp4").disabled = false;
      $("btnExportCbMp4").textContent = "Export MP4";
      if (hasVid) {
        $("btnDownload").href = `/api/videos/${encodeURIComponent(jobId)}/download`;
        $("btnDownload").classList.remove("hidden");
      } else {
        $("btnDownload").classList.add("hidden");
      }
      setChalkboardViewMode(hasVid ? "mp4" : "html", jobId, hasVid, spec, playerHtmlOverride);
      renderDetailedSolution(spec);
      return;
    }

    // Legacy scenes-based video fallback
    $("chalkboardFrame").classList.add("hidden");
    $("chalkboardFrame").removeAttribute("srcdoc");
    $("chalkboardFrame").src = "about:blank";
    $("chalkboardFrame").dataset.job = "";
    $("chalkboardFrame").dataset.src = "";
    $("chalkboardVideo").pause();
    $("chalkboardVideo").classList.add("hidden");
    $("cbModeTabs").classList.add("hidden");
    $("btnExportCbMp4").classList.add("hidden");
    $("btnOpenCbFullscreen").classList.add("hidden");
    $("liveCanvas").classList.remove("hidden");
    $("legacyControls").classList.remove("hidden");
    $("liveDownloadBtn").classList.remove("hidden");
    $("playerMeta").textContent = dur ? ` • ${dur} • Legacy Explainer` : " • Legacy Explainer";
    if (meta && meta.has_video) {
      $("btnDownload").href = `/api/videos/${encodeURIComponent(jobId)}/download`;
      $("btnDownload").classList.remove("hidden");
    } else {
      $("btnDownload").classList.add("hidden");
    }
    const audioUrl = (meta && meta.has_audio) ? `/api/videos/${encodeURIComponent(jobId)}/audio` : null;
    state.player.load(spec, audioUrl, true);
    renderDetailedSolution(spec);
  } catch (e) {
    showMsg("genMessage", `Could not load video: ${e.message}`, true);
  }
}

function setProgress(label, pct) {
  $("workspaceEmpty").classList.add("hidden");
  $("workspaceActive").classList.remove("hidden");
  $("renderProgress").classList.remove("hidden");
  $("progressLabel").textContent = label;
  $("progressPct").textContent = `${pct}%`;
  $("progressFill").style.width = `${pct}%`;
}

async function generateSpec() {
  $("genMessage").classList.add("hidden");
  const btn = $("btnGenerateSpec");
  const secs = getSelectedSeconds();
  const engine = $("cbEngineSelect") ? $("cbEngineSelect").value : "auto";
  const effort = $("cbEffortSelect") ? $("cbEffortSelect").value : "medium";
  const wantMp4 = Boolean($("cbExportMp4") && $("cbExportMp4").checked && state.config && state.config.mp4_export_available);

  btn.disabled = true;
  btn.textContent = "Generating...";
  if (state.player) state.player.pause();
  if ($("chalkboardVideo")) $("chalkboardVideo").pause();
  $("playerWrap").classList.add("hidden");
  setProgress("Solving & building Chalkboard 3D/2D scene...", 28);
  try {
    let data;
    if (state.activeTab === "concept") {
      const title = $("conceptTitle").value.trim();
      if (!title) { $("renderProgress").classList.add("hidden"); return showMsg("genMessage", "Enter a topic or concept name first.", true); }
      data = await fetchJson("/api/generate-concept", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          concept_title: title,
          subject: "Auto",
          engine,
          target_seconds: secs,
          presentation_style: "chalkboard",
          reasoning_effort: effort,
        }),
      });
    } else {
      const fd = new FormData();
      fd.append("target_seconds", String(secs));
      fd.append("engine", engine);
      fd.append("presentation_style", "chalkboard");
      fd.append("reasoning_effort", effort);
      if (state.activeTab === "image") {
        if (!state.imageFile) { $("renderProgress").classList.add("hidden"); return showMsg("genMessage", "Upload or paste a question photo first.", true); }
        fd.append("image", state.imageFile);
        fd.append("answer_hint", $("imgAnswerHint").value);
      } else {
        const txt = $("questionText").value.trim();
        if (!txt) { $("renderProgress").classList.add("hidden"); return showMsg("genMessage", "Paste a question or pick one from Previous Papers.", true); }
        fd.append("question_text", txt);
        fd.append("answer_hint", $("textAnswerHint").value);
        if (state.questionSourceId) fd.append("source_id", String(state.questionSourceId));
      }
      data = await fetchJson("/api/generate-spec", { method: "POST", body: fd });
    }
    if (data.user) { state.user = data.user; updateAuthUI(); }
    state.currentJobId = data.job_id;
    state.currentSpec = data.spec;
    $("renderProgress").classList.add("hidden");
    const meta = data.meta || {
      job_id: data.job_id,
      title: data.spec.title,
      renderer: "chalkboard",
      engine: data.spec.engine,
      engine_label: data.spec.engine_label,
      openai_usage: data.openai_usage,
      render: { duration_seconds: data.spec.target_duration_sec || secs },
    };
    await showPlayer(data.job_id, meta, data.spec, data.player_html || null);
    if (wantMp4) {
      await exportCurrentChalkboardMp4(data.job_id);
    } else {
      showMsg("genMessage", "Ready — interactive Chalkboard 3D/2D scene loaded!");
      loadStats(); loadLibrary();
    }
  } catch (e) {
    $("renderProgress").classList.add("hidden");
    if (e.status === 401) {
      openAuthModal("login", "Sign in (or create a free account) to create explainer videos.");
    } else if (e.status === 402) {
      switchView("pricing");
      showMsg("pricingMessage", e.message, true);
    } else {
      showMsg("genMessage", e.message, true);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate Chalkboard Video";
  }
}

let _libCache = [];
let _libFilterMode = "all";

function renderLibraryGrid() {
  const grid = $("libraryGrid");
  if (!grid) return;
  const q = String($("librarySearch")?.value || "").trim().toLowerCase();
  const filtered = _libCache.filter((m) => {
    if (_libFilterMode === "concept" && m.mode !== "concept") return false;
    if (_libFilterMode === "question" && m.mode === "concept") return false;
    if (q) {
      const hay = `${m.title || ""} ${m.topic || ""} ${m.job_id || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
  grid.innerHTML = filtered.length ? filtered.map((m) => {
    const r = m.render || {};
    const dur = r.duration_seconds ? `${Math.round(Number(r.duration_seconds))}s` : "";
    const tagTxt = m.renderer === "chalkboard" ? (m.engine_label || "Chalkboard 3D/2D") : (m.mode === "concept" ? "Concept" : "Question");
    const tagCls = m.renderer === "chalkboard" ? "green" : (m.mode === "concept" ? "green" : "amber");
    return `<div class="lib-card">
      <div class="lib-card-top">
        <span class="tag ${tagCls}">${escapeHtml(tagTxt)}</span>
        ${dur ? `<span class="lib-dur">${dur}</span>` : ""}
      </div>
      <h4>${escapeHtml(m.title || m.job_id)}</h4>
      <div class="muted-sm">${escapeHtml(m.topic || "")}</div>
      <div class="lib-actions">
        <button class="btn btn-secondary btn-sm lib-open-btn" data-open="${m.job_id}">Open Explainer</button>
        ${m.has_video ? `<a class="btn btn-ghost btn-sm" href="/api/videos/${m.job_id}/download" download>MP4</a>` : ""}
        <button class="btn btn-quiet-del btn-sm" data-del="${m.job_id}">Remove</button>
      </div>
    </div>`;
  }).join("") : `<div class="muted-sm">No matching explainers found.</div>`;

  grid.querySelectorAll("[data-open]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.open;
      const meta = _libCache.find((x) => x.job_id === id);
      switchView("studio");
      showPlayer(id, meta);
    });
  });
  grid.querySelectorAll("[data-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Remove this saved explainer?")) return;
      await fetchJson(`/api/videos/${encodeURIComponent(btn.dataset.del)}`, { method: "DELETE" });
      loadLibrary(); loadStats();
    });
  });
}

async function loadLibrary() {
  const data = await fetchJson("/api/videos");
  _libCache = (data.videos || []).filter((m) => m.has_audio || m.has_video || m.status === "done");
  renderLibraryGrid();
}

function getSelectedSeconds() {
  if ($("cbTargetSec")) return Math.max(15, Math.min(120, Number($("cbTargetSec").value) || 35));
  return 35;
}

function wireEvents() {
  document.querySelectorAll(".main-nav .nav-btn[data-view]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  document.querySelectorAll(".nav-dd-item[data-view]").forEach((b) => b.addEventListener("click", () => {
    switchView(b.dataset.view);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }));
  if ($("btnBrandHome")) $("btnBrandHome").addEventListener("click", () => { switchView("home"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("btnNavResources") && $("navResourcesMenu")) {
    $("btnNavResources").addEventListener("click", (ev) => {
      ev.stopPropagation();
      const menu = $("navResourcesMenu");
      const open = menu.classList.toggle("hidden") === false;
      $("btnNavResources").setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", (ev) => {
      const dd = $("navResourcesDd");
      if (dd && !dd.contains(ev.target)) {
        $("navResourcesMenu").classList.add("hidden");
        $("btnNavResources").setAttribute("aria-expanded", "false");
      }
    });
  }
  if ($("topSearchForm")) {
    $("topSearchForm").addEventListener("submit", (ev) => {
      ev.preventDefault();
      const q = ($("topGlobalSearch").value || "").trim();
      if (!q) return switchView("pyq");
      if ($("qFilterText")) $("qFilterText").value = q;
      switchView("pyq");
      setTimeout(() => {
        if ($("qFilterText")) $("qFilterText").scrollIntoView({ behavior: "smooth", block: "center" });
      }, 120);
    });
  }
  if ($("btnHeroStart")) $("btnHeroStart").addEventListener("click", () => { switchView("studio"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("btnHeroMock")) $("btnHeroMock").addEventListener("click", () => { switchView("mock"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("btnHeroChart")) $("btnHeroChart").addEventListener("click", () => {
    switchView("imp");
    setTimeout(() => {
      const tab = document.querySelector('#impTabs .nav-btn[data-itab="weightage"]');
      if (tab) tab.click();
    }, 80);
  });
  if ($("btnHeroRemindPyq")) $("btnHeroRemindPyq").addEventListener("click", () => { switchView("pyq"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("btnHeroRemindGo")) $("btnHeroRemindGo").addEventListener("click", () => { switchView("mock"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("btnHomeOpenDeals")) $("btnHomeOpenDeals").addEventListener("click", () => openEntryDealModal(true));
  if ($("btnHomeOpenAuth")) $("btnHomeOpenAuth").addEventListener("click", () => openAuthModal("login"));
  // Interactive Home Mini-Demo Tabs + Live 1-Question MCQ check
  document.querySelectorAll("#homeDemoTabs .demo-tab[data-demo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.demo;
      document.querySelectorAll("#homeDemoTabs .demo-tab").forEach((x) => {
        const active = x === btn;
        x.classList.toggle("active", active);
        x.setAttribute("aria-selected", String(active));
      });
      document.querySelectorAll(".demo-pane").forEach((p) => {
        p.classList.toggle("active", p.id === `demo-pane-${target}`);
      });
    });
  });
  if ($("btnDemoTryConcept")) {
    $("btnDemoTryConcept").addEventListener("click", () => {
      switchView("studio");
      switchTab("concept");
      if ($("conceptTitle")) { $("conceptTitle").focus(); }
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }
  const demoRes = $("homeDemoMcqResult");
  document.querySelectorAll("#homeDemoMcq .demo-opt").forEach((btn) => {
    btn.addEventListener("click", () => {
      const picked = Number(btn.dataset.demoOpt);
      const correct = 1; // (2) 30 m/s
      document.querySelectorAll("#homeDemoMcq .demo-opt").forEach((o) => {
        const oi = Number(o.dataset.demoOpt);
        o.classList.remove("is-correct", "is-wrong");
        if (oi === correct) o.classList.add("is-correct");
        else if (oi === picked) o.classList.add("is-wrong");
      });
      if (demoRes) {
        const ok = picked === correct;
        demoRes.className = `demo-mcq-result ${ok ? "ok" : "wrong"}`;
        demoRes.innerHTML = `<b>${ok ? "Correct (+4 marks)" : "Not quite (−1 mark)"} — Answer is (2) 30 m/s.</b> Using v = u + gt with u = 0, g = 10 m/s², t = 3 s gives v = 0 + 10 × 3 = <b>30 m/s</b>.`;
      }
    });
  });
  document.querySelectorAll("[data-hero-exam]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const ex = btn.dataset.heroExam;
      switchView("hub");
      setTimeout(() => {
        const exTab = document.querySelector(`#hubExamTabs .tab[data-hexam="${ex}"]`);
        if (exTab) exTab.click();
      }, 120);
    });
  });
  document.querySelectorAll("#sourceTabs .tab[data-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

  const dz = $("dropzone"), inp = $("imageInput");
  const handleFile = (f) => {
    if (!f || !f.type.startsWith("image/")) return;
    state.imageFile = f;
    $("imagePreview").src = URL.createObjectURL(f);
    $("imagePreview").classList.remove("hidden");
    $("dropPrompt").classList.add("hidden");
  };
  inp.addEventListener("change", () => handleFile(inp.files[0]));
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("drag"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("drag"));
  dz.addEventListener("drop", (e) => { e.preventDefault(); dz.classList.remove("drag"); handleFile(e.dataTransfer.files[0]); });
  window.addEventListener("paste", (e) => {
    if (state.activeView !== "studio") return;
    const items = e.clipboardData?.items || [];
    for (const it of items) {
      if (it.type && it.type.startsWith("image/")) {
        const f = it.getAsFile();
        if (f) { switchTab("image"); handleFile(f); break; }
      }
    }
  });
  if ($("cbTabHtml")) $("cbTabHtml").addEventListener("click", () => {
    if (state.currentJobId) setChalkboardViewMode("html", state.currentJobId, Boolean(state.currentMeta?.has_video), state.currentSpec, state.currentPlayerHtml);
  });
  if ($("cbTabMp4")) $("cbTabMp4").addEventListener("click", () => {
    if (state.currentJobId && state.currentMeta?.has_video) setChalkboardViewMode("mp4", state.currentJobId, true);
  });
  if ($("btnExportCbMp4")) $("btnExportCbMp4").addEventListener("click", () => {
    if (state.currentJobId) exportCurrentChalkboardMp4(state.currentJobId);
  });

  $("btnGenerateSpec").addEventListener("click", generateSpec);
  $("btnRefreshLib").addEventListener("click", () => { loadLibrary(); loadStats(); });

  // Archive filters
  ["archExam", "archYear", "chkShowDups"].forEach((id) => $(id).addEventListener("change", loadArchive));
  $("archSearch").addEventListener("input", loadArchive);
  $("btnIndexBatch").addEventListener("click", startBatchIndex);
  $("btnResyncPapers").addEventListener("click", async () => { await fetchJson("/api/papers/sync", { method: "POST" }); loadStats(); loadArchive(); });
  ["qFilterExam", "qFilterSubject"].forEach((id) => $(id).addEventListener("change", loadPyqQuestions));
  $("qFilterTopic").addEventListener("change", loadPyqQuestions);
  $("qFilterText").addEventListener("input", loadPyqQuestions);

  // Library filter controls
  document.querySelectorAll("#libraryFilterTabs .tab[data-lf]").forEach((b) => {
    b.addEventListener("click", () => {
      _libFilterMode = b.dataset.lf || "all";
      document.querySelectorAll("#libraryFilterTabs .tab").forEach((x) => x.classList.toggle("active", x === b));
      renderLibraryGrid();
    });
  });
  if ($("librarySearch")) $("librarySearch").addEventListener("input", renderLibraryGrid);

  // Generator controls
  ["genExam", "genSubject"].forEach((id) => $(id).addEventListener("change", () => refreshGenTopics()));
  $("genTopic").addEventListener("change", loadReferencePreview);
  $("btnGenQuestions").addEventListener("click", runQuestionGenerator);

  // Auth & Billing controls
  $("btnOpenLogin").addEventListener("click", () => openAuthModal("login"));
  $("btnOpenSignup").addEventListener("click", () => openAuthModal("signup"));
  $("btnCloseAuth").addEventListener("click", () => $("authModal").classList.add("hidden"));
  $("authTabLogin").addEventListener("click", () => openAuthModal("login"));
  $("authTabSignup").addEventListener("click", () => openAuthModal("signup"));
  $("authForm").addEventListener("submit", submitAuthForm);
  $("btnLogout").addEventListener("click", doLogout);
  $("userChip").addEventListener("click", () => switchView("pricing"));
  $("userChip").style.cursor = "pointer";
  document.querySelectorAll(".cycle-btn[data-cycle]").forEach((b) => {
    b.addEventListener("click", () => {
      state.billingCycle = b.dataset.cycle;
      syncCycleToggles();
      renderPlans();
      renderEntryDeals();
    });
  });
  if ($("btnOpenDeals")) $("btnOpenDeals").addEventListener("click", () => openEntryDealModal(true));
  if ($("btnQuickDeals")) $("btnQuickDeals").addEventListener("click", () => openEntryDealModal(true));
  if ($("btnGuestOpenAuth")) $("btnGuestOpenAuth").addEventListener("click", () => openAuthModal("login"));
  if ($("btnGuestViewPlans")) $("btnGuestViewPlans").addEventListener("click", () => switchView("pricing"));
  if ($("btnGuestGoogleFallback")) $("btnGuestGoogleFallback").addEventListener("click", () => onGoogleFallbackClick(true));
  if ($("btnGoogleFallback")) $("btnGoogleFallback").addEventListener("click", () => onGoogleFallbackClick(false));
  document.querySelectorAll("[data-quick-view]").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchView(btn.dataset.quickView);
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });
  if ($("btnPromoViewDeals")) $("btnPromoViewDeals").addEventListener("click", () => openEntryDealModal(true));
  if ($("btnPromoSignup")) $("btnPromoSignup").addEventListener("click", () => openAuthModal("signup"));
  if ($("btnDismissPromo")) $("btnDismissPromo").addEventListener("click", () => {
    sessionStorage.setItem("sv_promo_dismissed", "1");
    $("promoTopBar").classList.add("hidden");
  });
  if ($("btnCloseEntryDeal")) $("btnCloseEntryDeal").addEventListener("click", closeEntryDealModal);
  if ($("btnDealContinueGuest")) $("btnDealContinueGuest").addEventListener("click", closeEntryDealModal);
  if ($("btnDealStartFree")) $("btnDealStartFree").addEventListener("click", () => { closeEntryDealModal(); openAuthModal("signup"); });
  if ($("btnDealSignIn")) $("btnDealSignIn").addEventListener("click", () => { closeEntryDealModal(); openAuthModal("login"); });
  if ($("btnEntryCompareAll")) $("btnEntryCompareAll").addEventListener("click", () => { switchView("pricing"); window.scrollTo({ top: 0, behavior: "smooth" }); });
  if ($("entryTabSignup")) $("entryTabSignup").addEventListener("click", () => setEntryAuthMode("signup"));
  if ($("entryTabLogin")) $("entryTabLogin").addEventListener("click", () => setEntryAuthMode("login"));
  if ($("entryAuthForm")) $("entryAuthForm").addEventListener("submit", submitEntryAuthForm);
  if ($("entryDealModal")) $("entryDealModal").addEventListener("click", (e) => {
    if (e.target === $("entryDealModal")) closeEntryDealModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if ($("navResourcesMenu")) $("navResourcesMenu").classList.add("hidden");
      if ($("btnNavResources")) $("btnNavResources").setAttribute("aria-expanded", "false");
      closeEntryDealModal();
      $("authModal").classList.add("hidden");
      $("demoPayModal").classList.add("hidden");
      $("settingsModal").classList.add("hidden");
      $("pdfModal").classList.add("hidden");
      $("pdfFrame").src = "";
    }
  });
  $("btnCloseDemoPay").addEventListener("click", () => $("demoPayModal").classList.add("hidden"));
  $("btnCancelDemoPay").addEventListener("click", () => $("demoPayModal").classList.add("hidden"));
  $("btnConfirmDemoPay").addEventListener("click", confirmDemoPayment);

  // PDF Modal
  if ($("btnDetachQImg")) {
    $("btnDetachQImg").addEventListener("click", () => {
      state.questionSourceId = null;
      $("attachedQImgBanner").classList.add("hidden");
    });
  }
  $("btnClosePdf").addEventListener("click", () => { $("pdfModal").classList.add("hidden"); $("pdfFrame").src = ""; });
}

(async function init() {
  state.player = new window.StudyVideoPlayer({
    canvas: $("liveCanvas"),
    audio: $("liveAudio"),
    scrub: $("liveScrub"),
    timeLabel: $("liveTime"),
    playBtn: $("livePlayBtn"),
    speedSel: $("liveSpeed"),
    downloadBtn: $("liveDownloadBtn"),
  });
  wireEvents();
  await loadConfig();
  await loadAuthConfig();
  await loadCurrentUser();
  await loadPlans();
  await loadStats();
  if (window.loadPricingRoadmap) window.loadPricingRoadmap();
  await loadTopicsCatalog();
  await loadLibrary();
})();
