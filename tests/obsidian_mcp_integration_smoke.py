"""Exercise the Obsidian integration against a disposable Home Assistant Core."""

import asyncio
import json
import logging
from pathlib import Path
import shutil
import socket
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ifaddr import Adapter, IP

from aiohttp import ClientSession
from homeassistant import config_entries, loader
from homeassistant.bootstrap import async_load_base_functionality, async_process_ha_core_config
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component

DOMAIN = "obsidian_mcp"
TOKEN = "a-local-test-token-that-is-not-a-secret"
HEADERS = {"Accept": "application/json, text/event-stream"}
INITIALIZE = {
    "protocolVersion": "2025-06-18",
    "capabilities": {},
    "clientInfo": {"name": "integration-smoke", "version": "1"},
}


async def request(client, endpoint, method, params, headers=HEADERS):
    async with client.post(endpoint, headers=headers, json={
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params
    }) as response:
        if response.status != 200:
            return response.status, None
        return response.status, await response.json()


async def call_tool(client, endpoint, name, arguments, headers=HEADERS):
    status, payload = await request(
        client, endpoint, "tools/call", {"name": name, "arguments": arguments}, headers
    )
    assert status == 200 and "result" in payload, payload
    return payload["result"]


async def smoke(config, port):
    hass = HomeAssistant(str(config))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    endpoint = f"http://127.0.0.1:{port}/api/obsidian_mcp/mcp"
    ha_config = {"http": {"server_host": "127.0.0.1", "server_port": port}}

    try:
        hass.config_entries = config_entries.ConfigEntries(hass, ha_config)
        await loader.async_get_custom_components(hass)
        assert await async_load_base_functionality(hass)
        await async_process_ha_core_config(hass, {})
        # Some CI sandboxes disallow enumerating network interfaces. The HTTP
        # server and all MCP traffic still use a real loopback socket.
        loopback = Adapter("lo", "lo", [IP("127.0.0.1", 8, "lo")])
        with patch("ifaddr.get_adapters", return_value=[loopback]):
            assert await async_setup_component(hass, "http", ha_config)
        await hass.async_start()
        # Translation catalogues stay complete and free of literal URLs.
        component = config / "custom_components" / DOMAIN
        languages = ["en", "es", "de", "fr", "it", "nl", "pt"]
        catalogues = {
            "strings": json.loads((component / "strings.json").read_text()),
            **{
                language: json.loads(
                    (component / "translations" / f"{language}.json").read_text()
                )
                for language in languages
            },
        }
        assert catalogues["strings"] == catalogues["en"]

        def catalogue_keys(value, prefix=""):
            keys = set()
            for key, item in value.items():
                path = f"{prefix}.{key}" if prefix else key
                keys.add(path)
                if isinstance(item, dict):
                    keys |= catalogue_keys(item, path)
            return keys

        for language in languages:
            assert catalogue_keys(catalogues[language]) == catalogue_keys(
                catalogues["en"]
            ), language
        for catalogue in catalogues.values():
            assert "http" not in json.dumps(catalogue)
            wizard = json.dumps(catalogue["config"]["step"]["user"])
            assert "/share" not in wizard
        assert set(catalogues["en"]["selector"]["storage_mode"]["options"]) == {
            "local", "livesync"
        }
        assert set(catalogues["en"]["selector"]["connection"]["options"]) == {
            "chatgpt", "other", "none"
        }

        # The wizard's local folder is created safely and reused.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "vault_selection", component / "vault_selection.py"
        )
        vault_selection = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vault_selection)
        ensure_local_vault = vault_selection.ensure_local_vault
        with TemporaryDirectory(prefix="obsidian-local-vault-") as directory:
            share = Path(directory)
            vault = ensure_local_vault(str(share / "obsidian-vault"), share)
            assert vault.is_dir()
            (vault / "Keep.md").write_text("# Keep")
            assert ensure_local_vault(str(vault), share) == vault
            assert (vault / "Keep.md").read_text() == "# Keep"
            link = share / "linked"
            link.symlink_to(vault, target_is_directory=True)
            for unsafe in (str(link), str(share.parent / "outside")):
                try:
                    ensure_local_vault(unsafe, share)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Unsafe local vault accepted: {unsafe}")

        async def wizard_fields(choices):
            flow = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "user"}
            )
            assert flow["type"] is FlowResultType.FORM, flow
            assert flow["step_id"] == "user", flow
            assert {str(k) for k in flow["data_schema"].schema} == {"storage_mode"}
            result = flow
            for choice in choices:
                result = await hass.config_entries.flow.async_configure(
                    flow["flow_id"], choice
                )
            hass.config_entries.flow.async_abort(flow["flow_id"])
            return result

        # LiveSync branch asks only for its settings, then who connects;
        # ChatGPT then asks only for the tunnel ID and key.
        step = await wizard_fields([{"storage_mode": "livesync"}])
        assert step["step_id"] == "livesync", step
        assert {str(k) for k in step["data_schema"].schema} == {
            "livesync_settings", "livesync_interval"
        }
        step = await wizard_fields([
            {"storage_mode": "livesync"}, {"livesync_interval": 60},
        ])
        assert step["step_id"] == "connect", step
        assert {str(k) for k in step["data_schema"].schema} == {"connection"}
        step = await wizard_fields([
            {"storage_mode": "livesync"}, {"livesync_interval": 60},
            {"connection": "chatgpt"},
        ])
        assert step["step_id"] == "chatgpt", step
        assert {str(k) for k in step["data_schema"].schema} == {
            "tunnel_id", "tunnel_runtime_key"
        }
        # Another MCP client asks only for its Bearer token.
        step = await wizard_fields([
            {"storage_mode": "local"}, {"connection": "other"},
        ])
        assert step["step_id"] == "remote", step
        assert {str(k) for k in step["data_schema"].schema} == {"remote_mcp_api_key"}

        # Local with nobody connecting: no path question, folder created.
        share = config / "share"
        share.mkdir()
        local_vault = share / "obsidian-vault"
        # The disposable vault lives under a temporary shared root; keep the
        # patch for entry setup and reloads during the rest of the smoke.
        patch(
            "custom_components.obsidian_mcp.vault_selection.SHARED_ROOT", share
        ).start()
        with patch(
            "custom_components.obsidian_mcp.config_flow.DEFAULT_LOCAL_VAULT",
            str(local_vault),
        ), patch(
            "custom_components.obsidian_mcp.config_flow.SHARED_ROOT", share

        ):
            flow = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "user"}
            )
            step = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"storage_mode": "local"}
            )
            assert step["step_id"] == "connect", step
            assert {str(k) for k in step["data_schema"].schema} == {"connection"}
            created = await hass.config_entries.flow.async_configure(
                flow["flow_id"], {"connection": "none"}
            )
        assert created["type"] is FlowResultType.CREATE_ENTRY, created
        assert local_vault.is_dir()
        assert created["result"].data["vault_path"] == str(local_vault)
        assert created["result"].data["enable_tunnel"] is False
        assert created["result"].data["enable_remote_mcp"] is False
        values = {
            "storage_mode": "local",
            "enable_livesync": False,
            "enable_tunnel": False,
            "enable_remote_mcp": False,
        }
        await hass.async_block_till_done()
        entry = created["result"]
        assert entry.state.value == "loaded", entry.state
        runtime = entry.runtime_data
        assert runtime.url.startswith("http://127.0.0.1:")

        # Exercise rotation on isolated private files, never a real vault or database.
        from custom_components.obsidian_mcp.provisioning import provision_and_check
        from custom_components.obsidian_mcp.settings_import import SettingsImportError
        from custom_components.obsidian_mcp.tunnel_key import TunnelKeyError
        with TemporaryDirectory(prefix="obsidian-credentials-") as directory:
            base = Path(directory)
            original = {"couchDB_URI": "https://example.invalid", "couchDB_DBNAME": "test",
                        "couchDB_USER": "old", "couchDB_PASSWORD": "fake-old", "encrypt": True}
            key = "test-runtime-key-old"
            new_key = "test-runtime-key-new"
            fixture_values = {**values, "vault_path": str(local_vault)}
            provision_and_check(base, fixture_values, json.dumps(original), key)
            settings_path = base / "settings/livesync-operativo.json"
            key_path = base / "tunnel/api-key"
            assert key_path.read_text() == key
            assert key_path.stat().st_mode & 0o777 == 0o600
            candidate = {**original, "couchDB_PASSWORD": "fake-new"}
            for settings, replacement in ((candidate, False), ({**candidate, "encrypt": False}, True)):
                try:
                    provision_and_check(base, fixture_values, json.dumps(settings), new_key, replacement)
                except SettingsImportError:
                    pass
                else:
                    raise AssertionError("Unsafe settings replacement accepted")
                assert json.loads(settings_path.read_text()) == original
                assert key_path.read_text() == key
            try:
                provision_and_check(base, fixture_values, tunnel_key="invalid")
            except TunnelKeyError:
                pass
            else:
                raise AssertionError("Invalid key accepted")
            assert key_path.read_text() == key
            try:
                provision_and_check(base, {**fixture_values, "enable_remote_mcp": True}, tunnel_key=new_key)
            except ValueError:
                pass
            else:
                raise AssertionError("Invalid configuration accepted")
            assert key_path.read_text() == key
            with patch("custom_components.obsidian_mcp.provisioning.check_couchdb") as check:
                provision_and_check(base, fixture_values, json.dumps(candidate), new_key, True)
                check.assert_called_once()
            assert json.loads(settings_path.read_text()) == candidate
            assert key_path.read_text() == new_key
            provision_and_check(base, fixture_values)
            assert key_path.read_text() == new_key
            assert json.loads(settings_path.read_text()) == candidate

        async with ClientSession() as client:
            assert (await request(client, endpoint, "initialize", INITIALIZE))[0] == 404
            status, reply = await request(client, runtime.url, "initialize", INITIALIZE)
            assert status == 200 and reply["result"]["serverInfo"]["name"] == "Obsidian HA", reply

            reconfigure = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            details = await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {
                **values, "enable_remote_mcp": True
            })
            assert details["step_id"] == "details", details
            fields = {str(k) for k in details["data_schema"].schema}
            assert fields == {"vault_path", "remote_mcp_api_key"}, fields
            changed = await hass.config_entries.flow.async_configure(
                reconfigure["flow_id"],
                {"vault_path": str(local_vault), "remote_mcp_api_key": TOKEN},
            )
            assert changed["type"] is FlowResultType.ABORT, changed
            await hass.async_block_till_done()
            assert runtime.url is None and entry.runtime_data.url

            # Saved keys are not sent to the browser unless explicitly requested.
            fake_key = "test-runtime-key-admin-view"
            base = config / DOMAIN
            provision_and_check(base, entry.data, tunnel_key=fake_key)
            key_path = base / "tunnel/api-key"
            before = key_path.stat().st_ino
            tunnel_client = base / "tunnel/bin/tunnel-client"
            tunnel_client.parent.mkdir(parents=True, exist_ok=True)
            tunnel_client.write_text("#!/bin/sh\n")
            tunnel_client.chmod(0o755)
            reconfigure = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            details = await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {
                **values, "enable_remote_mcp": True, "enable_tunnel": True
            })
            fields = {str(k): k.description or {} for k in details["data_schema"].schema}
            assert not fields["tunnel_runtime_key"].get("suggested_value")
            assert not fields["remote_mcp_api_key"].get("suggested_value")
            assert details["description_placeholders"]["tunnel_status"] == "✓"
            assert details["description_placeholders"]["remote_status"] == "✓"
            hass.config_entries.flow.async_abort(reconfigure["flow_id"])

            reconfigure = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            details = await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {
                **values, "enable_remote_mcp": True, "enable_tunnel": True,
                "show_saved_credentials": True
            })
            fields = {str(k): k.description or {} for k in details["data_schema"].schema}
            assert fields["tunnel_runtime_key"]["suggested_value"] == fake_key
            assert fields["remote_mcp_api_key"]["suggested_value"] == TOKEN
            changed = await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {
                "vault_path": str(local_vault), "tunnel_id": "tunnel_test",
                "remote_mcp_api_key": TOKEN, "tunnel_runtime_key": fake_key
            })
            assert changed["type"] is FlowResultType.ABORT
            await hass.async_block_till_done()
            assert key_path.stat().st_ino == before
            assert key_path.read_text() == fake_key
            assert "show_saved_credentials" not in entry.data
            assert "tunnel_runtime_key" not in entry.data
            assert entry.data["remote_mcp_api_key"] == TOKEN

            # Blank bearer preserves the existing token during reconfiguration.
            reconfigure = await hass.config_entries.flow.async_init(
                DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id}
            )
            await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {
                **values, "enable_remote_mcp": True, "enable_tunnel": True
            })
            changed = await hass.config_entries.flow.async_configure(reconfigure["flow_id"], {})
            assert changed["type"] is FlowResultType.ABORT, changed
            await hass.async_block_till_done()
            assert entry.data["remote_mcp_api_key"] == TOKEN
            diagnostic = await hass.config_entries.options.async_init(entry.entry_id)
            assert diagnostic["type"] is FlowResultType.FORM, diagnostic
            result = await hass.config_entries.options.async_configure(diagnostic["flow_id"], {})
            assert result["type"] is FlowResultType.ABORT, result
            assert result["reason"] == "runtime_status", result
            statuses = result["description_placeholders"]
            assert set(statuses) == {"vault", "mcp", "couchdb", "livesync", "tunnel", "remote"}
            assert statuses["mcp"] == "Listener reachable", statuses
            assert TOKEN not in str(statuses)
            assert entry.data["remote_mcp_api_key"] == TOKEN

            assert (await request(client, endpoint, "initialize", INITIALIZE))[0] == 401
            assert (await request(client, endpoint, "initialize", INITIALIZE, {
                **HEADERS, "Authorization": "Bearer incorrect"
            }))[0] == 401
            auth = {**HEADERS, "Authorization": f"Bearer {TOKEN}"}
            assert (await request(client, endpoint, "initialize", INITIALIZE, {
                **auth, "Origin": "https://example.org"
            }))[0] == 403
            status, reply = await request(client, endpoint, "tools/list", {}, auth)
            assert status == 200 and "result" in reply, reply
            expected_hints = {
                "list_notes": (True, False, True),
                "search_notes": (True, False, True),
                "read_note": (True, False, True),
                "read_note_with_revision": (True, False, True),
                "note_revision": (True, False, True),
                "write_note": (False, True, False),
                "append_note": (False, False, False),
                "rename_note": (False, True, True),
                "delete_note": (False, True, True),
            }
            tools = reply["result"]["tools"]
            assert len(tools) == len(expected_hints), tools
            assert {tool["name"] for tool in tools} == expected_hints.keys(), tools
            for tool in tools:
                assert "inputSchema" in tool, tool
                read_only, destructive, idempotent = expected_hints[tool["name"]]
                hints = tool.get("annotations", {})
                assert hints.get("readOnlyHint") is read_only, tool
                assert hints.get("destructiveHint") is destructive, tool
                assert hints.get("idempotentHint") is idempotent, tool
                assert hints.get("openWorldHint") is False, tool

            written = await call_tool(
                client, endpoint, "write_note", {"name": "Example.md", "content": "# Example"}, auth
            )
            assert not written.get("isError"), written
            revision = await call_tool(
                client, endpoint, "read_note_with_revision", {"name": "Example.md"}, auth
            )
            info = revision.get("structuredContent") or json.loads(revision["content"][0]["text"])
            assert info["content"] == "# Example", revision
            stale = await call_tool(client, endpoint, "append_note", {
                "name": "Example.md", "content": " altered", "expected_sha256": "stale"
            }, auth)
            assert stale["isError"], stale
            appended = await call_tool(client, endpoint, "append_note", {
                "name": "Example.md", "content": " changed", "expected_sha256": info["sha256"]
            }, auth)
            assert not appended.get("isError"), appended
            moved = await call_tool(client, endpoint, "rename_note", {
                "source": "Example.md", "destination": "Folder/Example.md"
            }, auth)
            assert not moved.get("isError"), moved
            deleted = await call_tool(client, endpoint, "delete_note", {"name": "Folder/Example.md"}, auth)
            assert not deleted.get("isError"), deleted
            trash = config / DOMAIN / "mcp-trash" / "deleted"
            assert next(trash.glob("*/Folder/Example.md")).read_text() == "# Example changed"

            assert await hass.config_entries.async_unload(entry.entry_id)
            assert (await request(client, endpoint, "initialize", INITIALIZE, auth))[0] == 404
    finally:
        await hass.async_stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    with TemporaryDirectory(prefix="obsidian-mcp-") as temporary:
        config = Path(temporary)
        source = Path(__file__).resolve().parents[1] / "custom_components" / DOMAIN
        shutil.copytree(source, config / "custom_components" / DOMAIN)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        asyncio.run(smoke(config, port))
        print("Obsidian MCP integration smoke test passed.")
