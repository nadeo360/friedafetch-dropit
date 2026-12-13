"""Config flow: attach Drop It to a Frieda account and enter the person the requests are about."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

from .const import (
    CONF_ACCOUNT,
    CONF_ADDRESS,
    CONF_COUNTRY,
    CONF_CREDIT,
    CONF_DAILY_LIMIT,
    CONF_EMAILS,
    CONF_FORMER_ADDRESSES,
    CONF_FULL_NAME,
    CONF_LIVE,
    CONF_LIVE_CONFIRM,
    CONF_REGION_EU,
    CONF_REGION_US,
    CONF_REPEAT_MONTHS,
    CORE_DOMAIN,
    COUNTRIES,
    DEFAULT_COUNTRY,
    DEFAULT_CREDIT,
    DEFAULT_DAILY_LIMIT,
    DEFAULT_LIVE,
    DEFAULT_REGION_EU,
    DEFAULT_REGION_US,
    DEFAULT_REPEAT_MONTHS,
    DOMAIN,
    MAX_DAILY_LIMIT,
    MAX_REPEAT_MONTHS,
)

MAX_TEXT = 500  # a name or an address block; more is a mistake (or an attack on the letters)


def _vol():
    from custom_components.friedafetch.schema import vol  # noqa: PLC0415

    return vol


def _label(entry: ConfigEntry) -> str:
    try:
        from custom_components.friedafetch.accounts import account_label  # noqa: PLC0415
    except ImportError:
        return entry.title
    return account_label(entry)


def _person_schema(values: dict[str, Any]) -> Any:
    vol = _vol()
    multi = TextSelector(TextSelectorConfig(multiline=True))
    return vol.Schema(
        {
            vol.Required(CONF_FULL_NAME, description={"suggested_value": values.get(CONF_FULL_NAME)}): TextSelector(),
            vol.Required(CONF_ADDRESS, description={"suggested_value": values.get(CONF_ADDRESS)}): multi,
            vol.Optional(
                CONF_FORMER_ADDRESSES, description={"suggested_value": values.get(CONF_FORMER_ADDRESSES)}
            ): multi,
            vol.Optional(CONF_EMAILS, description={"suggested_value": values.get(CONF_EMAILS)}): multi,
            vol.Required(CONF_COUNTRY, default=values.get(CONF_COUNTRY, DEFAULT_COUNTRY)): SelectSelector(
                SelectSelectorConfig(options=COUNTRIES, translation_key="country", mode=SelectSelectorMode.DROPDOWN)
            ),
        }
    )


def _check_person(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    for key in (CONF_FULL_NAME, CONF_ADDRESS, CONF_FORMER_ADDRESSES, CONF_EMAILS):
        value = str(user_input.get(key) or "")
        if len(value) > MAX_TEXT:
            errors[key] = "too_long"
    if not str(user_input.get(CONF_FULL_NAME) or "").strip():
        errors[CONF_FULL_NAME] = "required"
    if not str(user_input.get(CONF_ADDRESS) or "").strip():
        errors[CONF_ADDRESS] = "required"
    for item in str(user_input.get(CONF_EMAILS) or "").replace(",", "\n").split():
        if "@" not in item or len(item) > 254:
            errors[CONF_EMAILS] = "bad_email"
    return errors


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    out = dict(user_input)
    for key in (CONF_FULL_NAME, CONF_ADDRESS, CONF_FORMER_ADDRESSES, CONF_EMAILS):
        out[key] = "\n".join(line.strip() for line in str(out.get(key) or "").splitlines() if line.strip())
    return out


class DropItConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per Frieda account."""

    VERSION = 1

    def __init__(self) -> None:
        self._account: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        core_entries = self.hass.config_entries.async_entries(CORE_DOMAIN)
        if not core_entries:
            return self.async_abort(reason="no_frieda")
        configured = {e.unique_id for e in self._async_current_entries()}
        free = [e for e in core_entries if e.entry_id not in configured]
        if not free:
            return self.async_abort(reason="already_configured")
        if user_input is not None:
            self._account = user_input[CONF_ACCOUNT]
            await self.async_set_unique_id(self._account)
            self._abort_if_unique_id_configured()
            return await self.async_step_person()
        vol = _vol()
        options = [SelectOptionDict(value=e.entry_id, label=f"{_label(e)} ({e.title})") for e in free]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ACCOUNT, default=free[0].entry_id): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                    )
                }
            ),
        )

    async def async_step_person(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _check_person(user_input)
            if not errors:
                core = self.hass.config_entries.async_get_entry(self._account or "")
                title = f"Drop It ({_label(core)})" if core else "Drop It"
                return self.async_create_entry(
                    title=title,
                    data={CONF_ACCOUNT: self._account},
                    options={**_clean(user_input), CONF_LIVE: DEFAULT_LIVE},
                )
        return self.async_show_form(step_id="person", data_schema=_person_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DropItOptionsFlow()


class DropItOptionsFlow(OptionsFlow):
    """Person, scope and sending; test mode is switched off only with a ticked confirmation."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["person", "scope", "sending"])

    def _save(self, values: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **values})

    async def async_step_person(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _check_person(user_input)
            if not errors:
                cleared = {k: "" for k in (CONF_FORMER_ADDRESSES, CONF_EMAILS) if k not in user_input}
                return self._save({**_clean(user_input), **cleared})
        values = user_input or dict(self.config_entry.options)
        return self.async_show_form(step_id="person", data_schema=_person_schema(values), errors=errors)

    async def async_step_scope(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        vol = _vol()
        o = self.config_entry.options
        return self.async_show_form(
            step_id="scope",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REGION_EU, default=o.get(CONF_REGION_EU, DEFAULT_REGION_EU)): BooleanSelector(),
                    vol.Required(CONF_REGION_US, default=o.get(CONF_REGION_US, DEFAULT_REGION_US)): BooleanSelector(),
                    vol.Required(CONF_CREDIT, default=o.get(CONF_CREDIT, DEFAULT_CREDIT)): BooleanSelector(),
                    vol.Required(
                        CONF_REPEAT_MONTHS, default=o.get(CONF_REPEAT_MONTHS, DEFAULT_REPEAT_MONTHS)
                    ): NumberSelector(
                        NumberSelectorConfig(min=0, max=MAX_REPEAT_MONTHS, step=1, mode=NumberSelectorMode.BOX)
                    ),
                }
            ),
        )

    async def async_step_sending(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        o = self.config_entry.options
        if user_input is not None:
            confirmed = bool(user_input.pop(CONF_LIVE_CONFIRM, False))
            if user_input.get(CONF_LIVE) and not o.get(CONF_LIVE) and not confirmed:
                errors[CONF_LIVE_CONFIRM] = "confirm_live"
            else:
                user_input[CONF_DAILY_LIMIT] = int(user_input.get(CONF_DAILY_LIMIT) or DEFAULT_DAILY_LIMIT)
                return self._save(user_input)
        vol = _vol()
        return self.async_show_form(
            step_id="sending",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LIVE, default=o.get(CONF_LIVE, DEFAULT_LIVE)): BooleanSelector(),
                    vol.Optional(CONF_LIVE_CONFIRM, default=False): BooleanSelector(),
                    vol.Required(
                        CONF_DAILY_LIMIT, default=o.get(CONF_DAILY_LIMIT, DEFAULT_DAILY_LIMIT)
                    ): NumberSelector(
                        NumberSelectorConfig(min=1, max=MAX_DAILY_LIMIT, step=1, mode=NumberSelectorMode.BOX)
                    ),
                }
            ),
            errors=errors,
        )
