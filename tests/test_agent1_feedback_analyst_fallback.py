from __future__ import annotations

import os

import pytest

# Avoid importing global settings during test collection (Settings requires PFL_DATABASE_URL).
os.environ.setdefault("PFL_DATABASE_URL", "sqlite+pysqlite:///:memory:")

from pfl.pipeline.agent1_feedback_analyst import _fallback_analyze  # noqa: E402
from pfl.schemas import Intent, Sentiment, Severity, Source  # noqa: E402


@pytest.mark.parametrize(
    "text,expected_intent,expected_sentiment,expected_severity,expected_theme",
    [
        (
            "App crashes on login - urgent",
            Intent.bug,
            Sentiment.neutral,
            Severity.critical,
            "Auth",
        ),
        (
            "Love the app, awesome performance",
            Intent.praise,
            Sentiment.positive,
            Severity.low,
            "Performance",
        ),
        (
            "Please add a feature to export invoices (billing)",
            Intent.feature_request,
            Sentiment.neutral,
            Severity.low,
            "Billing",
        ),
    ],
)
def test_fallback_analyze_classifies_reasonably(
    text: str,
    expected_intent: Intent,
    expected_sentiment: Sentiment,
    expected_severity: Severity,
    expected_theme: str,
):
    item = _fallback_analyze(text, source=Source.trustpilot, source_ref="ref-1")

    assert item.cleaned_text == text
    assert item.intent == expected_intent
    assert item.sentiment == expected_sentiment
    assert item.severity == expected_severity
    assert item.theme == expected_theme
    assert isinstance(item.summary, str) and item.summary
    assert isinstance(item.key_points, list)
