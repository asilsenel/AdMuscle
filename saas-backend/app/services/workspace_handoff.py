from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol

from app.core.config import Settings
from app.models.client import Client
from app.models.tenant import Tenant
from app.schemas.audit import AuditRunRequest
from app.services.storage import StorageService


class WorkspaceHandoff(Protocol):
    def handoff(
        self,
        *,
        tenant: Tenant,
        client: Client,
        request: AuditRunRequest,
        source_documents: dict[str, Path],
        aggregate_health_score: float | None,
    ) -> "WorkspaceHandoffResult":
        ...


@dataclass(frozen=True)
class WorkspaceHandoffResult:
    workspace_dir: str
    files: dict[str, str]


class WorkspaceManager:
    def __init__(self, settings: Settings, storage_service: StorageService) -> None:
        self.settings = settings
        self.storage_service = storage_service

    def handoff(
        self,
        *,
        tenant: Tenant,
        client: Client,
        request: AuditRunRequest,
        source_documents: dict[str, Path],
        aggregate_health_score: float | None,
    ) -> WorkspaceHandoffResult:
        workspace_uri = self.storage_service.workspace_ads_uri(
            tenant_id=tenant.id,
            client_id=client.id,
        )
        existing_files = self.storage_service.list_workspace_root_files(
            tenant_id=tenant.id,
            client_id=client.id,
        )
        self._seed_workspace_template(
            tenant=tenant,
            client=client,
            existing_files=existing_files,
        )

        report_text = self._read_file(source_documents.get("ADS-AUDIT-REPORT.md"))
        action_plan_text = self._read_file(source_documents.get("ADS-ACTION-PLAN.md"))
        strategy_text = self._read_file(source_documents.get("ADS-STRATEGY.md"))
        quick_wins_text = self._read_file(source_documents.get("ADS-QUICK-WINS.md"))

        files_to_write = {
            "account.md": self._build_account_markdown(
                tenant=tenant,
                client=client,
                request=request,
                aggregate_health_score=aggregate_health_score,
            ),
            "goals.md": self._build_goals_markdown(
                request=request,
                strategy_text=strategy_text,
                quick_wins_text=quick_wins_text,
            ),
            "intent-map.md": self._build_intent_map_markdown(
                request=request,
                report_text=report_text,
                action_plan_text=action_plan_text,
                strategy_text=strategy_text,
            ),
            "findings.md": self._build_findings_markdown(
                aggregate_health_score=aggregate_health_score,
                report_text=report_text,
                action_plan_text=action_plan_text,
            ),
            "change-log.md": self._build_change_log_markdown(),
            "learnings.md": self._build_learnings_markdown(report_text=report_text, quick_wins_text=quick_wins_text),
        }

        uploaded_files: dict[str, str] = {}
        for file_name, body in files_to_write.items():
            upload = self.storage_service.upload_workspace_markdown(
                tenant_id=tenant.id,
                client_id=client.id,
                file_name=file_name,
                body=body,
                upsert=True,
            )
            uploaded_files[file_name] = upload.uri

        return WorkspaceHandoffResult(
            workspace_dir=workspace_uri,
            files=uploaded_files,
        )

    def _seed_workspace_template(
        self,
        *,
        tenant: Tenant,
        client: Client,
        existing_files: set[str],
    ) -> None:
        template_dir = self.settings.workspace_template_dir
        if not template_dir.exists():
            return

        for template_file in template_dir.glob("*.md"):
            if template_file.name in existing_files:
                continue
            self.storage_service.upload_workspace_markdown(
                tenant_id=tenant.id,
                client_id=client.id,
                file_name=template_file.name,
                body=template_file.read_text(encoding="utf-8"),
                upsert=False,
            )
            existing_files.add(template_file.name)

    def _build_account_markdown(
        self,
        *,
        tenant: Tenant,
        client: Client,
        request: AuditRunRequest,
        aggregate_health_score: float | None,
    ) -> str:
        active_platforms = request.platform_names() or client.active_platforms
        tracking_confidence = self._tracking_confidence_from_score(aggregate_health_score)
        today = date.today().isoformat()
        return f"""
## Last Updated
{today} by /claude-ads handoff

# Account Profile

## Identity
- Customer ID: {client.client_key}
- Descriptive Name: {client.name}
- Currency: TBD
- Timezone: TBD
- Account Status: ENABLED
- Auto-tagging: TBD

## Connection
- Mode: Export
- Last verified: {today}
- Accessible accounts: 1 (selected this one)

## Business
- Business model: {request.business_context.business_type or client.business_type or "Unknown"}
- Industry: {request.business_context.industry or client.industry or "Unknown"}
- Primary offer: TBD from onboarding
- Geo scope: {request.business_context.geo_scope or "Unknown"}

## Conversion setup
- Primary conversions: Pending platform-specific setup
- Secondary conversions: Pending platform-specific setup
- Value model: TBD
- Tracking confidence: {tracking_confidence}

## Campaign Summary
- Search campaigns: Unknown
- PMax campaigns: Unknown
- Brand campaigns: Unknown
- Other: {", ".join(active_platforms) if active_platforms else "No active platforms supplied"}
- Total campaigns: Unknown

## Notes
- Constraints: Tenant {tenant.slug}
- Risks: Seeded from Claude Ads output; live Google Ads connectivity comes in Phase 2
- Known caveats: Strategy memory initialized before Copilot read-layer activation
"""

    def _build_goals_markdown(
        self,
        *,
        request: AuditRunRequest,
        strategy_text: str,
        quick_wins_text: str,
    ) -> str:
        today = date.today().isoformat()
        priority_buckets = ", ".join(request.platform_names()) or "TBD"
        protected = self._first_nonempty_bullet(quick_wins_text) or "Protect winning campaigns and verified tracking."
        return f"""
## Last Updated
{today} by /claude-ads handoff

# Goals

## Primary KPI
- KPI: {request.business_context.primary_goal or "TBD"}
- Target CPA / ROAS: {self._extract_first_metric(strategy_text) or "TBD from onboarding"}
- Conversion quality notes: Seeded from Claude Ads strategy before Phase 2 live data

## Budget posture
- Monthly range: {request.business_context.monthly_budget or "TBD"}
- Budget constraints: Use Claude Ads 70/20/10 recommendation as baseline
- Priority buckets: {priority_buckets}

## What matters most now
- {request.business_context.notes or "Establish a stable baseline strategy"}
- {self._first_nonempty_bullet(strategy_text) or "Validate tracking and conversion definitions"}
- {self._first_nonempty_bullet(quick_wins_text) or "Execute the highest-confidence quick wins first"}

## What should be protected
- {protected}

## What is off-limits or risky
- Avoid large structural changes until Copilot has account memory and live query data
"""

    def _build_intent_map_markdown(
        self,
        *,
        request: AuditRunRequest,
        report_text: str,
        action_plan_text: str,
        strategy_text: str,
    ) -> str:
        today = date.today().isoformat()
        business_type = request.business_context.business_type or "generic"
        return f"""
## Last Updated
{today} by /claude-ads handoff

# Intent Map

## Proven Buyer Intent
- {self._first_nonempty_bullet(strategy_text) or f"Seed from {business_type} strategy once search-term data is available"}

## Mixed / Ambiguous Intent
- {self._first_nonempty_bullet(report_text) or "Needs Phase 2 query clustering from Google Ads search-term reads"}

## Waste / Exclusion Signals
- {self._first_nonempty_bullet(action_plan_text) or "Promote Claude Ads quick wins into negative keyword candidates"}

## Competitor / Comparison Intent
- Review competitor campaigns and comparison terms in the next Copilot audit cycle

## Branded Intent
- Separate and protect brand demand from prospecting traffic

## Structural Implications
- Translate Claude Ads action plan into campaign splits, negative lists, and routing guardrails

## Open Hypotheses
- Which search terms represent high-intent buyers versus researchers?
- Which campaigns should remain protected while new structure is introduced?
"""

    def _build_findings_markdown(
        self,
        *,
        aggregate_health_score: float | None,
        report_text: str,
        action_plan_text: str,
    ) -> str:
        today = date.today().isoformat()
        severity = "High" if aggregate_health_score is not None and aggregate_health_score < 60 else "Medium"
        return f"""
# Findings

## {today} — Claude Ads onboarding synthesis
- Severity: {severity}
- What is happening: {self._first_nonempty_bullet(report_text) or "Initial audit completed and waiting for live execution memory."}
- Why it matters: The Copilot workspace should start from explicit strategy, not a blank slate.
- Recommended move: {self._first_nonempty_bullet(action_plan_text) or "Review the prioritized action plan and map it into staged drafts."}
"""

    def _build_change_log_markdown(self) -> str:
        today = date.today().isoformat()
        return f"""
# Change Log

## {today} — Workspace seeded from Claude Ads
- What changed: Created initial Google Ads Copilot workspace memory from the Phase 1 audit wrapper
- Why: Preserve onboarding strategy and audit context for Phase 2
- Expected effect: Faster first-pass intent mapping and safer draft generation
- Review after: First connected Copilot run
"""

    def _build_learnings_markdown(self, *, report_text: str, quick_wins_text: str) -> str:
        today = date.today().isoformat()
        return f"""
# Learnings

## What Works
- [{today}] {self._first_nonempty_bullet(quick_wins_text) or "Keep validated quick wins visible for early execution."}

## What Doesn't Work
- [{today}] {self._first_nonempty_bullet(report_text) or "Audit findings need live query validation before becoming durable rules."}

## Buyer Language
- [{today}] Capture real search terms here once Copilot starts reading live account data
"""

    @staticmethod
    def _read_file(path: Path | None) -> str:
        if path is None or not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    @staticmethod
    def _first_nonempty_bullet(text: str) -> str | None:
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("- ") and len(line) > 2:
                return line[2:]
        return None

    @staticmethod
    def _extract_first_metric(text: str) -> str | None:
        match = re.search(r"(CPA|ROAS|CVR|CTR)[^\n]*", text, flags=re.IGNORECASE)
        return match.group(0).strip() if match else None

    @staticmethod
    def _tracking_confidence_from_score(score: float | None) -> str:
        if score is None:
            return "Medium"
        if score >= 80:
            return "High"
        if score >= 60:
            return "Medium"
        return "Low"
