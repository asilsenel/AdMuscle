import json

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session as SQLAlchemySession
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings


settings = get_settings()
engine = create_engine(settings.database_url, future=True, pool_pre_ping=True)


class RLSSession(SQLAlchemySession):
    """SQLAlchemy session that reapplies Supabase JWT claims per transaction."""


@event.listens_for(RLSSession, "after_begin")
def apply_supabase_rls_context(session: RLSSession, transaction, connection) -> None:
    claims = session.info.get("jwt_claims")
    if not claims:
        return

    connection.execute(text("set local role authenticated"))
    connection.execute(
        text("select set_config('request.jwt.claim.sub', :sub, true)"),
        {"sub": str(claims.get("sub", ""))},
    )
    connection.execute(
        text("select set_config('request.jwt.claim.role', :role, true)"),
        {"role": str(claims.get("role", "authenticated"))},
    )
    connection.execute(
        text("select set_config('request.jwt.claims', :claims, true)"),
        {"claims": json.dumps(claims)},
    )


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=RLSSession,
)
