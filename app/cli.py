"""Typer CLI toolbox for the Norris HL7 Integration Gateway."""

import asyncio
import json
import logging
from pathlib import Path
from typing import Annotated

import typer

from app.config import get_settings
from app.db import Base, create_db_engine
from app.mllp import MLLPServer
from simulators.ehr_sender import EHRSimulator, load_sample_messages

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


@cli.command("mllp-serve")
def mllp_serve(
    host: Annotated[
        str | None,
        typer.Option(help="Bind host (defaults to settings.mllp_host)"),
    ] = None,
    port: Annotated[
        int | None,
        typer.Option(help="Bind port (defaults to settings.mllp_port)"),
    ] = None,
) -> None:
    """Start the async MLLP TCP server to accept incoming HL7 v2.5 frames."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    server = MLLPServer(host=host, port=port)
    typer.echo(f"Starting MLLP listener on {server.host}:{server.port} (Ctrl+C to stop)...")
    try:
        asyncio.run(server.serve_forever())
    except KeyboardInterrupt:
        typer.echo("MLLP listener stopped.")


@cli.command("ehr-simulate")
def ehr_simulate(
    host: Annotated[str, typer.Option(help="Target MLLP server host")] = "127.0.0.1",
    port: Annotated[int | None, typer.Option(help="Target MLLP TCP port")] = None,
    category: Annotated[
        str,
        typer.Option(
            help="Sample subset from samples/manifest.json: adt, valid, invalid, or all"
        ),
    ] = "adt",
    file: Annotated[
        Path | None,
        typer.Option(help="Specific HL7 sample file to send"),
    ] = None,
    per_message: Annotated[
        bool,
        typer.Option(help="Open a new TCP connection per message instead of streaming"),
    ] = False,
    delay: Annotated[
        float,
        typer.Option(help="Seconds to pause between messages"),
    ] = 0.0,
) -> None:
    """Send synthetic HL7 v2.5 samples over MLLP using the Hospital EHR simulator."""
    settings = get_settings()
    target_port = settings.mllp_port if port is None else port
    try:
        messages = load_sample_messages(category=category, file_path=file)
    except (ValueError, OSError) as exc:
        typer.echo(f"Failed to load samples: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if not messages:
        typer.echo("No sample messages matched the selected filter.", err=True)
        raise typer.Exit(code=1)

    sim = EHRSimulator(host=host, port=target_port)
    results = asyncio.run(
        sim.send_batch(
            messages,
            persistent_connection=not per_message,
            delay_seconds=delay,
        )
    )
    for res in results:
        typer.echo(
            f"[EHR-SIM] {res.file} ({res.message_type}, MSH-10={res.control_id}) -> "
            f"ACK={res.ack_code} (MSA-2={res.ack_control_id}) in {res.latency_ms:.2f} ms"
        )


if __name__ == "__main__":
    cli()
