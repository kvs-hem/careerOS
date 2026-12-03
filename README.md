# CompassOS — Personal AI Career Companion

> **Not another job portal, resume builder, or generic chatbot.** CompassOS is a stateful, human-in-the-loop Career Operating System that continuously calibrates a student's skills, roadmap, projects, and opportunities toward their goal.

---

## Problem & Target Focus

Students face fragmented guidance across dozens of portals and static roadmaps. CompassOS connects three core building blocks into **Block 8 (Personal AI Career Agent)**:

- **Block 2 — Build Your Career Roadmap:** Interactive dependency graph with parallel *"What-If"* track branching (`AI & Backend` vs. `Full-Stack Product`) without losing completed foundation progress.
- **Block 4 — Build & Showcase Studio:** Skill-gap-driven project blueprints with system architecture, interactive MVP milestones, and GitHub README starters.
- **Block 5 — Opportunity & Deadline Radar:** Eligibility-grounded matching across hackathons, buildathons, fellowships, and internships with exact missing-skill deltas and AI Fast-Track Sprints.
- **Block 8 — Personal AI Career Agent:** Five specialized workflows (**Diagnostic Profiler**, **Skill-Gap Architect**, **Opportunity Radar**, **Weekly Re-Planner**, and **State-Aware Companion Co-Pilot**) with **Human-in-the-Loop Plan Diffs** and a **Multi-Agent Decision Trace**.

---

## Architecture

```mermaid
flowchart LR
    U[Student UI Workspace] <--> API[FastAPI Orchestrator]
    API <--> DB[(SQLite State Twin)]
    API --> AG[Block 8 Multi-Agent Engine]
    AG --> G[Gemini 2.5 Flash Structured JSON]
    AG --> F[Deterministic Grounded Fallback]
    AG --> TR[Agent Decision Trace Log]
```

---

## Quick Start

```bash
cd career-os
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

### Optional: Enable Live Gemini 2.5 Flash
Either:
1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=...`, **or**
2. Click **"Configure Gemini Key"** in the bottom-left sidebar inside the running app.

---

## 3-Minute Live Demo Script (One Student's Journey)

1. **Command Center (Week 1 — Aarav Mehta):** Show Aarav's calibrated **Readiness Score**, 6-axis **Skill Radar**, time-budgeted weekly tasks (`11.5h / 12h`), and the pending **Block 8 Plan Diff Proposal** (`Accept & Update My Week` keeps the student in control).
2. **Roadmap Canvas (Block 2):** Inspect the active FastAPI milestone and click **Full-Stack Product Track** vs **AI & Backend Track** to show live branching.
3. **Build Studio (Block 4):** Inspect *DocuPulse*, check off an MVP milestone, or generate a custom **AI Scope Project** aligned to top skill gaps.
4. **Opportunity Radar (Block 5):** Show live **Eligibility %** and missing-skill gaps, then click **AI Fast-Track Sprint** on an urgent deadline.
5. **Time-Travel Simulation (`Simulate Next Week`):** Click the top-right button to advance Aarav from Week 1 to Week 2—watch Readiness, Opportunity Eligibility, and the **AI Agent Trace** update in real time.
6. **Live Intake (`New Student Intake`) or Preset (`Diya Sharma · Class 12`):** Demonstrate adaptability across college and Class 10/12 students.
