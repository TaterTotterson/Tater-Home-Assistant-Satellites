"""Compile creative visual briefs into persistent, scoped dashboard properties."""

from copy import deepcopy
import re

STYLE_KEY = "tater_studio_style"
START = "/* Tater Studio palette */"
END = "/* End Tater Studio palette */"
COLORS = {"background", "background_end", "surface", "text", "muted", "accent", "border"}
PALETTE_SCHEMA = {
    "type": "object",
    "description": "Create a look from the user's visual brief; these are inline colors, not an installed HA theme name. Omit properties that should stay unchanged.",
    "properties": {
        "label": {
            "type": "string",
            "description": "A friendly name for this look, e.g. Evil orange wizard.",
        },
        **{
            key: {
                "type": "string",
                "pattern": "^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$",
            }
            for key in sorted(COLORS)
        },
        "radius": {"type": "integer", "minimum": 0, "maximum": 48},
        "glow": {"type": "boolean"},
        "font": {"type": "string", "enum": ["inherit", "serif", "sans-serif", "monospace"]},
    },
    "additionalProperties": False,
}


def palette(value):
    if not isinstance(value, dict) or not value or set(value) - set(PALETTE_SCHEMA["properties"]):
        raise ValueError("Return a palette of colors and supported appearance properties.")
    result = deepcopy(value)
    for key, val in result.items():
        if key in COLORS and (
            not isinstance(val, str)
            or not re.fullmatch(r"#(?:[\da-fA-F]{3}|[\da-fA-F]{6}|[\da-fA-F]{8})", val)
        ):
            raise ValueError(f"{key} must be a hex color such as #ff7a18.")
        if key == "label" and (not isinstance(val, str) or not val.strip() or len(val) > 80):
            raise ValueError("Use a short, nonempty label for the look.")
        if key == "radius" and (type(val) is not int or not 0 <= val <= 48):
            raise ValueError("Card radius must be between 0 and 48 pixels.")
        if key == "glow" and type(val) is not bool:
            raise ValueError("glow must be true or false.")
        if key == "font" and (
            not isinstance(val, str) or val not in {"inherit", "serif", "sans-serif", "monospace"}
        ):
            raise ValueError("Choose a generic font: inherit, serif, sans-serif, or monospace.")
    if not set(result) - {"label"}:
        raise ValueError("Choose actual visual properties as well as a label.")
    return result


def css_for(style):
    declarations = []
    for key, variable in (
        ("accent", "primary-color"),
        ("accent", "accent-color"),
        ("text", "primary-text-color"),
        ("text", "ha-card-header-color"),
        ("muted", "secondary-text-color"),
        ("surface", "ha-card-background"),
    ):
        if key in style:
            declarations.append(f"--{variable}: {style[key]};")
    properties = []
    for key, prop in (
        ("surface", "background"),
        ("text", "color"),
        ("border", "border-color"),
        ("font", "font-family"),
    ):
        if key in style:
            properties.append(f"{prop}: {style[key]};")
    if "border" in style:
        properties.extend(["border-style: solid;", "border-width: 1px;"])
    if "radius" in style:
        properties.append(f"border-radius: {style['radius']}px;")
    if "glow" in style:
        shadow = (
            f"0 0 18px {style.get('accent', style.get('border', '#ff7a18'))}"
            if style["glow"]
            else "none"
        )
        properties.append(f"box-shadow: {shadow};")
    return (
        START
        + "\n:host, ha-card { "
        + " ".join(declarations)
        + " }\nha-card { "
        + " ".join(properties)
        + " }\n"
        + END
    )


def append_css(card, css):
    mod = card.setdefault("card_mod", {})
    if not isinstance(mod, dict):
        raise ValueError(
            "This card has unsupported card-mod settings; preserve or edit them first."
        )
    style = mod.get("style", "")

    def merge(existing):
        if not isinstance(existing, str):
            raise ValueError("This card has an unsupported root CSS style.")
        original = re.sub(
            re.escape(START) + r".*?" + re.escape(END), "", existing, flags=re.S
        ).strip()
        return (original + "\n" if original else "") + css

    if isinstance(style, dict):
        style["."] = merge(style.get(".", ""))
    else:
        mod["style"] = merge(style)


def paint(
    node,
    kind="dashboard",
    inherited=None,
    *,
    card_mod=False,
    force=True,
    apply_ids=None,
    _active=False,
):
    """Apply nearest declared palette; never touch entity IDs or layout containers."""
    if not isinstance(node, dict):
        return
    active = apply_ids is None or _active or id(node) in apply_ids
    style = dict(inherited or {})
    if STYLE_KEY in node:
        style.update(palette(node[STYLE_KEY]))
    if style and active:
        if kind == "view" and "background" in style:
            background = (
                f"linear-gradient(135deg,{style['background']},{style['background_end']})"
                if "background_end" in style
                else style["background"]
            )
            if force or "background" not in node:
                node["background"] = background
        if kind == "section" and "surface" in style:
            if force or "background" not in node:
                node["background"] = {"color": style["surface"], "opacity": 70}
        if kind == "card":
            if node.get("type") in {"tile", "heading"} and "accent" in style:
                if force or "color" not in node:
                    node["color"] = style["accent"]
            if card_mod and set(style) - {"label", "background", "background_end"}:
                append_css(node, css_for(style))
    for key, value in list(node.items()):
        if key in {STYLE_KEY, "card_mod"}:
            continue
        if key in {"views", "sections", "cards"} and isinstance(value, list):
            child_kind = {"views": "view", "sections": "section", "cards": "card"}[key]
            for child in value:
                paint(
                    child,
                    child_kind,
                    style,
                    card_mod=card_mod,
                    force=force,
                    apply_ids=apply_ids,
                    _active=active,
                )
        elif key == "card" and isinstance(value, dict):
            paint(
                value,
                "card",
                style,
                card_mod=card_mod,
                force=force,
                apply_ids=apply_ids,
                _active=active,
            )
        elif isinstance(value, dict):
            paint(
                value,
                "options",
                style,
                card_mod=card_mod,
                force=force,
                apply_ids=apply_ids,
                _active=active,
            )
