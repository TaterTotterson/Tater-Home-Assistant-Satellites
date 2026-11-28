from copy import deepcopy
import importlib
import json
import unittest

import test_dashboard_workflow as fixtures
from test_dashboard_workflow import workflow, PLAN, VIEW, SECTION, EXPLAIN
from test_dashboard_studio import studio, config

style = importlib.import_module(studio.__package__ + ".dashboard_style")
EVIL = {
    "label": "Evil orange wizard",
    "accent": "#ff7a18",
    "background": "#090508",
    "background_end": "#341408",
    "surface": "#21120d",
    "text": "#fff2df",
    "muted": "#c8b39b",
    "border": "#8b451d",
    "radius": 20,
    "glow": True,
    "font": "serif",
}


class PaletteTests(unittest.TestCase):
    def test_inline_style_does_not_require_a_named_theme_or_change_layout_and_controls(self):
        source = config()
        source["views"][0][style.STYLE_KEY] = EVIL
        before = deepcopy(source)
        style.paint(source, card_mod=True)
        view = source["views"][0]
        self.assertNotIn("theme", view)
        self.assertIn("#090508", view["background"])
        card = view["sections"][0]["cards"][0]
        self.assertEqual(card["entity"], "light.office")
        self.assertEqual(card["type"], "tile")
        self.assertEqual(view["path"], before["views"][0]["path"])
        self.assertEqual(view["max_columns"], before["views"][0]["max_columns"])
        css = card["card_mod"]["style"]
        for value in (
            "#ff7a18",
            "#21120d",
            "#fff2df",
            "border-radius: 20px",
            "box-shadow:",
            "font-family: serif",
        ):
            self.assertIn(value, css)
        self.assertEqual(
            studio.validate_config(
                source, {"light.office"}, available_themes=["default"], card_mod=True
            ),
            [],
        )

    def test_restyling_is_idempotent_and_preserves_existing_css_and_selectors(self):
        source = config()
        card = source["views"][0]["sections"][0]["cards"][0]
        card["card_mod"] = {
            "prepend": True,
            "style": {
                ".": "ha-card { padding: 12px; }",
                "ha-markdown$": "h3 { font-style: italic; }",
            },
        }
        source["views"][0][style.STYLE_KEY] = deepcopy(EVIL)
        style.paint(source, card_mod=True)
        once = deepcopy(source)
        style.paint(source, card_mod=True)
        self.assertEqual(source, once)
        source["views"][0][style.STYLE_KEY]["accent"] = "#ff9900"
        style.paint(source, card_mod=True)
        self.assertEqual(card["card_mod"]["style"]["."].count(style.START), 1)
        self.assertIn("padding: 12px", card["card_mod"]["style"]["."])
        self.assertEqual(card["card_mod"]["style"]["ha-markdown$"], "h3 { font-style: italic; }")
        self.assertTrue(card["card_mod"]["prepend"])

    def test_native_fallback_does_not_add_an_unavailable_component(self):
        source = config()
        source["views"][0][style.STYLE_KEY] = EVIL
        style.paint(source, card_mod=False)
        card = source["views"][0]["sections"][0]["cards"][0]
        self.assertNotIn("card_mod", card)
        self.assertEqual(card["color"], EVIL["accent"])
        self.assertEqual(
            studio.validate_config(source, {"light.office"}, available_themes=["default"]), []
        )

    def test_palette_rejects_raw_css_imports_templates_and_invalid_values(self):
        for value in (
            {"accent": "orange; background:url(https://example.com)"},
            {"surface": "${document.cookie}"},
            {"label": "Name alone"},
            {"radius": True},
            {"glow": "yes"},
            {"font": []},
            {"font": "url(font)"},
            {"theme": "evil_orange_wizard"},
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                style.palette(value)


class StyleWorkflowTests(unittest.IsolatedAsyncioTestCase):
    setUp = fixtures.WorkflowTests.setUp
    run_design = fixtures.WorkflowTests.run_design

    async def test_creative_theme_brief_uses_one_style_task_and_no_installed_theme_name(self):
        self.original = config()
        before = deepcopy(self.original)
        self.components = [
            {"id": "card_mod", "label": "card-mod", "types": [], "guidance": "Static CSS only"}
        ]
        self.provider.design.side_effect = [
            {
                "mode": "design",
                "tasks": [
                    {
                        "id": "evil",
                        "tool": "style",
                        "target": "v1",
                        "instruction": "Make this an evil orange wizard theme without changing controls.",
                    }
                ],
            },
            {"palette": EVIL},
            EXPLAIN,
        ]
        result = await self.run_design()
        self.assertEqual(self.provider.design.await_count, 3)
        self.assertEqual(self.original, before)
        self.assertNotIn("theme", result["config"]["views"][0])
        self.assertIn(
            "#ff7a18", result["config"]["views"][0]["sections"][0]["cards"][0]["card_mod"]["style"]
        )
        schema = self.provider.design.await_args_list[1].args[2]
        self.assertEqual(schema["title"], "dashboard_style")
        self.assertIn("palette", schema["properties"])
        self.assertNotIn("theme", schema["properties"]["palette"]["properties"])

    async def test_style_declared_before_building_is_inherited_by_later_cards(self):
        plan = deepcopy(PLAN)
        plan["tasks"].insert(
            1,
            {
                "id": "look",
                "tool": "style",
                "target": "office",
                "instruction": "Use an evil orange wizard look.",
            },
        )
        self.components = [
            {"id": "card_mod", "label": "card-mod", "types": [], "guidance": "Static CSS only"}
        ]
        self.provider.design.side_effect = [plan, VIEW, {"palette": EVIL}, SECTION, EXPLAIN]
        result = await self.run_design()
        cards = result["config"]["views"][0]["sections"][0]["cards"]
        self.assertTrue(all("#ff7a18" in card["card_mod"]["style"] for card in cards))

    async def test_focused_style_cannot_target_a_different_view(self):
        self.original = config()
        self.provider.design.side_effect = [
            {
                "mode": "design",
                "tasks": [
                    {
                        "id": "evil",
                        "tool": "style",
                        "target": "dashboard",
                        "instruction": "Restyle everything.",
                    }
                ],
            }
        ] * 2
        with self.assertRaisesRegex(ValueError, "saved draft is unchanged"):
            await self.run_design(focus={"view_index": 0, "section_index": 0})
        self.assertEqual(self.original, config())

    async def test_named_theme_choices_stay_constrained_to_installed_names(self):
        schema = workflow.task_schema("edit_view", {"tile"}, ["default", "Midnight"])
        self.assertEqual(
            schema["properties"]["options"]["properties"]["theme"]["enum"], ["default", "Midnight"]
        )

    async def test_appearance_only_plan_cannot_rebuild_or_remove_controls(self):
        self.original = config()
        self.provider.design.side_effect = [
            {"mode": "style", "replace": True, "tasks": deepcopy(PLAN["tasks"])},
            {
                "mode": "style",
                "tasks": [
                    {
                        "id": "remove",
                        "tool": "remove",
                        "target": "c1",
                        "instruction": "Remove the light.",
                    }
                ],
            },
        ]
        with self.assertRaisesRegex(ValueError, "preserving all controls"):
            await self.run_design()
        self.assertEqual(self.provider.design.await_count, 2)
        self.assertEqual(self.original, config())

    async def test_appearance_only_style_can_default_to_the_selected_scope(self):
        self.original = config()
        self.provider.design.side_effect = [
            {
                "mode": "style",
                "tasks": [
                    {"id": "evil", "tool": "style", "instruction": "Use an orange wizard palette."}
                ],
            },
            {"palette": EVIL},
            EXPLAIN,
        ]
        result = await self.run_design(focus={"view_index": 0, "section_index": 0})
        self.assertEqual(result["config"]["views"][0]["sections"][0][style.STYLE_KEY], EVIL)
        self.assertNotIn(style.STYLE_KEY, result["config"]["views"][0])
        feedback = json.loads(self.provider.design.call_args.args[0][-1]["content"])["completed"][
            0
        ]["result"]
        self.assertNotIn("glow", feedback["applied_appearance"])
        self.assertIn("card glow", feedback["requires_card_mod"])

    async def test_later_card_edit_keeps_its_explicit_color_in_a_styled_view(self):
        self.original = config()
        self.original["views"][0][style.STYLE_KEY] = EVIL
        self.components = [
            {"id": "card_mod", "label": "card-mod", "types": [], "guidance": "Static CSS only"}
        ]
        style.paint(self.original, card_mod=True)
        self.provider.design.side_effect = [
            {
                "mode": "design",
                "tasks": [
                    {
                        "id": "blue",
                        "tool": "edit_card",
                        "target": "c1",
                        "instruction": "Make only this control blue.",
                    }
                ],
            },
            {"card": {"type": "tile", "color": "blue"}},
            EXPLAIN,
        ]
        result = await self.run_design()
        self.assertEqual(result["config"]["views"][0]["sections"][0]["cards"][0]["color"], "blue")

    async def test_added_card_inherits_existing_palette_without_restyling_other_cards(self):
        self.original = config()
        self.original["views"][0][style.STYLE_KEY] = EVIL
        self.components = [
            {"id": "card_mod", "label": "card-mod", "types": [], "guidance": "Static CSS only"}
        ]
        style.paint(self.original, card_mod=True)
        before = deepcopy(self.original["views"][0]["sections"][0]["cards"][0])
        self.provider.design.side_effect = [
            {
                "mode": "design",
                "tasks": [
                    {
                        "id": "temperature",
                        "tool": "add_card",
                        "target": "s1",
                        "instruction": "Add temperature.",
                    }
                ],
            },
            {"card": {"type": "tile", "entity": "sensor.office_temperature"}},
            EXPLAIN,
        ]
        result = await self.run_design()
        cards = result["config"]["views"][0]["sections"][0]["cards"]
        self.assertEqual(cards[0], before)
        self.assertIn("#ff7a18", cards[1]["card_mod"]["style"])
