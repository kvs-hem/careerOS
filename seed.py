from __future__ import annotations

from datetime import datetime, timezone
from .models import (
    AgentProposal,
    AgentTraceEntry,
    CareerOSState,
    ChatMessage,
    DiffItem,
    Opportunity,
    ProjectBlueprint,
    ProjectMilestoneItem,
    RoadmapMilestone,
    SkillNode,
    StudentProfile,
    SuggestedAction,
    WeeklyTask,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def recompute_state_metrics(state: CareerOSState) -> CareerOSState:
    """Deterministically ground readiness_score and opportunity eligibility in real skill levels."""
    skill_map = {s.name: s for s in state.profile.skills}

    if state.profile.skills:
        ratios = [min(1.0, s.level / max(1, s.target_level)) for s in state.profile.skills]
        base_skill_score = sum(ratios) / len(ratios) * 82
    else:
        base_skill_score = 20.0

    shipped_projects = sum(1 for p in state.projects if p.status == "shipped")
    completed_milestones = sum(1 for m in state.roadmap if m.status == "completed")
    bonus = min(18.0, shipped_projects * 7.0 + completed_milestones * 3.0)
    state.profile.readiness_score = max(5, min(99, round(base_skill_score + bonus)))

    # Recompute opportunity eligibility scores from real skill deltas
    for opp in state.opportunities:
        if not opp.required_skills:
            continue
        ratios = []
        missing = []
        for req_skill, req_level in opp.required_skills.items():
            cur = skill_map.get(req_skill)
            cur_lvl = cur.level if cur else 20
            ratios.append(min(1.0, cur_lvl / max(1, req_level)))
            if cur_lvl < req_level:
                missing.append(f"{req_skill} ({cur_lvl}/{req_level})")
        score = round((sum(ratios) / len(ratios)) * 100)
        opp.eligibility_score = max(10, min(99, score))
        opp.missing_skills = missing
        if opp.status != "applied":
            opp.status = "eligible" if opp.eligibility_score >= 78 and len(missing) <= 1 else "almost_ready"

    # Unlock roadmap milestones whose dependencies are all completed
    completed_ids = {m.id for m in state.roadmap if m.status == "completed"}
    for m in state.roadmap:
        if m.track not in ("shared", state.profile.active_track):
            if m.status != "completed":
                m.status = "alternative"
            continue
        if m.status == "alternative":
            m.status = "locked"
        if m.status == "locked":
            if all(dep in completed_ids for dep in m.depends_on):
                m.status = "in_progress"

    return state


def build_aarav_seed(gemini_configured: bool = False) -> CareerOSState:
    profile = StudentProfile(
        id="stu-aarav",
        name="Aarav Mehta",
        stage="2nd-Year B.Tech CS (Sem 4)",
        north_star="Land a Paid AI / Backend Engineering Internship",
        target_timeline_weeks=16,
        weekly_hours=12,
        bio_raw=(
            "I know Python basics and college DSA, have built tiny scripts, and feel lost seeing "
            "hundreds of roadmaps online. I want a real AI/Backend internship in 4 months and can commit ~12 hrs/week."
        ),
        interests=["Applied AI & Agents", "Backend APIs", "Developer Tools", "Hackathons"],
        constraints=["12 hrs/week alongside college classes", "Prefers hands-on building over passive video courses"],
        active_track="ai-backend",
        week_number=1,
        skills=[
            SkillNode(name="Python", category="Core", level=72, target_level=85, verified_by=["m-1"]),
            SkillNode(name="Git & GitHub", category="Core", level=58, target_level=78, verified_by=["m-1"]),
            SkillNode(name="FastAPI & APIs", category="Systems", level=38, target_level=80, verified_by=[]),
            SkillNode(name="LLM & RAG Systems", category="AI/ML", level=28, target_level=78, verified_by=[]),
            SkillNode(name="React & UI", category="Product", level=36, target_level=68, verified_by=[]),
            SkillNode(name="SQL & Data Modeling", category="Systems", level=44, target_level=75, verified_by=[]),
        ],
    )

    roadmap = [
        RoadmapMilestone(
            id="m-1",
            phase="Phase 1 · Foundation",
            title="Python + Git Workflow Baseline",
            description="Clean virtual environments, Git branching, PR hygiene, and modular Python packaging.",
            track="shared",
            status="completed",
            estimated_hours=8,
            skills_gained={"Python": 8, "Git & GitHub": 12},
            depends_on=[],
            x_col=0,
            y_row=1,
            why_now="Completed during diagnostic intake — gives you the baseline to ship real repos.",
        ),
        RoadmapMilestone(
            id="m-2",
            phase="Phase 2 · Core Stack",
            title="Production REST APIs with FastAPI & SQLite",
            description="Build typed Pydantic endpoints, async handlers, persistent SQL storage, and OpenAPI docs.",
            track="ai-backend",
            status="in_progress",
            estimated_hours=12,
            skills_gained={"FastAPI & APIs": 24, "SQL & Data Modeling": 16},
            depends_on=["m-1"],
            x_col=1,
            y_row=0,
            why_now="FastAPI & APIs is your #1 highest-leverage skill gap blocking 2 internship matches.",
        ),
        RoadmapMilestone(
            id="m-2b",
            phase="Phase 2 · Core Stack",
            title="Interactive Full-Stack React + Next.js App",
            description="Component state architecture, responsive Tailwind UI, and typed API consumption.",
            track="fullstack-product",
            status="alternative",
            estimated_hours=14,
            skills_gained={"React & UI": 28, "FastAPI & APIs": 12},
            depends_on=["m-1"],
            x_col=1,
            y_row=2,
            why_now="Alternative Branch: Switch to Full-Stack Product track if you prefer visual UI engineering.",
        ),
        RoadmapMilestone(
            id="m-3",
            phase="Phase 3 · Proof of Work",
            title="Ship Agentic RAG Portfolio Project (DocuPulse)",
            description="Deploy a grounded document Q&A + citation engine with structured Gemini outputs & README.",
            track="ai-backend",
            status="locked",
            estimated_hours=16,
            skills_gained={"LLM & RAG Systems": 34, "FastAPI & APIs": 12, "Git & GitHub": 10},
            depends_on=["m-2"],
            x_col=2,
            y_row=0,
            why_now="Turns theoretical AI interest into verifiable GitHub proof-of-work recruiters inspect.",
        ),
        RoadmapMilestone(
            id="m-3b",
            phase="Phase 3 · Proof of Work",
            title="Ship SaaS Workflow UI + Live Dashboard",
            description="End-to-end polished SaaS tool with auth, analytics charts, and deployed live URL.",
            track="fullstack-product",
            status="alternative",
            estimated_hours=16,
            skills_gained={"React & UI": 24, "SQL & Data Modeling": 14, "Git & GitHub": 10},
            depends_on=["m-2b"],
            x_col=2,
            y_row=2,
            why_now="Alternative Branch: Primary flagship portfolio project for product engineering roles.",
        ),
        RoadmapMilestone(
            id="m-4",
            phase="Phase 4 · Launchpad",
            title="Hackathon Demo + Targeted Internship Sprints",
            description="Enter 1 timed buildathon for team/shipping proof, then apply to high-fit startups with tailored repo pitch.",
            track="shared",
            status="locked",
            estimated_hours=10,
            skills_gained={"Git & GitHub": 10, "LLM & RAG Systems": 10},
            depends_on=["m-3"],
            x_col=3,
            y_row=1,
            why_now="Converts your shipped proof-of-work directly into interviews and verified competition badges.",
        ),
    ]

    weekly_plan = [
        WeeklyTask(
            id="t-1",
            title="Build 3 typed FastAPI endpoints (/ingest, /query, /health) with Pydantic validation",
            category="Build",
            estimated_hours=4.0,
            done=False,
            linked_milestone_id="m-2",
            why_agent_picked="Closes your 42-point FastAPI gap while directly advancing DocuPulse Milestone 1.",
        ),
        WeeklyTask(
            id="t-2",
            title="Wire SQLite persistence layer for student/document state",
            category="Learn",
            estimated_hours=3.0,
            done=False,
            linked_milestone_id="m-2",
            why_agent_picked="Raises SQL & Data Modeling from 44 -> 60, required by ScaleBridge AI Intern role.",
        ),
        WeeklyTask(
            id="t-3",
            title="Draft problem statement & team pitch for Campus AI Buildathon (6 days left)",
            category="Opportunity",
            estimated_hours=1.5,
            done=False,
            linked_milestone_id=None,
            why_agent_picked="You already meet 78%+ baseline for this beginner-friendly buildathon; deadline is imminent.",
        ),
        WeeklyTask(
            id="t-4",
            title="Push clean README architecture diagram + .env.example to GitHub",
            category="Build",
            estimated_hours=2.0,
            done=True,
            linked_milestone_id="m-1",
            why_agent_picked="Completed! Establishes recruiter-readable repository hygiene.",
        ),
    ]

    projects = [
        ProjectBlueprint(
            id="proj-docupulse",
            title="DocuPulse — Cited Study & Lecture RAG API",
            tagline="Turn messy PDF notes into a grounded Q&A workspace with page-level citations and quiz generation.",
            difficulty="Intermediate",
            estimated_hours=14,
            target_gaps=["FastAPI & APIs", "LLM & RAG Systems", "SQL & Data Modeling"],
            tech_stack=["Python", "FastAPI", "Gemini 2.5 Flash", "SQLite", "PyMuPDF"],
            status="active",
            skills_reward={"FastAPI & APIs": 18, "LLM & RAG Systems": 26, "Git & GitHub": 8},
            mvp_milestones=[
                ProjectMilestoneItem(id="pm-1", title="Chunk PDF syllabus & store embeddings/metadata in SQLite", done=True),
                ProjectMilestoneItem(id="pm-2", title="Expose FastAPI /ask endpoint returning structured JSON citations", done=False),
                ProjectMilestoneItem(id="pm-3", title="Add automated hallucination-check prompt + live demo UI", done=False),
                ProjectMilestoneItem(id="pm-4", title="Publish GitHub repo with benchmark GIF & setup script", done=False),
            ],
            architecture_notes=(
                "Client -> FastAPI (/ingest, /ask) -> Deterministic Chunker + SQLite Metadata Store -> "
                "Gemini Structured Output (answer + exact source_chunk_ids) -> Citation Verifier."
            ),
            readme_preview=(
                "# DocuPulse\n> Grounded lecture-note Q&A engine built with FastAPI & Gemini Structured Outputs.\n\n"
                "## Why It Matters\nEliminates generic LLM hallucinations by enforcing chunk-ID citation verification."
            ),
        ),
        ProjectBlueprint(
            id="proj-prpilot",
            title="PR-Pilot — GitHub Diff Risk & Test Generator",
            tagline="Webhook bot that reviews pull requests, flags missing edge-case tests, and suggests pytest cases.",
            difficulty="Stretch",
            estimated_hours=18,
            target_gaps=["LLM & RAG Systems", "Git & GitHub", "FastAPI & APIs"],
            tech_stack=["FastAPI", "GitHub Webhooks", "Gemini Function Calling", "Pytest"],
            status="recommended",
            skills_reward={"LLM & RAG Systems": 22, "Git & GitHub": 16, "FastAPI & APIs": 14},
            mvp_milestones=[
                ProjectMilestoneItem(id="pm-21", title="Parse unified git diff into changed symbols", done=False),
                ProjectMilestoneItem(id="pm-22", title="Run Gemini rubric reviewer with structured risk tags", done=False),
                ProjectMilestoneItem(id="pm-23", title="Post clean summary comment on sample GitHub PR", done=False),
            ],
            architecture_notes="GitHub Webhook -> FastAPI Signature Verifier -> Diff Parser -> Gemini Review Agent -> PR Comment API.",
            readme_preview="# PR-Pilot\nAutomated PR risk & test-gap analyzer for student engineering teams.",
        ),
        ProjectBlueprint(
            id="proj-streamguard",
            title="StreamGuard — Real-Time Campus Event & API Monitor",
            tagline="Lightweight FastAPI telemetry collector + anomaly alert dashboard for student club apps.",
            difficulty="Starter",
            estimated_hours=10,
            target_gaps=["FastAPI & APIs", "SQL & Data Modeling", "React & UI"],
            tech_stack=["FastAPI", "SQLite", "Tailwind UI", "Server-Sent Events"],
            status="recommended",
            skills_reward={"FastAPI & APIs": 16, "SQL & Data Modeling": 18, "React & UI": 10},
            mvp_milestones=[
                ProjectMilestoneItem(id="pm-31", title="Ingest JSON latency events into SQLite", done=False),
                ProjectMilestoneItem(id="pm-32", title="Stream live threshold alerts via SSE", done=False),
                ProjectMilestoneItem(id="pm-33", title="Render p95 latency sparkline dashboard", done=False),
            ],
            architecture_notes="Event Producer -> FastAPI /events -> SQLite Rollup -> SSE Live Alert Stream.",
            readme_preview="# StreamGuard\nZero-bloat observability microservice for student hackathon deployments.",
        ),
    ]

    opportunities = [
        Opportunity(
            id="opp-buildathon",
            title="Campus AI & Agentic Systems Buildathon",
            org="Google Developer Groups Campus",
            kind="Buildathon",
            deadline_days=6,
            deadline_label="Closes in 6 days",
            stipend_or_prize="₹75,000 Prize + Cloud Credits",
            required_skills={"Python": 65, "Git & GitHub": 50, "FastAPI & APIs": 40},
            fast_track_sprint=[
                "Complete 2 FastAPI endpoints from DocuPulse MVP (4 hrs)",
                "Reuse DocuPulse architecture diagram as your 3-slide buildathon pitch",
            ],
            why_matched="Matches your Python (72) & Git (58) strengths; just 2 points shy on FastAPI—doable this week.",
        ),
        Opportunity(
            id="opp-scalebridge",
            title="Summer Backend & AI Engineering Intern",
            org="ScaleBridge Labs (Remote)",
            kind="Internship",
            deadline_days=19,
            deadline_label="Closes in 19 days",
            stipend_or_prize="₹25,000 / mo Stipend",
            required_skills={"Python": 75, "FastAPI & APIs": 65, "LLM & RAG Systems": 60, "SQL & Data Modeling": 55},
            fast_track_sprint=[
                "Finish Milestone 'Production REST APIs with FastAPI & SQLite' (+24 FastAPI, +16 SQL)",
                "Ship DocuPulse MVP to unlock 85%+ eligibility before Day 19",
            ],
            why_matched="High-fit remote internship aligned with your North Star; blocked only by API & RAG proof-of-work.",
        ),
        Opportunity(
            id="opp-oss-fellow",
            title="Open-Source AI Tooling Micro-Fellowship",
            org="DevCollective India",
            kind="Fellowship",
            deadline_days=28,
            deadline_label="Closes in 28 days",
            stipend_or_prize="₹40,000 Grant + Mentorship",
            required_skills={"Python": 70, "Git & GitHub": 70, "LLM & RAG Systems": 55},
            fast_track_sprint=[
                "Open 2 clean PRs on an open-source Python/FastAPI tool",
                "Publish DocuPulse with thorough tests and contributor guide",
            ],
            why_matched="Ideal backup/amplifier pathway if you enjoy developer tooling and open source.",
        ),
        Opportunity(
            id="opp-hackathon",
            title="FinTech & GenAI National Hackathon",
            org="HackSphere 2026",
            kind="Hackathon",
            deadline_days=12,
            deadline_label="Closes in 12 days",
            stipend_or_prize="₹1,50,000 + Fast-Track Interviews",
            required_skills={"Python": 70, "FastAPI & APIs": 55, "React & UI": 50},
            fast_track_sprint=[
                "Pair with 1 frontend teammate OR switch temporarily to Full-Stack track sprint",
                "Expose DocuPulse JSON API behind a clean single-page UI",
            ],
            why_matched="Great interview pipeline; requires either a frontend teammate or boosting React & UI.",
        ),
    ]

    proposals = [
        AgentProposal(
            id="prop-1",
            title="Prioritize FastAPI Sprint to Unlock Campus Buildathon (6 Days Left)",
            trigger="Deadline Proximity + 2-Point Skill Delta Detected",
            summary=(
                "You are only 2 points away from qualifying cleanly for the Campus AI Buildathon (closes in 6 days). "
                "If we front-load the DocuPulse FastAPI endpoint task this week, you'll hit 80%+ eligibility AND reuse the exact same code for your internship portfolio."
            ),
            diff_items=[
                DiffItem(action="BOOST", target="FastAPI & APIs (+8 pts)", impact="Unlocks Campus AI Buildathon eligibility"),
                DiffItem(action="ADD", target="2-hr Buildathon Pitch Prep", impact="Reuses DocuPulse architecture notes"),
                DiffItem(action="SHIFT", target="React UI polish -> Week 2", impact="Keeps workload within 12 hrs/week cap"),
            ],
            new_tasks=[
                WeeklyTask(
                    id="t-prop-1",
                    title="Submit Campus AI Buildathon registration with DocuPulse MVP spec",
                    category="Opportunity",
                    estimated_hours=1.5,
                    done=False,
                    linked_milestone_id="m-2",
                    why_agent_picked="Added via accepted Weekly Re-Planner proposal — secures Day 6 deadline.",
                )
            ],
            status="pending",
            created_at=_now_iso(),
        )
    ]

    traces = [
        AgentTraceEntry(
            id="tr-1",
            timestamp=_now_iso(),
            agent_name="Diagnostic Profiler",
            mode="live-gemini" if gemini_configured else "deterministic-fallback",
            inputs_summary="Stage: 2nd-Yr B.Tech CS | Weekly Cap: 12h | Goal: AI/Backend Internship in 16w",
            reasoning_steps=[
                "Extracted 6 baseline skill dimensions from student bio & college context.",
                "Identified bottleneck: Strong Python (72) but low API/Systems proof-of-work (FastAPI 38, RAG 28).",
                "Selected dual-branch roadmap placing FastAPI + SQLite before LLM RAG project to avoid tutorial hell.",
            ],
            output_summary="Generated 6-node Roadmap + Week 1 Action Plan (11.5h total, under 12h budget).",
        ),
        AgentTraceEntry(
            id="tr-2",
            timestamp=_now_iso(),
            agent_name="Opportunity Radar",
            mode="live-gemini" if gemini_configured else "deterministic-fallback",
            inputs_summary="Scanned 4 opportunities against Aarav's live skill graph",
            reasoning_steps=[
                "Campus AI Buildathon: 2-pt delta on FastAPI -> flagged as immediate 6-day fast-track.",
                "ScaleBridge AI Intern: blocked by FastAPI (38/65) and RAG (28/60) -> linked directly to DocuPulse.",
            ],
            output_summary="Ranked 4 opportunities with exact gap-to-qualify sprints & emitted Proposal #prop-1.",
        ),
    ]

    chat_history = [
        ChatMessage(
            id="msg-1",
            role="assistant",
            content=(
                "Hey Aarav — I've mapped your 12 hrs/week schedule against your 16-week internship goal. "
                "Right now, **FastAPI & APIs (38/80)** is your highest-leverage bottleneck: closing just part of it unlocks the "
                "**Campus AI Buildathon (6 days left)** and directly powers your **DocuPulse** portfolio project.\n\n"
                "Review the pending proposal on your Command Center when ready—you're always in control before I modify your week."
            ),
            timestamp=_now_iso(),
            suggested_actions=[
                SuggestedAction(label="Accept Buildathon Fast-Track", action_type="accept_proposal", payload={"proposal_id": "prop-1"}),
                SuggestedAction(label="Preview Full-Stack Track", action_type="switch_track", payload={"track": "fullstack-product"}),
            ],
            trace_id="tr-2",
        )
    ]

    state = CareerOSState(
        persona_key="aarav-cs",
        profile=profile,
        roadmap=roadmap,
        weekly_plan=weekly_plan,
        projects=projects,
        opportunities=opportunities,
        proposals=proposals,
        traces=traces,
        chat_history=chat_history,
        gemini_configured=gemini_configured,
    )
    return recompute_state_metrics(state)


def build_diya_seed(gemini_configured: bool = False) -> CareerOSState:
    """Alternate persona preset: Class 12 student deciding between AI/CS and Product Design."""
    profile = StudentProfile(
        id="stu-diya",
        name="Diya Sharma",
        stage="Class 12 PCM + CS Student",
        north_star="Choose the right B.Tech/Design degree & build 2 standout pre-college projects",
        target_timeline_weeks=12,
        weekly_hours=8,
        bio_raw=(
            "I just finished Class 12 boards and I'm confused between B.Tech CS, Data Science, and UI/UX Product Design. "
            "I like visual problem-solving AND Python, and have 8 hrs/week before college admissions."
        ),
        interests=["Interactive Web Apps", "Human-Centered AI", "Data Storytelling"],
        constraints=["8 hrs/week during entrance prep", "Needs clarity on stream & degree fit before counseling"],
        active_track="fullstack-product",
        week_number=1,
        skills=[
            SkillNode(name="Python", category="Core", level=54, target_level=72, verified_by=["m-d1"]),
            SkillNode(name="Git & GitHub", category="Core", level=35, target_level=65, verified_by=[]),
            SkillNode(name="React & UI", category="Product", level=48, target_level=78, verified_by=["m-d1"]),
            SkillNode(name="SQL & Data Modeling", category="Systems", level=30, target_level=60, verified_by=[]),
            SkillNode(name="LLM & RAG Systems", category="AI/ML", level=25, target_level=62, verified_by=[]),
            SkillNode(name="FastAPI & APIs", category="Systems", level=22, target_level=58, verified_by=[]),
        ],
    )
    roadmap = [
        RoadmapMilestone(
            id="m-d1",
            phase="Phase 1 · Career Discovery",
            title="Aptitude & Stream Fit Calibration (CS vs Design)",
            description="Complete hands-on 1-week micro-sprint in both UI prototyping and Python logic to test real enjoyment.",
            track="shared",
            status="completed",
            estimated_hours=6,
            skills_gained={"Python": 6, "React & UI": 8},
            depends_on=[],
            x_col=0,
            y_row=1,
            why_now="Replaces generic stream quizzes with actual hands-on signal before college counseling.",
        ),
        RoadmapMilestone(
            id="m-d2",
            phase="Phase 2 · Track Exploration",
            title="Build Interactive Career / Study Visualizer",
            description="Combine clean UI layout with JSON data filtering to experience Product Engineering firsthand.",
            track="fullstack-product",
            status="in_progress",
            estimated_hours=10,
            skills_gained={"React & UI": 22, "Git & GitHub": 20},
            depends_on=["m-d1"],
            x_col=1,
            y_row=2,
            why_now="Tests your creative + coding blend before committing to CS + Design electives.",
        ),
        RoadmapMilestone(
            id="m-d2b",
            phase="Phase 2 · Track Exploration",
            title="Python Data & AI Notebook Explorer",
            description="Analyze real public datasets and build a mini recommendation engine in Python.",
            track="ai-backend",
            status="alternative",
            estimated_hours=10,
            skills_gained={"Python": 18, "SQL & Data Modeling": 18, "LLM & RAG Systems": 15},
            depends_on=["m-d1"],
            x_col=1,
            y_row=0,
            why_now="Alternative Branch: Try this if you want to compare pure Data/AI against Product Design.",
        ),
        RoadmapMilestone(
            id="m-d3",
            phase="Phase 3 · Showcase",
            title="Launch Public Portfolio & Junior Hackathon Entry",
            description="Ship 1 polished project with a 90-second Loom/demo video for scholarships & summer programs.",
            track="shared",
            status="locked",
            estimated_hours=10,
            skills_gained={"Git & GitHub": 15, "React & UI": 10},
            depends_on=["m-d2"],
            x_col=2,
            y_row=1,
            why_now="Gives you tangible proof-of-work entering Day 1 of college.",
        ),
    ]
    weekly_plan = [
        WeeklyTask(
            id="td-1",
            title="Ship 2 interactive screens for Campus Stream Explorer mini-app",
            category="Build",
            estimated_hours=4.0,
            done=False,
            linked_milestone_id="m-d2",
            why_agent_picked="Tests whether you enjoy UI engineering enough to pick CS + Design.",
        ),
        WeeklyTask(
            id="td-2",
            title="Create GitHub profile README + commit your first project repo",
            category="Learn",
            estimated_hours=2.0,
            done=False,
            linked_milestone_id="m-d2",
            why_agent_picked="Builds early GitHub habit ahead of college peers.",
        ),
        WeeklyTask(
            id="td-3",
            title="Apply to Young Builders Summer Ideathon (closes in 9 days)",
            category="Opportunity",
            estimated_hours=1.5,
            done=False,
            linked_milestone_id=None,
            why_agent_picked="Open specifically to Class 12 & incoming freshmen.",
        ),
    ]
    projects = [
        ProjectBlueprint(
            id="proj-diya-1",
            title="StreamLens — Interactive College Major Explorer",
            tagline="Visual comparison tool mapping real daily work, projects, and 4-year outcomes across CS, AI & Design.",
            difficulty="Starter",
            estimated_hours=10,
            target_gaps=["React & UI", "Git & GitHub"],
            tech_stack=["HTML/CSS", "JavaScript", "Tailwind", "GitHub Pages"],
            status="active",
            skills_reward={"React & UI": 20, "Git & GitHub": 18},
            mvp_milestones=[
                ProjectMilestoneItem(id="dpm-1", title="Structure JSON dataset for 4 college tracks", done=True),
                ProjectMilestoneItem(id="dpm-2", title="Build side-by-side comparison cards + filter UI", done=False),
                ProjectMilestoneItem(id="dpm-3", title="Deploy live on GitHub Pages", done=False),
            ],
            architecture_notes="Static JSON Career Matrix -> Interactive Filter UI -> GitHub Pages Deployment.",
            readme_preview="# StreamLens\nHelping Class 12 students compare CS, AI, and Design through real projects.",
        )
    ]
    opportunities = [
        Opportunity(
            id="opp-diya-1",
            title="Young Builders Pre-College Ideathon",
            org="TechStart Youth India",
            kind="Buildathon",
            deadline_days=9,
            deadline_label="Closes in 9 days",
            stipend_or_prize="₹30,000 Scholarship + Laptop Grant",
            required_skills={"Python": 45, "React & UI": 45, "Git & GitHub": 30},
            fast_track_sprint=["Finish StreamLens comparison view and submit a 2-minute prototype walkthrough."],
            why_matched="Tailored for Class 12 students; you already clear the baseline!",
        ),
        Opportunity(
            id="opp-diya-2",
            title="Women in Tech & Design Summer Bootcamp Fellowship",
            org="DesignCode Foundation",
            kind="Fellowship",
            deadline_days=21,
            deadline_label="Closes in 21 days",
            stipend_or_prize="Full Scholarship + 1:1 Mentorship",
            required_skills={"React & UI": 60, "Git & GitHub": 50, "Python": 50},
            fast_track_sprint=["Deploy StreamLens on GitHub Pages (+18 GitHub, +20 React & UI)."],
            why_matched="Ideal bridge before college; requires 1 deployed UI repo.",
        ),
    ]
    proposals = [
        AgentProposal(
            id="prop-diya-1",
            title="Run a 7-Day Dual-Signal Check Before Locking Your Degree Preference",
            trigger="Stream Uncertainty Detected in Class 12 Intake",
            summary="Before choosing between B.Tech CS and Design, ship StreamLens this week and inspect if you prefer styling interactions or data modeling.",
            diff_items=[
                DiffItem(action="ADD", target="15-min Friday Reflection Check-in", impact="Calibrates CS vs Design fit score"),
                DiffItem(action="UNLOCK", target="DesignCode Fellowship Eligibility", impact="Deploying StreamLens hits 80%+ match"),
            ],
            status="pending",
            created_at=_now_iso(),
        )
    ]
    traces = [
        AgentTraceEntry(
            id="tr-d1",
            timestamp=_now_iso(),
            agent_name="Diagnostic Profiler",
            mode="live-gemini" if gemini_configured else "deterministic-fallback",
            inputs_summary="Stage: Class 12 PCM+CS | Weekly Cap: 8h | Dilemma: CS vs Design vs Data",
            reasoning_steps=[
                "Detected pre-college career discovery dilemma (Block 1 + Block 2).",
                "Set Product/Full-Stack as primary experiment track with AI/Data as visible parallel branch.",
            ],
            output_summary="Generated 4-node discovery roadmap + 7.5h weekly sprint.",
        )
    ]
    chat_history = [
        ChatMessage(
            id="msg-d1",
            role="assistant",
            content=(
                "Hi Diya! Instead of guessing between CS, Data Science, and Design from blogs, let's test your fit through "
                "one small real build (**StreamLens**, 8 hrs/week). You can also click the **AI/Data** alternate branch in your Roadmap anytime to compare."
            ),
            timestamp=_now_iso(),
            suggested_actions=[],
            trace_id="tr-d1",
        )
    ]
    state = CareerOSState(
        persona_key="diya-hs",
        profile=profile,
        roadmap=roadmap,
        weekly_plan=weekly_plan,
        projects=projects,
        opportunities=opportunities,
        proposals=proposals,
        traces=traces,
        chat_history=chat_history,
        gemini_configured=gemini_configured,
    )
    return recompute_state_metrics(state)
