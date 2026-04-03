from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedAgencyUser, get_claude_ads_runner, get_current_user, get_db
from app.models.audit_run import AuditCommand, AuditRun, AuditRunStatus
from app.models.client import Client
from app.models.tenant import Tenant
from app.schemas.audit import AuditRunRequest, AuditRunResponse, OutputArtifact
from app.services.claude_ads_runner import ClaudeAdsExecutionResult, ClaudeAdsRunner


router = APIRouter()


@router.post("/run", response_model=AuditRunResponse, status_code=status.HTTP_200_OK)
def run_audit(
    request: AuditRunRequest,
    db: Session = Depends(get_db),
    runner: ClaudeAdsRunner = Depends(get_claude_ads_runner),
    current_user: AuthenticatedAgencyUser = Depends(get_current_user),
) -> AuditRunResponse:
    if request.tenant_id != current_user.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The authenticated tenant cannot access the requested tenant scope.",
        )

    tenant = db.get(Tenant, request.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found.")

    client = db.get(Client, request.client_id)
    if client is None or client.tenant_id != request.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found.")

    audit_run = AuditRun(
        tenant_id=request.tenant_id,
        client_id=request.client_id,
        command=AuditCommand(request.command),
        business_type=request.business_context.business_type,
        requested_platforms=request.platform_names(),
        input_payload=request.redacted_payload(),
        status=AuditRunStatus.QUEUED,
    )
    db.add(audit_run)
    db.commit()
    db.refresh(audit_run)

    audit_run.status = AuditRunStatus.RUNNING
    audit_run.started_at = datetime.now(timezone.utc)
    db.add(audit_run)
    db.commit()

    try:
        result = runner.run(request=request, audit_run=audit_run, tenant=tenant, client=client)
    except Exception as exc:
        audit_run.status = AuditRunStatus.FAILED
        audit_run.failure_reason = str(exc)
        audit_run.completed_at = datetime.now(timezone.utc)
        db.add(audit_run)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Audit run failed: {exc}",
        ) from exc

    _apply_result(audit_run=audit_run, result=result)
    db.add(audit_run)
    db.commit()
    db.refresh(audit_run)

    return AuditRunResponse(
        audit_run_id=audit_run.id,
        tenant_id=audit_run.tenant_id,
        client_id=audit_run.client_id,
        command=audit_run.command.value,
        status=audit_run.status.value,
        artifacts_uri=audit_run.artifacts_uri,
        workspace_uri=audit_run.workspace_uri,
        aggregate_health_score=float(audit_run.aggregate_score) if audit_run.aggregate_score is not None else None,
        summary=audit_run.result_summary.get("summary"),
        output_files=[
            OutputArtifact(name=name, path=path)
            for name, path in result.output_files.items()
        ],
    )


def _apply_result(audit_run: AuditRun, result: ClaudeAdsExecutionResult) -> None:
    audit_run.status = AuditRunStatus.COMPLETED
    audit_run.result_summary = result.result_summary
    audit_run.output_manifest = {
        "output_files": result.output_files,
        "workspace_files": result.workspace_files,
        "runtime_mode": result.runtime_mode,
    }
    audit_run.artifacts_uri = result.artifacts_uri
    audit_run.workspace_uri = result.workspace_uri
    audit_run.aggregate_score = result.aggregate_health_score
    audit_run.completed_at = datetime.now(timezone.utc)
    audit_run.failure_reason = None
