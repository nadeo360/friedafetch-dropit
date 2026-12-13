"""To-do list of what Drop It cannot do alone: replies to review, web forms, identity checks, complaints.

Ticking an item off settles the request ("done", outcome "manual"); the panel offers the finer outcomes. Only admins
may tick items off. Every user can read the list, so it names the company and never the subject of its reply.
"""

from __future__ import annotations

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DropItConfigEntry
from .const import ST_ACTION, ST_ANSWERED, ST_FAILED, ST_FORM, ST_OVERDUE
from .entity import DropItEntity

TEXTS = {
    "de": {
        ST_ANSWERED: "Antwort von {name} prüfen",
        ST_OVERDUE: "{name} antwortet nicht – Beschwerde prüfen",
        ST_ACTION: "{name} braucht etwas von dir",
        ST_FORM: "Formular von {name} ausfüllen",
        ST_FAILED: "Brief an {name} kam nicht an",
    },
    "en": {
        ST_ANSWERED: "Review the reply from {name}",
        ST_OVERDUE: "{name} does not answer – consider a complaint",
        ST_ACTION: "{name} needs something from you",
        ST_FORM: "Fill in the web form of {name}",
        ST_FAILED: "The letter to {name} did not arrive",
    },
}


async def async_setup_entry(
    hass: HomeAssistant, entry: DropItConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    data = entry.runtime_data
    async_add_entities([DropItTodo(data.campaign, data.name or data.label, "tasks")])


class DropItTodo(DropItEntity, TodoListEntity):
    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM
    _attr_icon = "mdi:clipboard-list-outline"

    @property
    def todo_items(self) -> list[TodoItem]:
        texts = TEXTS["de" if self.hass.config.language.startswith("de") else "en"]
        items = []
        for row in self.campaign.todo_rows():
            detail = row.get("webform") if row["status"] == ST_FORM else None
            items.append(
                TodoItem(
                    uid=row["id"],
                    summary=texts[row["status"]].format(name=row["name"]),
                    status=TodoItemStatus.NEEDS_ACTION,
                    description=str(detail or row.get("email") or ""),
                )
            )
        return items

    async def async_update_todo_item(self, item: TodoItem) -> None:
        if item.status != TodoItemStatus.COMPLETED:
            return
        await self.async_require_admin()
        if not item.uid or self.campaign.status(item.uid) not in (
            ST_ANSWERED,
            ST_OVERDUE,
            ST_ACTION,
            ST_FORM,
            ST_FAILED,
        ):
            raise HomeAssistantError("This task is no longer open")
        self.campaign.mark(item.uid, "done", "manual")
