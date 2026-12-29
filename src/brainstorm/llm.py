"""mlx-lm wrapper. Loads model once, exposes chat() for all four LLM passes."""
from __future__ import annotations
from typing import Any

from brainstorm.config import SummarizationConfig
from brainstorm.errors import LLMError
from brainstorm.progress import Progress


class LLM:
    """Wraps a loaded mlx-lm model + tokenizer + sampler. Single instance per run."""

    def __init__(self, config: SummarizationConfig, progress: Progress | None = None):
        self.config = config
        self.progress = progress
        self._model: Any = None
        self._tokenizer: Any = None
        self._sampler: Any = None

    def load(self) -> None:
        if self._model is not None:
            return
        if self.progress:
            self.progress.stage("load_llm", model=self.config.model)
        try:
            from mlx_lm import load
            from mlx_lm.sample_utils import make_sampler
        except ImportError as e:
            raise LLMError(
                code="mlx_lm_missing",
                user_message="mlx-lm is not installed.",
                next_action="Install with: pip install 'mlx-lm>=0.20'",
            ) from e

        try:
            self._model, self._tokenizer = load(self.config.model)
        except Exception as e:
            raise LLMError(
                code="model_load_failed",
                user_message=f"Couldn't load {self.config.model}.",
                next_action="First-run downloads ~5 GB. Check disk + network for the initial download, "
                            "then it's cached.",
            ) from e

        self._sampler = make_sampler(temp=self.config.temperature, top_p=self.config.top_p)
        if self.progress:
            self.progress.done()

    def count_tokens(self, text: str) -> int:
        if self._tokenizer is None:
            self.load()
        return len(self._tokenizer.encode(text))

    def chat(self, system: str, user: str, max_tokens: int = 4096) -> str:
        if self._model is None:
            self.load()
        from mlx_lm import generate
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        # Qwen3 supports enable_thinking; suppress reasoning tokens for clean output
        try:
            prompt = self._tokenizer.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=False,
                enable_thinking=False,
            )
        except TypeError:
            prompt = self._tokenizer.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=False,
            )
        try:
            return generate(
                self._model, self._tokenizer, prompt=prompt,
                max_tokens=max_tokens, sampler=self._sampler, verbose=False,
            )
        except Exception as e:
            raise LLMError(
                code="generation_failed",
                user_message=f"LLM generation failed: {e}",
                next_action="Check memory pressure (other apps) and try again.",
            ) from e
