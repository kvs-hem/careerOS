from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Optional, Type, TypeVar

from pydantic import BaseModel, Field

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
from .seed import build_aarav_seed, recompute_state_metrics

T = TypeVar("T", bound=BaseModel)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _uid(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"


def _call_gemini_structured(
    api_key: Optional[str],
    prompt: str,
    schema_cls: Type[T],
) -> tuple[Optional[T], Optional[str]]:
    """Invoke Gemini 2.5 Flash with strict JSON schema output. Returns (parsed, error)."""
    key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not key:
        return None, "No GEMINI_API_KEY configured"
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema_cls,
                temperature=0.35,
            ),
        )
        raw_text = response.text or ""
        if not raw_text:
            return None, "Empty response from Gemini"
        return schema_cls.model_validate_json(raw_text), None
    except Exception as exc:
        return None, str(exc)[:180]


# --- Structured output schemas for each specialized agent ---


class OnboardingOutput(BaseModel):
    name: str
    north_star: str
    target_timeline_weeks: int = 16
    active_track: str = "ai-backend"
    interests: list[str]
    constraints: list[str]
    skills: list[SkillNode]
    weekly_tasks: list[WeeklyTask]
    reasoning_steps: list[str]
    welcome_message: str


class ProjectArchitectOutput(BaseModel):
    title: str
    tagline: str
    difficulty: str = "Intermediate"
    estimated_hours: int = 14
    target_gaps: list[str]
    tech_stack: list[str]
    milestone_titles: list[str]
    architecture_notes: str
    readme_preview: str
    reasoning_steps: list[str]


class ReplanOutput(BaseModel):
    title: str
    summary: str
    diff_items: list[DiffItem]
    new_tasks: list[WeeklyTask]
    reasoning_steps: list[str]


class FastTrackOutput(BaseModel):
    sprint_steps: list[str]
    proposal_title: str
    proposal_summary: str
    added_task_title: str
    added_task_hours: float = 2.5
    reasoning_steps: list[str]


class CopilotOutput(BaseModel):
    reply: str
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)
    reasoning_steps: list[str]


# --- Agent 1: Diagnostic Profiler (Onboarding) ---


def run_diagnostic_onboarding(
    name: str,
    stage: str,
    weekly_hours: int,
    raw_bio: str,
    goal_hint: str,
    api_key: Optional[str] = None,
) -> CareerOSState:
    base_state = build_aarav_seed(gemini_configured=bool(api_key or os.getenv("GEMINI_API_KEY")))
    prompt = f"""
You are the Diagnostic Profiler agent inside Career OS.
Analyze this student's unstructured intake and calibrate a realistic Student Profile, 6-skill matrix (using exact skill names: Python, Git & GitHub, FastAPI & APIs, LLM & RAG Systems, React & UI, SQL & Data Modeling), and 4 concrete Week 1 tasks that fit within {weekly_hours} hrs/week.

Student Name: {name}
Education Stage: {stage}
Weekly Hours Available: {weekly_hours}
Goal Hint: {goal_hint}
Raw Story / Resume / Confusion: {raw_bio}

Choose active_track as either "ai-backend" or "fullstack-product".
Ensure tasks use category "Learn", "Build", or "Opportunity" and total hours <= {weekly_hours}.
Include 3 concise reasoning_steps explaining the skill-gap diagnosis.
"""
    parsed, err = _call_gemini_structured(api_key, prompt, OnboardingOutput)

    if parsed:
        mode = "live-gemini"
        track = "fullstack-product" if "fullstack" in parsed.active_track.lower() else "ai-backend"
        profile = StudentProfile(
            id=_uid("stu"),
            name=parsed.name or name,
            stage=stage,
            north_star=parsed.north_star,
            target_timeline_weeks=max(6, min(32, parsed.target_timeline_weeks)),
            weekly_hours=weekly_hours,
            bio_raw=raw_bio,
            interests=parsed.interests[:4],
            constraints=parsed.constraints[:3],
            active_track=track,
            week_number=1,
            skills=parsed.skills[:6],
        )
        weekly_plan = parsed.weekly_tasks[:4]
        for idx, t in enumerate(weekly_plan):
            if not t.id:
                t.id = _uid(f"t{idx}")
        reasoning = parsed.reasoning_steps
        welcome = parsed.welcome_message
    else:
        mode = "deterministic-fallback"
        lower = f"{raw_bio} {goal_hint} {stage}".lower()
        is_frontend = any(k in lower for k in ["ui", "design", "frontend", "react", "web", "figma"])
        track = "fullstack-product" if is_frontend else "ai-backend"
        python_lvl = 68 if "python" in lower else 42
        react_lvl = 62 if any(k in lower for k in ["react", "html", "css", "ui"]) else 34
        api_lvl = 52 if any(k in lower for k in ["api", "backend", "fastapi", "flask", "node"]) else 30
        ai_lvl = 46 if any(k in lower for k in ["ai", "ml", "llm", "rag", "gemini"]) else 24

        profile = StudentProfile(
            id=_uid("stu"),
            name=name or "Student",
            stage=stage,
            north_star=goal_hint or "Build standout proof-of-work & land first tech internship",
            target_timeline_weeks=16,
            weekly_hours=weekly_hours,
            bio_raw=raw_bio,
            interests=["Product Building", "Applied AI"] if not is_frontend else ["Interactive UI", "Full-Stack Apps"],
            constraints=[f"{weekly_hours} hrs/week availability", "Needs structured weekly execution"],
            active_track=track,
            week_number=1,
            skills=[
                SkillNode(name="Python", category="Core", level=python_lvl, target_level=82),
                SkillNode(name="Git & GitHub", category="Core", level=48, target_level=78),
                SkillNode(name="FastAPI & APIs", category="Systems", level=api_lvl, target_level=78),
                SkillNode(name="LLM & RAG Systems", category="AI/ML", level=ai_lvl, target_level=76),
                SkillNode(name="React & UI", category="Product", level=react_lvl, target_level=75),
                SkillNode(name="SQL & Data Modeling", category="Systems", level=40, target_level=72),
            ],
        )
        weekly_plan = [
            WeeklyTask(
                id=_uid("t"),
                title=f"Audit core baseline & push clean GitHub portfolio starter repo",
                category="Build",
                estimated_hours=min(3.0, round(weekly_hours * 0.25, 1)),
                done=False,
                linked_milestone_id="m-1",
                why_agent_picked="Establishes visible proof-of-work baseline in Week 1.",
            ),
            WeeklyTask(
                id=_uid("t"),
                title=(
                    "Build interactive React component flow for flagship app"
                    if track == "fullstack-product"
                    else "Build 3 typed FastAPI endpoints with persistent SQLite store"
                ),
                category="Build",
                estimated_hours=min(4.5, round(weekly_hours * 0.4, 1)),
                done=False,
                linked_milestone_id="m-2b" if track == "fullstack-product" else "m-2",
                why_agent_picked="Targets your single highest-leverage skill gap for internship eligibility.",
            ),
            WeeklyTask(
                id=_uid("t"),
                title="Scope submission idea for upcoming Campus AI Buildathon (6 days left)",
                category="Opportunity",
                estimated_hours=min(2.5, round(weekly_hours * 0.2, 1)),
                done=False,
                why_agent_picked="Timed opportunity match keeps momentum tied to real deadlines.",
            ),
        ]
        reasoning = [
            f"Parsed stage '{stage}' and {weekly_hours}h/week capacity into 6 skill dimensions.",
            f"Selected '{track}' primary track based on stated interests & baseline strengths.",
            "Allocated tasks strictly inside weekly time budget to prevent overwhelm.",
        ]
        if err and err != "No GEMINI_API_KEY configured":
            reasoning.append(f"Fallback note: {err}")
        welcome = (
            f"Welcome {profile.name}! I calibrated your **Career Graph** around **{profile.north_star}** "
            f"within your **{weekly_hours} hrs/week** budget and queued your highest-leverage Week 1 sprint."
        )

    trace = AgentTraceEntry(
        id=_uid("tr"),
        timestamp=_now_iso(),
        agent_name="Diagnostic Profiler",
        mode=mode,
        inputs_summary=f"Stage: {stage} | Hours: {weekly_hours}h/wk | Bio: {raw_bio[:80]}...",
        reasoning_steps=reasoning,
        output_summary=f"Calibrated {len(profile.skills)} skills, track '{profile.active_track}', and {len(weekly_plan)} tasks.",
    )

    base_state.persona_key = "custom"
    base_state.profile = profile
    base_state.weekly_plan = weekly_plan
    base_state.proposals = []
    base_state.traces = [trace]
    base_state.chat_history = [
        ChatMessage(
            id=_uid("msg"),
            role="assistant",
            content=welcome,
            timestamp=_now_iso(),
            trace_id=trace.id,
        )
    ]
    return recompute_state_metrics(base_state)


# --- Agent 2: Skill-Gap & Project Architect ---


def run_project_architect(
    state: CareerOSState,
    custom_interest: str = "",
    api_key: Optional[str] = None,
) -> tuple[CareerOSState, ProjectBlueprint]:
    gaps = sorted(state.profile.skills, key=lambda s: s.target_level - s.level, reverse=True)[:3]
    gap_summary = ", ".join(f"{s.name} ({s.level}/{s.target_level})" for s in gaps)

    prompt = f"""
You are the Skill-Gap & Project Architect agent in Career OS.
Design ONE standout portfolio project tailored specifically to close this student's top skill gaps.
Student Stage: {state.profile.stage}
North Star: {state.profile.north_star}
Track: {state.profile.active_track}
Weekly Hours: {state.profile.weekly_hours}
Top Skill Gaps: {gap_summary}
Custom Focus Request: {custom_interest or "None — optimize for maximum internship signal"}

Return a sharp, non-generic project with 4 concrete MVP milestones, concise architecture_notes, and a clean README markdown preview.
"""
    parsed, err = _call_gemini_structured(api_key, prompt, ProjectArchitectOutput)

    if parsed:
        mode = "live-gemini"
        diff = parsed.difficulty if parsed.difficulty in ("Starter", "Intermediate", "Stretch") else "Intermediate"
        proj = ProjectBlueprint(
            id=_uid("proj"),
            title=parsed.title,
            tagline=parsed.tagline,
            difficulty=diff,
            estimated_hours=max(6, min(30, parsed.estimated_hours)),
            target_gaps=parsed.target_gaps[:3],
            tech_stack=parsed.tech_stack[:5],
            mvp_milestones=[
                ProjectMilestoneItem(id=_uid("pm"), title=t, done=False)
                for t in parsed.milestone_titles[:4]
            ],
            architecture_notes=parsed.architecture_notes,
            readme_preview=parsed.readme_preview,
            status="active",
            skills_reward={g.name: 18 for g in gaps[:2]},
        )
        reasoning = parsed.reasoning_steps
    else:
        mode = "deterministic-fallback"
        focus = custom_interest.strip() or f"{gaps[0].name} + {gaps[1].name if len(gaps) > 1 else 'GitHub'}"
        proj = ProjectBlueprint(
            id=_uid("proj"),
            title=f"PulseForge — {custom_interest.strip().title() if custom_interest.strip() else 'Skill-Synced AI Interview & Repo Evaluator'}",
            tagline=f"Custom-scoped proof-of-work engineered to close your {gaps[0].name} gap.",
            difficulty="Intermediate",
            estimated_hours=14,
            target_gaps=[g.name for g in gaps[:3]],
            tech_stack=["Python", "FastAPI", "Gemini Structured Output", "SQLite", "Tailwind UI"],
            mvp_milestones=[
                ProjectMilestoneItem(id=_uid("pm"), title="Define Pydantic schema & SQLite storage for evaluation runs", done=False),
                ProjectMilestoneItem(id=_uid("pm"), title="Implement FastAPI scoring endpoint with Gemini JSON output", done=False),
                ProjectMilestoneItem(id=_uid("pm"), title="Build interactive diff & rubric visualization dashboard", done=False),
                ProjectMilestoneItem(id=_uid("pm"), title="Publish GitHub repo with architecture diagram & test suite", done=False),
            ],
            architecture_notes=f"Client UI -> FastAPI Orchestrator -> {focus} Pipeline -> SQLite History + Grounded Feedback Cards.",
            readme_preview=f"# PulseForge\n> Custom CareerOS blueprint targeting `{gap_summary}`.\n\n## Architecture\nBuilt for verifiable engineering signal.",
            status="active",
            skills_reward={g.name: 18 for g in gaps[:2]},
        )
        reasoning = [
            f"Ranked student skill deltas: top gaps are {gap_summary}.",
            f"Scoped project under 15h (~1.2 weeks at {state.profile.weekly_hours}h/wk).",
            "Decomposed into 4 verifiable milestones so each commit boosts Readiness Score.",
        ]
        if err and err != "No GEMINI_API_KEY configured":
            reasoning.append(f"Fallback note: {err}")

    for p in state.projects:
        if p.status == "active":
            p.status = "recommended"
    state.projects.insert(0, proj)

    trace = AgentTraceEntry(
        id=_uid("tr"),
        timestamp=_now_iso(),
        agent_name="Skill-Gap Architect",
        mode=mode,
        inputs_summary=f"Top gaps: {gap_summary} | Focus: {custom_interest or 'Auto'}",
        reasoning_steps=reasoning,
        output_summary=f"Generated Blueprint '{proj.title}' ({len(proj.mvp_milestones)} milestones).",
    )
    state.traces.insert(0, trace)
    return recompute_state_metrics(state), proj


# --- Agent 3: Opportunity Radar Fast-Track ---


def run_opportunity_fast_track(
    state: CareerOSState,
    opportunity_id: str,
    api_key: Optional[str] = None,
) -> tuple[CareerOSState, AgentProposal]:
    opp = next((o for o in state.opportunities if o.id == opportunity_id), None)
    if not opp:
        raise ValueError("Opportunity not found")

    prompt = f"""
You are the Opportunity Radar agent inside Career OS.
Student Readiness: {state.profile.readiness_score}% | Weekly Hours: {state.profile.weekly_hours}
Target Opportunity: {opp.title} ({opp.org}, {opp.kind}, {opp.deadline_label})
Current Eligibility: {opp.eligibility_score}%
Missing Skills: {', '.join(opp.missing_skills) or 'None — ready to apply!'}

Generate a 3-step fast_track_sprint and a human-in-the-loop proposal to fit this into the student's current week without burning out.
"""
    parsed, err = _call_gemini_structured(api_key, prompt, FastTrackOutput)

    if parsed:
        mode = "live-gemini"
        opp.fast_track_sprint = parsed.sprint_steps[:3]
        proposal = AgentProposal(
            id=_uid("prop"),
            title=parsed.proposal_title,
            trigger=f"Opportunity Fast-Track Requested ({opp.deadline_label})",
            summary=parsed.proposal_summary,
            diff_items=[
                DiffItem(action="ADD", target=parsed.added_task_title, impact=f"Targets {opp.title}"),
                DiffItem(action="BOOST", target=opp.missing_skills[0] if opp.missing_skills else "Application Polish", impact="Maximizes acceptance odds before deadline"),
            ],
            new_tasks=[
                WeeklyTask(
                    id=_uid("t"),
                    title=parsed.added_task_title,
                    category="Opportunity",
                    estimated_hours=max(1.0, min(5.0, parsed.added_task_hours)),
                    done=False,
                    why_agent_picked=f"Fast-track sprint for {opp.title} ({opp.deadline_label}).",
                )
            ],
            status="pending",
            created_at=_now_iso(),
        )
        reasoning = parsed.reasoning_steps
    else:
        mode = "deterministic-fallback"
        gap_txt = opp.missing_skills[0] if opp.missing_skills else "Submission Polish"
        opp.fast_track_sprint = [
            f"Focus 3 hrs on closing {gap_txt} via your active project.",
            f"Package a 60-second demo clip & concise architecture README tailored to {opp.org}.",
            f"Submit before {opp.deadline_label} with verified GitHub proof link.",
        ]
        proposal = AgentProposal(
            id=_uid("prop"),
            title=f"Fast-Track Sprint for {opp.title}",
            trigger=f"Opportunity Radar Trigger ({opp.deadline_label})",
            summary=f"You're at {opp.eligibility_score}% eligibility for {opp.title}. Adding one targeted 2.5h sprint closes {gap_txt} in time.",
            diff_items=[
                DiffItem(action="ADD", target=f"2.5h Fast-Track: {gap_txt}", impact=f"Pushes {opp.title} toward 85%+ fit"),
                DiffItem(action="UNLOCK", target="Submission Readiness Checklist", impact=f"Beats {opp.deadline_label}"),
            ],
            new_tasks=[
                WeeklyTask(
                    id=_uid("t"),
                    title=f"Complete fast-track deliverable for {opp.title} ({gap_txt})",
                    category="Opportunity",
                    estimated_hours=2.5,
                    done=False,
                    why_agent_picked=f"Generated by Opportunity Radar to close {gap_txt} before {opp.deadline_label}.",
                )
            ],
            status="pending",
            created_at=_now_iso(),
        )
        reasoning = [
            f"Evaluated {opp.title}: eligibility={opp.eligibility_score}%, missing={opp.missing_skills}.",
            f"Aligned sprint with student's {state.profile.weekly_hours}h weekly budget.",
            "Emitted pending AgentProposal so student approves before mutating weekly plan.",
        ]
        if err and err != "No GEMINI_API_KEY configured":
            reasoning.append(f"Fallback note: {err}")

    state.proposals.insert(0, proposal)
    trace = AgentTraceEntry(
        id=_uid("tr"),
        timestamp=_now_iso(),
        agent_name="Opportunity Radar",
        mode=mode,
        inputs_summary=f"Opportunity: {opp.title} | Eligibility: {opp.eligibility_score}%",
        reasoning_steps=reasoning,
        output_summary=f"Created 3-step Fast-Track Sprint & pending Proposal '{proposal.title}'.",
    )
    state.traces.insert(0, trace)
    return state, proposal


# --- Agent 4: Proactive Weekly Re-Planner (Block 8 Core) ---


def run_weekly_replanner(
    state: CareerOSState,
    trigger_event: str,
    api_key: Optional[str] = None,
) -> tuple[CareerOSState, AgentProposal]:
    done_count = sum(1 for t in state.weekly_plan if t.done)
    urgent_opps = sorted(state.opportunities, key=lambda o: o.deadline_days)[:2]
    opp_str = ", ".join(f"{o.title} ({o.eligibility_score}%, {o.deadline_label})" for o in urgent_opps)

    prompt = f"""
You are the Block 8 Weekly Re-Planner agent in Career OS.
Trigger Event: {trigger_event}
Student: {state.profile.name} (Week {state.profile.week_number}, Readiness {state.profile.readiness_score}%, Budget {state.profile.weekly_hours}h/wk)
Tasks completed this week: {done_count}/{len(state.weekly_plan)}
Top Urgent Opportunities: {opp_str}

Propose a concise, concrete Plan Adjustment Diff (2-3 diff_items with action ADD/SHIFT/UNLOCK/BOOST, and 1-2 new_tasks) that adapts to this progress while keeping the student in control.
"""
    parsed, err = _call_gemini_structured(api_key, prompt, ReplanOutput)

    if parsed:
        mode = "live-gemini"
        for idx, t in enumerate(parsed.new_tasks):
            if not t.id:
                t.id = _uid(f"trp{idx}")
        proposal = AgentProposal(
            id=_uid("prop"),
            title=parsed.title,
            trigger=trigger_event,
            summary=parsed.summary,
            diff_items=parsed.diff_items[:3],
            new_tasks=parsed.new_tasks[:2],
            status="pending",
            created_at=_now_iso(),
        )
        reasoning = parsed.reasoning_steps
    else:
        mode = "deterministic-fallback"
        next_m = next((m for m in state.roadmap if m.status == "in_progress"), None)
        next_title = next_m.title if next_m else "Internship Application Sprint"
        top_opp = urgent_opps[0] if urgent_opps else None
        proposal = AgentProposal(
            id=_uid("prop"),
            title=f"Week {state.profile.week_number} Adaptive Re-Plan: Focus on {next_title[:36]}",
            trigger=trigger_event,
            summary=(
                f"Based on '{trigger_event}', your Readiness Score is now {state.profile.readiness_score}%. "
                f"I recommend shifting focus to '{next_title}' and locking in your {top_opp.title if top_opp else 'next'} milestone."
            ),
            diff_items=[
                DiffItem(action="UNLOCK", target=next_title, impact="Advances core roadmap phase"),
                DiffItem(
                    action="BOOST",
                    target=top_opp.title if top_opp else "Portfolio Polish",
                    impact=f"Readiness now {state.profile.readiness_score}%",
                ),
            ],
            new_tasks=[
                WeeklyTask(
                    id=_uid("t"),
                    title=f"Execute next milestone sprint: {next_title[:48]}",
                    category="Build",
                    estimated_hours=3.5,
                    done=False,
                    linked_milestone_id=next_m.id if next_m else None,
                    why_agent_picked=f"Proposed automatically in response to: {trigger_event}.",
                )
            ],
            status="pending",
            created_at=_now_iso(),
        )
        reasoning = [
            f"Observed trigger '{trigger_event}' with {done_count}/{len(state.weekly_plan)} tasks done.",
            f"Checked urgent opportunities: {opp_str}.",
            "Generated structured Plan Diff awaiting explicit student approval.",
        ]
        if err and err != "No GEMINI_API_KEY configured":
            reasoning.append(f"Fallback note: {err}")

    state.proposals.insert(0, proposal)
    trace = AgentTraceEntry(
        id=_uid("tr"),
        timestamp=_now_iso(),
        agent_name="Weekly Re-Planner",
        mode=mode,
        inputs_summary=f"Trigger: {trigger_event} | Readiness: {state.profile.readiness_score}%",
        reasoning_steps=reasoning,
        output_summary=f"Emitted Proposal '{proposal.title}' with {len(proposal.diff_items)} diffs.",
    )
    state.traces.insert(0, trace)
    return state, proposal


# --- Agent 5: Grounded Companion Co-Pilot ---


def run_copilot_chat(
    state: CareerOSState,
    user_message: str,
    api_key: Optional[str] = None,
) -> tuple[CareerOSState, ChatMessage]:
    skills_txt = ", ".join(f"{s.name}: {s.level}/{s.target_level}" for s in state.profile.skills)
    tasks_txt = "; ".join(f"[{'x' if t.done else ' '}] {t.title} ({t.estimated_hours}h)" for t in state.weekly_plan)
    opps_txt = "; ".join(f"{o.title} ({o.eligibility_score}%, {o.deadline_label})" for o in state.opportunities)
    pending_props = [p for p in state.proposals if p.status == "pending"]

    prompt = f"""
You are the Personal AI Career Companion (Block 8) inside Career OS.
Answer the student using ONLY their real stateful context below—be concrete, concise, encouraging, and strategic (never generic).
If helpful, include 1-2 suggested_actions with action_type in ["add_task", "switch_track", "accept_proposal", "fast_track_opp"].
For add_task payload use {{"title": "...", "category": "Build"|"Learn"|"Opportunity", "estimated_hours": 2.0}}.
For switch_track payload use {{"track": "ai-backend" | "fullstack-product"}}.
For accept_proposal payload use {{"proposal_id": "<id>"}}.
For fast_track_opp payload use {{"opportunity_id": "<id>"}}.

Student: {state.profile.name} | Stage: {state.profile.stage} | Week {state.profile.week_number} | Readiness: {state.profile.readiness_score}%
North Star: {state.profile.north_star} | Weekly Cap: {state.profile.weekly_hours}h | Active Track: {state.profile.active_track}
Skills: {skills_txt}
This Week's Tasks: {tasks_txt}
Opportunities: {opps_txt}
Pending Proposal IDs: {[p.id for p in pending_props]}

Student Question: {user_message}
"""
    parsed, err = _call_gemini_structured(api_key, prompt, CopilotOutput)

    if parsed:
        mode = "live-gemini"
        reply = parsed.reply
        actions = parsed.suggested_actions[:2]
        reasoning = parsed.reasoning_steps
    else:
        mode = "deterministic-fallback"
        lower = user_message.lower()
        top_opp = sorted(state.opportunities, key=lambda o: o.deadline_days)[0]
        weakest = min(state.profile.skills, key=lambda s: s.level - s.target_level if s.target_level > s.level else 99)
        actions = []

        if "hackathon" in lower or "buildathon" in lower or "opportunity" in lower or "internship" in lower:
            reply = (
                f"Looking at your live state (**Week {state.profile.week_number}, Readiness {state.profile.readiness_score}%**), "
                f"**{top_opp.title}** ({top_opp.deadline_label}) is at **{top_opp.eligibility_score}% eligibility**. "
                f"Rather than pausing your roadmap, reuse your active project work—spend 2.5h from your **{state.profile.weekly_hours}h** weekly cap on a fast-track sprint so both your portfolio and application advance together."
            )
            actions.append(
                SuggestedAction(
                    label=f"Fast-Track {top_opp.title[:22]}",
                    action_type="fast_track_opp",
                    payload={"opportunity_id": top_opp.id},
                )
            )
        elif "switch" in lower or "track" in lower or "frontend" in lower or "full-stack" in lower or "fullstack" in lower:
            alt_track = "fullstack-product" if state.profile.active_track == "ai-backend" else "ai-backend"
            reply = (
                f"You're currently on **{state.profile.active_track}**. Switching to **{alt_track}** preserves your completed foundation "
                f"and shifts your Phase 2–3 milestones toward that track. Want to preview it on the Roadmap Canvas?"
            )
            actions.append(
                SuggestedAction(
                    label=f"Switch to {alt_track}",
                    action_type="switch_track",
                    payload={"track": alt_track},
                )
            )
        else:
            reply = (
                f"Right now your biggest bottleneck toward **{state.profile.north_star}** is **{weakest.name} ({weakest.level}/{weakest.target_level})**. "
                f"You have **{sum(t.estimated_hours for t in state.weekly_plan if not t.done):.1f}h** of open tasks left this week inside your {state.profile.weekly_hours}h budget. "
                f"Finish the active milestone first—each completed deliverable automatically updates your opportunity match scores."
            )
            actions.append(
                SuggestedAction(
                    label=f"+ Add 2h {weakest.name} Drill",
                    action_type="add_task",
                    payload={
                        "title": f"Focused 2h practice sprint on {weakest.name}",
                        "category": "Learn",
                        "estimated_hours": 2.0,
                    },
                )
            )
            if pending_props:
                actions.append(
                    SuggestedAction(
                        label="Accept Pending Agent Proposal",
                        action_type="accept_proposal",
                        payload={"proposal_id": pending_props[0].id},
                    )
                )

        reasoning = [
            f"Read live state: Week {state.profile.week_number}, Readiness {state.profile.readiness_score}%, {len(state.weekly_plan)} tasks.",
            f"Identified bottleneck skill '{weakest.name}' and top deadline '{top_opp.title}'.",
            "Attached executable state-mutation buttons directly to companion reply.",
        ]
        if err and err != "No GEMINI_API_KEY configured":
            reasoning.append(f"Fallback note: {err}")

    trace = AgentTraceEntry(
        id=_uid("tr"),
        timestamp=_now_iso(),
        agent_name="Companion Co-Pilot",
        mode=mode,
        inputs_summary=f"Query: {user_message[:75]}",
        reasoning_steps=reasoning,
        output_summary=f"Responded with {len(actions)} executable state action(s).",
    )
    state.traces.insert(0, trace)

    user_msg = ChatMessage(
        id=_uid("msg"),
        role="user",
        content=user_message,
        timestamp=_now_iso(),
    )
    assistant_msg = ChatMessage(
        id=_uid("msg"),
        role="assistant",
        content=reply,
        timestamp=_now_iso(),
        suggested_actions=actions,
        trace_id=trace.id,
    )
    state.chat_history.extend([user_msg, assistant_msg])
    return state, assistant_msg
