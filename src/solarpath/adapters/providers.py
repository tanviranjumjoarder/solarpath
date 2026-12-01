"""Explicit provider selection: never switch credentials or models after a failure."""
from . import claude, gemini, openai_compat


def selected(provider: str):
    if provider == "anthropic":
        return claude.DEFAULT_MODEL, "ANTHROPIC_API_KEY", claude.price_known, (
            claude.ClaudeExtractor, claude.ClaudeSlotChecker, claude.ClaudeExplainer)
    if provider == "gemini":
        return gemini.DEFAULT_MODEL, "GEMINI_API_KEY", gemini.price_known, (
            gemini.GeminiExtractor, gemini.GeminiSlotChecker, gemini.GeminiExplainer)
    if provider == "openai":  # any OpenAI-compatible endpoint, including local servers (SOLARPATH_AI_BASE_URL)
        return openai_compat.DEFAULT_MODEL, openai_compat.KEY_NAME, openai_compat.price_known, (
            openai_compat.OpenAIExtractor, openai_compat.OpenAISlotChecker, openai_compat.OpenAIExplainer)
    raise ValueError("SOLARPATH_AI_PROVIDER must be anthropic, gemini or openai")
