"""Settings for built-in actions, separate from optional plugin discovery."""
import sys
from memory.config_manager import get_plugin_config


def settings(extra):
    sections = {}
    for name, module in list(sys.modules.items()):
        if not name.startswith("features."):
            continue
        fields = getattr(module, "FEATURE_SETTINGS", None)
        if not fields:
            continue
        tool = module.TOOL["name"]
        ns = fields.get("namespace") or tool
        sections[ns] = dict(plugin=tool, namespace=ns, title=fields.get("title") or tool,
                            fields=fields.get("fields", []), values=get_plugin_config(ns),
                            action=fields.get("action"))
    return list(sections.values()) + [s for s in extra() if s["namespace"] not in sections]
