/* Exam Roadmap, 1st/2nd-Year Weightage, Repeated PYQs, Formulas, Flashcards & Mock Series Hub */
(function () {
  const hState = {
    roadmap: null,
    exam: "JEE",
    subject: "Physics",
    yearFilter: "ALL",
    topic: "",
    subtab: "concepts",
    detail: null,
    mockModeCount: 30,
    formulaPage: 1,
  };

  function el(id) { return document.getElementById(id); }
  function esc(s) { return window.escapeHtml ? window.escapeHtml(s) : String(s ?? ""); }

  function mapActionTab(action) {
    if (action === "syllabus") return "concepts";
    if (action === "concepts" || action === "examiner") return "concepts";
    if (action === "practice") return "practice";
    if (action === "repeated") return "repeated";
    if (action === "revision") return "revision";
    if (action === "mocks") return "mocks";
    return "concepts";
  }

  function renderRoadmapCards() {
    const r = hState.roadmap;
    if (!r) return;

    el("hubTracksGrid").innerHTML = (r.tracks || []).map((t) => {
      const targetExam = t.id === "EAMCET" ? "AP EAMCET" : t.id;
      const isSelected = (hState.exam === targetExam) || (t.id === "EAMCET" && (hState.exam === "AP EAMCET" || hState.exam === "TS EAMCET"));
      return `
        <div class="track-card ${esc(t.accent)} ${isSelected ? "selected" : ""}">
          <div class="track-head ${esc(t.accent)}" data-pick-track="${esc(targetExam)}">
            ${esc(t.title)}
          </div>
          <table class="track-table">
            <thead>
              <tr><th>S.No.</th><th>Preparation Category</th><th>Details</th></tr>
            </thead>
            <tbody>
              ${(t.items || []).map((it) => `
                <tr class="track-row" data-track-exam="${esc(targetExam)}" data-track-action="${esc(it.action)}">
                  <td><span class="sno-badge ${esc(t.accent)}">${it.sno}</span></td>
                  <td><b>${esc(it.cat)}</b></td>
                  <td>${esc(it.detail)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    }).join("");

    el("hubTracksGrid").querySelectorAll("[data-pick-track]").forEach((hdr) => {
      hdr.addEventListener("click", () => {
        if (typeof window.switchView === "function") window.switchView("hub");
        selectHubExam(hdr.dataset.pickTrack, "concepts", true);
      });
    });

    el("hubTracksGrid").querySelectorAll("[data-track-action]").forEach((row) => {
      row.addEventListener("click", () => {
        const ex = row.dataset.trackExam;
        const act = row.dataset.trackAction;
        if (act === "video") {
          openConceptVideo();
          return;
        }
        if (typeof window.switchView === "function") window.switchView("hub");
        if (act === "examiner") {
          selectHubExam(ex, "concepts", true);
          return;
        }
        selectHubExam(ex, mapActionTab(act), true);
      });
    });

    el("hubComparisonBody").innerHTML = (r.comparison || []).map((row) => {
      const cell = (v, ex) => {
        if (v === true) return `<span class="cmp-yes" title="Click to open" data-cmp-ex="${ex}" data-cmp-tab="${row.tab}">${window.uiIcon("check")}</span>`;
        if (v === false) return `<span class="cmp-no" title="${esc(row.note || "Available inside Study Hub")}" data-cmp-ex="${ex}" data-cmp-tab="${row.tab}">—</span>`;
        return `<button type="button" class="btn btn-secondary btn-sm" data-cmp-ex="${ex}" data-cmp-tab="${row.tab}">${esc(v)}</button>`;
      };
      return `
        <tr>
          <td><b>${esc(row.feature)}</b></td>
          <td style="text-align:center;">${cell(row.jee, "JEE")}</td>
          <td style="text-align:center;">${cell(row.neet, "NEET")}</td>
          <td style="text-align:center;">${cell(row.eamcet, "AP EAMCET")}</td>
        </tr>`;
    }).join("");

    el("hubComparisonBody").querySelectorAll("[data-cmp-ex]").forEach((node) => {
      node.style.cursor = "pointer";
      node.addEventListener("click", () => {
        const tab = node.dataset.cmpTab;
        if (tab === "video") { openConceptVideo(); return; }
        if (typeof window.switchView === "function") window.switchView("hub");
        selectHubExam(node.dataset.cmpEx, mapActionTab(tab), true);
      });
    });
  }

  function openConceptVideo() {
    if (typeof window.switchView === "function") window.switchView("studio");
    if (typeof window.switchTab === "function") window.switchTab("concept");
    const ct = document.getElementById("conceptTitle");
    const cs = document.getElementById("conceptSubject");
    const ce = document.getElementById("conceptExam");
    if (ct && hState.topic) ct.value = hState.topic;
    if (cs && ["Physics", "Chemistry", "Mathematics", "Biology"].includes(hState.subject)) cs.value = hState.subject;
    else if (cs && (hState.subject === "Botany" || hState.subject === "Zoology")) cs.value = "Biology";
    if (ce) ce.value = hState.exam === "JEE" ? "JEE Main" : hState.exam;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function openExaminerGen() {
    if (typeof window.switchView === "function") window.switchView("qgen");
    const ge = document.getElementById("genExam");
    const gs = document.getElementById("genSubject");
    if (ge) ge.value = hState.exam;
    if (gs) {
      if (hState.subject === "Botany" || hState.subject === "Zoology") gs.value = "Biology";
      else if (["Physics", "Chemistry", "Mathematics"].includes(hState.subject)) gs.value = hState.subject;
    }
    if (typeof window.refreshGenTopics === "function") window.refreshGenTopics(hState.topic);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function getChaptersForCurrent() {
    if (!hState.roadmap) return [];
    const list = (hState.roadmap.syllabus && hState.roadmap.syllabus[hState.exam]) || [];
    return list.filter((c) => {
      if (c.subject !== hState.subject) return false;
      if (hState.yearFilter !== "ALL") {
        if (!c.year_level.includes(hState.yearFilter)) return false;
      }
      return true;
    });
  }

  function selectHubExam(exam, targetTab = null, scrollBench = false) {
    hState.exam = exam;
    document.querySelectorAll("#hubExamTabs .tab").forEach((b) => b.classList.toggle("active", b.dataset.hexam === exam));

    const subjects = exam === "NEET"
      ? ["Botany", "Zoology", "Physics", "Chemistry"]
      : ["Physics", "Chemistry", "Mathematics"];
    if (!subjects.includes(hState.subject)) hState.subject = subjects[0];

    el("hubSubjectTabs").innerHTML = subjects.map((s) => `
      <button type="button" class="cbt-subj-btn ${hState.subject === s ? "active" : ""}" data-hsubj="${esc(s)}">${esc(s)}</button>`).join("");
    el("hubSubjectTabs").querySelectorAll("[data-hsubj]").forEach((b) => {
      b.addEventListener("click", () => {
        hState.subject = b.dataset.hsubj;
        selectHubExam(hState.exam);
      });
    });

    if (targetTab) switchDetailTab(targetTab);
    renderRoadmapCards();
    renderChapterList();
    if (scrollBench) {
      el("hubWorkbench").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function renderChapterList() {
    const list = getChaptersForCurrent();
    if (!list.length) {
      el("hubChapterList").innerHTML = `<div class="muted-sm" style="padding:12px;">No chapters match this filter.</div>`;
      return;
    }
    if (!list.some((c) => c.topic === hState.topic)) {
      hState.topic = list[0].topic;
    }
    el("hubChapterList").innerHTML = list.map((c, idx) => `
      <button type="button" class="hub-chap-item ${c.topic === hState.topic ? "active" : ""}" data-pick-topic="${esc(c.topic)}">
        <div class="hub-chap-top">
          <span class="hub-prio ${c.priority.toLowerCase()}">#${idx + 1} ${esc(c.priority)}</span>
          <span class="tag">${esc(c.year_level)}</span>
          ${c.has_kit ? `<span class="tag green">Notes Ready</span>` : ""}
        </div>
        <div class="hub-chap-name">${esc(c.topic)}</div>
        <div class="hub-chap-meta">
          <span>${c.pyq_count > 0 ? `${c.pyq_count} PYQs • ${c.weightage_pct}% wt` : `Est. ${c.weightage_pct}% wt • Notes Ready`}</span>
        </div>
        <div class="acc-track" style="height:5px;margin-top:4px;"><div class="acc-fill strong" style="width:${Math.min(100, Math.round(c.weightage_pct * 4.5))}%"></div></div>
      </button>`).join("");

    el("hubChapterList").querySelectorAll("[data-pick-topic]").forEach((b) => {
      b.addEventListener("click", () => {
        hState.topic = b.dataset.pickTopic;
        renderChapterList();
        loadChapterDetail();
      });
    });

    loadChapterDetail();
  }

  async function loadChapterDetail() {
    el("hubMsg").classList.add("hidden");
    el("hubTabBody").innerHTML = `<div class="muted-sm" style="padding:16px;">Loading chapter resources...</div>`;
    try {
      const qs = new URLSearchParams({ exam: hState.exam, subject: hState.subject, topic: hState.topic });
      hState.detail = await window.fetchJson(`/api/hub/chapter-detail?${qs}`);
      const fp = hState.detail.formulas_pdf || {};
      if (fp.pages && fp.pages.length) {
        hState.formulaPage = fp.pages[0];
      } else if (fp.subject_range && fp.subject_range.length) {
        hState.formulaPage = fp.subject_range[0];
      } else {
        hState.formulaPage = 1;
      }
      renderDetailPane();
    } catch (e) {
      el("hubTabBody").innerHTML = `<div class="msg-box err">${esc(e.message)}</div>`;
    }
  }

  function switchDetailTab(tabName) {
    hState.subtab = tabName;
    document.querySelectorAll("#hubDetailTabs .nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.htab === tabName));
    if (hState.detail) renderDetailPane();
  }

  function renderDetailPane() {
    const d = hState.detail;
    if (!d) return;
    const ch = d.chapter || {};
    const kit = d.kit;

    el("hubChapBanner").innerHTML = `
      <div>
        <h3 style="margin:0 0 4px;">${esc(ch.topic || hState.topic)}</h3>
        <div class="mini-actions">
          <span class="tag green">${esc(hState.exam)}</span>
          <span class="tag violet">${esc(ch.subject || hState.subject)}</span>
          <span class="tag">${esc(ch.year_level || "1st & 2nd Year")}</span>
          <span class="tag amber">${ch.weightage_pct || 0}% Weightage • ${esc(ch.priority || "High")} Priority</span>
          ${ch.pyq_count > 0 ? `<span class="tag">${ch.pyq_count} Indexed PYQs (${ch.clean_mcq_count || 0} clean MCQs)</span>` : `<span class="tag amber">Study Guide Ready • PYQ PDFs pending</span>`}
        </div>
      </div>
      <div class="mini-actions">
        <button type="button" class="btn btn-secondary btn-sm" id="btnHubAiVideo">${window.uiIcon("play")} Concept Explainer</button>
        <button type="button" class="btn btn-primary btn-sm" id="btnHubPracticeBits">${window.uiIcon("zap")} Chapter Practice Test</button>
      </div>`;

    el("btnHubAiVideo").addEventListener("click", openConceptVideo);
    el("btnHubPracticeBits").addEventListener("click", () => {
      if (typeof window.startDirectMockTest !== "function") return;
      if (ch.all_mcq_count < 3 && hState.roadmap) {
        openExaminerGen();
        return;
      }
      window.startDirectMockTest({
        mode: "chapter",
        exam: hState.exam,
        subject: hState.subject,
        topic: hState.topic,
        count: 15,
        clean_only: true,
      });
    });

    const showKitPrompt = !d.has_ai_kit && ["concepts", "practice", "revision"].includes(hState.subtab);
    el("hubKitPrompt").classList.toggle("hidden", !showKitPrompt);

    const body = el("hubTabBody");

    if (hState.subtab === "concepts") {
      const imp = d.imp_insights || {};
      const safePractice = /^https?:\/\//i.test(String(imp.practice_url || "")) ? imp.practice_url : "";
      const impStatusTag = imp.syllabus_status === "REMOVED"
        ? `<span class="tag coral">REMOVED</span>`
        : imp.syllabus_status === "REDUCED"
        ? `<span class="tag amber">REDUCED</span>`
        : imp.syllabus_status === "ACTIVE"
        ? `<span class="tag green">IN SYLLABUS</span>`
        : "";
      const impBannerHtml = (imp.expected_qs || imp.share_estimate || imp.recent_pyq_counts || safePractice) ? `
        <div class="imp-insights-box">
          <div class="card-head" style="margin:0 0 8px;">
            <div class="mini-actions">
              <span class="tag green">${window.uiIcon("book")} From Blueprint Guides</span>
              ${imp.expected_qs ? `<span class="tag amber">Est. ${esc(imp.expected_qs)}</span>` : ""}
              ${imp.share_estimate ? `<span class="tag amber">${esc(imp.share_estimate)} PYQ share</span>` : ""}
              ${imp.recent_pyq_counts ? `<span class="tag">${esc(imp.recent_pyq_counts)}</span>` : ""}
              ${impStatusTag}
            </div>
            ${safePractice ? `<a class="btn btn-primary btn-sm" href="${esc(safePractice)}" target="_blank" rel="noopener noreferrer">Practice on MARKS →</a>` : ""}
          </div>
          ${(imp.guide_concepts && imp.guide_concepts.length) ? `
            <div class="imp-mini-concepts">
              ${imp.guide_concepts.slice(0, 4).map((gc) => `
                <div class="imp-mini-item">
                  <div>
                    <span class="imp-prio-pill ${String(gc.priority).includes("VERY") ? "vhigh" : String(gc.priority).includes("HIGH") ? "high" : "med"}">${esc(gc.priority)}</span>
                    <b>${esc(gc.title)}</b>
                    ${gc.formulas ? `<div class="muted-sm" style="margin-top:2px;">${esc(gc.formulas)}</div>` : ""}
                  </div>
                  <button type="button" class="btn btn-ghost btn-sm" data-imp-explain="${esc(gc.title + " (" + (ch.topic || hState.topic) + ")")}">${window.uiIcon("bulb")} Explain</button>
                </div>`).join("")}
            </div>` : (imp.high_yield_concepts && imp.high_yield_concepts.length) ? `
            <div class="quick-chips" style="margin:4px 0 0;">
              ${imp.high_yield_concepts.map((hc) => `<button type="button" class="chip-btn" data-imp-explain="${esc(hc)}">${esc(hc)}</button>`).join("")}
            </div>` : ""}
        </div>` : "";

      body.innerHTML = `
        ${impBannerHtml}
        <div class="card-head" style="margin:0 0 10px;">
          <h4 class="hub-sec-title" style="margin:0;">Important Concepts (By Priority)</h4>
          <span class="tag ${d.has_ai_kit ? "green" : ""}">${d.has_ai_kit ? "Deep-Dive Notes Saved" : "Instant Archive Insights"}</span>
        </div>
        <div class="hub-card-grid">
          ${(kit.important_concepts || []).map((c, i) => `
            <div class="hub-box">
              <div class="mini-actions" style="margin-bottom:6px;">
                <span class="tag green">#${i + 1}</span>
                <span class="tag ${c.priority === "High" ? "amber" : ""}">${esc(c.priority)}</span>
                <strong>${esc(c.title)}</strong>
              </div>
              <div class="muted-sm" style="color:var(--text-secondary);line-height:1.5;">${esc(c.summary)}</div>
            </div>`).join("")}
        </div>
        <div class="card-head" style="margin:18px 0 10px;">
          <h4 class="hub-sec-title" style="margin:0;">Examiner's Perspective (Based on PYQs)</h4>
          <button type="button" class="btn btn-secondary btn-sm" id="btnJumpExaminer2">${window.uiIcon("edit")} Build Practice Paper</button>
        </div>
        <div class="hub-card-grid">
          ${(kit.examiner_perspective || []).map((ex) => `
            <div class="hub-box">
              <div><b>Pattern:</b> ${esc(ex.pattern)}</div>
              <div class="muted-sm" style="margin-top:4px;color:var(--coral);"><b>Common Trap:</b> ${esc(ex.trap)}</div>
              <div class="muted-sm" style="margin-top:4px;color:var(--green-deep);"><b>Fast Shortcut:</b> ${esc(ex.shortcut)}</div>
            </div>`).join("")}
        </div>`;
      el("btnJumpExaminer2").addEventListener("click", openExaminerGen);
      body.querySelectorAll("[data-imp-explain]").forEach((b) => {
        b.addEventListener("click", () => {
          if (typeof window.sendConceptToStudio === "function") window.sendConceptToStudio(b.dataset.impExplain);
          else openConceptVideo();
        });
      });
      return;
    }

    if (hState.subtab === "practice") {
      const fp = d.formulas_pdf || {};
      const mappedPages = fp.pages || [];
      const maxPdfPg = fp.total_pdf_pages || 83;
      const curPg = Math.max(1, Math.min(maxPdfPg, hState.formulaPage || (fp.subject_range ? fp.subject_range[0] : 1)));

      const formulaCardsHtml = `
        <h4 class="hub-sec-title">1. Core Chapter Equations, Laws &amp; Rules</h4>
        <div class="recap-formula-grid" style="margin-bottom:16px;">
          ${(kit.formulas || []).map((f, idx) => `
            <div class="recap-formula-card">
              <div class="recap-f-head">
                <span class="tag green">#${idx + 1}</span>
                <strong>${esc(f.name)}</strong>
              </div>
              <div class="recap-eq">${esc(f.formula)}</div>
              <div class="recap-when">${esc(f.when_to_use)}</div>
            </div>`).join("")}
        </div>`;

      const formulaBookHtml = fp.available ? `
        <div class="hub-box" style="margin-bottom:16px;">
          <div class="card-head" style="margin-bottom:10px;">
            <div>
              <strong>IIT-JEE Formula PCM Sheet (Page ${curPg} of ${maxPdfPg})</strong>
              <div class="muted-sm">${mappedPages.length ? `Mapped formula sheets for ${esc(hState.topic)}: ${mappedPages.map((p) => `p.${p}`).join(", ")}` : `Showing ${esc(hState.subject)} section (Math p.1–24 • Physics p.25–63 • Chem p.64–83)`}</div>
            </div>
            <div class="mini-actions">
              <button type="button" class="btn btn-ghost btn-sm" id="btnFmlPrev" ${curPg <= 1 ? "disabled" : ""}>← Prev</button>
              <button type="button" class="btn btn-ghost btn-sm" id="btnFmlNext" ${curPg >= maxPdfPg ? "disabled" : ""}>Next →</button>
              <button type="button" class="btn btn-secondary btn-sm" id="btnOpenFormulaPdf">${window.uiIcon("file")} Open Formula PDF</button>
            </div>
          </div>
          ${mappedPages.length ? `
            <div class="quick-chips" style="margin:0 0 10px;">
              ${mappedPages.map((p) => `<button type="button" class="chip-btn ${p === curPg ? "active" : ""}" data-fml-pg="${p}">Sheet p.${p}</button>`).join("")}
            </div>` : ""}
          <div class="cbt-qimg-wrap" style="margin:0;">
            <img class="cbt-qimg" src="/api/hub/formula-page/${curPg}" alt="Formula sheet page ${curPg}" />
          </div>
        </div>` : "";

      body.innerHTML = `
        ${formulaCardsHtml}
        ${formulaBookHtml}
        <h4 class="hub-sec-title">2. Chapter Practice Bits &amp; 3. PYQs</h4>
        <div class="hub-box" style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;">
          <div>
            <strong>${esc(hState.topic)} — Chapter Practice Test</strong>
            <div class="muted-sm">Interactive timed MCQ practice pulled from verified archive PYQs with instant error review.</div>
          </div>
          <div class="mini-actions">
            <button type="button" class="btn btn-primary btn-sm" id="btnStartBits15">${window.uiIcon("zap")} Start 15-Q Practice</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btnGoAllPyqs">${window.uiIcon("book")} Browse Chapter PYQs</button>
          </div>
        </div>`;

      if (el("btnFmlPrev")) el("btnFmlPrev").addEventListener("click", () => { hState.formulaPage = Math.max(1, curPg - 1); renderDetailPane(); });
      if (el("btnFmlNext")) el("btnFmlNext").addEventListener("click", () => { hState.formulaPage = Math.min(maxPdfPg, curPg + 1); renderDetailPane(); });
      if (el("btnOpenFormulaPdf")) el("btnOpenFormulaPdf").addEventListener("click", () => {
        if (window.openPdfViewer) window.openPdfViewer("IIT-JEE-Formula-PCM.pdf", `IIT-JEE Formula PCM (Page ${curPg})`, curPg);
      });
      body.querySelectorAll("[data-fml-pg]").forEach((b) => {
        b.addEventListener("click", () => {
          hState.formulaPage = Number(b.dataset.fmlPg);
          renderDetailPane();
        });
      });
      el("btnStartBits15").addEventListener("click", () => el("btnHubPracticeBits").click());
      el("btnGoAllPyqs").addEventListener("click", () => switchDetailTab("pyqs"));
      return;
    }

    if (hState.subtab === "repeated") {
      const grps = d.repeated_groups || [];
      if (!grps.length) {
        body.innerHTML = `<div class="muted-sm">No cross-year near-duplicate clusters found in this specific topic yet — browse all indexed PYQs in the <b>All Chapter PYQs</b> tab.</div>`;
        return;
      }
      body.innerHTML = grps.map((g, gi) => `
        <div class="hub-box" style="margin-bottom:14px;">
          <div class="card-head" style="margin-bottom:8px;">
            <div class="mini-actions">
              <span class="tag amber">Repeated ${g.repeat_count}×</span>
              <span class="tag green">${esc(g.years_label)}</span>
              ${g.cross_exam ? `<span class="tag violet">Cross-Exam PYQ Pattern</span>` : ""}
              ${(g.keywords || []).map((k) => `<span class="tag">${esc(k)}</span>`).join("")}
            </div>
            <span class="muted-sm">Theme #${gi + 1}</span>
          </div>
          <div class="hub-repeat-list">
            ${(g.questions || []).map((q) => renderCompactPyqCard(q)).join("")}
          </div>
        </div>`).join("");
      wirePyqCardButtons(body);
      return;
    }

    if (hState.subtab === "pyqs") {
      const pyqs = d.pyqs || [];
      if (!pyqs.length) {
        body.innerHTML = `<div class="muted-sm">No indexed PDF PYQs in this exact bucket yet — use <b>Generate Questions</b> or view another chapter.</div>`;
        return;
      }
      body.innerHTML = pyqs.map((q) => renderCompactPyqCard(q)).join("");
      wirePyqCardButtons(body);
      return;
    }

    if (hState.subtab === "revision") {
      const fp = d.formulas_pdf || {};
      const mappedPages = fp.pages || [];
      body.innerHTML = `
        <div class="recap-hero">
          <div>
            <span class="tag green">ONE-SHOT CHAPTER RECAP</span>
            <h3>${esc(ch.topic || hState.topic)}</h3>
            <p>${esc(kit.tagline || `${hState.subject} • ${ch.year_level || "1st & 2nd Year"} Complete Revision Sheet`)}</p>
          </div>
          <div class="mini-actions">
            ${fp.available && mappedPages.length ? `<button type="button" class="btn btn-ghost btn-sm" id="btnRecapOpenPdf">${window.uiIcon("file")} Formula Book p.${mappedPages[0]}</button>` : ""}
            <button type="button" class="btn btn-primary btn-sm" id="btnRecapVideo">${window.uiIcon("play")} Watch Recap</button>
          </div>
        </div>

        <h4 class="hub-sec-title">All Must-Know Equations, Formulas &amp; Laws</h4>
        <div class="recap-formula-grid" style="margin-bottom:18px;">
          ${(kit.formulas || []).map((f, idx) => `
            <div class="recap-formula-card">
              <div class="recap-f-head">
                <span class="tag green">#${idx + 1}</span>
                <strong>${esc(f.name)}</strong>
              </div>
              <div class="recap-eq">${esc(f.formula)}</div>
              <div class="recap-when">${esc(f.when_to_use)}</div>
            </div>`).join("")}
        </div>

        <div class="hub-card-grid" style="margin-bottom:18px;">
          <div class="hub-box recap-syn-box">
            <h4>${window.uiIcon("book")} Chapter Synopsis &amp; Core Rules</h4>
            <ul class="hub-bullets">${(kit.synopsis || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
          </div>
          <div class="hub-box recap-trap-box">
            <h4>${window.uiIcon("alert")} Exam Traps &amp; Memory Shortcuts</h4>
            <ul class="hub-bullets">${(kit.revision_notes || []).map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
          </div>
        </div>

        <div class="card-head" style="margin-bottom:10px;">
          <h4 class="hub-sec-title" style="margin:0;">Active Recall Flashcards (${(kit.flashcards || []).length} Cards — Click to flip!)</h4>
          <button type="button" class="btn btn-secondary btn-sm" id="btnFlipAllCards">Flip All Answers</button>
        </div>
        <div class="flashcard-grid">
          ${(kit.flashcards || []).map((fc, idx) => `
            <button type="button" class="flashcard" data-fc="${idx}">
              <span class="fc-side-lbl">CARD ${idx + 1} • CLICK TO FLIP</span>
              <div class="fc-front">${esc(fc.front)}</div>
              <div class="fc-back hidden">${esc(fc.back)}</div>
            </button>`).join("")}
        </div>`;

      if (el("btnRecapVideo")) el("btnRecapVideo").addEventListener("click", openConceptVideo);
      if (el("btnRecapOpenPdf")) el("btnRecapOpenPdf").addEventListener("click", () => {
        if (window.openPdfViewer) window.openPdfViewer("IIT-JEE-Formula-PCM.pdf", `IIT-JEE Formula PCM (p.${mappedPages[0]})`, mappedPages[0]);
      });
      body.querySelectorAll(".flashcard").forEach((card) => {
        card.addEventListener("click", () => {
          card.classList.toggle("flipped");
          card.querySelector(".fc-front").classList.toggle("hidden");
          card.querySelector(".fc-back").classList.toggle("hidden");
        });
      });
      let allFlipped = false;
      el("btnFlipAllCards").addEventListener("click", () => {
        allFlipped = !allFlipped;
        el("btnFlipAllCards").textContent = allFlipped ? "Hide Answers (Questions)" : "Flip All Answers";
        body.querySelectorAll(".flashcard").forEach((card) => {
          card.classList.toggle("flipped", allFlipped);
          card.querySelector(".fc-front").classList.toggle("hidden", allFlipped);
          card.querySelector(".fc-back").classList.toggle("hidden", !allFlipped);
        });
      });
      return;
    }

    if (hState.subtab === "mocks") {
      const packs = (hState.roadmap && hState.roadmap.mock_packs && hState.roadmap.mock_packs[hState.exam]) || [];
      const fullCnt = hState.exam === "JEE" ? 75 : (hState.exam === "NEET" ? 180 : 160);
      body.innerHTML = `
        <div class="card-head" style="margin-bottom:12px;">
          <div>
            <h4 class="hub-sec-title" style="margin:0;">${esc(hState.exam)} Mock Test Series (${packs.length} Packs)</h4>
            <div class="muted-sm">Choose <b>30 Questions (Monthly Standard)</b> or <b>Full Length (${fullCnt} Qs)</b></div>
          </div>
          <div class="tabs" id="hubMockSizeTabs">
            <button type="button" class="tab ${hState.mockModeCount === 30 ? "active" : ""}" data-msize="30">30 Qs (Standard)</button>
            <button type="button" class="tab ${hState.mockModeCount === fullCnt ? "active" : ""}" data-msize="${fullCnt}">Full (${fullCnt} Qs)</button>
          </div>
        </div>
        <div class="mock-pack-grid">
          ${packs.map((pk) => `
            <div class="hub-box mock-pack-card">
              <strong>Mock Test #${pk.num}</strong>
              <span class="muted-sm">${hState.mockModeCount} Qs • Verified Syllabus Mix</span>
              <button type="button" class="btn btn-primary btn-sm" data-launch-pack="${pk.num}">Start Mock #${pk.num}</button>
            </div>`).join("")}
        </div>`;
      body.querySelectorAll("[data-msize]").forEach((b) => {
        b.addEventListener("click", () => {
          hState.mockModeCount = Number(b.dataset.msize);
          renderDetailPane();
        });
      });
      body.querySelectorAll("[data-launch-pack]").forEach((b) => {
        b.addEventListener("click", () => {
          if (typeof window.startDirectMockTest !== "function") return;
          window.startDirectMockTest({
            mode: "exam",
            exam: hState.exam,
            count: hState.mockModeCount,
            clean_only: true,
          });
        });
      });
    }
  }

  function renderCompactPyqCard(q) {
    const qFull = `${q.stem}\n${(q.options || []).map((o, i) => `(${i + 1}) ${o}`).join("\n")}`;
    return `
      <div class="q-card" style="margin-bottom:10px;">
        <div class="q-card-top">
          <div class="q-badges">
            <span class="tag green">${esc(q.exam)} ${esc(q.year)}</span>
            <span class="tag">${esc(q.shift)} • Q${q.q_num}</span>
            ${q.answer_key ? `<span class="tag amber">Key: ${esc(q.answer_key)}</span>` : ""}
          </div>
          <div class="mini-actions">
            ${q.rel_path ? `<button type="button" class="btn btn-ghost btn-sm" data-hpdf="${esc(q.rel_path)}" data-hpg="${q.page_num}" data-htitle="${esc(q.exam)} ${esc(q.year)} (p.${q.page_num})">${window.uiIcon("file")} PDF p.${q.page_num}</button>` : ""}
            <button type="button" class="btn btn-primary btn-sm" data-hvid="${esc(qFull)}" data-hans="${esc(q.answer_key || "")}" data-hsid="${q.source_id || ""}">${window.uiIcon("play")} Explain Solution</button>
          </div>
        </div>
        ${q.source_id ? `<div class="cbt-qimg-wrap" style="margin:4px 0;"><img class="cbt-qimg" loading="lazy" src="/api/tests/qimage/${encodeURIComponent(q.source_id)}?v=20261225_10" alt="PYQ ${q.q_num}" /></div>` : `<div class="q-text">${esc(q.stem)}</div>`}
      </div>`;
  }

  function wirePyqCardButtons(root) {
    root.querySelectorAll("[data-hpdf]").forEach((b) => {
      b.addEventListener("click", () => {
        if (window.openPdfViewer) window.openPdfViewer(b.dataset.hpdf, b.dataset.htitle, Number(b.dataset.hpg));
      });
    });
    root.querySelectorAll("[data-hvid]").forEach((b) => {
      b.addEventListener("click", () => {
        if (window.sendQuestionToVideoStudio) window.sendQuestionToVideoStudio(b.dataset.hvid, b.dataset.hans, b.dataset.hsid);
      });
    });
  }

  async function runGenerateKit() {
    const btn = el("btnGenChapterKit");
    btn.disabled = true;
    btn.textContent = "Generating Study Kit...";
    el("hubMsg").classList.add("hidden");
    try {
      const res = await window.fetchJson("/api/hub/generate-kit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exam: hState.exam, subject: hState.subject, topic: hState.topic }),
      });
      if (res.user && typeof state !== "undefined" && typeof updateAuthUI === "function") {
        state.user = res.user;
        updateAuthUI();
      }
      if (hState.detail) hState.detail.kit = res.kit;
      window.showMsg("hubMsg", res.cached ? "Loaded saved Study Kit!" : "Study Kit generated & saved for instant future access!");
      hState.roadmap = await window.fetchJson("/api/hub/roadmap");
      renderChapterList();
    } catch (e) {
      if (e.status === 401 && typeof openAuthModal === "function") {
        openAuthModal("login", "Sign in (free) to generate and save a Study Kit for this chapter.");
      } else if (e.status === 402 && typeof switchView === "function") {
        switchView("pricing");
        window.showMsg("pricingMessage", e.message, true);
      } else {
        window.showMsg("hubMsg", e.message, true);
      }
    } finally {
      btn.disabled = false;
      btn.textContent = "Generate Study Kit";
    }
  }

  function wireHubEvents() {
    document.querySelectorAll("#hubExamTabs .tab").forEach((b) => {
      b.addEventListener("click", () => selectHubExam(b.dataset.hexam));
    });
    document.querySelectorAll("#hubYearTabs .tab").forEach((b) => {
      b.addEventListener("click", () => {
        hState.yearFilter = b.dataset.hyr;
        document.querySelectorAll("#hubYearTabs .tab").forEach((x) => x.classList.toggle("active", x === b));
        renderChapterList();
      });
    });
    document.querySelectorAll("#hubDetailTabs .nav-btn").forEach((b) => {
      b.addEventListener("click", () => switchDetailTab(b.dataset.htab));
    });
    el("btnGenChapterKit").addEventListener("click", runGenerateKit);
  }

  window.loadPricingRoadmap = async function () {
    if (!hState.roadmap) {
      try {
        hState.roadmap = await window.fetchJson("/api/hub/roadmap");
      } catch {
        return;
      }
    }
    renderRoadmapCards();
  };

  window.loadStudyHub = async function () {
    if (!hState.roadmap) {
      try {
        hState.roadmap = await window.fetchJson("/api/hub/roadmap");
        renderRoadmapCards();
        selectHubExam(hState.exam);
      } catch (e) {
        window.showMsg("hubMsg", e.message, true);
      }
    } else if (!el("hubChapterList").innerHTML.trim()) {
      selectHubExam(hState.exam);
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireHubEvents);
  } else {
    wireHubEvents();
  }
})();
