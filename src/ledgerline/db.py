from typing import Literal

from ledgerline.config import Settings

Role = Literal["rag_rw", "app_rw", "agent_ro"]


def conninfo(settings: Settings, role: Role) -> str:
    secret = {
        "rag_rw": settings.rag_rw_password,
        "app_rw": settings.app_rw_password,
        "agent_ro": settings.agent_ro_password,
    }[role]
    if secret is None:
        raise ValueError(f"{role.upper()}_PASSWORD is not set")
    return (
        f"host={settings.postgres_host} port={settings.postgres_port} "
        f"dbname={settings.postgres_db} user={role} password={secret.get_secret_value()}"
    )
