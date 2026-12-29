/* Important Exam Guides, Weightage Blueprints, NEET 2026 Trend, Clickable PYQ Links & Official Syllabus (imp/) */
(function () {
  const iState = {
    summary: null,
    tab: "catalog",
    exam: "JEE", // used in concepts, weightage, links
    wtMode: "jee_weightage", // "jee_weightage" | "neet_weightage" | "neet_2027"
    subject: "",
    priority: "",
    q: "",
    searchTimer: null,
  };

  function el(id) { return document.getElementById(id); }
  function esc(s) { return window.escapeHtml ? window.escapeHtml(s) : String(s ?? ""); }

  function safeExtUrl(url) {
    const u = String(url || "").trim();
    return /^https?:\/\//i.test(u) ? u : "";
  }

  function fmtSize(bytes) {
    const kb = Math.round((Number(bytes) || 0) / 1024);
    return kb >= 1024 ? `${(kb / 1024).toFixed(2)} MB` : `${kb} KB`;
  }

  function sendConceptToStudio(topic) {
    if (typeof window.switchView === "function") window.switchView("studio");
    if (typeof window.switchTab === "function") window.switchTab("concept");
    const inp = document.getElementById("conceptTitle");
    if (inp) {
      inp.value = String(topic || "").trim();
      inp.focus();
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  window.sendConceptToStudio = sendConceptToStudio;

  function renderKpis(s) {
    if (!s || !el("impKpiRow")) return;
    el("impKpiRow").innerHTML = `
      <span class="imp-kpi"><b>${s.unique_guides}</b> Unique PDFs</span>
      <span class="imp-kpi"><b>${s.jee_total_concepts}</b> JEE Concepts</span>
      <span class="imp-kpi"><b>${s.jee_pyq_links + s.neet_pyq_links}</b> Clickable PYQs</span>
      <span class="imp-kpi"><b>${s.neet_syllabus_units}</b> Official Units</span>`;
  }

  function syncFilterBar() {
    const bar = el("impFilterBar");
    const exT = el("impExamToggle");
    const subjSel = el("impSubjectFilter");
    const prioSel = el("impPriorityFilter");
    const search = el("impSearch");

    if (iState.tab === "trend") {
      bar.classList.add("hidden");
      return;
    }
    bar.classList.remove("hidden");

    // Exam toggle buttons
    if (iState.tab === "concepts" || iState.tab === "links") {
      exT.classList.remove("hidden");
      exT.innerHTML = `
        <button type="button" class="tab ${iState.exam === "JEE" ? "active" : ""}" data-iex="JEE">JEE Main</button>
        <button type="button" class="tab ${iState.exam === "NEET" ? "active" : ""}" data-iex="NEET">NEET</button>`;
      exT.querySelectorAll("[data-iex]").forEach((b) => b.addEventListener("click", () => {
        iState.exam = b.dataset.iex;
        iState.subject = "";
        syncFilterBar();
        loadCurrentTab();
      }));
    } else if (iState.tab === "weightage") {
      exT.classList.remove("hidden");
      exT.innerHTML = `
        <button type="button" class="tab ${iState.wtMode === "jee_weightage" ? "active" : ""}" data-iwt="jee_weightage">JEE Main</button>
        <button type="button" class="tab ${iState.wtMode === "neet_weightage" ? "active" : ""}" data-iwt="neet_weightage">NEET 2021–25</button>
        <button type="button" class="tab ${iState.wtMode === "neet_2027" ? "active" : ""}" data-iwt="neet_2027">NEET 2027</button>`;
      exT.querySelectorAll("[data-iwt]").forEach((b) => b.addEventListener("click", () => {
        iState.wtMode = b.dataset.iwt;
        iState.subject = "";
        syncFilterBar();
        loadCurrentTab();
      }));
    } else {
      exT.classList.add("hidden");
      exT.innerHTML = "";
    }

    // Subject dropdown options per tab
    let subjects = [];
    if (iState.tab === "concepts") {
      subjects = iState.exam === "JEE" ? ["Physics", "Chemistry", "Mathematics"] : ["Biology", "Chemistry", "Physics"];
    } else if (iState.tab === "weightage") {
      subjects = iState.wtMode === "jee_weightage" ? ["Mathematics", "Physics", "Chemistry"]
        : iState.wtMode === "neet_weightage" ? ["Physics", "Chemistry", "Biology"]
        : ["Botany", "Zoology", "Physics", "Chemistry"];
    } else if (iState.tab === "links") {
      subjects = iState.exam === "JEE" ? ["Mathematics", "Physics", "Chemistry"] : ["Biology", "Botany", "Zoology", "Chemistry", "Physics"];
    } else if (iState.tab === "syllabus") {
      subjects = ["Physics", "Chemistry", "Biology"];
    }
    subjSel.classList.toggle("hidden", !subjects.length);
    if (subjects.length) {
      subjSel.innerHTML = `<option value="">All Subjects</option>` + subjects.map((s) => `<option value="${esc(s)}" ${iState.subject === s ? "selected" : ""}>${esc(s)}</option>`).join("");
    }

    // Priority filter only for JEE concepts
    prioSel.classList.toggle("hidden", !(iState.tab === "concepts" && iState.exam === "JEE"));
    if (iState.tab !== "concepts" || iState.exam !== "JEE") {
      iState.priority = "";
      prioSel.value = "";
    }
    search.placeholder = iState.tab === "catalog"
      ? "Search guides by title, exam or category..."
      : iState.tab === "syllabus"
      ? "Search official NMC units or topics (e.g. optics, PCR, equilibrium)..."
      : iState.tab === "links"
      ? "Search chapter name or status (REDUCED / REMOVED)..."
      : "Search chapters, concepts, formulas...";
  }

  async function loadCurrentTab() {
    const body = el("impBody");
    body.innerHTML = `<div class="muted-sm" style="padding:18px;">Loading...</div>`;
    try {
      if (iState.tab === "catalog") {
        const qs = new URLSearchParams({ section: "catalog", q: iState.q });
        const d = await window.fetchJson(`/api/imp/data?${qs}`);
        renderCatalog(d);
      } else if (iState.tab === "concepts") {
        const section = iState.exam === "JEE" ? "jee_concepts" : "neet_concepts";
        const qs = new URLSearchParams({ section, subject: iState.subject, priority: iState.priority, q: iState.q });
        const d = await window.fetchJson(`/api/imp/data?${qs}`);
        if (iState.exam === "JEE") renderJeeConcepts(d);
        else renderNeetConcepts(d);
      } else if (iState.tab === "weightage") {
        const qs = new URLSearchParams({ section: iState.wtMode, subject: iState.subject, q: iState.q });
        const d = await window.fetchJson(`/api/imp/data?${qs}`);
        if (iState.wtMode === "jee_weightage") renderJeeWeightage(d);
        else if (iState.wtMode === "neet_weightage") renderNeetWeightage(d);
        else renderNeet2027(d);
      } else if (iState.tab === "trend") {
        const d = await window.fetchJson("/api/imp/data?section=neet_trend");
        renderNeetTrend(d);
      } else if (iState.tab === "links") {
        const section = iState.exam === "JEE" ? "jee_pyq_index" : "neet_pyq_index";
        const qs = new URLSearchParams({ section, subject: iState.subject, q: iState.q });
        const d = await window.fetchJson(`/api/imp/data?${qs}`);
        renderLinks(d, iState.exam === "JEE");
      } else if (iState.tab === "syllabus") {
        const qs = new URLSearchParams({ section: "neet_syllabus", subject: iState.subject, q: iState.q });
        const d = await window.fetchJson(`/api/imp/data?${qs}`);
        renderNeetSyllabus(d);
      }
    } catch (e) {
      body.innerHTML = `<div class="msg-box err">${esc(e.message)}</div>`;
    }
  }

  function openGuideSection(sec) {
    if (sec === "jee_concepts") { iState.tab = "concepts"; iState.exam = "JEE"; }
    else if (sec === "neet_concepts") { iState.tab = "concepts"; iState.exam = "NEET"; }
    else if (sec === "jee_weightage") { iState.tab = "weightage"; iState.wtMode = "jee_weightage"; }
    else if (sec === "neet_weightage") { iState.tab = "weightage"; iState.wtMode = "neet_weightage"; }
    else if (sec === "neet_2027") { iState.tab = "weightage"; iState.wtMode = "neet_2027"; }
    else if (sec === "neet_trend") { iState.tab = "trend"; }
    else if (sec === "jee_pyq_index") { iState.tab = "links"; iState.exam = "JEE"; }
    else if (sec === "neet_pyq_index") { iState.tab = "links"; iState.exam = "NEET"; }
    else if (sec === "neet_syllabus") { iState.tab = "syllabus"; }
    else return;
    iState.subject = "";
    iState.q = "";
    if (el("impSearch")) el("impSearch").value = "";
    document.querySelectorAll("#impTabs .nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.itab === iState.tab));
    syncFilterBar();
    loadCurrentTab();
  }

  function renderCatalog(d) {
    const items = d.items || [];
    const dups = d.duplicates || [];
    const body = el("impBody");
    const dupNote = dups.length ? `
      <div class="imp-dedup-note muted-sm" style="margin-top:14px;background:transparent;border:0;padding:4px 2px;">
        Showing ${items.length} unique guides (${dups.length} duplicate PDF hidden automatically).
      </div>` : "";
    body.innerHTML = (items.length ? `
      <div class="imp-card-grid">
        ${items.map((g) => `
          <div class="imp-card">
            <div class="mini-actions" style="margin-bottom:8px;">
              <span class="tag ${g.exam === "NEET" ? "green" : "violet"}">${esc(g.exam)}</span>
              <span class="tag">${esc(g.category)}</span>
            </div>
            <h3>${esc(g.title)}</h3>
            <p class="muted-sm" style="margin:6px 0 10px;line-height:1.45;">${esc(g.summary)}</p>
            <div class="imp-meta-line">${g.pages} pages • ${fmtSize(g.size_bytes)} • <b>${esc(g.stat_label)}</b></div>
            <div class="imp-card-actions calm-actions">
              <button type="button" class="btn btn-primary btn-sm" data-open-sec="${esc(g.section)}">Explore Data</button>
              <div class="imp-inline-links">
                <button type="button" class="imp-text-link" data-view-imp="${esc(g.filename)}" data-title="${esc(g.title)}">View PDF</button>
                <span class="muted-sm">·</span>
                <a class="imp-text-link" href="/api/imp/pdf?name=${encodeURIComponent(g.filename)}&download=1" download>Download</a>
              </div>
            </div>
          </div>`).join("")}
      </div>` : `<div class="muted-sm">No guides match your search.</div>`) + dupNote;

    body.querySelectorAll("[data-open-sec]").forEach((b) => b.addEventListener("click", () => openGuideSection(b.dataset.openSec)));
    body.querySelectorAll("[data-view-imp]").forEach((b) => b.addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer(`imp/${b.dataset.viewImp}`, b.dataset.title, 1);
    }));
  }

  function prioClass(p) {
    const u = String(p || "").toUpperCase();
    if (u.includes("VERY HIGH")) return "vhigh";
    if (u.includes("HIGH")) return "high";
    return "med";
  }

  function renderJeeConcepts(d) {
    const chaps = d.chapters || [];
    const body = el("impBody");
    if (!chaps.length) { body.innerHTML = `<div class="muted-sm">No concepts match this filter.</div>`; return; }
    body.innerHTML = `
      <div class="muted-sm" style="margin-bottom:10px;">Showing <b>${d.total_concepts}</b> concepts across <b>${chaps.length}</b> chapters from <i>JEE Main Most Asked Concepts</i>. Click <b>Explain</b> to open any concept directly in the Concept tab.</div>
      ${chaps.map((ch) => `
        <div class="imp-chap-group">
          <div class="imp-chap-head">
            <div>
              <span class="tag violet">${esc(ch.subject)}</span>
              <span class="tag">${esc(ch.year_level)}</span>
              <span class="imp-prio-pill ${prioClass(ch.chapter_priority)}">${esc(ch.chapter_priority)}</span>
              <strong>${esc(ch.chapter)}</strong>
            </div>
            <button type="button" class="btn btn-ghost btn-sm" data-pdf-pg="${ch.page}">${window.uiIcon("file")} Guide p.${ch.page}</button>
          </div>
          <div class="imp-concept-grid">
            ${ch.concepts.map((c) => `
              <div class="imp-cpt-card">
                <div class="imp-cpt-top">
                  <span class="imp-prio-pill ${prioClass(c.priority)}">${esc(c.priority)}</span>
                  <button type="button" class="btn btn-secondary btn-sm" data-explain="${esc(c.title + " (" + ch.chapter + ")")}">${window.uiIcon("bulb")} Explain</button>
                </div>
                <h4>${c.num}. ${esc(c.title)}</h4>
                <p>${esc(c.summary)}</p>
                ${c.formulas ? `<div class="imp-formula-line"><b>Formula / Rule:</b> ${esc(c.formulas)} ${c.has_glyph_note ? `<span class="tag amber" title="PDF subscript glyph — click Guide PDF page to see exact subscript">Check PDF p.${c.page}</span>` : ""}</div>` : ""}
              </div>`).join("")}
          </div>
        </div>`).join("")}`;
    body.querySelectorAll("[data-explain]").forEach((b) => b.addEventListener("click", () => sendConceptToStudio(b.dataset.explain)));
    body.querySelectorAll("[data-pdf-pg]").forEach((b) => b.addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/JEE  MOST ASKED CONCEPTS [[CHAPTER WISE].pdf", `JEE Most Asked Concepts (p.${b.dataset.pdfPg})`, Number(b.dataset.pdfPg));
    }));
  }

  function renderNeetConcepts(d) {
    const items = d.items || [];
    const body = el("impBody");
    if (!items.length) { body.innerHTML = `<div class="muted-sm">No concepts match this filter.</div>`; return; }
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 10px;">
        <span class="muted-sm"><b>${items.length}</b> high-yield NEET chapter groups with estimated PYQ share percentages.</span>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewNeetCptPdf">${window.uiIcon("file")} Open Source PDF</button>
      </div>
      <div class="imp-concept-grid">
        ${items.map((x) => `
          <div class="imp-cpt-card">
            <div class="imp-cpt-top">
              <div class="mini-actions">
                <span class="tag green">${esc(x.subject)}</span>
                <span class="tag amber">${esc(x.approx_share)} share</span>
              </div>
              <button type="button" class="btn btn-secondary btn-sm" data-explain="${esc(x.chapter)}">${window.uiIcon("bulb")} Explain</button>
            </div>
            <h4>#${x.num} ${esc(x.chapter)}</h4>
            <p>${esc(x.concepts)}</p>
          </div>`).join("")}
      </div>`;
    if (el("btnViewNeetCptPdf")) el("btnViewNeetCptPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/Neet most asked Concepts  of all subjects.pdf", "NEET Most Asked Concepts", 1);
    });
    body.querySelectorAll("[data-explain]").forEach((b) => b.addEventListener("click", () => sendConceptToStudio(b.dataset.explain)));
  }

  function renderJeeWeightage(d) {
    const rows = d.rows || [];
    const body = el("impBody");
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 10px;">
        <span class="muted-sm">Expected questions per JEE Main paper by Intermediate 1st &amp; 2nd Year (<b>${rows.length}</b> chapters).</span>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewJeeWtPdf">${window.uiIcon("file")} View Weightage PDF</button>
      </div>
      <div class="table-wrap" style="max-height:540px;">
        <table class="papers-table">
          <thead><tr><th>Subject</th><th>Year</th><th>#</th><th>Chapter</th><th>Expected Qs / Paper</th><th>Action</th></tr></thead>
          <tbody>
            ${rows.map((r) => `
              <tr>
                <td><span class="tag violet">${esc(r.subject)}</span></td>
                <td>${esc(r.year_level)}</td>
                <td>${r.sno}</td>
                <td><b>${esc(r.chapter)}</b></td>
                <td><span class="tag green">${esc(r.expected_qs)}</span></td>
                <td><button type="button" class="btn btn-ghost btn-sm" data-explain="${esc(r.chapter)}">${window.uiIcon("bulb")} Explain</button></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    if (el("btnViewJeeWtPdf")) el("btnViewJeeWtPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/JEE_Main_Complete_Syllabus_Weightage.pdf", "JEE Main Syllabus & Weightage", 1);
    });
    body.querySelectorAll("[data-explain]").forEach((b) => b.addEventListener("click", () => sendConceptToStudio(b.dataset.explain)));
  }

  function renderNeetWeightage(d) {
    const pattern = d.pattern || [];
    const rows = d.chapters || [];
    const body = el("impBody");
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 10px;">
        <span class="muted-sm">NEET-UG Exam Pattern (<b>${d.total_questions} Qs • ${d.total_marks} Marks</b>) &amp; 2021–2025 chapter question ranges.</span>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewNeetWtPdf">${window.uiIcon("file")} View Weightage PDF</button>
      </div>
      <div class="imp-pattern-strip">
        ${pattern.map((p) => `<div class="imp-pat-card"><strong>${esc(p.subject)}</strong><span>${p.questions} Qs • ${p.marks} Marks</span></div>`).join("")}
      </div>
      <div class="table-wrap" style="max-height:500px;margin-top:12px;">
        <table class="papers-table">
          <thead><tr><th>Subject</th><th>Year</th><th>#</th><th>Chapter</th><th>Est. Questions</th><th>Action</th></tr></thead>
          <tbody>
            ${rows.map((r) => `
              <tr>
                <td><span class="tag green">${esc(r.subject)}</span></td>
                <td>${esc(r.year_level)}</td>
                <td>${r.sno}</td>
                <td><b>${esc(r.chapter)}</b></td>
                <td><span class="tag amber">${esc(r.est_qs)}</span></td>
                <td><button type="button" class="btn btn-ghost btn-sm" data-explain="${esc(r.chapter)}">${window.uiIcon("bulb")} Explain</button></td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    if (el("btnViewNeetWtPdf")) el("btnViewNeetWtPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/NEET[ SUBJECTS &Chapters wise Weightage].pdf", "NEET Subjects & Chapters Weightage", 1);
    });
    body.querySelectorAll("[data-explain]").forEach((b) => b.addEventListener("click", () => sendConceptToStudio(b.dataset.explain)));
  }

  function renderNeet2027(d) {
    const rows = d.rows || [];
    const hls = d.highlights || [];
    const body = el("impBody");
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 10px;">
        <span class="muted-sm"><b>NEET 2027</b> Subject &amp; Chapter-Wise Weightage (Botany, Zoology, Physics, Chemistry).</span>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewNeet27Pdf">${window.uiIcon("file")} View NEET 2027 PDF</button>
      </div>
      ${hls.length ? `<div class="imp-hl-grid">${hls.map((h) => `<div class="imp-hl-card"><b>${esc(h.subject)} Highlights:</b> <span>${esc(h.text)}</span></div>`).join("")}</div>` : ""}
      <div class="table-wrap" style="max-height:520px;margin-top:12px;">
        <table class="papers-table">
          <thead><tr><th>Subject</th><th>Class</th><th>Chapter / Topic</th><th>Qs</th><th>Marks</th><th>Weightage</th></tr></thead>
          <tbody>
            ${rows.map((r) => `
              <tr class="${r.is_subtopic ? "imp-subrow" : ""}">
                <td><span class="tag green">${esc(r.subject)}${r.branch ? ` • ${esc(r.branch)}` : ""}</span></td>
                <td>${esc(r.year_level)}</td>
                <td>${r.is_subtopic ? `<span class="muted-sm">↳ ${esc(r.chapter)}</span>` : `<b>${esc(r.chapter)}</b>`}</td>
                <td>${r.questions}</td>
                <td>${r.marks}</td>
                <td>${r.weightage_pct !== null ? `<div class="imp-bar-wrap"><div class="imp-bar" style="width:${Math.min(100, r.weightage_pct * 3.4)}%"></div><span>${r.weightage_pct}%</span></div>` : `<span class="muted-sm">—</span>`}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>`;
    if (el("btnViewNeet27Pdf")) el("btnViewNeet27Pdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/NEET 2027 SUBJECT& CHAPTER WISE WEIGHTAGE.pdf", "NEET 2027 Chapter-Wise Weightage", 1);
    });
  }

  function renderNeetTrend(d) {
    const cw = d.class_wise || [];
    const qt = d.question_types || [];
    const body = el("impBody");
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 12px;">
        <div>
          <h3 style="margin:0;">NEET 2026 Paper &amp; Trend Analysis</h3>
          <div class="muted-sm">Source: ${esc(d.source || "NEET 2026 Analysis")} • Exact duplicate file deduplicated automatically.</div>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewTrendPdf">${window.uiIcon("file")} View Trend PDF</button>
      </div>

      <div class="row-2" style="align-items:start;gap:16px;">
        <div class="hub-box">
          <h4 class="hub-sec-title" style="margin:0 0 10px;">Class 11 vs Class 12 Distribution</h4>
          <div class="imp-split-list">
            ${cw.map((r) => `
              <div class="imp-split-row">
                <div class="imp-split-head"><b>${esc(r.subject)}</b><span class="muted-sm">Class 11: ${r.c11_q} (${r.c11_pct}%) • Class 12: ${r.c12_q} (${r.c12_pct}%)</span></div>
                <div class="imp-dual-bar">
                  <div class="bar-c11" style="width:${r.c11_pct}%"></div>
                  <div class="bar-c12" style="width:${r.c12_pct}%"></div>
                </div>
              </div>`).join("")}
          </div>
          <div class="imp-legend"><span><i class="lg-c11"></i> Class 11</span><span><i class="lg-c12"></i> Class 12</span></div>
          <ul class="hub-bullets" style="margin-top:10px;">${(d.takeaways_class || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
        </div>

        <div class="hub-box">
          <h4 class="hub-sec-title" style="margin:0 0 10px;">Question Format Distribution (180 Qs)</h4>
          <div class="table-wrap" style="max-height:none;">
            <table class="papers-table">
              <thead><tr><th>Subject</th><th>Single MCQ</th><th>Stmt I&amp;II</th><th>Multi-Stmt</th><th>A&amp;R</th><th>Match</th><th>Diagram</th><th>Total</th></tr></thead>
              <tbody>
                ${qt.map((r) => `
                  <tr class="${r.subject === "Total" ? "imp-total-row" : ""}">
                    <td><b>${esc(r.subject)}</b></td>
                    <td>${r.single_mcq}</td>
                    <td>${r.stmt_1_2}</td>
                    <td>${r.multi_stmt}</td>
                    <td>${r.assertion_reason}</td>
                    <td>${r.match_column}</td>
                    <td>${r.diagram}</td>
                    <td><b>${r.total}</b></td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
          <ul class="hub-bullets" style="margin-top:10px;">${(d.takeaways_types || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
        </div>
      </div>`;
    if (el("btnViewTrendPdf")) el("btnViewTrendPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/Neet 2026  [PYQ'S]Trend analysis.pdf", "NEET 2026 PYQ Trend Analysis", 1);
    });
  }

  function renderLinks(d, isJee) {
    const hubs = d.hub_links || [];
    const chaps = d.chapters || [];
    const body = el("impBody");
    const pdfName = isJee
      ? "JEE_Main_Chapter_Wise_PYQs_–_All_Subjects_Index_with_clickable_practice.pdf"
      : "NEET_Chapter_WISE_PYQ'S_WITH_CLICKABLE_PRACTICE_LINKS_for_all_Subjects.pdf";
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 10px;">
        <div class="mini-actions">
          ${hubs.map((h) => {
            const u = safeExtUrl(h.url);
            return u ? `<a class="btn btn-secondary btn-sm" href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(h.label)} ↗</a>` : "";
          }).join("")}
        </div>
        <button type="button" class="btn btn-ghost btn-sm" id="btnViewIdxPdf">${window.uiIcon("file")} Open Index PDF</button>
      </div>
      <div class="table-wrap" style="max-height:540px;">
        <table class="papers-table">
          <thead>
            <tr>
              <th>Subject</th>
              <th>#</th>
              <th>Chapter</th>
              ${isJee ? `<th>Status</th><th>2026 | 2025 Qs</th>` : ""}
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${chaps.map((r) => {
              const u = safeExtUrl(r.url);
              const statusTag = !isJee ? ""
                : r.status === "REMOVED" ? `<span class="tag coral">REMOVED</span>`
                : r.status === "REDUCED" ? `<span class="tag amber">REDUCED</span>`
                : `<span class="tag green">ACTIVE</span>`;
              return `
                <tr>
                  <td><span class="tag ${isJee ? "violet" : "green"}">${esc(r.subject)}</span></td>
                  <td>${r.num}</td>
                  <td><b>${esc(r.chapter)}</b></td>
                  ${isJee ? `<td>${statusTag}</td><td>${r.q_2026} Qs | ${r.q_2025} Qs</td>` : ""}
                  <td class="mini-actions">
                    ${u ? `<a class="btn btn-primary btn-sm" href="${esc(u)}" target="_blank" rel="noopener noreferrer">Practice PYQs →</a>` : ""}
                    <button type="button" class="btn btn-ghost btn-sm" data-explain="${esc(r.chapter)}">${window.uiIcon("bulb")} Explain</button>
                  </td>
                </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>`;
    if (el("btnViewIdxPdf")) el("btnViewIdxPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer(`imp/${pdfName}`, isJee ? "JEE Main Clickable PYQ Index" : "NEET Clickable PYQ Index", 1);
    });
    body.querySelectorAll("[data-explain]").forEach((b) => b.addEventListener("click", () => sendConceptToStudio(b.dataset.explain)));
  }

  function renderNeetSyllabus(d) {
    const units = d.units || [];
    const body = el("impBody");
    body.innerHTML = `
      <div class="card-head" style="margin:0 0 12px;">
        <div>
          <span class="tag green">OFFICIAL NOTICE • ${esc(d.notice_date || "22 Dec 2025")}</span>
          <strong style="margin-left:8px;">${esc(d.authority || "NMC / NTA")} — ${esc(d.academic_session || "NEET (UG)")}</strong>
          <div class="muted-sm">Showing <b>${units.length}</b> units (cleaned of government eOffice headers &amp; footers).</div>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" id="btnViewOfficialPdf">${window.uiIcon("file")} Open Official Syllabus PDF</button>
      </div>
      <div class="imp-syl-list">
        ${units.map((u) => `
          <details class="imp-syl-item">
            <summary>
              <span class="tag green">${esc(u.subject)}${u.branch ? ` • ${esc(u.branch)}` : ""}</span>
              <span class="tag">UNIT ${u.unit_num}</span>
              <b>${esc(u.title)}</b>
              <span class="muted-sm" style="margin-left:auto;">PDF p.${u.page}</span>
            </summary>
            <div class="imp-syl-body">${esc(u.topics)}</div>
          </details>`).join("")}
      </div>`;
    if (el("btnViewOfficialPdf")) el("btnViewOfficialPdf").addEventListener("click", () => {
      if (window.openPdfViewer) window.openPdfViewer("imp/NEET[ NTA Official Syllabus].pdf", "Official NMC / NTA NEET Syllabus", 1);
    });
  }

  function wireImpEvents() {
    document.querySelectorAll("#impTabs .nav-btn[data-itab]").forEach((b) => {
      b.addEventListener("click", () => {
        iState.tab = b.dataset.itab;
        iState.subject = "";
        iState.q = "";
        if (el("impSearch")) el("impSearch").value = "";
        document.querySelectorAll("#impTabs .nav-btn").forEach((x) => x.classList.toggle("active", x === b));
        syncFilterBar();
        loadCurrentTab();
      });
    });
    if (el("impSubjectFilter")) el("impSubjectFilter").addEventListener("change", (e) => {
      iState.subject = e.target.value;
      loadCurrentTab();
    });
    if (el("impPriorityFilter")) el("impPriorityFilter").addEventListener("change", (e) => {
      iState.priority = e.target.value;
      loadCurrentTab();
    });
    if (el("impSearch")) el("impSearch").addEventListener("input", (e) => {
      iState.q = e.target.value.trim();
      clearTimeout(iState.searchTimer);
      iState.searchTimer = setTimeout(loadCurrentTab, 160);
    });
  }

  window.loadImpGuides = async function () {
    if (!iState.summary) {
      try {
        iState.summary = await window.fetchJson("/api/imp/summary");
        renderKpis(iState.summary);
      } catch (e) {
        el("impBody").innerHTML = `<div class="msg-box err">${esc(e.message)}</div>`;
        return;
      }
    }
    syncFilterBar();
    loadCurrentTab();
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireImpEvents);
  } else {
    wireImpEvents();
  }
})();
