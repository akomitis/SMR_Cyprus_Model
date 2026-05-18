from src.scenario_presets import CORE_THESIS_SCENARIOS, SCENARIO_CATEGORIES, SCENARIO_PRESETS, validate_preset_integrity


def test_all_scenario_presets_have_required_fields() -> None:
    assert validate_preset_integrity() == []


def test_all_category_scenario_keys_exist() -> None:
    for category in SCENARIO_CATEGORIES.values():
        for scenario_key in category["scenario_keys"]:
            assert scenario_key in SCENARIO_PRESETS


def test_core_thesis_scenarios_exist() -> None:
    for scenario_key in CORE_THESIS_SCENARIOS:
        assert scenario_key in SCENARIO_PRESETS


def test_no_duplicate_scenario_ids() -> None:
    ids = [preset["id"] for preset in SCENARIO_PRESETS.values()]
    assert len(ids) == len(set(ids))


def test_custom_scenario_exists_and_is_editable() -> None:
    custom = SCENARIO_PRESETS["CUSTOM_USER_DEFINED"]
    assert custom["assumption_lock_state"] == "editable"


def test_all_predefined_scenarios_are_locked() -> None:
    for key, preset in SCENARIO_PRESETS.items():
        if key == "CUSTOM_USER_DEFINED":
            continue
        assert preset["assumption_lock_state"] == "locked"
