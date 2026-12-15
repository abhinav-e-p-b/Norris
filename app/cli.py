"""Typer CLI toolbox for the Norris HL7 Integration Gateway."""

import json
from pathlib import Path

import typer

from app.config import get_settings
from app.db import Base, create_db_engine

cli = typer.Typer(help="Norris HL7 Integration Gateway CLI")

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


@cli.command("db-init")
def db_init() -> None:
    """Create all database tables directly (for local SQLite dev without Alembic)."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    Base.metadata.create_all(bind=engine)
    typer.echo(f"Initialized database schema at: {settings.database_url}")


@cli.command("samples-list")
def samples_list() -> None:
    """List synthetic HL7 v2.5 sample messages defined in samples/manifest.json."""
    manifest_path = SAMPLES_DIR / "manifest.json"
    if not manifest_path.exists():
        typer.echo("samples/manifest.json not found.", err=True)
        raise typer.Exit(code=1)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest["samples"]:
        typer.echo(
            f"[{entry['category']:7s}] {entry['file']:42s} -> "
            f"{entry['expected_ack']} (ERR={entry['expected_err'] or '-'}) : {entry['description']}"
        )


@cli.command("config-show")
def config_show() -> None:
    """Print active non-secret gateway configuration."""
    settings = get_settings()
    typer.echo(f"app_env={settings.app_env}")
    typer.echo(f"database_url={settings.database_url}")
    typer.echo(f"mllp={settings.mllp_host}:{settings.mllp_port} (tls={settings.mllp_tls_enabled})")
    typer.echo(f"hl7_version={settings.hl7_version} processing_id={settings.hl7_processing_id}")
    typer.echo(f"fhir_base_url={settings.fhir_base_url} (enabled={settings.fhir_enabled})")


if __name__ == "__main__":
    cli()
