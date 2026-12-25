"""Configure storage and services, with a separate read-only diagnostic flow."""

import asyncio
import os
import stat
from pathlib import Path
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import DEFAULT_LOCAL_VAULT, DOMAIN
from .couchdb_check import CouchCheckError, check_couchdb
from .provisioning import provision_and_check
from .settings_import import SettingsImportError
from .tunnel_key import TunnelKeyError, validate_runtime_key
from .vault_selection import ensure_local_vault

SHARED_ROOT = Path("/share")


def _choice(options, translation_key):
    return SelectSelector(SelectSelectorConfig(
        options=options, translation_key=translation_key,
        mode=SelectSelectorMode.LIST,
    ))

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
MULTILINE = TextSelector(TextSelectorConfig(multiline=True))
SETTINGS_FILE = "settings/livesync-operativo.json"
KEY_FILE = "tunnel/api-key"


def _provisioned(base):
    """Check for existing files without reading or exposing their contents."""
    return tuple((base / name).exists() or (base / name).is_symlink()
                 for name in (SETTINGS_FILE, KEY_FILE))

 
def _saved_tunnel_key(base):
    """Read a bounded private key only for an explicitly requested admin form."""
    target = base / KEY_FILE
    if base.is_symlink() or target.parent.is_symlink():
        return ""
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 8192:
                return ""
            raw = stream.read(8193)
        return validate_runtime_key(raw).decode("utf-8")
    except (OSError, UnicodeError, TunnelKeyError):
        return ""


class ObsidianConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure a single Obsidian MCP instance."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """First wizard question: where the notes live, in plain language."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            mode = user_input["storage_mode"]
            self._wizard = {
                "storage_mode": mode,
                "enable_livesync": False,
                "enable_tunnel": False,
                "enable_remote_mcp": False,
                "remote_mcp_api_key": "",
            }
            self._wizard_settings = ""
            self._wizard_tunnel_key = ""
            if mode == "local":
                self._wizard["vault_path"] = DEFAULT_LOCAL_VAULT
                return await self.async_step_connect()
            self._wizard["livesync_shared_vault_path"] = ""
            return await self.async_step_livesync()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("storage_mode", default="local"):
                    _choice(["local", "livesync"], "storage_mode"),
            }),
        )

    async def async_step_livesync(self, user_input=None, errors=None, detail=""):
        """Guided LiveSync step: settings JSON and interval, nothing else."""
        if user_input is not None:
            settings = (user_input.get("livesync_settings") or "").strip()
            self._wizard_settings = settings
            self._wizard["enable_livesync"] = bool(settings)
            self._wizard["livesync_interval"] = user_input.get("livesync_interval", 60)
            return await self.async_step_connect()
        return self.async_show_form(
            step_id="livesync",
            data_schema=vol.Schema({
                vol.Optional("livesync_settings"): MULTILINE,
                vol.Required("livesync_interval", default=60):
                    vol.All(vol.Coerce(int), vol.Range(min=30, max=3600)),
            }),
            errors=errors or {},
            description_placeholders={"detail": detail},
        )

    async def async_step_connect(self, user_input=None, errors=None, detail=""):
        """Wizard question: who will connect to the notes."""
        if user_input is not None:
            choice = user_input["connection"]
            self._wizard["enable_tunnel"] = choice == "chatgpt"
            self._wizard["enable_remote_mcp"] = choice == "other"
            if choice == "chatgpt":
                return await self.async_step_chatgpt()
            if choice == "other":
                return await self.async_step_remote()
            return await self._wizard_finish("connect")
        return self.async_show_form(
            step_id="connect",
            data_schema=vol.Schema({
                vol.Required("connection", default="none"):
                    _choice(["chatgpt", "other", "none"], "connection"),
            }),
            errors=errors or {},
            description_placeholders={"detail": detail},
        )

    async def async_step_chatgpt(self, user_input=None, errors=None, detail=""):
        if user_input is not None:
            self._wizard["tunnel_id"] = (user_input.get("tunnel_id") or "").strip()
            self._wizard_tunnel_key = user_input.get("tunnel_runtime_key") or ""
            return await self._wizard_finish("chatgpt")
        return self.async_show_form(
            step_id="chatgpt",
            data_schema=vol.Schema({
                vol.Required("tunnel_id"): str,
                vol.Required("tunnel_runtime_key"): PASSWORD,
            }),
            errors=errors or {},
            description_placeholders={"detail": detail},
        )

    async def async_step_remote(self, user_input=None, errors=None, detail=""):
        if user_input is not None:
            self._wizard["remote_mcp_api_key"] = (
                user_input.get("remote_mcp_api_key") or ""
            ).strip()
            return await self._wizard_finish("remote")
        return self.async_show_form(
            step_id="remote",
            data_schema=vol.Schema({
                vol.Required("remote_mcp_api_key"): PASSWORD,
            }),
            errors=errors or {},
            description_placeholders={"detail": detail},
        )

    async def _wizard_finish(self, step_id):
        """Create the local folder if needed, validate and create the entry."""
        base = Path(self.hass.config.path(DOMAIN))
        values = dict(self._wizard)
        try:
            if values["storage_mode"] == "local":
                await self.hass.async_add_executor_job(
                    ensure_local_vault, values["vault_path"], SHARED_ROOT
                )
            await self.hass.async_add_executor_job(
                provision_and_check, base, values,
                self._wizard_settings, self._wizard_tunnel_key, False,
            )
        except (SettingsImportError, TunnelKeyError, CouchCheckError, ValueError) as err:
            message = str(err)
        except OSError:
            message = "Required file unavailable"
        else:
            return self.async_create_entry(title="Obsidian MCP", data=values)
        step = {
            "connect": self.async_step_connect,
            "chatgpt": self.async_step_chatgpt,
            "remote": self.async_step_remote,
        }[step_id]
        return await step(errors={"base": "invalid_configuration"}, detail=message)

    async def async_step_reconfigure(self, user_input=None):
        return await self._select(
            "reconfigure", self._get_reconfigure_entry().data, user_input
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ObsidianOptionsFlow()

    async def _select(self, step, current, user_input):
        if user_input is not None:
            self._mode_step = step
            self._current = dict(current)
            selected = dict(user_input)
            self._show_saved = step == "reconfigure" and selected.pop("show_saved_credentials", False)
            self._pending = {**current, **selected}
            if self._pending["storage_mode"] == "local":
                self._pending["enable_livesync"] = False
            return await self.async_step_details()
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({
                vol.Required("storage_mode", default=current.get("storage_mode", "livesync")):
                    vol.In(["local", "livesync"]),
                vol.Required("enable_livesync", default=current.get("enable_livesync", False)): bool,
                vol.Required("enable_tunnel", default=current.get("enable_tunnel", False)): bool,
                vol.Required("enable_remote_mcp", default=current.get("enable_remote_mcp", False)): bool,
                **({vol.Optional("show_saved_credentials", default=False): bool}
                   if step == "reconfigure" else {}),
            }),
        )

    async def async_step_details(self, user_input=None):
        base = Path(self.hass.config.path(DOMAIN))
        values = self._pending
        errors = {}
        message = ""
        if user_input is not None:
            submitted = dict(user_input)
            settings = submitted.pop("livesync_settings", "")
            replace_settings = submitted.pop("replace_livesync_settings", False)
            tunnel_key = submitted.pop("tunnel_runtime_key", "")
            token = submitted.pop("remote_mcp_api_key", "")
            active_path = ("vault_path" if values["storage_mode"] == "local"
                           else "livesync_shared_vault_path")
            submitted[active_path] = (
                submitted.get(active_path, "").strip()
                or values.get(active_path, "")
            )
            if values["enable_tunnel"]:
                submitted["tunnel_id"] = (
                    submitted.get("tunnel_id", "").strip()
                    or values.get("tunnel_id", "")
                )
            values.update(submitted)
            values["remote_mcp_api_key"] = (
                token.strip() or self._current.get("remote_mcp_api_key", "")
                if values.get("enable_remote_mcp") else ""
            )
            try:
                await self.hass.async_add_executor_job(
                    provision_and_check, base, values, settings, tunnel_key, replace_settings
                )
            except (SettingsImportError, TunnelKeyError, CouchCheckError, ValueError) as err:
                errors["base"] = "invalid_configuration"
                message = str(err)
            except OSError:
                errors["base"] = "invalid_configuration"
                message = "Required file unavailable"
            else:
                if self._mode_step == "reconfigure":
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data=dict(values)
                    )
                return self.async_create_entry(title="Obsidian MCP", data=dict(values))

        has_settings, has_key = await self.hass.async_add_executor_job(_provisioned, base)
        saved_key = ""
        saved_token = ""
        if self._show_saved:
            saved_key = await self.hass.async_add_executor_job(_saved_tunnel_key, base)
            saved_token = self._current.get("remote_mcp_api_key", "") if values["enable_remote_mcp"] else ""
        fields = {}
        if values["storage_mode"] == "local":
            fields[vol.Optional("vault_path", description={
                "suggested_value": values.get("vault_path", "")
            })] = str
        else:
            fields[vol.Optional("livesync_shared_vault_path", description={
                "suggested_value": values.get("livesync_shared_vault_path", "")
            })] = str
            if values["enable_livesync"]:
                fields[vol.Required("livesync_interval", default=values.get("livesync_interval", 60))] = (
                    vol.All(vol.Coerce(int), vol.Range(min=30, max=3600))
                )
            fields[vol.Optional("livesync_settings")] = MULTILINE
            if has_settings:
                fields[vol.Required("replace_livesync_settings", default=False)] = bool
        if values["enable_tunnel"]:
            fields[vol.Optional("tunnel_id", description={
                "suggested_value": values.get("tunnel_id", "")
            })] = str
            fields[vol.Optional("tunnel_runtime_key", description={
                "suggested_value": saved_key
            } if saved_key else {})] = PASSWORD
        if values["enable_remote_mcp"]:
            fields[vol.Optional("remote_mcp_api_key", description={
                "suggested_value": saved_token
            } if saved_token else {})] = PASSWORD
        return self.async_show_form(
            step_id="details",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={
                "detail": message,
                "tunnel_status": "✓" if has_key else "—",
                "remote_status": "✓" if self._current.get("remote_mcp_api_key") else "—",
            },
        )


def _vault_accessible(vault):
    return vault.is_dir() and not vault.is_symlink() and os.access(
        vault, os.R_OK | os.W_OK | os.X_OK
    )


async def _listener_reachable(url):
    """Check the private listener without touching notes or remote services."""
    if not url:
        return False
    try:
        endpoint = urlsplit(url)
        if endpoint.hostname != "127.0.0.1" or not endpoint.port:
            return False
        async with asyncio.timeout(3):
            _, writer = await asyncio.open_connection(endpoint.hostname, endpoint.port)
            writer.close()
            await writer.wait_closed()
        return True
    except (OSError, ValueError, TimeoutError):
        return False


class ObsidianOptionsFlow(OptionsFlow):
    """Run explicit, read-only diagnostics in one place."""

    async def async_step_init(self, user_input=None):
        if user_input is None:
            return self.async_show_form(step_id="init", data_schema=vol.Schema({}))
        data = self.config_entry.data
        runtime = getattr(self.config_entry, "runtime_data", None)
        base = Path(self.hass.config.path(DOMAIN))
        es = self.hass.config.language.split("-")[0] == "es"

        def label(english, spanish):
            return spanish if es else english

        disabled = label("Disabled", "Desactivado")
        unavailable = label("Unavailable", "No disponible")
        running = label("Process running", "Proceso iniciado")
        not_checked = label("Not verified", "Sin verificar")

        def process_status(name, enabled):
            if not enabled:
                return disabled
            proc = runtime.processes.get(name) if runtime else None
            if proc is None:
                return unavailable
            if proc.returncode is None:
                return running
            return label("Stopped (exit code ", "Detenido (código ") + str(proc.returncode) + ")"

        vault = runtime.storage.vault if runtime else None
        vault_ok = bool(vault and await self.hass.async_add_executor_job(_vault_accessible, vault))
        listener = await _listener_reachable(runtime.url if runtime else None)
        mode = data.get("storage_mode", "livesync")
        has_settings, _ = await self.hass.async_add_executor_job(_provisioned, base)
        couch = disabled
        if mode == "livesync":
            if not has_settings:
                couch = label("Settings missing", "Faltan los ajustes")
            else:
                try:
                    await self.hass.async_add_executor_job(check_couchdb, base / SETTINGS_FILE)
                except (CouchCheckError, OSError):
                    couch = label("Connection or credentials failed", "Error de conexión o credenciales")
                else:
                    couch = label("Metadata readable", "Metadatos accesibles")
        remote = disabled
        if data.get("enable_remote_mcp"):
            remote = (label("Configured", "Configurado") + "; " + not_checked
                      if runtime and runtime.client and listener else unavailable)
        status = {
            "vault": (str(vault) + " — " + label("Accessible", "Accesible")
                      if vault_ok else unavailable),
            "mcp": label("Listener reachable", "Servidor accesible") if listener else unavailable,
            "couchdb": couch,
            "livesync": process_status("LiveSync", mode == "livesync" and data.get("enable_livesync")),
            "tunnel": process_status("OpenAI tunnel", data.get("enable_tunnel")),
            "remote": remote,
        }
        return self.async_abort(reason="runtime_status", description_placeholders=status)
