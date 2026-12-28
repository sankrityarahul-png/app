/* Mock Tests & Chapter-Wise Tests (CBT Runner + Analytics + Weak-Spot Fixer) */
(function () {
  const mState = {
    catalog: null,
    audit: null,
    mode: "exam",
    exam: "JEE",
    count: 30,
    session: null,
    currentIdx: 0,
    subjectFilter: "ALL",
    answers: {},
    marked: new Set(),
    visited: new Set(),
    remainingSec: 0,
    startedMs: 0,
    timerId: null,
    submitting: false,
    lastResult: null,
    reviewFilter: "all",
    weakestTopic: null,
  };

  function el(id) { return document.getElementById(id); }
  function esc(s) { return window.escapeHtml ? window.escapeHtml(s) : String(s ?? ""); }

  function fmtTimer(sec) {
    const s = Math.max(0, Math.floor(sec));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h > 0 ? `${h}:${p(m)}:${p(r)}` : `${p(m)}:${p(r)}`;
  }

  function showPanel(panel) {
    el("mockHubPanel").classList.toggle("hidden", panel !== "hub");
    el("mockCbtPanel").classList.toggle("hidden", panel !== "cbt");
    el("mockResultPanel").classList.toggle("hidden", panel !== "result");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function stopTimer() {
    if (mState.timerId) {
      clearInterval(mState.timerId);
      mState.timerId = null;
    }
  }

  function getExamBp(exam) {
    if (!mState.catalog) return null;
    return (mState.catalog.exams || []).find((x) => x.exam === exam) || null;
  }

  function renderExamConfig() {
    const bp = getExamBp(mState.exam);
    if (!bp) return;
    el("mockExamNote").textContent = `${bp.label}: ${bp.note}`;

    // Exam mock count chips
    const presets = bp.preset_counts || [30, 45, 75];
    if (!presets.includes(mState.count)) mState.count = presets[0];
    el("mockCountChips").innerHTML = presets.map((n) => {
      const mins = Math.max(10, Math.round((bp.full_minutes * n) / bp.full_count));
      const tag = n >= bp.full_count ? "Full" : "Mini";
      return `<button type="button" class="chip-btn ${n === mState.count ? "active" : ""}" data-cnt="${n}">${n} Qs • ${mins}m (${tag})</button>`;
    }).join("");
    el("mockCountChips").querySelectorAll("[data-cnt]").forEach((b) => {
      b.addEventListener("click", () => {
        mState.count = Number(b.dataset.cnt);
        renderExamConfig();
      });
    });

    // Optional past paper dropdown for selected exam
    const papers = (mState.catalog.papers || []).filter((p) => p.exam === mState.exam);
    el("mockPaperSelect").innerHTML = `<option value="">Smart Balanced Mix (Recommended — clean MCQs first)</option>` +
      papers.map((p) => `<option value="${p.id}">${esc(p.year)} • ${esc(p.shift)} (${p.question_count} Qs)</option>`).join("");

    // Subjects available for this exam (NEET has P+C only)
    const subjSel = el("mockSubjectSelect");
    const prevSubj = subjSel.value;
    subjSel.innerHTML = (bp.subjects || ["Physics", "Chemistry"]).map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    if ((bp.subjects || []).includes(prevSubj)) subjSel.value = prevSubj;

    renderChapterOptions();
    el("btnStartMockTest").textContent = mState.mode === "chapter"
      ? `Start Chapter Test (${bp.label})`
      : `Start ${mState.count >= bp.full_count ? "Full" : "Mini"} ${bp.label} Mock (${mState.count} Qs)`;
  }

  function renderChapterOptions() {
    if (!mState.catalog) return;
    const subj = el("mockSubjectSelect").value;
    const list = (mState.catalog.chapters || []).filter((c) => c.exam === mState.exam && c.subject === subj);
    const sel = el("mockTopicSelect");
    if (!list.length) {
      sel.innerHTML = `<option value="">No playable chapters found yet</option>`;
      return;
    }
    sel.innerHTML = list.map((c) => {
      const tag = `${c.clean_mcq} clean / ${c.all_mcq} total MCQs`;
      return `<option value="${esc(c.topic)}">${esc(c.topic)} (${tag})</option>`;
    }).join("");
  }

  function renderAudit() {
    const a = mState.audit;
    if (!a) return;
    el("mockAuditGrid").innerHTML = `
      <div class="audit-kpi good"><span>Clean Text MCQs</span><strong>${a.strict_clean_mcqs.toLocaleString()}</strong></div>
      <div class="audit-kpi warn"><span>PDF-Linked MCQs</span><strong>${a.mcq_with_formula_or_diagram_hint.toLocaleString()}</strong></div>
      <div class="audit-kpi"><span>Numerical Qs</span><strong>${a.numerical_integer_questions.toLocaleString()}</strong></div>
      <div class="audit-kpi"><span>Total Indexed</span><strong>${a.total_rows.toLocaleString()}</strong></div>`;
    el("mockAuditBody").innerHTML = Object.entries(a.by_exam || {}).map(([ex, st]) => `
      <tr>
        <td><span class="tag green">${esc(ex)}</span></td>
        <td>${st.total.toLocaleString()}</td>
        <td><b>${st.clean_text.toLocaleString()}</b></td>
        <td>${st.with_pdf_options.toLocaleString()}</td>
        <td>${st.numerical.toLocaleString()}</td>
      </tr>`).join("");
  }

  async function loadHistory() {
    try {
      const data = await window.fetchJson("/api/tests/history");
      const list = data.attempts || [];
      if (!list.length) {
        el("mockHistoryWrap").innerHTML = `<div class="muted-sm">No test attempts yet. Start your first Exam Mock or Chapter Test above!</div>`;
        return;
      }
      el("mockHistoryWrap").innerHTML = `
        <div class="table-wrap" style="max-height:260px;">
          <table class="papers-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Test</th>
                <th>Type</th>
                <th>Score</th>
                <th>Accuracy</th>
                <th>Time</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              ${list.map((a) => `
                <tr>
                  <td>${new Date(a.created_at * 1000).toLocaleDateString()}</td>
                  <td><b>${esc(a.title)}</b></td>
                  <td><span class="tag ${a.mode === "chapter" ? "violet" : "green"}">${a.mode === "chapter" ? "Chapter" : "Exam Mock"}</span></td>
                  <td><b>${a.score} / ${a.max_score}</b></td>
                  <td>${a.accuracy_pct}% <span class="muted-sm">(${a.correct}C / ${a.wrong}W)</span></td>
                  <td>${fmtTimer(a.time_taken_sec)}</td>
                  <td><button type="button" class="btn btn-secondary btn-sm" data-open-attempt="${esc(a.test_id)}">Review</button></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
      el("mockHistoryWrap").querySelectorAll("[data-open-attempt]").forEach((b) => {
        b.addEventListener("click", async () => {
          try {
            const detail = await window.fetchJson(`/api/tests/attempts/${encodeURIComponent(b.dataset.openAttempt)}`);
            renderResult(detail);
          } catch (e) {
            window.showMsg("mockHubMsg", e.message, true);
          }
        });
      });
    } catch (e) {
      el("mockHistoryWrap").innerHTML = `<div class="muted-sm">${esc(e.message)}</div>`;
    }
  }

  async function startTest(overridePayload = null) {
    const btn = el("btnStartMockTest");
    el("mockHubMsg").classList.add("hidden");
    let body;
    if (overridePayload) {
      body = overridePayload;
    } else if (mState.mode === "chapter") {
      const topic = el("mockTopicSelect").value;
      if (!topic) return window.showMsg("mockHubMsg", "Pick a chapter first.", true);
      body = {
        mode: "chapter",
        exam: mState.exam,
        subject: el("mockSubjectSelect").value,
        topic,
        count: Number(el("mockChapterCount").value) || 15,
        clean_only: el("mockCleanOnly").checked,
      };
    } else {
      const pid = el("mockPaperSelect").value;
      body = {
        mode: "exam",
        exam: mState.exam,
        count: mState.count,
        paper_id: pid ? Number(pid) : null,
        clean_only: el("mockCleanOnly").checked,
      };
    }
    btn.disabled = true;
    const origTxt = btn.textContent;
    btn.textContent = "Preparing test...";
    try {
      const session = await window.fetchJson("/api/tests/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (session.user && typeof state !== "undefined" && typeof updateAuthUI === "function") {
        state.user = session.user;
        updateAuthUI();
      }
      beginSession(session);
    } catch (e) {
      showPanel("hub");
      if (e.status === 402 && typeof switchView === "function") {
        switchView("pricing");
        window.showMsg("pricingMessage", e.message, true);
      } else {
        window.showMsg("mockHubMsg", e.message, true);
      }
    } finally {
      btn.disabled = false;
      btn.textContent = origTxt;
    }
  }

  function beginSession(session) {
    stopTimer();
    mState.session = session;
    mState.currentIdx = 0;
    mState.subjectFilter = "ALL";
    mState.answers = {};
    mState.marked = new Set();
    mState.visited = new Set([0]);
    mState.remainingSec = session.duration_sec;
    mState.startedMs = Date.now();
    mState.submitting = false;

    el("cbtTitle").textContent = session.title;
    const mw = session.mark_wrong < 0 ? `−${Math.abs(session.mark_wrong)}` : "0";
    el("cbtMarkingTag").textContent = `+${session.mark_correct} correct / ${mw} wrong`;
    el("cbtInlinePdfWrap").classList.add("hidden");
    el("cbtInlinePdfFrame").src = "";

    renderSubjectTabs();
    renderCurrentQuestion();
    renderPalette();
    updateTimerDisplay();
    showPanel("cbt");

    mState.timerId = setInterval(() => {
      const elapsed = Math.floor((Date.now() - mState.startedMs) / 1000);
      mState.remainingSec = Math.max(0, session.duration_sec - elapsed);
      updateTimerDisplay();
      if (mState.remainingSec <= 0) {
        stopTimer();
        submitTest(true);
      }
    }, 1000);
  }

  function updateTimerDisplay() {
    const tEl = el("cbtTimer");
    tEl.textContent = fmtTimer(mState.remainingSec);
    tEl.classList.toggle("warn", mState.remainingSec > 60 && mState.remainingSec <= 300);
    tEl.classList.toggle("danger", mState.remainingSec <= 60);
  }

  function getFilteredIndices() {
    if (!mState.session) return [];
    const qs = mState.session.questions;
    if (mState.subjectFilter === "ALL") return qs.map((_, i) => i);
    return qs.map((q, i) => (q.subject === mState.subjectFilter ? i : -1)).filter((i) => i >= 0);
  }

  function renderSubjectTabs() {
    const subjs = [...new Set(mState.session.questions.map((q) => q.subject))];
    const tabs = ["ALL", ...subjs];
    el("cbtSubjectTabs").innerHTML = tabs.map((s) => {
      const cnt = s === "ALL" ? mState.session.questions.length : mState.session.questions.filter((q) => q.subject === s).length;
      return `<button type="button" class="cbt-subj-btn ${mState.subjectFilter === s ? "active" : ""}" data-sf="${esc(s)}">${s === "ALL" ? "All Subjects" : esc(s)} (${cnt})</button>`;
    }).join("");
    el("cbtSubjectTabs").querySelectorAll("[data-sf]").forEach((b) => {
      b.addEventListener("click", () => {
        mState.subjectFilter = b.dataset.sf;
        const idxs = getFilteredIndices();
        if (idxs.length && !idxs.includes(mState.currentIdx)) {
          goToQuestion(idxs[0]);
        } else {
          renderSubjectTabs();
          renderPalette();
        }
      });
    });
  }

  function goToQuestion(idx) {
    if (!mState.session || idx < 0 || idx >= mState.session.questions.length) return;
    mState.currentIdx = idx;
    mState.visited.add(idx);
    el("cbtInlinePdfWrap").classList.add("hidden");
    el("cbtInlinePdfFrame").src = "";
    renderCurrentQuestion();
    renderPalette();
  }

  function formatStemText(stem) {
    return String(stem || "")
      .replace(/\s+(Assertion\s+A\s*:)/gi, "\n\n$1")
      .replace(/\s+(Reason\s+R\s*:)/gi, "\n\n$1")
      .replace(/\s+(Statement\s+(?:I|II|1|2)\s*:)/gi, "\n\n$1")
      .replace(/\s+(In the light of the above)/gi, "\n\n$1")
      .replace(/\s+(List\s*[-–]\s*(?:I|II))/gi, "\n$1")
      .trim();
  }

  function formatOptionLabel(q, opt, i) {
    if (q.options_clean === false) {
      return `Option (${i + 1}) — shown in question above`;
    }
    const clean = String(opt || "").trim();
    if (!clean || clean.length <= 1 || /^(and|or|at|in|of|to|by|is|the)$/i.test(clean)) {
      return `Option (${i + 1}) — shown in question above`;
    }
    return clean;
  }

  function renderCurrentQuestion() {
    const qs = mState.session.questions;
    const q = qs[mState.currentIdx];
    el("cbtProgressTag").textContent = `Question ${mState.currentIdx + 1} of ${qs.length}`;
    el("cbtQBadges").innerHTML = `
      <span class="tag green">Q${mState.currentIdx + 1}</span>
      <span class="tag violet">${esc(q.subject)}</span>
      <span class="tag amber">${esc(q.topic)}</span>
      <span class="tag">${esc(q.exam)} ${esc(q.year)} ${esc(q.shift)}</span>`;

    const imgWrap = el("cbtQImageWrap");
    const imgEl = el("cbtQImage");
    const stemEl = el("cbtQStem");
    const hintEl = el("cbtVisualHint");

    if (q.source_id) {
      stemEl.textContent = formatStemText(q.stem);
      stemEl.classList.add("hidden");
      hintEl.classList.add("hidden");
      imgWrap.classList.remove("hidden");
      imgEl.onload = () => {
        stemEl.classList.add("hidden");
        hintEl.classList.add("hidden");
        imgWrap.classList.remove("hidden");
      };
      imgEl.onerror = () => {
        imgWrap.classList.add("hidden");
        stemEl.classList.remove("hidden");
        hintEl.classList.toggle("hidden", !q.has_visual_hint);
      };
      imgEl.src = `/api/tests/qimage/${encodeURIComponent(q.source_id)}?v=20261225_10`;
    } else {
      imgWrap.classList.add("hidden");
      stemEl.textContent = formatStemText(q.stem);
      stemEl.classList.remove("hidden");
      hintEl.classList.toggle("hidden", !q.has_visual_hint);
    }

    el("btnToggleInlinePdf").classList.toggle("hidden", !q.rel_path);

    const picked = mState.answers[mState.currentIdx];
    el("cbtOptions").innerHTML = q.options.map((opt, i) => `
      <button type="button" class="cbt-opt ${picked === i ? "selected" : ""}" data-opt="${i}">
        <span class="cbt-opt-key">${i + 1}</span>
        <span class="cbt-opt-txt">${esc(formatOptionLabel(q, opt, i))}</span>
      </button>`).join("");
    el("cbtOptions").querySelectorAll("[data-opt]").forEach((b) => {
      b.addEventListener("click", () => {
        mState.answers[mState.currentIdx] = Number(b.dataset.opt);
        renderCurrentQuestion();
        renderPalette();
      });
    });

    el("btnCbtMark").textContent = mState.marked.has(mState.currentIdx) ? "Unmark Review" : "Mark for Review";
    el("btnCbtPrev").disabled = mState.currentIdx === 0;
    el("btnCbtSaveNext").textContent = mState.currentIdx === qs.length - 1 ? "Save (Last Q)" : "Save & Next →";
  }

  function palClass(i) {
    const hasAns = mState.answers[i] !== undefined;
    const isMarked = mState.marked.has(i);
    if (isMarked && hasAns) return "answered-marked";
    if (isMarked) return "marked";
    if (hasAns) return "answered";
    if (mState.visited.has(i)) return "not-answered";
    return "not-visited";
  }

  function renderPalette() {
    const qs = mState.session.questions;
    let ans = 0, notAns = 0, mrk = 0, notVis = 0;
    qs.forEach((_, i) => {
      const c = palClass(i);
      if (c === "answered" || c === "answered-marked") ans++;
      if (c === "marked" || c === "answered-marked") mrk++;
      if (c === "not-answered") notAns++;
      if (c === "not-visited") notVis++;
    });
    el("cbtPalLegend").innerHTML = `
      <span class="leg-item"><i class="dot answered"></i>${ans} Answered</span>
      <span class="leg-item"><i class="dot not-answered"></i>${notAns} Visited</span>
      <span class="leg-item"><i class="dot marked"></i>${mrk} Marked</span>
      <span class="leg-item"><i class="dot not-visited"></i>${notVis} Left</span>`;

    const idxs = getFilteredIndices();
    el("cbtPalette").innerHTML = idxs.map((i) => `
      <button type="button" class="pal-btn ${palClass(i)} ${i === mState.currentIdx ? "current" : ""}" data-go="${i}">${i + 1}</button>`).join("");
    el("cbtPalette").querySelectorAll("[data-go]").forEach((b) => {
      b.addEventListener("click", () => goToQuestion(Number(b.dataset.go)));
    });
  }

  async function submitTest(auto = false) {
    if (!mState.session || mState.submitting) return;
    if (!auto) {
      const answeredCount = Object.keys(mState.answers).length;
      const left = mState.session.total_questions - answeredCount;
      const ok = confirm(`Submit test now? Answered: ${answeredCount}, Unanswered: ${left}.`);
      if (!ok) return;
    }
    mState.submitting = true;
    stopTimer();
    const btn = el("btnSubmitCbt");
    btn.disabled = true;
    btn.textContent = "Grading...";
    try {
      const elapsed = Math.floor((Date.now() - mState.startedMs) / 1000);
      const res = await window.fetchJson("/api/tests/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          test_id: mState.session.test_id,
          answers: mState.answers,
          time_taken_sec: elapsed,
        }),
      });
      mState.session = null;
      renderResult(res);
      loadHistory();
    } catch (e) {
      alert(`Could not submit test: ${e.message}`);
    } finally {
      mState.submitting = false;
      btn.disabled = false;
      btn.textContent = "Submit Test";
    }
  }

  function accClass(pct) {
    return pct >= 75 ? "strong" : pct >= 45 ? "mid" : "weak";
  }

  function renderResult(res) {
    mState.lastResult = res;
    mState.reviewFilter = "all";
    el("resTitle").textContent = res.title;
    el("resSub").textContent = `${res.exam} • ${res.total_questions} Questions • Submitted ${new Date(res.created_at * 1000).toLocaleString()}`;
    el("resKpis").innerHTML = `
      <div class="res-kpi primary"><span>SCORE</span><strong>${res.score} / ${res.max_score}</strong></div>
      <div class="res-kpi"><span>ACCURACY</span><strong>${res.accuracy_pct}%</strong></div>
      <div class="res-kpi good"><span>CORRECT</span><strong>${res.correct}</strong></div>
      <div class="res-kpi bad"><span>WRONG</span><strong>${res.wrong}</strong></div>
      <div class="res-kpi"><span>SKIPPED</span><strong>${res.unattempted}</strong></div>
      <div class="res-kpi"><span>TIME TAKEN</span><strong>${fmtTimer(res.time_taken_sec)}</strong></div>`;

    el("resSubjectBars").innerHTML = (res.subject_stats || []).map((s) => `
      <div class="acc-row">
        <div class="acc-top">
          <strong>${esc(s.subject)}</strong>
          <span>${s.accuracy_pct}% • ${s.correct}C / ${s.wrong}W / ${s.unattempted}S • <b>${s.score} pts</b></span>
        </div>
        <div class="acc-track"><div class="acc-fill ${accClass(s.accuracy_pct)}" style="width:${s.accuracy_pct}%"></div></div>
      </div>`).join("");

    const topics = res.topic_stats || [];
    el("resTopicBars").innerHTML = topics.map((t) => `
      <div class="acc-row">
        <div class="acc-top">
          <strong>${esc(t.topic)} <span class="muted-sm">(${esc(t.subject)})</span></strong>
          <span>${t.accuracy_pct}% • ${t.correct}/${t.total}</span>
        </div>
        <div class="acc-track"><div class="acc-fill ${accClass(t.accuracy_pct)}" style="width:${t.accuracy_pct}%"></div></div>
      </div>`).join("");

    const weak = topics.find((t) => t.wrong > 0 || t.accuracy_pct < 60) || topics[0];
    mState.weakestTopic = weak ? { exam: res.exam, subject: weak.subject, topic: weak.topic } : null;
    const wkBtn = el("btnPracticeWeakest");
    if (mState.weakestTopic) {
      wkBtn.textContent = `Practice ${weak.topic.slice(0, 26)}`;
      wkBtn.classList.remove("hidden");
    } else {
      wkBtn.classList.add("hidden");
    }

    document.querySelectorAll("#resFilterTabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.rf === "all"));
    renderReviewList();
    showPanel("result");
  }

  function renderReviewList() {
    if (!mState.lastResult) return;
    const rf = mState.reviewFilter;
    const items = (mState.lastResult.review || []).filter((q) => rf === "all" || q.status === rf);
    if (!items.length) {
      el("resReviewList").innerHTML = `<div class="muted-sm">No questions in this filter.</div>`;
      return;
    }
    el("resReviewList").innerHTML = items.map((q) => {
      const badgeCls = q.status === "correct" ? "green" : q.status === "wrong" ? "red" : "amber";
      const badgeTxt = q.status === "correct" ? "Correct" : q.status === "wrong" ? "Wrong" : "Skipped";
      return `
        <div class="q-card">
          <div class="q-card-top">
            <div class="q-badges">
              <span class="tag ${badgeCls}">Q${q.index + 1} • ${badgeTxt}</span>
              <span class="tag violet">${esc(q.subject)}</span>
              <span class="tag amber">${esc(q.topic)}</span>
              <span class="tag">${esc(q.exam)} ${esc(q.year)} ${esc(q.shift)}</span>
            </div>
            <div class="mini-actions">
              ${q.rel_path ? `<button type="button" class="btn btn-ghost btn-sm" data-rv-pdf="${esc(q.rel_path)}" data-rv-pg="${q.page_num}" data-rv-title="${esc(q.exam)} ${esc(q.year)} (p.${q.page_num})">${window.uiIcon ? window.uiIcon("file") : ""} Original PDF p.${q.page_num}</button>` : ""}
              <button type="button" class="btn btn-primary btn-sm" data-rv-video="${q.index}">${window.uiIcon ? window.uiIcon("play") : ""} Explain Solution</button>
            </div>
          </div>
          ${q.source_id ? `<div class="cbt-qimg-wrap"><img class="cbt-qimg" loading="lazy" src="/api/tests/qimage/${encodeURIComponent(q.source_id)}?v=20261225_10" alt="Question ${q.index + 1}" /></div>` : `<div class="q-text">${esc(formatStemText(q.stem))}</div>`}
          <div class="q-options">
            ${q.options.map((opt, i) => {
              const cls = i === q.correct_index ? "correct" : (i === q.picked_index && q.picked_index !== q.correct_index ? "wrong-pick" : "");
              const lbl = i === q.correct_index ? " (Official Key)" : (i === q.picked_index ? " (Your pick)" : "");
              return `<div class="q-opt ${cls}">(${i + 1}) ${esc(formatOptionLabel(q, opt, i))}${lbl}</div>`;
            }).join("")}
          </div>
        </div>`;
    }).join("");

    el("resReviewList").querySelectorAll("[data-rv-pdf]").forEach((b) => {
      b.addEventListener("click", () => {
        if (window.openPdfViewer) window.openPdfViewer(b.dataset.rvPdf, b.dataset.rvTitle, Number(b.dataset.rvPg));
      });
    });
    el("resReviewList").querySelectorAll("[data-rv-video]").forEach((b) => {
      const q = mState.lastResult.review.find((x) => String(x.index) === b.dataset.rvVideo);
      b.addEventListener("click", () => {
        if (!q || !window.sendQuestionToVideoStudio) return;
        const full = `${q.stem}\n${q.options.map((o, i) => `(${i + 1}) ${o}`).join("\n")}`;
        window.sendQuestionToVideoStudio(full, `(${q.correct_index + 1}) ${q.options[q.correct_index]}`, q.source_id || null);
      });
    });
  }

  function wireMockEvents() {
    document.querySelectorAll("#mockModeTabs .tab").forEach((b) => {
      b.addEventListener("click", () => {
        mState.mode = b.dataset.mode;
        document.querySelectorAll("#mockModeTabs .tab").forEach((t) => t.classList.toggle("active", t === b));
        el("mockExamControls").classList.toggle("hidden", mState.mode !== "exam");
        el("mockChapterControls").classList.toggle("hidden", mState.mode !== "chapter");
        renderExamConfig();
      });
    });
    document.querySelectorAll("#mockExamBtns .tier-btn").forEach((b) => {
      b.addEventListener("click", () => {
        mState.exam = b.dataset.exam;
        document.querySelectorAll("#mockExamBtns .tier-btn").forEach((x) => x.classList.toggle("active", x === b));
        renderExamConfig();
      });
    });
    el("mockSubjectSelect").addEventListener("change", renderChapterOptions);
    el("btnStartMockTest").addEventListener("click", () => startTest());
    el("btnRefreshAttempts").addEventListener("click", loadHistory);

    // CBT controls
    el("btnToggleInlinePdf").addEventListener("click", () => {
      const wrap = el("cbtInlinePdfWrap");
      const q = mState.session && mState.session.questions[mState.currentIdx];
      if (!q || !q.rel_path) return;
      const opening = wrap.classList.contains("hidden");
      wrap.classList.toggle("hidden", !opening);
      if (opening) {
        el("cbtInlinePdfTitle").textContent = `${q.exam} ${q.year} ${q.shift} — Page ${q.page_num}`;
        el("cbtInlinePdfFrame").src = `/api/papers/pdf?rel_path=${encodeURIComponent(q.rel_path)}#page=${q.page_num}`;
      } else {
        el("cbtInlinePdfFrame").src = "";
      }
    });
    el("btnCloseInlinePdf").addEventListener("click", () => {
      el("cbtInlinePdfWrap").classList.add("hidden");
      el("cbtInlinePdfFrame").src = "";
    });
    el("btnCbtPrev").addEventListener("click", () => goToQuestion(mState.currentIdx - 1));
    el("btnCbtClear").addEventListener("click", () => {
      delete mState.answers[mState.currentIdx];
      renderCurrentQuestion();
      renderPalette();
    });
    el("btnCbtMark").addEventListener("click", () => {
      if (mState.marked.has(mState.currentIdx)) mState.marked.delete(mState.currentIdx);
      else mState.marked.add(mState.currentIdx);
      renderCurrentQuestion();
      renderPalette();
    });
    el("btnCbtSaveNext").addEventListener("click", () => {
      if (mState.currentIdx < mState.session.questions.length - 1) goToQuestion(mState.currentIdx + 1);
      else renderPalette();
    });
    el("btnSubmitCbt").addEventListener("click", () => submitTest(false));
    el("btnExitCbt").addEventListener("click", () => {
      if (!confirm("Leave this test? Your current answers won't be saved.")) return;
      stopTimer();
      mState.session = null;
      showPanel("hub");
    });

    // Result controls
    el("btnBackToMockHub").addEventListener("click", () => showPanel("hub"));
    el("btnPracticeWeakest").addEventListener("click", () => {
      if (!mState.weakestTopic) return;
      startTest({
        mode: "chapter",
        exam: mState.weakestTopic.exam,
        subject: mState.weakestTopic.subject,
        topic: mState.weakestTopic.topic,
        count: 15,
        clean_only: true,
      });
    });
    document.querySelectorAll("#resFilterTabs .tab").forEach((b) => {
      b.addEventListener("click", () => {
        mState.reviewFilter = b.dataset.rf;
        document.querySelectorAll("#resFilterTabs .tab").forEach((t) => t.classList.toggle("active", t === b));
        renderReviewList();
      });
    });
  }

  window.loadMockHub = async function () {
    if (!mState.catalog) {
      try {
        const [cat, aud] = await Promise.all([
          window.fetchJson("/api/tests/catalog"),
          window.fetchJson("/api/tests/audit"),
        ]);
        mState.catalog = cat;
        mState.audit = aud;
        renderExamConfig();
        renderAudit();
      } catch (e) {
        window.showMsg("mockHubMsg", e.message, true);
      }
    }
    loadHistory();
  };

  window.startDirectMockTest = async function (opts) {
    if (typeof window.switchView === "function") window.switchView("mock");
    await window.loadMockHub();
    await startTest(opts);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireMockEvents);
  } else {
    wireMockEvents();
  }
})();
