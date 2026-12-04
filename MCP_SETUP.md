# Alignment Compass migration (draft)

The original REST application and calculation modules are unchanged. This branch adds an optional MCP entry point that exposes the same GetBirthInfo calculation.

## Test before deployment

Use a fresh Python 3.10+ environment (preferably match the working Render Python version). Follow README.md for the existing dependencies, including its documented Swiss Ephemeris upgrade, then install the optional transport:

```sh
pip install -r requirements-mcp.txt
python -m unittest test_mcp_server -v
uvicorn mcp_server:app --host 127.0.0.1 --port 8000
```

The unit and protocol tests mock the chart calculation. They do not require real birth details or a Maps credential. For an authorized end-to-end test, set MAPS_API_KEY in the environment (never commit it), and compare a fictional or consented chart from the old endpoint with the MCP tool's result. Both should return human_design, gene_keys and astrology. Verify historical timezone accuracy against a trusted chart. Do not deploy if tests fail.

## Render rollout

First use a staging service or branch deployment. Keep the existing service's working build commands and add `pip install -r requirements-mcp.txt` only to the staging build. Set the staging hostname via MCP_ALLOWED_HOSTS (comma-separated, exact host names), retain the existing MAPS_API_KEY as a secret, and use this start command if it matches your existing Uvicorn deployment:

```sh
uvicorn mcp_server:app --host 0.0.0.0 --port $PORT
```

The MCP Streamable HTTP endpoint is /mcp. The original POST /generate-details remains available. Check the legacy endpoint as well as MCP initialize, tools/list and tools/call. Never point the live Render service at this branch until staging succeeds. To disable the integration, restore the original build/start commands and deploy the original main branch.

## Privacy and security before enabling

The original REST API is unauthenticated; the draft MCP endpoint is also unauthenticated to match the old integration. Host/origin validation is not authentication. This means anyone who can reach these endpoints can potentially invoke Google Maps lookups at the service owner's expense. Review access control, rate limits, Google Maps key restrictions and quotas, privacy disclosures, and logging/retention before public or client-facing use. Ask users for consent to transmit birth data and do not log their input or expose credentials. Do not send real client data during testing.

After deployment, connect the verified HTTPS /mcp URL to the ChatGPT plugin with the appropriate authentication settings, verify discovery and a sample calculation, then migrate the original report instructions and knowledge files. The plugin and its sharing settings are separate from server deployment.
