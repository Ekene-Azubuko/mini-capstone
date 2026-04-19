from app.services.enrollment_prompt_service import EnrollmentPromptService


def test_list_prompts_filters_pack_and_limit() -> None:
    service = EnrollmentPromptService()

    prompts = service.list_prompts(pack_id="assistant_command", limit=3)

    assert len(prompts) == 3
    assert all(prompt.pack_id == "assistant_command" for prompt in prompts)


def test_resolve_prompt_text_uses_catalog_text_for_fixed_prompt() -> None:
    service = EnrollmentPromptService()

    resolved = service.resolve_prompt_text("core-001")

    assert resolved == "The red lamp is on by the front door."


def test_resolve_prompt_text_rejects_mismatched_fixed_prompt() -> None:
    service = EnrollmentPromptService()

    try:
        service.resolve_prompt_text("core-001", "This text does not match.")
    except ValueError as exc:
        assert str(exc) == "Submitted prompt_text does not match the selected prompt"
    else:  # pragma: no cover
        raise AssertionError("Expected prompt mismatch to raise ValueError")


def test_template_prompt_requires_rendered_text() -> None:
    service = EnrollmentPromptService()

    try:
        service.resolve_prompt_text("tmpl-121")
    except ValueError as exc:
        assert str(exc) == "Template prompts require rendered prompt_text"
    else:  # pragma: no cover
        raise AssertionError("Expected template prompt to require prompt_text")


def test_list_prompts_excludes_prompt_ids() -> None:
    service = EnrollmentPromptService()

    prompts = service.list_prompts(
        pack_id="assistant_command",
        exclude_prompt_ids={"cmd-031", "cmd-032"},
        limit=5,
    )

    assert all(prompt.prompt_id not in {"cmd-031", "cmd-032"} for prompt in prompts)

