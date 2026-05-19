"""Tests for the request classifier."""

import pytest

from router.classifier import classify_request, Route


class TestTranslationRouting:
    def test_english_translate_keyword(self):
        msgs = [{"role": "user", "content": "Translate this to English: Halo apa kabar?"}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO

    def test_indonesian_translate_keyword(self):
        msgs = [{"role": "user", "content": "Terjemahkan ke bahasa Inggris: Selamat pagi"}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO

    def test_translator_system_prompt(self):
        msgs = [
            {"role": "system", "content": "You are a translator. Translate the user's text to English."},
            {"role": "user", "content": "Halo sayang"},
        ]
        result = classify_request(msgs)
        assert result.route == Route.MIMO


class TestSummarizationRouting:
    def test_summarize_keyword(self):
        msgs = [{"role": "user", "content": "Summarize this article: ...long text..."}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO

    def test_indonesian_summarize(self):
        msgs = [{"role": "user", "content": "Ringkas dokumen ini dalam 5 poin"}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO

    def test_rangkum_keyword(self):
        msgs = [{"role": "user", "content": "Rangkumkan log error dari server"}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO


class TestPremiumRouting:
    def test_code_writing(self):
        msgs = [{"role": "user", "content": "Write a function to parse CSV files in Python"}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM

    def test_debugging(self):
        msgs = [{"role": "user", "content": "Debug this error: TypeError: cannot read property of undefined"}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM

    def test_analysis(self):
        msgs = [{"role": "user", "content": "Analyze this code and explain why it's slow"}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM

    def test_architecture(self):
        msgs = [{"role": "user", "content": "Design a microservices architecture for an e-commerce platform"}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM


class TestExplicitOverride:
    def test_model_mimo(self):
        msgs = [{"role": "user", "content": "anything"}]
        result = classify_request(msgs, model="mimo")
        assert result.route == Route.MIMO
        assert result.confidence == 1.0

    def test_model_premium(self):
        msgs = [{"role": "user", "content": "anything"}]
        result = classify_request(msgs, model="premium")
        assert result.route == Route.PREMIUM
        assert result.confidence == 1.0

    def test_model_mimo_prefix(self):
        msgs = [{"role": "user", "content": "anything"}]
        result = classify_request(msgs, model="mimo-v2.5-instruct")
        assert result.route == Route.MIMO


class TestEdgeCases:
    def test_multimodal_goes_premium(self):
        msgs = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "..."}}]}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM

    def test_empty_messages(self):
        result = classify_request([])
        assert result.route == Route.PREMIUM  # safe default

    def test_short_simple_question(self):
        msgs = [{"role": "user", "content": "What is HTTP?"}]
        result = classify_request(msgs)
        assert result.route == Route.MIMO  # short Q&A

    def test_default_route_for_ambiguous(self):
        msgs = [{"role": "user", "content": "Help me with this project please, I need some guidance on how to proceed with the implementation of the new feature that we discussed yesterday in the meeting."}]
        result = classify_request(msgs)
        assert result.route == Route.PREMIUM  # ambiguous defaults to premium
