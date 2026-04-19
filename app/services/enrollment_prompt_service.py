"""Prompt catalog access and validation for scripted enrollment."""

from dataclasses import dataclass

from app.data.enrollment_prompts import ENROLLMENT_PROMPTS, PROMPT_PACKS, EnrollmentPromptDefinition


@dataclass(frozen=True, slots=True)
class PromptPackSummary:
    pack_id: str
    title: str
    description: str
    prompt_count: int
    template_count: int


class EnrollmentPromptService:
    """Read-only access to the scripted enrollment prompt catalog."""

    def list_packs(self) -> list[PromptPackSummary]:
        summaries: list[PromptPackSummary] = []
        for pack in PROMPT_PACKS:
            prompts = [prompt for prompt in ENROLLMENT_PROMPTS if prompt.pack_id == pack.pack_id]
            summaries.append(
                PromptPackSummary(
                    pack_id=pack.pack_id,
                    title=pack.title,
                    description=pack.description,
                    prompt_count=len(prompts),
                    template_count=sum(1 for prompt in prompts if prompt.is_template),
                )
            )
        return summaries

    def list_prompts(
        self,
        *,
        pack_id: str | None = None,
        include_templates: bool = False,
        exclude_prompt_ids: set[str] | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[EnrollmentPromptDefinition]:
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if limit <= 0:
            raise ValueError("limit must be positive")

        prompts = list(ENROLLMENT_PROMPTS)
        if pack_id is not None:
            if not any(pack.pack_id == pack_id for pack in PROMPT_PACKS):
                raise ValueError("Unknown prompt pack")
            prompts = [prompt for prompt in prompts if prompt.pack_id == pack_id]
        if not include_templates:
            prompts = [prompt for prompt in prompts if not prompt.is_template]
        if exclude_prompt_ids:
            prompts = [prompt for prompt in prompts if prompt.prompt_id not in exclude_prompt_ids]
        return prompts[offset : offset + limit]

    def get_prompt(self, prompt_id: str) -> EnrollmentPromptDefinition | None:
        for prompt in ENROLLMENT_PROMPTS:
            if prompt.prompt_id == prompt_id:
                return prompt
        return None

    def resolve_prompt_text(self, prompt_id: str, prompt_text: str | None = None) -> str:
        prompt = self.get_prompt(prompt_id)
        if prompt is None:
            raise ValueError("Unknown enrollment prompt")

        provided_text = prompt_text.strip() if prompt_text else None
        if prompt.is_template:
            if not provided_text:
                raise ValueError("Template prompts require rendered prompt_text")
            return provided_text

        if provided_text and provided_text != prompt.text:
            raise ValueError("Submitted prompt_text does not match the selected prompt")
        return prompt.text
