"""Judges of the result of the sandbox-marked tests (TST-62, task S0-T11).

Pure functions over the text of the JUnit file that pytest writes for
``ci_sandbox prove``; nothing here starts a program or reads a file. The proof
names its test cases: every case of ``REQUIRED`` must be reported exactly once
and passed, and no other case may be reported. A number of passed tests alone
would accept unrelated tests that carry the marker in place of required ones.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Sequence

# pytest writes the class name of a unittest case as the dotted path of its
# module below the root folder, then the class (observed with pytest 9.2.0).
MODULE_PREFIX = "scripts.tests."
# The marker modules, their classes and test methods; test_sandbox_prove.py
# compares this table with the methods that the marker modules really hold.
REQUIRED = {
    "test_sandbox_sentinel.SentinelRules": (
        "test_both_profiles_block_read_and_network",
        "test_repository_secrets_are_not_mounted",
        "test_planted_leaks_are_seen",
        "test_network_attempts_table",
        "test_scenario_and_staging_mounts",
        "test_profiles_and_check_commands_ignore_calibration_sentinels",
        "test_world_step_arguments_and_environment_hide_the_set",
    ),
    "test_sandbox_mounts.MountRules": (
        "test_filesystem_modes_in_both_profiles",
        "test_environment_names_and_values",
        "test_hostile_surroundings_do_not_reach_the_sandbox",
        "test_exit_statuses_and_setup_failure",
        "test_timeout_kills_the_process_group",
        "test_timeout_with_a_stalled_supervisor_is_bounded",
        "test_die_with_parent",
        "test_driver_killed_while_a_layer_is_unarmed",
        "test_driver_killed_at_the_first_sandbox_process",
        "test_check_commands_have_teeth",
        "test_swapped_source_is_not_mounted",
        "test_member_faults_on_the_open_descriptor",
        "test_link_swapped_between_name_check_and_open",
        "test_admitted_member_is_read_only_and_lists_only_admitted_names",
        "test_step_one_sees_the_declaration_alone_and_cannot_write_the_vault",
        "test_declaration_changed_between_steps_is_digest",
        "test_exchanged_name_after_open_still_reads_the_admitted_object",
        "test_gender_table_undeclared_absent_and_unreadable",
        "test_each_wrong_form_of_an_answer_is_refused",
        "test_step_output_streams_are_thrown_away",
        "test_absent_declaration_and_absent_first_table",
    ),
    "test_sandbox_mounts.WorldDoorFaults": (
        "test_c3_declared_salary_spread_absent_is_member",
        "test_f1_step_output_stays_out_of_every_error_place",
        "test_f4_a_permitted_name_with_passed_twice_is_read",
        "test_f4_two_answers_and_a_tail_are_refused_in_both_steps",
    ),
    "test_sandbox_loading.LoadingRules": (
        "test_load_offline_read_only_in_both_profiles",
        "test_signature_check_stays_on",
        "test_empty_folder_and_read_only_install",
        "test_automatic_loading_is_off",
        "test_namespace_creation_refused_is_reported",
        "test_extension_files_are_the_checked_objects",
    ),
}
# Marked test functions of ``scripts/tests``, by module: the parameter names of each
# function, in brackets as pytest reports them; empty for a function without any.
REQUIRED_FUNCTIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "test_world_steps": {
        "test_declare_entry_point": (),
        "test_confirm_entry_point": (),
        "test_only_one_plain_closed_word_of_an_error_is_answered": (
            "declare-list",
            "declare-other_text",
            "declare-two_words",
            "declare-unknown_word",
            "declare-no_word",
            "confirm-list",
            "confirm-other_text",
            "confirm-two_words",
            "confirm-unknown_word",
            "confirm-no_word",
        ),
        "test_good_set": (),
        "test_undated_words": (),
        "test_the_signed_words_of_the_repository_pass": (),
        "test_gender_not_drawn": (
            "False",
            "True",
        ),
        "test_mix_refusals": (
            "total-unmapped_category",
            "subtotal-unmapped_category",
            "rest-unmapped_category",
            "unknown-unmapped_category",
            "overlap-unmapped_category",
            "no_qatari-unmapped_category",
            "two_qatari-unmapped_category",
            "below-FIT_OUT_OF_TOLERANCE",
            "above-FIT_OUT_OF_TOLERANCE",
            "duplicate-one_row_per_cell",
            "dimension-unmapped_category",
            "row_period-mismatched_period",
        ),
        "test_exact_tolerance": (
            "58",
            "62",
        ),
        "test_missing_metadata": (
            "period",
            "population",
        ),
        "test_first_shape": (
            "[]-declared_format_shape",
            "{}-declared_format_shape",
            "{-declared_format_shape",
        ),
        "test_missing_digest": (),
        "test_member_digest": (),
        "test_declaration_digest": (),
        "test_first_cannot_open_a_table": (),
        "test_observed_grant_before_table_open": (
            "missing",
            "extra",
        ),
        "test_public_files_are_read_only_and_private_shadow_hidden": (),
        "test_unknown_failure_is_silent": (
            "unknown_code",
            "other_class",
        ),
        "test_second_codes_not_admitted_for_first": (),
        "test_grid_is_read_from_the_cache_and_no_other_place_opens": (),
        "test_scratch_stays_empty": (),
        "test_observed_public_places": (
            "missing",
            "extra",
            "extra_real_file",
        ),
        "test_mix_must_be_declared": (),
        "test_a_step_is_not_started_on_an_exchanged_folder": (
            "1",
            "2",
        ),
    },
    "test_register_places": {
        "test_real_listing_and_erofs": (
            "bundle",
            "snapshot",
        ),
        "test_swapped_source_is_not_mounted": (),
        "test_world_steps_first_has_nothing_second_has_complete_set": (),
        "test_snapshot_later_step_only_snapshot_and_private_digest": (),
        "test_later_step_refuses_writable_snapshot_parent": (),
        "test_inside_load_bundle_faults": (
            "none-passed",
            "manifest-register_bundle_pin",
            "table-register_bundle_table",
            "missing_cell-frame_hash_mismatch",
            "changed_cell-frame_hash_mismatch",
            "extra_cell-frame_hash_mismatch",
        ),
    },
}
# Marked test functions outside ``scripts/tests``, by the full dotted path of
# their module; test_sandbox_prove.py compares it with every tracked test file.
REQUIRED_ELSEWHERE = {
    "custodian.tests.test_mobility_cache_admission": (
        "test_cached_weather_uses_allowed_read_only_sandbox",
    ),
}
PASSED, FAILED, SKIPPED = "passed", "failed", "skipped"
Case = tuple[str, str, str]


def required_cases() -> frozenset[tuple[str, str]]:
    """Return the required test cases as ``(class name, test name)`` pairs."""
    methods = {
        (MODULE_PREFIX + owner, name)
        for owner, names in REQUIRED.items()
        for name in names
    }
    functions = {
        (MODULE_PREFIX + module, name + suffix)
        for module, cases in REQUIRED_FUNCTIONS.items()
        for name, given in cases.items()
        for suffix in ([f"[{case}]" for case in given] or [""])
    }
    elsewhere = {
        (owner, name) for owner, names in REQUIRED_ELSEWHERE.items() for name in names
    }
    return frozenset(methods | functions | elsewhere)


def read_cases(text: str) -> list[Case]:
    """Read the test cases of the one test suite of a JUnit file.

    Returns:
        ``(class name, test name, status)`` per ``testcase`` element, in file
        order; the status is ``failed`` when the case has a ``failure`` or
        ``error`` child, else ``skipped`` when it has a ``skipped`` child, else
        ``passed``.

    Raises:
        ValueError: The text is not well-formed XML, holds not exactly one
            ``testsuite``, or a case lacks its class name or name.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError("result file is not well-formed XML") from error
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if len(suites) != 1:
        raise ValueError("result file does not hold exactly one testsuite")
    cases = []
    for case in suites[0].iter("testcase"):
        owner, name = case.get("classname"), case.get("name")
        if not owner or not name:
            raise ValueError("a testcase has no classname or no name")
        tags = {child.tag for child in case}
        status = (
            FAILED
            if tags & {"failure", "error"}
            else SKIPPED
            if "skipped" in tags
            else PASSED
        )
        cases.append((owner, name, status))
    return cases


def case_problems(cases: Sequence[Case], exit_status: int) -> list[str]:
    """List the reasons the test cases do not count as proof.

    Args:
        cases: The cases of ``read_cases``.
        exit_status: Exit status of pytest.

    Returns:
        ``FAIL`` lines; empty when every required case was reported exactly
        once and passed, no other case was reported, and pytest exited 0.
    """
    if not cases:
        return ["FAIL sandbox-tests: no sandbox test ran"]
    required = required_cases()
    seen = Counter((owner, name) for owner, name, _ in cases)
    lines = [
        f"FAIL sandbox-tests: required test case missing: {owner}::{name}"
        for owner, name in sorted(required - seen.keys())
    ]
    lines += [
        f"FAIL sandbox-tests: test case not in the required list: {owner}::{name}"
        for owner, name in sorted(seen.keys() - required)
    ]
    lines += [
        f"FAIL sandbox-tests: test case reported {count} times: {owner}::{name}"
        for (owner, name), count in sorted(seen.items())
        if count > 1
    ]
    lines += [
        f"FAIL sandbox-tests: {status} (a sandbox test must pass and is never "
        f"skipped): {owner}::{name}"
        for owner, name, status in sorted(cases)
        if status != PASSED
    ]
    failed = sum(1 for case in cases if case[2] == FAILED)
    if (exit_status == 0) != (failed == 0):
        lines.append(
            f"FAIL sandbox-tests: exit status {exit_status} disagrees with "
            f"{failed} failed test cases"
        )
    return lines
