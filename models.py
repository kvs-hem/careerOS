from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class SkillNode(BaseModel):
    name: str
    category: Literal["Core", "Systems", "AI/ML", "Product", "Soft"]
    level: int = Field(ge=0, le=100)
    target_level: int = Field(ge=0, le=100)
    verified_by: list[str] = Field(default_factory=list)


class StudentProfile(BaseModel):
    id: str
    name: str
    stage: str
    north_star: str
    target_timeline_weeks: int
    weekly_hours: int
    bio_raw: str
    interests: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    active_track: Literal["ai-backend", "fullstack-product"] = "ai-backend"
    week_number: int = 1
    readiness_score: int = 0
    skills: list[SkillNode] = Field(default_factory=list)


class RoadmapMilestone(BaseModel):
    id: str
    phase: str
    title: str
    description: str
    track: Literal["shared", "ai-backend", "fullstack-product"]
    status: Literal["completed", "in_progress", "locked", "alternative"]
    estimated_hours: int
    skills_gained: dict[str, int] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    x_col: int
    y_row: int
    why_now: str


class WeeklyTask(BaseModel):
    id: str
    title: str
    category: Literal["Learn", "Build", "Opportunity"]
    estimated_hours: float
    done: bool = False
    linked_milestone_id: Optional[str] = None
    why_agent_picked: str


class ProjectMilestoneItem(BaseModel):
    id: str
    title: str
    done: bool = False


class ProjectBlueprint(BaseModel):
    id: str
    title: str
    tagline: str
    difficulty: Literal["Starter", "Intermediate", "Stretch"]
    estimated_hours: int
    target_gaps: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    mvp_milestones: list[ProjectMilestoneItem] = Field(default_factory=list)
    architecture_notes: str
    readme_preview: str
    status: Literal["recommended", "active", "shipped"] = "recommended"
    skills_reward: dict[str, int] = Field(default_factory=dict)


class Opportunity(BaseModel):
    id: str
    title: str
    org: str
    kind: Literal["Hackathon", "Internship", "Fellowship", "Buildathon"]
    deadline_days: int
    deadline_label: str
    stipend_or_prize: str
    required_skills: dict[str, int] = Field(default_factory=dict)
    eligibility_score: int = 0
    missing_skills: list[str] = Field(default_factory=list)
    fast_track_sprint: list[str] = Field(default_factory=list)
    status: Literal["eligible", "almost_ready", "applied"] = "almost_ready"
    why_matched: str


class DiffItem(BaseModel):
    action: Literal["ADD", "SHIFT", "UNLOCK", "BOOST"]
    target: str
    impact: str


class AgentProposal(BaseModel):
    id: str
    title: str
    trigger: str
    summary: str
    diff_items: list[DiffItem] = Field(default_factory=list)
    new_tasks: list[WeeklyTask] = Field(default_factory=list)
    status: Literal["pending", "accepted", "dismissed"] = "pending"
    created_at: str


class AgentTraceEntry(BaseModel):
    id: str
    timestamp: str
    agent_name: Literal[
        "Diagnostic Profiler",
        "Skill-Gap Architect",
        "Opportunity Radar",
        "Weekly Re-Planner",
        "Companion Co-Pilot",
    ]
    mode: Literal["live-gemini", "deterministic-fallback"]
    inputs_summary: str
    reasoning_steps: list[str] = Field(default_factory=list)
    output_summary: str


class SuggestedAction(BaseModel):
    label: str
    action_type: Literal["add_task", "switch_track", "accept_proposal", "fast_track_opp"]
    payload: dict = Field(default_factory=dict)


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    timestamp: str
    suggested_actions: list[SuggestedAction] = Field(default_factory=list)
    trace_id: Optional[str] = None


class CareerOSState(BaseModel):
    persona_key: str = "aarav-cs"
    profile: StudentProfile
    roadmap: list[RoadmapMilestone] = Field(default_factory=list)
    weekly_plan: list[WeeklyTask] = Field(default_factory=list)
    projects: list[ProjectBlueprint] = Field(default_factory=list)
    opportunities: list[Opportunity] = Field(default_factory=list)
    proposals: list[AgentProposal] = Field(default_factory=list)
    traces: list[AgentTraceEntry] = Field(default_factory=list)
    chat_history: list[ChatMessage] = Field(default_factory=list)
    gemini_configured: bool = False
