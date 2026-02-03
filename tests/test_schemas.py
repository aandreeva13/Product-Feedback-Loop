from pfl.schemas import Intent, Severity, Sentiment, Source


def test_enums_have_expected_values():
    assert Source.trustpilot.value == "trustpilot"
    assert Intent.bug.value == "Bug"
    assert Sentiment.negative.value == "Negative"
    assert Severity.critical.value == "CRITICAL"
