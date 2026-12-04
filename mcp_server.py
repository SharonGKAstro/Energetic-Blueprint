"""Optional MCP entry point; the original hda_core:app remains unchanged.

Run with uvicorn mcp_server:app after installing requirements-mcp.txt.
"""
from contextlib import asynccontextmanager
from datetime import datetime
import os
import re
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.concurrency import run_in_threadpool

import hda_core


def _extra_values(name: str) -> list[str]:
    return [value.strip() for value in os.getenv(name, "").split(",") if value.strip()]


mcp = FastMCP(
    "Energetic Blueprint",
    instructions=(
        "Retrieve astrology, Human Design and Gene Keys only after obtaining "
        "the exact birth date, local birth time, historical UTC offset and birthplace. "
        "Never invent or substitute missing chart data. Obtain permission before "
        "sending personal birth information to this service."
    ),
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "energetic-blueprint.onrender.com",
            "energetic-blueprint.onrender.com:*",
            "localhost:*", "127.0.0.1:*", "testserver",
        ] + _extra_values("MCP_ALLOWED_HOSTS"),
        allowed_origins=[
            "https://chatgpt.com", "https://chat.openai.com",
            "https://energetic-blueprint.onrender.com",
            "http://localhost:*", "http://127.0.0.1:*",
        ] + _extra_values("MCP_ALLOWED_ORIGINS"),
    ),
)


def validate_birth_data(birthDate: str, birthTime: str, birthPlace: str):
    """Keep the existing API's input convention; reject implicit UTC."""
    date = birthDate.strip()
    time = birthTime.strip()
    place = birthPlace.strip()
    if not re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", date):
        raise ValueError("birthDate must be YYYY/MM/DD.")
    if not re.fullmatch(
        r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?[+-](?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?", time
    ):
        raise ValueError("birthTime must include an explicit historical UTC offset (e.g. 08:00-06:00).")
    try:
        datetime.fromisoformat(date.replace("/", "-") + "T" + time)
    except ValueError:
        raise ValueError("birthDate or birthTime is invalid.") from None
    if not place or len(place) > 300:
        raise ValueError("Provide a birthplace, preferably City, State/Region, Country.")
    return hda_core.BirthDataModel(birthDate=date, birthTime=time, birthPlace=place)


@mcp.tool(
    name="GetBirthInfo",
    annotations=ToolAnnotations(
        title="Get birth chart information",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def get_birth_info(
    birthDate: str, birthTime: str, birthPlace: str
) -> dict[str, Any]:
    """Return Human Design, Gene Keys and astrology from the original calculation engine.

    Args:
        birthDate: Gregorian birth date in YYYY/MM/DD format.
        birthTime: Exact local birth time HH:MM or HH:MM:SS with the correct
            historical UTC offset, such as 08:00-06:00. Never guess the offset.
        birthPlace: Birth city, state/region and country (not current residence).
    """
    data = validate_birth_data(birthDate, birthTime, birthPlace)
    try:
        result = await run_in_threadpool(hda_core.generate_details, data)
    except Exception:
        # Do not expose birth data, geocoding requests, or API credentials in errors.
        raise RuntimeError("Chart calculation failed. Verify the birthplace and try again, or contact the service owner.") from None
    if not isinstance(result, dict) or not {"human_design", "gene_keys", "astrology"} <= result.keys():
        raise RuntimeError("The calculation engine returned incomplete chart data.")
    return result


# Reuse the existing application and its Google Maps startup initialization.
# Existing REST routes precede the MCP mount. Switching back to hda_core:app
# disables MCP without changing the legacy endpoint.
app = hda_core.app
original_lifespan = app.router.lifespan_context
mcp_app = mcp.streamable_http_app()


@asynccontextmanager
async def combined_lifespan(application):
    async with original_lifespan(application) as state:
        async with mcp.session_manager.run():
            yield state


app.router.lifespan_context = combined_lifespan
app.mount("/", mcp_app)
