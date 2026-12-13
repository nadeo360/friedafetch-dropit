"""Counts of the requests: open, to review, settled and waiting in the queue."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DropItConfigEntry
from .entity import DropItEntity

SENSORS = {
    "open": ("open", "mdi:email-fast-outline"),
    "todo": ("todo", "mdi:clipboard-text-clock-outline"),
    "done": ("done", "mdi:check-decagram-outline"),
    "queued": ("queued", "mdi:tray-full"),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: DropItConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    data = entry.runtime_data
    async_add_entities(
        DropItCount(data.campaign, data.name or data.label, key, field) for key, (field, _) in SENSORS.items()
    )


class DropItCount(DropItEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, campaign, label: str, key: str, field: str) -> None:
        super().__init__(campaign, label, key)
        self._field = field
        self._attr_icon = SENSORS[key][1]

    @property
    def native_value(self) -> int:
        return int(self.campaign.summary()[self._field])

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self._field != "open":
            return None
        s = self.campaign.summary()
        return {"live": s["live"], "in_scope": s["in_scope"], "sent_today": s["sent_today"], "blocked": s["blocked"]}
