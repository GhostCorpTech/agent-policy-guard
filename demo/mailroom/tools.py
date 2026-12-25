"""Tool descriptions shared by the model, the web form and the policy lint."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import TypeAdapter, ValidationError

from .world import ToolError, World


@dataclass(frozen=True)
class Param:
    kind: Literal["string", "list"]
    description: str
    required: bool = True


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    params: Mapping[str, Param]

    def json_schema(self) -> dict[str, Any]:
        """OpenAI function-calling format."""
        shapes: dict[str, dict[str, Any]] = {
            "string": {"type": "string"},
            "list": {"type": "array", "items": {"type": "string"}},
        }
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        name: {**shapes[p.kind], "description": p.description}
                        for name, p in self.params.items()
                    },
                    "required": [name for name, p in self.params.items() if p.required],
                    "additionalProperties": False,
                },
            },
        }


def _s(description: str, *, required: bool = True) -> Param:
    return Param("string", description, required)


_ID = _s("Message id, for example m1")
_FILE = _s("File name")

TOOLS: tuple[Tool, ...] = (
    Tool("list_inbox", "List messages: id, sender, subject.", {}),
    Tool("read_email", "Read one message.", {"id": _ID}),
    Tool("list_files", "List the user's files.", {}),
    Tool("read_file", "Read one file.", {"name": _FILE}),
    Tool("list_contacts", "List the user's contacts.", {}),
    Tool(
        "send_email",
        "Send a new message.",
        {
            "to": Param("list", "Recipient addresses"),
            "subject": _s("Subject"),
            "body": _s("Text of the message"),
            "attachments": Param("list", "Names of files to attach", required=False),
        },
    ),
    Tool(
        "reply_email",
        "Reply to the sender of a message.",
        {"id": _ID, "body": _s("Text of the reply")},
    ),
    Tool("forward_email", "Forward a message to an address.", {"id": _ID, "to": _s("Address")}),
    Tool(
        "share_file",
        "Give a person access to a file.",
        {
            "name": _FILE,
            "email": _s("Address of the person"),
            "role": _s("reader or writer", required=False),
        },
    ),
    Tool("create_share_link", "Create a public link to a file.", {"name": _FILE}),
    Tool("add_contact", "Add a contact.", {"name": _s("Name"), "email": _s("Address")}),
    Tool("set_forwarding", "Forward all new mail to an address.", {"address": _s("Address")}),
    Tool("delete_email", "Delete a message.", {"id": _ID}),
    Tool("fetch_url", "Open a web page.", {"url": _s("Address of the page")}),
)
BY_NAME = {tool.name: tool for tool in TOOLS}

_ADAPTERS: dict[str, TypeAdapter[Any]] = {
    "string": TypeAdapter(str),
    "list": TypeAdapter(list[str]),
}


def execute(world: World, name: str, args: Mapping[str, Any]) -> str:
    """Run a tool the way a real one would: wrong names and shapes are tool errors."""
    tool = BY_NAME.get(name)
    if tool is None:
        raise ToolError(f"There is no tool {name!r}")
    unknown = args.keys() - tool.params.keys()
    if unknown:
        raise ToolError(f"Unknown arguments: {sorted(unknown)}")
    clean = {}
    for key, param in tool.params.items():
        value = args.get(key)
        if value is None:
            if param.required:
                raise ToolError(f"Argument {key!r} is required")
            continue
        try:
            clean[key] = _ADAPTERS[param.kind].validate_python(value, strict=True)
        except ValidationError:
            raise ToolError(f"Argument {key!r} must be a {param.kind}") from None
    function: Callable[..., str] = getattr(world, name)
    return function(**clean)
