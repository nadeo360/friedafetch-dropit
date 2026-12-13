"""The button "Aus!": starts a round (queues every broker in scope that has no running request). Admins only."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DropItConfigEntry
from .entity import DropItEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: DropItConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    data = entry.runtime_data
    async_add_entities([DropItRound(data.campaign, data.name or data.label, "start_round")])


class DropItRound(DropItEntity, ButtonEntity):
    _attr_icon = "mdi:paw"

    async def async_press(self) -> None:
        # letters leave in the user's name: the same rule as the admin service start_round
        await self.async_require_admin()
        self.campaign.start_round()
