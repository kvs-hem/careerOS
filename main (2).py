from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agents import (
    run_copilot_chat,
    run_diagnostic_onboarding,
    run_opportunity_fast_track,
    run_project_architect,
    run_weekly_replanner,
)
from .models import AgentTraceEntry, CareerOSState, WeeklyTask
from .seed import recompute_state_metrics
from .store import get_api_key, load_state, reset_to_persona, save_state, set_api_key

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="CompassOS — Personal AI Career Companion", version="1.0.0")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _apply_skill_gains(state: CareerOSState, gains: dict[str, int], source_id: str) -> None:
    skill_map = {s.name: s for s in state.profile.skills}
    for skill_name, delta in gains.items():
        if skill_name in skill_map:
            node = skill_map[skill_name]
            node.level = min(99, max(0, node.level + delta))
            if source_id and source_id not in node.verified_by:
                node.verified_by.append(source_id)


# --- Request Bodies ---


class ApiKeyPayload(BaseModel):
    api_key: str = ""


class OnboardingPayload(BaseModel):
    name: str = Field(min_length=1)
    stage: str = Field(min_length=2)
    weekly_hours: int = Field(ge=3, le=50, default=10)
    goal_hint: str = ""
    raw_bio: str = Field(min_length=10)


class TrackSwitchPayload(BaseModel):
    track: Literal["ai-backend", "fullstack-product"]


class ProjectGeneratePayload(BaseModel):
    custom_interest: str = ""


class ProposalRespondPayload(BaseModel):
    decision: Literal["accept", "dismiss"]


class DemoResetPayload(BaseModel):
    persona_key: Literal["aarav-cs", "diya-hs"] = "aarav-cs"


class ChatPayload(BaseModel):
    message: str = Field(min_length=1)


class ExecuteActionPayload(BaseModel):
    action_type: Literal["add_task", "switch_track", "accept_proposal", "fast_track_opp"]
    payload: dict = Field(default_factory=dict)


# --- Routes ---


@app.get("/api/health")
def health():
    return {"status": "ok", "gemini_configured": bool(get_api_key())}


@app.get("/api/state", response_model=CareerOSState)
def get_state():
    return load_state()


@app.post("/api/settings/key", response_model=CareerOSState)
def update_api_key(body: ApiKeyPayload):
    set_api_key(body.api_key)
    state = load_state()
    state.traces.insert(
        0,
        AgentTraceEntry(
            id=f"tr-{uuid.uuid4().hex[:6]}",
            timestamp=_now_iso(),
            agent_name="Diagnostic Profiler",
            mode="live-gemini" if body.api_key.strip() else "deterministic-fallback",
            inputs_summary="Runtime Gemini API key configuration updated",
            reasoning_steps=[
                "Live Gemini 2.5 Flash mode enabled."
                if body.api_key.strip()
                else "Switched to deterministic fallback engine (no API key)."
            ],
            output_summary="CareerOS engine mode updated cleanly.",
        ),
    )
    return save_state(state)


@app.post("/api/onboarding", response_model=CareerOSState)
def onboard_student(body: OnboardingPayload):
    state = run_diagnostic_onboarding(
        name=body.name.strip(),
        stage=body.stage.strip(),
        weekly_hours=body.weekly_hours,
        raw_bio=body.raw_bio.strip(),
        goal_hint=body.goal_hint.strip(),
        api_key=get_api_key(),
    )
    return save_state(state)


@app.post("/api/tasks/{task_id}/toggle", response_model=CareerOSState)
def toggle_task(task_id: str):
    state = load_state()
    task = next((t for t in state.weekly_plan if t.id == task_id), None)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.done = not task.done

    if task.done and task.linked_milestone_id:
        ms = next((m for m in state.roadmap if m.id == task.linked_milestone_id), None)
        if ms and ms.skills_gained:
            # Small incremental skill boost per task completed
            small_boost = {k: max(2, v // 5) for k, v in ms.skills_gained.items()}
            _apply_skill_gains(state, small_boost, task.id)

    return save_state(state)


@app.post("/api/milestones/{milestone_id}/complete", response_model=CareerOSState)
def complete_milestone(milestone_id: str):
    state = load_state()
    ms = next((m for m in state.roadmap if m.id == milestone_id), None)
    if not ms:
        raise HTTPException(status_code=404, detail="Milestone not found")
    if ms.status != "completed":
        ms.status = "completed"
        _apply_skill_gains(state, ms.skills_gained, ms.id)
        recompute_state_metrics(state)
        state, _ = run_weekly_replanner(
            state,
            trigger_event=f"Completed Roadmap Milestone: {ms.title}",
            api_key=get_api_key(),
        )
    return save_state(state)


@app.post("/api/track/switch", response_model=CareerOSState)
def switch_track(body: TrackSwitchPayload):
    state = load_state()
    if state.profile.active_track != body.track:
        state.profile.active_track = body.track
        state.traces.insert(
            0,
            AgentTraceEntry(
                id=f"tr-{uuid.uuid4().hex[:6]}",
                timestamp=_now_iso(),
                agent_name="Weekly Re-Planner",
                mode="deterministic-fallback",
                inputs_summary=f"Student switched Career Track -> {body.track}",
                reasoning_steps=[
                    "Preserved all completed shared foundation milestones.",
                    f"Activated '{body.track}' branch nodes and parked parallel track as alternative.",
                ],
                output_summary=f"Roadmap Canvas updated to {body.track}.",
            ),
        )
    return save_state(state)


@app.post("/api/projects/generate", response_model=CareerOSState)
def generate_project(body: ProjectGeneratePayload):
    state = load_state()
    state, _ = run_project_architect(
        state,
        custom_interest=body.custom_interest,
        api_key=get_api_key(),
    )
    return save_state(state)


@app.post("/api/projects/{project_id}/activate", response_model=CareerOSState)
def activate_project(project_id: str):
    state = load_state()
    target = next((p for p in state.projects if p.id == project_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Project not found")
    for p in state.projects:
        if p.status == "active":
            p.status = "recommended"
    if target.status != "shipped":
        target.status = "active"
    return save_state(state)


@app.post("/api/projects/{project_id}/milestones/{pm_id}/toggle", response_model=CareerOSState)
def toggle_project_milestone(project_id: str, pm_id: str):
    state = load_state()
    proj = next((p for p in state.projects if p.id == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    item = next((m for m in proj.mvp_milestones if m.id == pm_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Project milestone not found")
    item.done = not item.done

    if proj.mvp_milestones and all(m.done for m in proj.mvp_milestones) and proj.status != "shipped":
        proj.status = "shipped"
        _apply_skill_gains(state, proj.skills_reward, proj.id)
        recompute_state_metrics(state)
        state, _ = run_weekly_replanner(
            state,
            trigger_event=f"Shipped Portfolio Project: {proj.title}",
            api_key=get_api_key(),
        )
    return save_state(state)


@app.post("/api/opportunities/{opp_id}/fast-track", response_model=CareerOSState)
def fast_track_opportunity(opp_id: str):
    state = load_state()
    try:
        state, _ = run_opportunity_fast_track(state, opp_id, api_key=get_api_key())
    except ValueError:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return save_state(state)


@app.post("/api/opportunities/{opp_id}/apply", response_model=CareerOSState)
def apply_opportunity(opp_id: str):
    state = load_state()
    opp = next((o for o in state.opportunities if o.id == opp_id), None)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    opp.status = "applied"
    state.traces.insert(
        0,
        AgentTraceEntry(
            id=f"tr-{uuid.uuid4().hex[:6]}",
            timestamp=_now_iso(),
            agent_name="Opportunity Radar",
            mode="deterministic-fallback",
            inputs_summary=f"Logged application for {opp.title} ({opp.eligibility_score}% fit)",
            reasoning_steps=[
                "Recorded verified portfolio proof alongside application submission.",
                "Kept remaining weekly tasks aligned with next milestone.",
            ],
            output_summary=f"Marked '{opp.title}' as Applied.",
        ),
    )
    return save_state(state)


@app.post("/api/proposals/{prop_id}/respond", response_model=CareerOSState)
def respond_to_proposal(prop_id: str, body: ProposalRespondPayload):
    state = load_state()
    prop = next((p for p in state.proposals if p.id == prop_id), None)
    if not prop:
        raise HTTPException(status_code=404, detail="Proposal not found")
    if prop.status != "pending":
        return state

    if body.decision == "accept":
        prop.status = "accepted"
        existing_ids = {t.id for t in state.weekly_plan}
        for nt in prop.new_tasks:
            if nt.id not in existing_ids:
                state.weekly_plan.insert(0, nt)
        # Apply boost matching explicit "+N" delta if present in diff target
        for diff in prop.diff_items:
            if diff.action == "BOOST":
                m = re.search(r"\+(\d+)", diff.target)
                delta = int(m.group(1)) if m else 6
                for sk in state.profile.skills:
                    if sk.name.split()[0].lower() in diff.target.lower():
                        sk.level = min(99, sk.level + delta)
        state.traces.insert(
            0,
            AgentTraceEntry(
                id=f"tr-{uuid.uuid4().hex[:6]}",
                timestamp=_now_iso(),
                agent_name="Weekly Re-Planner",
                mode="deterministic-fallback",
                inputs_summary=f"Student ACCEPTED Proposal '{prop.title}'",
                reasoning_steps=[
                    "Human-in-the-loop approval received.",
                    f"Injected {len(prop.new_tasks)} task(s) into active weekly sprint.",
                ],
                output_summary="Weekly plan and skill projections updated.",
            ),
        )
    else:
        prop.status = "dismissed"
    return save_state(state)


@app.post("/api/replan", response_model=CareerOSState)
def trigger_replan():
    state = load_state()
    state, _ = run_weekly_replanner(
        state,
        trigger_event="Student Requested Mid-Week Calibration",
        api_key=get_api_key(),
    )
    return save_state(state)


@app.post("/api/demo/advance-week", response_model=CareerOSState)
def demo_advance_week():
    """Live Demo Superpower: simulate completing current sprint & advancing to next week."""
    state = load_state()
    state.profile.week_number += 1

    # Complete open weekly tasks
    for t in state.weekly_plan:
        t.done = True

    # Advance active roadmap milestone
    active_ms = next((m for m in state.roadmap if m.status == "in_progress"), None)
    if active_ms:
        active_ms.status = "completed"
        _apply_skill_gains(state, active_ms.skills_gained, active_ms.id)

    # Also advance 1 milestone on active project if any
    active_proj = next((p for p in state.projects if p.status == "active"), None)
    if active_proj:
        for pm in active_proj.mvp_milestones:
            if not pm.done:
                pm.done = True
                break
        if all(pm.done for pm in active_proj.mvp_milestones):
            active_proj.status = "shipped"
            _apply_skill_gains(state, active_proj.skills_reward, active_proj.id)

    # Refresh weekly tasks for the new week & tighten deadlines slightly
    for opp in state.opportunities:
        if opp.deadline_days > 2:
            opp.deadline_days = max(1, opp.deadline_days - 5)
            opp.deadline_label = f"Closes in {opp.deadline_days} days"

    recompute_state_metrics(state)

    next_ms = next((m for m in state.roadmap if m.status == "in_progress"), None)
    state.weekly_plan = [
        WeeklyTask(
            id=f"tw-{state.profile.week_number}-1",
            title=f"Core Sprint: {next_ms.title}" if next_ms else "Tailor GitHub portfolio & apply to top matched roles",
            category="Build",
            estimated_hours=5.0,
            done=False,
            linked_milestone_id=next_ms.id if next_ms else None,
            why_agent_picked=f"Auto-scheduled for Week {state.profile.week_number} after completing prior phase.",
        ),
        WeeklyTask(
            id=f"tw-{state.profile.week_number}-2",
            title="Publish clean architecture diagram + live demo recording for portfolio",
            category="Build",
            estimated_hours=3.0,
            done=False,
            linked_milestone_id=next_ms.id if next_ms else None,
            why_agent_picked="Increases recruiter conversion on shipped repositories.",
        ),
        WeeklyTask(
            id=f"tw-{state.profile.week_number}-3",
            title="Submit application to highest-eligibility matched opportunity",
            category="Opportunity",
            estimated_hours=2.0,
            done=False,
            linked_milestone_id=None,
            why_agent_picked="Eligibility threshold crossed following last week's skill gains.",
        ),
    ]

    state, _ = run_weekly_replanner(
        state,
        trigger_event=f"Time-Travel Simulation -> Week {state.profile.week_number}",
        api_key=get_api_key(),
    )
    return save_state(state)


@app.post("/api/demo/reset", response_model=CareerOSState)
def demo_reset(body: DemoResetPayload):
    return reset_to_persona(body.persona_key)


@app.post("/api/chat", response_model=CareerOSState)
def chat_with_companion(body: ChatPayload):
    state = load_state()
    state, _ = run_copilot_chat(state, body.message.strip(), api_key=get_api_key())
    return save_state(state)


@app.post("/api/actions/execute", response_model=CareerOSState)
def execute_suggested_action(body: ExecuteActionPayload):
    state = load_state()
    atype = body.action_type
    payload = body.payload

    if atype == "add_task":
        state.weekly_plan.insert(
            0,
            WeeklyTask(
                id=f"t-{uuid.uuid4().hex[:6]}",
                title=str(payload.get("title") or "Focused skill drill"),
                category=payload.get("category") if payload.get("category") in ("Learn", "Build", "Opportunity") else "Learn",
                estimated_hours=float(payload.get("estimated_hours") or 2.0),
                done=False,
                why_agent_picked="Added directly from Companion Co-Pilot recommendation.",
            ),
        )
    elif atype == "switch_track":
        track = payload.get("track")
        if track in ("ai-backend", "fullstack-product"):
            state.profile.active_track = track
    elif atype == "accept_proposal":
        pid = payload.get("proposal_id")
        if pid:
            save_state(state)
            return respond_to_proposal(str(pid), ProposalRespondPayload(decision="accept"))
    elif atype == "fast_track_opp":
        oid = payload.get("opportunity_id")
        if oid:
            state, _ = run_opportunity_fast_track(state, str(oid), api_key=get_api_key())
    return save_state(state)


# Serve static frontend
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))
