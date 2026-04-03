from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.models.audit_run import AuditRun
from app.models.client import Client
from app.models.tenant import Tenant
from app.schemas.audit import AuditRunRequest
from app.services.storage import RunDirectories, StorageService
from app.services.workspace_handoff import WorkspaceManager


@dataclass(frozen=True)
class ClaudeAdsExecutionResult:
    runtime_mode: str
    artifacts_uri: str
    workspace_uri: str
    aggregate_health_score: float | None
    result_summary: dict[str, Any]
    output_files: dict[str, str]
    workspace_files: dict[str, str]


class ClaudeAdsRunner:
    def __init__(
        self,
        *,
        settings: Settings,
        storage_service: StorageService,
        workspace_manager: WorkspaceManager,
    ) -> None:
        self.settings = settings
        self.storage_service = storage_service
        self.workspace_manager = workspace_manager

    def run(
        self,
        *,
        request: AuditRunRequest,
        audit_run: AuditRun,
        tenant: Tenant,
        client: Client,
    ) -> ClaudeAdsExecutionResult:
        run_dirs = self.storage_service.prepare_run_directories(
            tenant_id=tenant.id,
            client_id=client.id,
            audit_run_id=audit_run.id,
        )
        self._stage_inputs(run_dirs=run_dirs, request=request, tenant=tenant, client=client)

        runtime_mode = "simulate" if request.force_simulation else self.settings.claude_ads_runtime_mode
        if runtime_mode == "simulate":
            claude_result = self._simulate_run(run_dirs=run_dirs, request=request, client=client)
        else:
            self._preflight(runtime_mode=runtime_mode)
            if runtime_mode == "repo_sync":
                self._sync_repo_to_claude_runtime()
            claude_result = self._invoke_claude(run_dirs=run_dirs, request=request)

        workspace_result = self.workspace_manager.handoff(
            tenant=tenant,
            client=client,
            request=request,
            source_documents=claude_result["output_paths"],
            aggregate_health_score=claude_result["aggregate_health_score"],
        )
        return ClaudeAdsExecutionResult(
            runtime_mode=runtime_mode,
            artifacts_uri=str(run_dirs.run_root),
            workspace_uri=workspace_result.workspace_dir,
            aggregate_health_score=claude_result["aggregate_health_score"],
            result_summary=claude_result["summary_payload"],
            output_files={name: str(path) for name, path in claude_result["output_paths"].items()},
            workspace_files=workspace_result.files,
        )

    def _stage_inputs(
        self,
        *,
        run_dirs: RunDirectories,
        request: AuditRunRequest,
        tenant: Tenant,
        client: Client,
    ) -> None:
        runtime_payload = request.model_dump(mode="json")
        sanitized_payload = request.redacted_payload()
        self.storage_service.write_json(run_dirs.inputs_dir / "audit-request.runtime.json", runtime_payload)
        self.storage_service.write_json(run_dirs.inputs_dir / "audit-request.json", sanitized_payload)
        context_lines = [
            f"# Audit Request",
            f"- Tenant: {tenant.slug} ({tenant.id})",
            f"- Client: {client.name} ({client.client_key})",
            f"- Command: {request.command}",
            f"- Platforms: {', '.join(request.platform_names()) or 'none supplied'}",
            f"- Industry: {request.business_context.industry or 'unknown'}",
            f"- Business type: {request.business_context.business_type or 'unknown'}",
            f"- Monthly budget: {request.business_context.monthly_budget or 'unknown'}",
            f"- Primary goal: {request.business_context.primary_goal or 'unknown'}",
            "",
            "Use the JSON files in this directory as the source of truth for the backend orchestration context.",
        ]
        self.storage_service.write_text(run_dirs.inputs_dir / "audit-context.md", "\n".join(context_lines))

    def _preflight(self, *, runtime_mode: str) -> None:
        if shutil.which(self.settings.claude_bin) is None:
            raise RuntimeError(f"Claude CLI binary not found: {self.settings.claude_bin}")
        if not self.settings.claude_ads_repo.exists():
            raise RuntimeError(f"Claude Ads repo missing: {self.settings.claude_ads_repo}")
        if runtime_mode == "installed" and not (Path.home() / ".claude" / "skills" / "ads" / "SKILL.md").exists():
            raise RuntimeError(
                "Claude Ads is not installed into ~/.claude/skills. Switch to repo_sync or install the skill bundle first."
            )

    def _sync_repo_to_claude_runtime(self) -> None:
        skill_root = Path.home() / ".claude" / "skills"
        agents_root = Path.home() / ".claude" / "agents"
        skill_root.mkdir(parents=True, exist_ok=True)
        agents_root.mkdir(parents=True, exist_ok=True)

        repo_root = self.settings.claude_ads_repo
        self._copy_file(repo_root / "ads" / "SKILL.md", skill_root / "ads" / "SKILL.md")
        self._copy_tree(repo_root / "ads" / "references", skill_root / "ads" / "references")
        self._copy_tree(repo_root / "scripts", skill_root / "ads" / "scripts")
        self._copy_file(repo_root / "requirements.txt", skill_root / "ads" / "requirements.txt")

        for skill_dir in (repo_root / "skills").iterdir():
            if skill_dir.is_dir():
                self._copy_file(skill_dir / "SKILL.md", skill_root / skill_dir.name / "SKILL.md")
                if (skill_dir / "assets").exists():
                    self._copy_tree(skill_dir / "assets", skill_root / skill_dir.name / "assets")

        for agent_file in (repo_root / "agents").glob("*.md"):
            self._copy_file(agent_file, agents_root / agent_file.name)

    def _invoke_claude(self, *, run_dirs: RunDirectories, request: AuditRunRequest) -> dict[str, Any]:
        prompt = self._build_prompt(request=request)
        result = subprocess.run(
            [
                self.settings.claude_bin,
                "--print",
                "--output-format",
                "json",
                "--json-schema",
                json.dumps(self._result_schema()),
                "--permission-mode",
                "bypassPermissions",
                "--dangerously-skip-permissions",
                "--allowedTools",
                "Read,Write,Bash,Glob,Grep,Task",
                "--add-dir",
                str(self.settings.claude_ads_repo),
                "--max-budget-usd",
                str(self.settings.claude_max_budget_usd),
                prompt,
            ],
            cwd=run_dirs.run_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "Claude execution failed.")

        raw_json = json.loads(result.stdout)
        summary_payload = self._extract_payload(raw_json)
        output_paths = self._collect_output_paths(
            outputs_dir=run_dirs.outputs_dir,
            expected_files=summary_payload.get("output_files", []),
        )
        return {
            "aggregate_health_score": summary_payload.get("aggregate_health_score"),
            "summary_payload": summary_payload,
            "output_paths": output_paths,
        }

    def _simulate_run(self, *, run_dirs: RunDirectories, request: AuditRunRequest, client: Client) -> dict[str, Any]:
        output_paths = self._planned_outputs(request=request, outputs_dir=run_dirs.outputs_dir)
        for name, path in output_paths.items():
            self.storage_service.write_text(
                path,
                self._simulated_markdown(
                    file_name=name,
                    request=request,
                    client=client,
                ),
            )

        summary_payload = {
            "status": "completed",
            "command": request.command,
            "aggregate_health_score": 72.0 if request.command == "audit" else None,
            "business_type": request.business_context.business_type or client.business_type or "generic",
            "summary": "Simulated Claude Ads execution completed. Replace simulate mode with installed or repo_sync for live runs.",
            "key_findings": [
                "Tracking and account structure should be validated during onboarding.",
                "Workspace memory was seeded for Google Ads Copilot.",
            ],
            "output_files": list(output_paths.keys()),
        }
        return {
            "aggregate_health_score": summary_payload["aggregate_health_score"],
            "summary_payload": summary_payload,
            "output_paths": output_paths,
        }

    def _build_prompt(self, *, request: AuditRunRequest) -> str:
        command = self._command_text(request=request)
        return f"""{command}

Backend orchestration instructions:
- Read ./inputs/audit-request.runtime.json and ./inputs/audit-context.md before starting.
- Write deliverables into ./outputs using Claude Ads standard filenames only.
- For audit runs, create at least ADS-AUDIT-REPORT.md, ADS-ACTION-PLAN.md, and ADS-QUICK-WINS.md.
- For plan runs, create at least ADS-STRATEGY.md, CAMPAIGN-ARCHITECTURE.md, BUDGET-PLAN.md, CREATIVE-BRIEF.md, TRACKING-SETUP.md, and IMPLEMENTATION-ROADMAP.md.
- If you produce platform-specific markdown files, keep them in ./outputs too.
- End with JSON only. The JSON must match the provided schema and list every file you created.
"""

    @staticmethod
    def _command_text(*, request: AuditRunRequest) -> str:
        if request.command == "plan":
            business_type = request.business_context.business_type or "generic"
            return f"/ads plan {business_type}"
        return f"/ads {request.command}"

    @staticmethod
    def _result_schema() -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "status": {"type": "string"},
                "command": {"type": "string"},
                "aggregate_health_score": {"type": ["number", "null"]},
                "business_type": {"type": ["string", "null"]},
                "summary": {"type": "string"},
                "key_findings": {"type": "array", "items": {"type": "string"}},
                "output_files": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "status",
                "command",
                "aggregate_health_score",
                "business_type",
                "summary",
                "key_findings",
                "output_files",
            ],
            "additionalProperties": False,
        }

    def _planned_outputs(self, *, request: AuditRunRequest, outputs_dir: Path) -> dict[str, Path]:
        if request.command == "plan":
            names = [
                "ADS-STRATEGY.md",
                "CAMPAIGN-ARCHITECTURE.md",
                "BUDGET-PLAN.md",
                "CREATIVE-BRIEF.md",
                "TRACKING-SETUP.md",
                "IMPLEMENTATION-ROADMAP.md",
            ]
        else:
            names = [
                "ADS-AUDIT-REPORT.md",
                "ADS-ACTION-PLAN.md",
                "ADS-QUICK-WINS.md",
            ]
        return {name: outputs_dir / name for name in names}

    def _resolve_output_paths(self, outputs_dir: Path) -> dict[str, Path]:
        return {path.name: path for path in sorted(outputs_dir.glob("*.md"))}

    def _collect_output_paths(self, *, outputs_dir: Path, expected_files: list[str]) -> dict[str, Path]:
        if not expected_files:
            return self._resolve_output_paths(outputs_dir)

        output_paths: dict[str, Path] = {}
        missing_files: list[str] = []
        for file_name in expected_files:
            candidate = outputs_dir / file_name
            if candidate.exists():
                output_paths[file_name] = candidate
            else:
                missing_files.append(file_name)

        if missing_files:
            missing = ", ".join(missing_files)
            raise RuntimeError(f"Claude Ads reported outputs that were not written to disk: {missing}")

        return output_paths

    @staticmethod
    def _extract_payload(raw_json: Any) -> dict[str, Any]:
        if isinstance(raw_json, dict) and "summary" in raw_json and "output_files" in raw_json:
            return raw_json

        candidates: list[Any] = []
        if isinstance(raw_json, dict):
            candidates.extend(raw_json.values())
            if "content" in raw_json and isinstance(raw_json["content"], list):
                candidates.extend(item.get("text") for item in raw_json["content"] if isinstance(item, dict))

        for candidate in candidates:
            parsed = ClaudeAdsRunner._parse_candidate(candidate)
            if parsed is not None:
                return parsed

        raise RuntimeError("Unable to extract the structured Claude Ads result payload.")

    @staticmethod
    def _parse_candidate(candidate: Any) -> dict[str, Any] | None:
        if isinstance(candidate, dict) and "summary" in candidate and "output_files" in candidate:
            return candidate
        if not isinstance(candidate, str):
            return None
        candidate = candidate.strip()
        if not candidate:
            return None
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, dict) and "summary" in parsed and "output_files" in parsed:
            return parsed
        return None

    def _simulated_markdown(self, *, file_name: str, request: AuditRunRequest, client: Client) -> str:
        business_type = request.business_context.business_type or client.business_type or "generic"
        primary_goal = request.business_context.primary_goal or "pipeline growth"
        return f"""
# {file_name}

- Client: {client.name}
- Business type: {business_type}
- Primary goal: {primary_goal}
- Platforms: {", ".join(request.platform_names()) or "none supplied"}

This is a simulated artifact created by `ClaudeAdsRunner`. Replace simulation
mode with a live Claude Code runtime to execute the real Claude Ads skill set.
"""

    @staticmethod
    def _copy_file(source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    @staticmethod
    def _copy_tree(source: Path, destination: Path) -> None:
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination)
