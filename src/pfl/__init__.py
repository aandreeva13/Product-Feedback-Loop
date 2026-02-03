"""Product Feedback Loop (PFL).

Pipeline:
- Collect reviews from multiple sources
- Analyze (LLM) into intents/sentiment/severity + themes
- Prioritize themes
- Generate user stories
- Simulate Jira ticket creation
- Simulate Slack-style notifications
"""

__all__ = ["__version__"]

__version__ = "0.1.0"
