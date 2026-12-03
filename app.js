(() => {
  const store = {
    state: null,
    activeView: "command",
    selectedMilestoneId: null,
    selectedProjectId: null,
    oppFilter: "all",
    busy: false,
  };

  // --- Helpers ---
  const $ = (sel) => document.querySelector(sel);
  const esc = (str) =>
    String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  function formatRichText(text) {
    return esc(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
  }

  function toast(msg) {
    const stack = $("#toast-stack");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  async function api(path, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    if (!res.ok) {
      const err = await res.text();
      throw new Error(err || `HTTP ${res.status}`);
    }
    const data = await res.json();
    store.state = data;
    renderAll();
    return data;
  }

  // --- SVG Visualizations ---
  function renderReadinessRing(score) {
    const r = 46;
    const c = 2 * Math.PI * r;
    const offset = c - (Math.min(100, Math.max(0, score)) / 100) * c;
    const strokeColor = score >= 75 ? "#10b981" : score >= 50 ? "#818cf8" : "#f59e0b";
    return `
      <div class="ring-wrap">
        <svg width="112" height="112" viewBox="0 0 112 112">
          <circle cx="56" cy="56" r="${r}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="9"></circle>
          <circle cx="56" cy="56" r="${r}" fill="none" stroke="${strokeColor}" stroke-width="9"
            stroke-linecap="round" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
            transform="rotate(-90 56 56)" style="transition: stroke-dashoffset 0.6s ease;"></circle>
        </svg>
        <div class="ring-center">
          <span class="ring-score">${score}%</span>
          <span class="ring-label">Readiness</span>
        </div>
      </div>
    `;
  }

  function renderSkillRadarSVG(skills) {
    if (!skills || !skills.length) return "";
    const cx = 135, cy = 120, maxR = 82;
    const n = skills.length;
    const angleFor = (i) => (Math.PI * 2 * i) / n - Math.PI / 2;
    const pt = (i, val) => {
      const r = (val / 100) * maxR;
      const a = angleFor(i);
      return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    };

    const gridPolys = [25, 50, 75, 100]
      .map((ring) => {
        const pts = skills.map((_, i) => pt(i, ring).map((v) => v.toFixed(1)).join(",")).join(" ");
        return `<polygon points="${pts}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="1" />`;
      })
      .join("");

    const axes = skills
      .map((_, i) => {
        const [x, y] = pt(i, 100);
        return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(255,255,255,0.08)" stroke-width="1" />`;
      })
      .join("");

    const targetPts = skills.map((s, i) => pt(i, s.target_level).map((v) => v.toFixed(1)).join(",")).join(" ");
    const curPts = skills.map((s, i) => pt(i, s.level).map((v) => v.toFixed(1)).join(",")).join(" ");

    const labels = skills
      .map((s, i) => {
        const [x, y] = pt(i, 118);
        const short = s.name.split(" ")[0];
        return `<text x="${x.toFixed(1)}" y="${(y + 3).toFixed(1)}" text-anchor="middle" fill="#98a4be" font-size="10" font-family="Inter, sans-serif">${esc(short)}</text>`;
      })
      .join("");

    return `
      <svg width="270" height="240" viewBox="0 0 270 240" style="max-width:100%; display:block; margin: 0 auto;">
        ${gridPolys}
        ${axes}
        <polygon points="${targetPts}" fill="rgba(6, 182, 212, 0.08)" stroke="rgba(6, 182, 212, 0.55)" stroke-dasharray="4 3" stroke-width="1.5" />
        <polygon points="${curPts}" fill="rgba(99, 102, 241, 0.28)" stroke="#818cf8" stroke-width="2" />
        ${labels}
      </svg>
    `;
  }

  // --- Topbar & Sidebar Sync ---
  function renderChrome() {
    const s = store.state;
    if (!s) return;
    const p = s.profile;
    const initials = p.name
      .split(" ")
      .map((w) => w[0])
      .slice(0, 2)
      .join("")
      .toUpperCase();

    $("#top-avatar").textContent = initials || "ST";
    $("#top-student-name").textContent = p.name;
    const trackLabel = p.active_track === "ai-backend" ? "AI & Backend" : "Full-Stack Product";
    $("#top-student-meta").textContent = `Week ${p.week_number} · ${p.weekly_hours}h/wk · ${trackLabel}`;
    $("#top-north-star-text").textContent = p.north_star;

    const dot = $("#engine-status-dot");
    const txt = $("#engine-status-text");
    if (s.gemini_configured) {
      dot.className = "status-dot online";
      txt.textContent = "Live Gemini 2.5 Active";
      $("#copilot-mode-label").textContent = "Powered by Gemini 2.5 Flash";
    } else {
      dot.className = "status-dot offline";
      txt.textContent = "Demo Engine · Add Gemini Key";
      $("#copilot-mode-label").textContent = "Deterministic Engine (Add Key for Live AI)";
    }

    // Pending proposal badge
    const pendingCount = s.proposals.filter((pr) => pr.status === "pending").length;
    const badge = $("#nav-proposal-badge");
    if (pendingCount > 0) {
      badge.hidden = false;
      badge.textContent = String(pendingCount);
    } else {
      badge.hidden = true;
    }

    // Active preset highlight
    $("#btn-preset-aarav").classList.toggle("active-preset", s.persona_key === "aarav-cs");
    $("#btn-preset-diya").classList.toggle("active-preset", s.persona_key === "diya-hs");

    // Nav highlight
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === store.activeView);
    });
  }

  // --- View 1: Command Center ---
  function renderCommandCenter() {
    const s = store.state;
    const p = s.profile;
    const pendingProps = s.proposals.filter((pr) => pr.status === "pending");
    const doneTasks = s.weekly_plan.filter((t) => t.done).length;
    const plannedHours = s.weekly_plan.reduce((acc, t) => acc + t.estimated_hours, 0);
    const activeMs = s.roadmap.find((m) => m.status === "in_progress") || s.roadmap[0];
    const urgentOpp = [...s.opportunities].sort((a, b) => a.deadline_days - b.deadline_days)[0];

    const proposalsHTML = pendingProps.length
      ? pendingProps
          .map(
            (prop) => `
          <div class="card proposal-card span-12">
            <div class="card-header" style="margin-bottom:8px;">
              <div>
                <span class="eyebrow" style="color:var(--amber);">BLOCK 8 PROACTIVE PLAN DIFF · HUMAN-IN-THE-LOOP</span>
                <h3 class="card-title" style="font-size:16px;">${esc(prop.title)}</h3>
              </div>
              <span class="pill pill-amber">${esc(prop.trigger)}</span>
            </div>
            <p class="muted-copy">${esc(prop.summary)}</p>
            <div class="diff-list">
              ${prop.diff_items
                .map(
                  (d) => `
                <div class="diff-row">
                  <span class="diff-tag tag-${esc(d.action)}">${esc(d.action)}</span>
                  <strong>${esc(d.target)}</strong>
                  <span style="color:var(--text-secondary); margin-left:auto;">${esc(d.impact)}</span>
                </div>`
                )
                .join("")}
            </div>
            <div class="proposal-actions">
              <button class="btn-primary btn-sm" data-prop-accept="${esc(prop.id)}">✓ Accept &amp; Update My Week</button>
              <button class="btn-secondary btn-sm" data-prop-dismiss="${esc(prop.id)}">Dismiss</button>
            </div>
          </div>`
          )
          .join("")
      : "";

    const tasksHTML = s.weekly_plan
      .map(
        (t) => `
        <div class="task-item ${t.done ? "done" : ""}">
          <button class="task-checkbox" data-toggle-task="${esc(t.id)}" aria-label="Toggle task">${t.done ? "✓" : ""}</button>
          <div class="task-body">
            <div class="task-title">${esc(t.title)}</div>
            <div class="task-why">✦ ${esc(t.why_agent_picked)}</div>
          </div>
          <div class="task-meta">
            <span class="pill ${t.category === "Build" ? "pill-indigo" : t.category === "Opportunity" ? "pill-amber" : "pill-cyan"}">${esc(t.category)}</span>
            <span class="pill">${t.estimated_hours}h</span>
          </div>
        </div>`
      )
      .join("");

    const skillsHTML = p.skills
      .map(
        (sk) => `
        <div class="skill-row">
          <div class="skill-row-head">
            <span><strong>${esc(sk.name)}</strong> <span style="color:var(--text-muted);">· ${esc(sk.category)}</span></span>
            <span style="font-family:var(--font-mono); font-size:11.5px;">${sk.level} <span style="color:var(--text-muted);">/ ${sk.target_level}</span></span>
          </div>
          <div class="skill-track">
            <div class="skill-fill" style="width:${sk.level}%"></div>
            <div class="skill-target-marker" style="left:${sk.target_level}%" title="Target: ${sk.target_level}"></div>
          </div>
        </div>`
      )
      .join("");

    return `
      <div class="view-header">
        <div>
          <span class="eyebrow">COMMAND CENTER · WEEK ${p.week_number}</span>
          <h1 class="view-title">Career Operating System</h1>
          <p class="view-sub">${esc(p.stage)} · Budgeted ${plannedHours.toFixed(1)}h / ${p.weekly_hours}h weekly capacity</p>
        </div>
        <div style="display:flex; gap:8px;">
          <button class="btn-secondary btn-sm" data-goto="roadmap">Open Roadmap Canvas →</button>
          <button class="btn-secondary btn-sm" data-goto="traces">Inspect AI Trace (${s.traces.length})</button>
        </div>
      </div>

      <div class="bento-grid">
        ${proposalsHTML}

        <div class="card span-5">
          <div class="card-header">
            <h3 class="card-title">Readiness &amp; Career Twin</h3>
            <span class="pill pill-indigo">Week ${p.week_number} / ${p.target_timeline_weeks}</span>
          </div>
          <div class="readiness-hero">
            ${renderReadinessRing(p.readiness_score)}
            <div>
              <div style="font-weight:600; font-size:14px;">${esc(p.name)}</div>
              <div style="font-size:12px; color:var(--text-secondary); margin-top:2px;">${esc(p.north_star)}</div>
              <div class="metric-pills">
                ${p.interests.slice(0, 3).map((i) => `<span class="pill">${esc(i)}</span>`).join("")}
              </div>
            </div>
          </div>
          <div style="margin-top:14px;">
            ${renderSkillRadarSVG(p.skills)}
          </div>
        </div>

        <div class="card span-7">
          <div class="card-header">
            <div>
              <h3 class="card-title">Week ${p.week_number} Action Plan</h3>
              <span style="font-size:12px; color:var(--text-secondary);">${doneTasks}/${s.weekly_plan.length} completed · ${plannedHours.toFixed(1)}h scoped</span>
            </div>
            <button class="btn-secondary btn-sm" id="btn-inline-replan">↻ Re-Calibrate Week</button>
          </div>
          <div class="task-list">${tasksHTML}</div>
        </div>

        <div class="card span-6">
          <div class="card-header">
            <h3 class="card-title">Skill-Gap Matrix</h3>
            <span style="font-size:11.5px; color:var(--text-muted);">White marker = Role Target</span>
          </div>
          <div class="skill-list">${skillsHTML}</div>
        </div>

        <div class="card span-6" style="display:flex; flex-direction:column; gap:14px;">
          <div class="card-header" style="margin-bottom:0;">
            <h3 class="card-title">Connected Blocks Snapshot</h3>
            <span class="pill pill-cyan">Live Sync</span>
          </div>
          ${
            activeMs
              ? `<div style="padding:12px; border-radius:12px; background:rgba(99,102,241,0.09); border:1px solid rgba(129,140,248,0.3);">
                  <span class="eyebrow">BLOCK 2 · ACTIVE MILESTONE</span>
                  <div style="font-weight:600; margin-bottom:4px;">${esc(activeMs.title)}</div>
                  <div style="font-size:12px; color:var(--text-secondary); margin-bottom:10px;">${esc(activeMs.why_now)}</div>
                  <button class="btn-primary btn-sm" data-complete-ms="${esc(activeMs.id)}">✓ Complete Milestone (+Skill Boost)</button>
                </div>`
              : ""
          }
          ${
            urgentOpp
              ? `<div style="padding:12px; border-radius:12px; background:rgba(245,158,11,0.07); border:1px solid rgba(245,158,11,0.3);">
                  <div style="display:flex; justify-content:space-between; align-items:center;">
                    <span class="eyebrow" style="color:var(--amber);">BLOCK 5 · URGENT DEADLINE</span>
                    <span class="pill pill-amber">${esc(urgentOpp.deadline_label)}</span>
                  </div>
                  <div style="font-weight:600; margin:4px 0;">${esc(urgentOpp.title)}</div>
                  <div style="font-size:12px; color:var(--text-secondary); margin-bottom:10px;">Eligibility: <strong>${urgentOpp.eligibility_score}%</strong> · ${esc(urgentOpp.why_matched)}</div>
                  <button class="btn-secondary btn-sm" data-goto="opportunities">View in Opportunity Radar →</button>
                </div>`
              : ""
          }
        </div>
      </div>
    `;
  }

  // --- View 2: Interactive Roadmap Canvas ---
  function renderRoadmapView() {
    const s = store.state;
    const p = s.profile;
    if (!store.selectedMilestoneId || !s.roadmap.some((m) => m.id === store.selectedMilestoneId)) {
      const active = s.roadmap.find((m) => m.status === "in_progress") || s.roadmap[0];
      store.selectedMilestoneId = active ? active.id : null;
    }
    const selected = s.roadmap.find((m) => m.id === store.selectedMilestoneId);

    const colX = (c) => 16 + c * 198;
    const rowY = (r) => 24 + r * 130;

    const nodeMap = {};
    s.roadmap.forEach((m) => {
      nodeMap[m.id] = { x: colX(m.x_col), y: rowY(m.y_row), ms: m };
    });

    const edgesSVG = s.roadmap
      .flatMap((m) =>
        m.depends_on.map((depId) => {
          const from = nodeMap[depId];
          const to = nodeMap[m.id];
          if (!from || !to) return "";
          const x1 = from.x + 184;
          const y1 = from.y + 44;
          const x2 = to.x;
          const y2 = to.y + 44;
          const mx = (x1 + x2) / 2;
          const active = m.track === "shared" || m.track === p.active_track;
          const stroke = m.status === "completed" ? "#10b981" : active ? "#818cf8" : "rgba(255,255,255,0.14)";
          const dash = active ? "" : 'stroke-dasharray="5 5"';
          return `<path d="M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}" fill="none" stroke="${stroke}" stroke-width="${active ? 2.2 : 1.5}" ${dash} />`;
        })
      )
      .join("");

    const nodesHTML = s.roadmap
      .map((m) => {
        const pos = nodeMap[m.id];
        const statusPill =
          m.status === "completed"
            ? `<span class="pill pill-emerald">Done</span>`
            : m.status === "in_progress"
            ? `<span class="pill pill-indigo">Active</span>`
            : m.status === "alternative"
            ? `<span class="pill">Alt Branch</span>`
            : `<span class="pill">Locked</span>`;
        return `
          <div class="graph-node status-${esc(m.status)} ${m.id === store.selectedMilestoneId ? "selected" : ""}"
               style="left:${pos.x}px; top:${pos.y}px;"
               data-select-ms="${esc(m.id)}">
            <div class="node-phase">${esc(m.phase)}</div>
            <div class="node-title">${esc(m.title)}</div>
            <div class="node-footer">
              ${statusPill}
              <span>${m.estimated_hours}h</span>
            </div>
          </div>`;
      })
      .join("");

    return `
      <div class="view-header">
        <div>
          <span class="eyebrow">BLOCK 2 · ADAPTIVE CAREER ROADMAP</span>
          <h1 class="view-title">Interactive Milestone &amp; Branch Canvas</h1>
          <p class="view-sub">Compare parallel pathways without losing completed progress. Click any node to inspect or complete.</p>
        </div>
        <div class="track-switcher">
          <button class="track-btn ${p.active_track === "ai-backend" ? "active" : ""}" data-switch-track="ai-backend">AI &amp; Backend Track</button>
          <button class="track-btn ${p.active_track === "fullstack-product" ? "active" : ""}" data-switch-track="fullstack-product">Full-Stack Product Track</button>
        </div>
      </div>

      <div class="roadmap-layout">
        <div class="card roadmap-canvas-card">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <span style="font-size:12px; color:var(--text-secondary);">Active Branch: <strong style="color:var(--text-primary);">${p.active_track === "ai-backend" ? "AI & Backend Systems" : "Full-Stack Product Engineering"}</strong></span>
            <div style="display:flex; gap:8px;">
              <span class="pill pill-emerald">Completed</span>
              <span class="pill pill-indigo">Active</span>
              <span class="pill">Alternative Branch</span>
            </div>
          </div>
          <div class="graph-stage">
            <svg class="graph-svg" viewBox="0 0 810 420">${edgesSVG}</svg>
            ${nodesHTML}
          </div>
        </div>

        <div class="card" style="display:flex; flex-direction:column; gap:12px;">
          ${
            selected
              ? `
            <span class="eyebrow">${esc(selected.phase)}</span>
            <h3 class="card-title" style="font-size:17px;">${esc(selected.title)}</h3>
            <p class="muted-copy">${esc(selected.description)}</p>
            <div style="padding:10px 12px; border-radius:10px; background:rgba(99,102,241,0.09); border:1px solid rgba(129,140,248,0.28); font-size:12px;">
              <strong>✦ Why This Milestone Now:</strong><br>${esc(selected.why_now)}
            </div>
            <div>
              <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:6px;">SKILLS UNLOCKED</div>
              <div class="metric-pills">
                ${Object.entries(selected.skills_gained)
                  .map(([k, v]) => `<span class="pill pill-cyan">${esc(k)} +${v}</span>`)
                  .join("")}
              </div>
            </div>
            <div style="margin-top:auto; display:flex; flex-direction:column; gap:8px;">
              ${
                selected.status !== "completed"
                  ? `<button class="btn-primary full-width" data-complete-ms="${esc(selected.id)}">✓ Mark Completed &amp; Re-Plan</button>`
                  : `<div class="pill pill-emerald" style="justify-content:center; padding:8px;">✓ Milestone Verified</div>`
              }
              ${
                selected.track !== "shared" && selected.track !== p.active_track
                  ? `<button class="btn-secondary full-width" data-switch-track="${esc(selected.track)}">⇄ Switch to This Track</button>`
                  : ""
              }
            </div>
          `
              : `<p class="muted-copy">Select a node on the canvas.</p>`
          }
        </div>
      </div>
    `;
  }

  // --- View 3: Build & Showcase Studio ---
  function renderStudioView() {
    const s = store.state;
    if (!store.selectedProjectId || !s.projects.some((p) => p.id === store.selectedProjectId)) {
      const act = s.projects.find((p) => p.status === "active") || s.projects[0];
      store.selectedProjectId = act ? act.id : null;
    }
    const proj = s.projects.find((p) => p.id === store.selectedProjectId);

    const listHTML = s.projects
      .map(
        (p) => `
        <div class="project-list-card ${p.id === store.selectedProjectId ? "selected" : ""}" data-select-proj="${esc(p.id)}">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
            <span class="pill ${p.status === "shipped" ? "pill-emerald" : p.status === "active" ? "pill-indigo" : ""}">${esc(p.status.toUpperCase())}</span>
            <span style="font-size:11px; color:var(--text-muted);">${p.estimated_hours}h · ${esc(p.difficulty)}</span>
          </div>
          <div style="font-weight:600; font-size:13.5px; margin-bottom:4px;">${esc(p.title)}</div>
          <div style="font-size:12px; color:var(--text-secondary);">${esc(p.tagline)}</div>
        </div>`
      )
      .join("");

    return `
      <div class="view-header">
        <div>
          <span class="eyebrow">BLOCK 4 · BUILD &amp; SHOWCASE STUDIO</span>
          <h1 class="view-title">Skill-Gap Portfolio Workbench</h1>
          <p class="view-sub">Every project is scoped to close your highest-impact skill gaps and ship recruiter-grade GitHub proof.</p>
        </div>
        <form id="custom-proj-form" style="display:flex; gap:8px; align-items:center;">
          <input type="text" id="custom-proj-input" class="inline-input" style="width:240px;" placeholder="Custom domain (e.g. Health AI)..." />
          <button type="submit" class="btn-primary btn-sm" id="btn-gen-project">✦ AI Scope Project</button>
        </form>
      </div>

      <div class="studio-layout">
        <div class="studio-list">${listHTML}</div>

        <div class="card" style="display:flex; flex-direction:column; gap:14px;">
          ${
            proj
              ? `
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px;">
              <div>
                <div style="display:flex; gap:6px; margin-bottom:6px;">
                  ${proj.target_gaps.map((g) => `<span class="pill pill-amber">Closes: ${esc(g)}</span>`).join("")}
                </div>
                <h2 style="margin:0; font-family:var(--font-display); font-size:19px;">${esc(proj.title)}</h2>
                <p class="muted-copy" style="margin-top:4px;">${esc(proj.tagline)}</p>
              </div>
              ${
                proj.status === "recommended"
                  ? `<button class="btn-primary btn-sm" data-activate-proj="${esc(proj.id)}">Set as Active Build</button>`
                  : `<span class="pill ${proj.status === "shipped" ? "pill-emerald" : "pill-indigo"}">${proj.status === "shipped" ? "✓ Shipped to Portfolio" : "Active Build"}</span>`
              }
            </div>

            <div class="metric-pills">
              ${proj.tech_stack.map((t) => `<span class="pill pill-cyan">${esc(t)}</span>`).join("")}
            </div>

            <div>
              <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:6px;">SYSTEM ARCHITECTURE PIPELINE</div>
              <div class="arch-box">${esc(proj.architecture_notes)}</div>
            </div>

            <div>
              <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:6px;">MVP EXECUTION MILESTONES (Check all to Ship &amp; Boost Readiness)</div>
              <div class="task-list">
                ${proj.mvp_milestones
                  .map(
                    (pm) => `
                  <div class="task-item ${pm.done ? "done" : ""}">
                    <button class="task-checkbox" data-toggle-pm="${esc(proj.id)}::${esc(pm.id)}">${pm.done ? "✓" : ""}</button>
                    <div class="task-body">
                      <div class="task-title">${esc(pm.title)}</div>
                    </div>
                  </div>`
                  )
                  .join("")}
              </div>
            </div>

            <div>
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <span style="font-size:11.5px; color:var(--text-muted);">GITHUB README STARTER</span>
                <button class="btn-ghost btn-sm" id="btn-copy-readme">Copy Markdown</button>
              </div>
              <pre class="code-preview" id="readme-code">${esc(proj.readme_preview)}</pre>
            </div>
          `
              : `<p class="muted-copy">Select a project.</p>`
          }
        </div>
      </div>
    `;
  }

  // --- View 4: Opportunity Radar ---
  function renderOpportunitiesView() {
    const s = store.state;
    const items = s.opportunities.filter((o) => {
      if (store.oppFilter === "eligible") return o.status === "eligible";
      if (store.oppFilter === "almost_ready") return o.status === "almost_ready";
      return true;
    });

    const cardsHTML = items
      .map((o) => {
        const scoreColor = o.eligibility_score >= 78 ? "var(--emerald)" : o.eligibility_score >= 60 ? "var(--amber)" : "var(--rose)";
        return `
        <div class="card opp-card">
          <div class="opp-head">
            <div>
              <div style="display:flex; gap:6px; align-items:center; margin-bottom:6px;">
                <span class="pill pill-indigo">${esc(o.kind)}</span>
                <span class="pill ${o.deadline_days <= 7 ? "pill-rose" : "pill-amber"}">${esc(o.deadline_label)}</span>
                ${o.status === "applied" ? `<span class="pill pill-emerald">✓ Applied</span>` : ""}
              </div>
              <h3 class="card-title" style="font-size:16px;">${esc(o.title)}</h3>
              <div style="font-size:12px; color:var(--text-secondary);">${esc(o.org)} · ${esc(o.stipend_or_prize)}</div>
            </div>
            <div class="opp-score-box">
              <div class="opp-score" style="color:${scoreColor};">${o.eligibility_score}%</div>
              <div style="font-size:10.5px; color:var(--text-muted);">Eligibility</div>
            </div>
          </div>

          <div class="skill-track">
            <div class="skill-fill" style="width:${o.eligibility_score}%; background:${scoreColor};"></div>
          </div>

          <div style="font-size:12.5px; color:var(--text-secondary);">✦ ${esc(o.why_matched)}</div>

          <div class="metric-pills">
            ${
              o.missing_skills.length
                ? o.missing_skills.map((ms) => `<span class="pill pill-rose">Gap: ${esc(ms)}</span>`).join("")
                : `<span class="pill pill-emerald">✓ All Skill Thresholds Met</span>`
            }
          </div>

          <div class="sprint-box">
            <strong>Fast-Track to Qualify:</strong>
            <ul>
              ${o.fast_track_sprint.map((step) => `<li>${esc(step)}</li>`).join("")}
            </ul>
          </div>

          <div style="display:flex; gap:8px; margin-top:auto;">
            <button class="btn-secondary btn-sm" data-fast-track="${esc(o.id)}">⚡ AI Fast-Track Sprint</button>
            ${
              o.status !== "applied"
                ? `<button class="btn-primary btn-sm" data-apply-opp="${esc(o.id)}">Mark Applied</button>`
                : `<span class="pill pill-emerald">Application Logged</span>`
            }
          </div>
        </div>`;
      })
      .join("");

    return `
      <div class="view-header">
        <div>
          <span class="eyebrow">BLOCK 5 · OPPORTUNITY &amp; DEADLINE RADAR</span>
          <h1 class="view-title">Eligibility-Grounded Opportunities</h1>
          <p class="view-sub">Every hackathon and internship score recalculates live from your verified skills and shipped projects.</p>
        </div>
        <div class="track-switcher">
          <button class="track-btn ${store.oppFilter === "all" ? "active" : ""}" data-opp-filter="all">All (${s.opportunities.length})</button>
          <button class="track-btn ${store.oppFilter === "eligible" ? "active" : ""}" data-opp-filter="eligible">Eligible Now</button>
          <button class="track-btn ${store.oppFilter === "almost_ready" ? "active" : ""}" data-opp-filter="almost_ready">Almost Ready</button>
        </div>
      </div>

      <div class="opp-grid">${cardsHTML}</div>
    `;
  }

  // --- View 5: AI Agent Trace Inspector ---
  function renderTracesView() {
    const s = store.state;
    const traceHTML = s.traces
      .map(
        (tr) => `
        <div class="card trace-card">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:6px;">
            <div style="display:flex; align-items:center; gap:8px;">
              <strong style="font-family:var(--font-display); font-size:15px;">${esc(tr.agent_name)}</strong>
              <span class="pill ${tr.mode === "live-gemini" ? "pill-emerald" : "pill-indigo"}">${tr.mode === "live-gemini" ? "LIVE GEMINI 2.5" : "DETERMINISTIC ENGINE"}</span>
            </div>
            <span style="font-family:var(--font-mono); font-size:11px; color:var(--text-muted);">${esc(tr.timestamp)}</span>
          </div>
          <div style="font-size:12px; color:var(--cyan); font-family:var(--font-mono); margin-bottom:6px;">INPUTS: ${esc(tr.inputs_summary)}</div>
          <ol class="trace-steps">
            ${tr.reasoning_steps.map((st) => `<li>${esc(st)}</li>`).join("")}
          </ol>
          <div style="font-size:12.5px; color:var(--text-primary); padding-top:6px; border-top:1px solid var(--border-subtle);">
            <strong>Output:</strong> ${esc(tr.output_summary)}
          </div>
        </div>`
      )
      .join("");

    return `
      <div class="view-header">
        <div>
          <span class="eyebrow">BLOCK 8 · OBSERVABILITY &amp; REASONING AUDIT</span>
          <h1 class="view-title">Multi-Agent Decision Trace</h1>
          <p class="view-sub">Inspect every diagnostic, project scoping, opportunity scoring, and re-planning decision made by the Career OS.</p>
        </div>
      </div>
      <div class="trace-list">${traceHTML}</div>
    `;
  }

  // --- Co-Pilot Drawer ---
  function renderCopilot() {
    const s = store.state;
    if (!s) return;
    const p = s.profile;
    const openTasks = s.weekly_plan.filter((t) => !t.done).length;
    $("#copilot-context-strip").innerHTML = `
      <span class="pill pill-indigo">Readiness ${p.readiness_score}%</span>
      <span class="pill">${openTasks} open tasks</span>
      <span class="pill pill-cyan">${p.weekly_hours}h/wk cap</span>
    `;

    const msgContainer = $("#copilot-messages");
    msgContainer.innerHTML = s.chat_history
      .map(
        (m) => `
        <div class="chat-bubble ${esc(m.role)}">
          <div>${formatRichText(m.content)}</div>
          ${
            m.suggested_actions && m.suggested_actions.length
              ? `<div class="chat-actions">
                  ${m.suggested_actions
                    .map(
                      (act, idx) =>
                        `<button class="btn-secondary btn-sm" data-chat-action="${esc(m.id)}::${idx}">${esc(act.label)}</button>`
                    )
                    .join("")}
                </div>`
              : ""
          }
        </div>`
      )
      .join("");
    msgContainer.scrollTop = msgContainer.scrollHeight;
  }

  function renderWorkspace() {
    if (!store.state) return;
    const ws = $("#workspace");
    if (store.activeView === "command") ws.innerHTML = renderCommandCenter();
    else if (store.activeView === "roadmap") ws.innerHTML = renderRoadmapView();
    else if (store.activeView === "studio") ws.innerHTML = renderStudioView();
    else if (store.activeView === "opportunities") ws.innerHTML = renderOpportunitiesView();
    else if (store.activeView === "traces") ws.innerHTML = renderTracesView();
  }

  function renderAll() {
    renderChrome();
    renderWorkspace();
    renderCopilot();
  }

  // --- Modals & Command Palette ---
  function openModal(id) {
    $(`#${id}`).classList.remove("hidden");
  }
  function closeModal(id) {
    $(`#${id}`).classList.add("hidden");
  }

  function renderCommandPalette(filter = "") {
    const cmds = [
      { label: "Go to Command Center", hint: "View", run: () => { store.activeView = "command"; renderAll(); } },
      { label: "Go to Interactive Roadmap Canvas", hint: "Block 2", run: () => { store.activeView = "roadmap"; renderAll(); } },
      { label: "Go to Build & Showcase Studio", hint: "Block 4", run: () => { store.activeView = "studio"; renderAll(); } },
      { label: "Go to Opportunity Radar", hint: "Block 5", run: () => { store.activeView = "opportunities"; renderAll(); } },
      { label: "Inspect AI Agent Trace", hint: "Block 8", run: () => { store.activeView = "traces"; renderAll(); } },
      { label: "Simulate Next Week (+Advance Demo Journey)", hint: "Demo", run: () => $("#btn-advance-week").click() },
      { label: "Run Weekly Re-Planner", hint: "AI", run: () => $("#btn-trigger-replan").click() },
      { label: "Open New Student Diagnostic Onboarding", hint: "Intake", run: () => openModal("modal-onboarding") },
      { label: "Configure Gemini API Key", hint: "Settings", run: () => openModal("modal-settings") },
    ];
    const q = filter.trim().toLowerCase();
    const matched = cmds.filter((c) => c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q));
    $("#cmd-list").innerHTML = matched
      .map(
        (c, i) => `
        <button class="cmd-item" data-cmd-idx="${i}">
          <span>${esc(c.label)}</span>
          <span class="pill">${esc(c.hint)}</span>
        </button>`
      )
      .join("");
    $("#cmd-list").querySelectorAll(".cmd-item").forEach((el, i) => {
      el.onclick = () => {
        closeModal("modal-cmd");
        matched[i].run();
      };
    });
  }

  // --- Global Event Delegation ---
  document.addEventListener("click", async (e) => {
    const navBtn = e.target.closest(".nav-item");
    if (navBtn) {
      store.activeView = navBtn.dataset.view;
      renderAll();
      return;
    }

    const gotoBtn = e.target.closest("[data-goto]");
    if (gotoBtn) {
      store.activeView = gotoBtn.dataset.goto;
      renderAll();
      return;
    }

    const closeBtn = e.target.closest("[data-close-modal]");
    if (closeBtn) {
      closeModal(closeBtn.dataset.closeModal);
      return;
    }

    const toggleTaskBtn = e.target.closest("[data-toggle-task]");
    if (toggleTaskBtn) {
      await api(`/api/tasks/${toggleTaskBtn.dataset.toggleTask}/toggle`, "POST");
      toast("Task progress saved & readiness recalculated");
      return;
    }

    const completeMsBtn = e.target.closest("[data-complete-ms]");
    if (completeMsBtn) {
      toast("Completing milestone & running Block 8 Re-Planner...");
      await api(`/api/milestones/${completeMsBtn.dataset.completeMs}/complete`, "POST");
      toast("Milestone completed! Agent emitted a new weekly adaptation proposal.");
      return;
    }

    const selectMs = e.target.closest("[data-select-ms]");
    if (selectMs) {
      store.selectedMilestoneId = selectMs.dataset.selectMs;
      renderWorkspace();
      return;
    }

    const trackBtn = e.target.closest("[data-switch-track]");
    if (trackBtn) {
      await api("/api/track/switch", "POST", { track: trackBtn.dataset.switchTrack });
      toast(`Switched active track to ${trackBtn.dataset.switchTrack}`);
      return;
    }

    const propAccept = e.target.closest("[data-prop-accept]");
    if (propAccept) {
      await api(`/api/proposals/${propAccept.dataset.propAccept}/respond`, "POST", { decision: "accept" });
      toast("Plan diff accepted — tasks injected into your week!");
      return;
    }

    const propDismiss = e.target.closest("[data-prop-dismiss]");
    if (propDismiss) {
      await api(`/api/proposals/${propDismiss.dataset.propDismiss}/respond`, "POST", { decision: "dismiss" });
      toast("Proposal dismissed");
      return;
    }

    const selProj = e.target.closest("[data-select-proj]");
    if (selProj) {
      store.selectedProjectId = selProj.dataset.selectProj;
      renderWorkspace();
      return;
    }

    const actProj = e.target.closest("[data-activate-proj]");
    if (actProj) {
      await api(`/api/projects/${actProj.dataset.activateProj}/activate`, "POST");
      toast("Active build project updated");
      return;
    }

    const togglePm = e.target.closest("[data-toggle-pm]");
    if (togglePm) {
      const [pid, pmid] = togglePm.dataset.togglePm.split("::");
      await api(`/api/projects/${pid}/milestones/${pmid}/toggle`, "POST");
      toast("Project milestone updated");
      return;
    }

    if (e.target.closest("#btn-copy-readme")) {
      const txt = $("#readme-code")?.textContent || "";
      navigator.clipboard?.writeText(txt);
      toast("README markdown copied to clipboard");
      return;
    }

    const oppFilter = e.target.closest("[data-opp-filter]");
    if (oppFilter) {
      store.oppFilter = oppFilter.dataset.oppFilter;
      renderWorkspace();
      return;
    }

    const ftBtn = e.target.closest("[data-fast-track]");
    if (ftBtn) {
      toast("Opportunity Radar generating fast-track sprint...");
      await api(`/api/opportunities/${ftBtn.dataset.fastTrack}/fast-track`, "POST");
      toast("Fast-Track Proposal ready on Command Center!");
      return;
    }

    const applyBtn = e.target.closest("[data-apply-opp]");
    if (applyBtn) {
      await api(`/api/opportunities/${applyBtn.dataset.applyOpp}/apply`, "POST");
      toast("Application logged in Career OS");
      return;
    }

    if (e.target.closest("#btn-inline-replan")) {
      toast("Running Block 8 Weekly Re-Planner...");
      await api("/api/replan", "POST");
      toast("New weekly calibration proposal ready!");
      return;
    }

    const chatActBtn = e.target.closest("[data-chat-action]");
    if (chatActBtn) {
      const [msgId, idxStr] = chatActBtn.dataset.chatAction.split("::");
      const msg = store.state.chat_history.find((m) => m.id === msgId);
      const action = msg?.suggested_actions?.[Number(idxStr)];
      if (action) {
        await api("/api/actions/execute", "POST", {
          action_type: action.action_type,
          payload: action.payload,
        });
        toast(`Executed: ${action.label}`);
      }
      return;
    }

    const quickChip = e.target.closest(".quick-chip");
    if (quickChip) {
      $("#copilot-input").value = quickChip.dataset.prompt;
      $("#copilot-form").dispatchEvent(new Event("submit"));
    }
  });

  // --- Form & Header Controls ---
  document.addEventListener("submit", async (e) => {
    if (e.target.id === "custom-proj-form") {
      e.preventDefault();
      const val = $("#custom-proj-input").value.trim();
      const btn = $("#btn-gen-project");
      btn.disabled = true;
      btn.textContent = "Scoping...";
      try {
        const data = await api("/api/projects/generate", "POST", { custom_interest: val });
        store.selectedProjectId = data.projects[0]?.id || null;
        renderAll();
        toast("Custom AI Project Blueprint generated!");
      } finally {
        btn.disabled = false;
        btn.textContent = "✦ AI Scope Project";
      }
    }
  });

  $("#btn-preset-aarav").onclick = async () => {
    await api("/api/demo/reset", "POST", { persona_key: "aarav-cs" });
    store.selectedMilestoneId = null;
    store.selectedProjectId = null;
    toast("Loaded Aarav Mehta (2nd-Yr CS Internship Journey)");
  };

  $("#btn-preset-diya").onclick = async () => {
    await api("/api/demo/reset", "POST", { persona_key: "diya-hs" });
    store.selectedMilestoneId = null;
    store.selectedProjectId = null;
    toast("Loaded Diya Sharma (Class 12 Stream Discovery Journey)");
  };

  $("#btn-advance-week").onclick = async () => {
    const btn = $("#btn-advance-week");
    btn.disabled = true;
    toast("Time-traveling +1 week & re-computing career state...");
    try {
      await api("/api/demo/advance-week", "POST");
      toast(`Simulated Week ${store.state.profile.week_number}! Readiness & opportunities updated.`);
    } finally {
      btn.disabled = false;
    }
  };

  $("#btn-trigger-replan").onclick = async () => {
    toast("Running Block 8 Weekly Re-Planner...");
    await api("/api/replan", "POST");
    store.activeView = "command";
    renderAll();
    toast("Re-Planner emitted a human-in-the-loop proposal");
  };

  $("#btn-toggle-copilot").onclick = () => $("#copilot-drawer").classList.toggle("collapsed");
  $("#btn-close-copilot").onclick = () => $("#copilot-drawer").classList.add("collapsed");

  $("#btn-open-onboarding").onclick = () => openModal("modal-onboarding");
  $("#btn-open-settings").onclick = () => openModal("modal-settings");

  $("#hours-slider").oninput = (e) => {
    $("#hours-val").textContent = e.target.value;
  };

  $("#onboarding-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const btn = $("#btn-submit-onboarding");
    btn.disabled = true;
    btn.textContent = "Calibrating Career OS...";
    try {
      await api("/api/onboarding", "POST", {
        name: fd.get("name"),
        stage: fd.get("stage"),
        weekly_hours: Number(fd.get("weekly_hours")),
        goal_hint: fd.get("goal_hint"),
        raw_bio: fd.get("raw_bio"),
      });
      closeModal("modal-onboarding");
      store.activeView = "command";
      store.selectedMilestoneId = null;
      store.selectedProjectId = null;
      renderAll();
      toast("New Student Career OS calibrated!");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run AI Diagnostic & Build Career OS";
    }
  };

  $("#settings-form").onsubmit = async (e) => {
    e.preventDefault();
    const key = $("#gemini-key-input").value;
    await api("/api/settings/key", "POST", { api_key: key });
    closeModal("modal-settings");
    toast(key.trim() ? "Live Gemini 2.5 Flash enabled!" : "Switched to Deterministic Engine");
  };

  $("#copilot-form").onsubmit = async (e) => {
    e.preventDefault();
    const input = $("#copilot-input");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    const btn = $("#copilot-send-btn");
    btn.disabled = true;
    btn.textContent = "...";
    try {
      await api("/api/chat", "POST", { message: msg });
    } finally {
      btn.disabled = false;
      btn.textContent = "Send";
    }
  };

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      renderCommandPalette("");
      openModal("modal-cmd");
      setTimeout(() => $("#cmd-search").focus(), 40);
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "j") {
      e.preventDefault();
      $("#copilot-drawer").classList.toggle("collapsed");
    } else if (e.key === "Escape") {
      ["modal-onboarding", "modal-settings", "modal-cmd"].forEach(closeModal);
    }
  });

  $("#cmd-search").oninput = (e) => renderCommandPalette(e.target.value);

  // Boot
  if (window.innerWidth < 1280) {
    $("#copilot-drawer").classList.add("collapsed");
  }
  api("/api/state").catch((err) => {
    console.error(err);
    toast("Failed to connect to CareerOS API");
  });
})();
