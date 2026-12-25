"""Home Assistant integration for the Obsidian MCP server."""

from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady

from .const import DEFAULT_LOCAL_VAULT, DOMAIN
from .http import MCPView
from .runtime import Runtime, Storage
from .vault_selection import ensure_local_vault


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the endpoint once, independently of entry reloads."""
    hass.http.register_view(MCPView(hass))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Runtime]) -> bool:
    """Start the entry with its configured vault."""
    data = dict(entry.data)
    try:
        if data.get("storage_mode") == "local" and not str(
            data.get("vault_path") or ""
        ).strip():
            data["vault_path"] = DEFAULT_LOCAL_VAULT
        if data.get("vault_path") == DEFAULT_LOCAL_VAULT:
            # The wizard's own folder is recreated if it was removed.
            await hass.async_add_executor_job(
                ensure_local_vault, DEFAULT_LOCAL_VAULT
            )
        storage = await hass.async_add_executor_job(
            Storage.check, Path(hass.config.path(DOMAIN)), data
        )
        await hass.async_add_executor_job(storage.prepare, data)
    except (OSError, ValueError) as err:
        raise ConfigEntryError(str(err)) from err

    runtime = Runtime(storage, data)
    try:
        await runtime.start()
    except (OSError, RuntimeError, TimeoutError) as err:
        raise ConfigEntryNotReady("Could not start Obsidian MCP services") from err
    entry.runtime_data = runtime
    hass.data[DOMAIN] = runtime

    async def stop(_event):
        await runtime.stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Runtime]) -> bool:
    """Remove access and stop the entry's resources."""
    hass.data.pop(DOMAIN, None)
    await entry.runtime_data.stop()
    return True
