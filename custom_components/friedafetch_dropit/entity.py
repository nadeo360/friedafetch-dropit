"""Shared base of the Drop It entities: one device per entry, refreshed whenever the requests change."""

from __future__ import annotations

from homeassistant.exceptions import Unauthorized
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .campaign import Campaign, listener
from .const import DOMAIN


class DropItEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, campaign: Campaign, label: str, key: str) -> None:
        self.campaign = campaign
        self._attr_translation_key = key
        self._attr_unique_id = f"{campaign.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, campaign.entry_id)},
            name=f"Drop It ({label})",
            manufacturer="Frieda",
            model="Drop It",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(listener(self.hass, self.campaign.entry_id, self.async_write_ha_state))

    async def async_require_admin(self) -> None:
        """Refuse an action of a user who is not an admin: entity actions are open to every user, unlike the
        admin service start_round. Calls without a user (automations, scripts run by the system) pass, as with
        async_register_admin_service."""
        context = self._context
        if context is None or context.user_id is None:
            return
        user = await self.hass.auth.async_get_user(context.user_id)
        if user is None or not user.is_admin:
            raise Unauthorized(context=context)
