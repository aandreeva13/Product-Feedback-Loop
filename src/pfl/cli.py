from __future__ import annotations

import asyncio

import typer
from rich import print

from pfl.config import settings
from pfl.connectors.apple_app_store import AppleAppStoreConnector
from pfl.connectors.google_play import GooglePlayConnector
from pfl.connectors.tavily_client import TavilyClient
from pfl.connectors.trustpilot import TrustpilotConnector
from pfl.connectors.tripadvisor import TripadvisorConnector
from pfl.pipeline.collector import Collector
from pfl.pipeline.feedbackloop_run import run_feedbackloop_sync
from pfl.pipeline.sim_persistence import SimPersistence
from pfl.schemas import Source

app = typer.Typer(no_args_is_help=True)


@app.command()
def collect(source: Source, target: str, limit: int = 25):
    """Collect feedback from a source and persist it.

    Examples:
      python -m pfl.cli collect trustpilot "mycompany" --limit 10
    """

    async def _run():
        if not settings.tavily_api_key:
            raise typer.BadParameter("PFL_TAVILY_API_KEY must be set for web sources")

        tavily = TavilyClient(api_key=settings.tavily_api_key)
        if source == Source.trustpilot:
            connector = TrustpilotConnector(tavily)
        elif source == Source.tripadvisor:
            connector = TripadvisorConnector(tavily)
        elif source == Source.google_play:
            connector = GooglePlayConnector(tavily=tavily)
        elif source == Source.apple_app_store:
            connector = AppleAppStoreConnector(tavily=tavily)
        else:
            raise typer.BadParameter(f"Unsupported source: {source}")

        collector = Collector(settings=settings, connector=connector)
        reviews = await collector.run(target=target, limit=limit)
        print({"source": source.value, "target": target, "persisted": len(reviews)})

    asyncio.run(_run())


@app.command()
def run(
    source: str = "trustpilot",
    target: str = "smoke",
    item_limit: int = 50,
    top_themes: int = 5,
    use_llm: bool = False,
):
    """Run the full feedback loop (agents 0→5) end-to-end.

    Creates a run row, executes Agent 0→5, then prints a concise summary.

    Example:
      python -m pfl.cli run --source trustpilot --target "<url or query>" --item-limit 50 --top-themes 5 --use-llm
    """

    result = run_feedbackloop_sync(
        settings=settings,
        source=source,
        target=target,
        item_limit=item_limit,
        use_llm=use_llm,
        top_themes=top_themes,
    )

    run_id = result.get("run_id")
    collect_stats = result.get("collect") or {}

    print(
        {
            "run_id": run_id,
            "raw_reviews_inserted": collect_stats.get("inserted"),
            "analyzed_items_inserted": result.get("analyzed_items_inserted"),
            "prioritized_themes_count": len(result.get("prioritized_themes") or []),
            "user_stories_inserted": result.get("user_stories_inserted"),
            "jira_sim_results_inserted": result.get("jira_sim_results_inserted"),
            "notification_sim_results_inserted": result.get("notification_sim_results_inserted"),
            "where_to_look": {
                "runs": f"runs.id={run_id}",
                "raw_reviews": f"raw_reviews.run_id={run_id}",
                "analyzed_items": f"analyzed_items.run_id={run_id}",
                "prioritized_themes": f"prioritized_themes.run_id={run_id}",
                "user_stories": f"user_stories.run_id={run_id}",
                "jira_sim_results": f"jira_sim_results.run_id={run_id}",
                "notification_sim_results": f"notification_sim_results.run_id={run_id}",
            },
        }
    )


@app.command()
def sim_persist_test(run_id: int = 999999, theme: str = "test-theme"):
    """Minimal smoke test: write 1 row into each sim table under a run_id.

    Example:
      python -m pfl.cli sim-persist-test --run-id 123
    """

    sp = SimPersistence(settings=settings)

    jira_id = sp.write_jira_sim_result(
        run_id=run_id,
        theme=theme,
        issue_key=f"SIM-{run_id}",
        payload={"note": "smoke-test"},
    )
    notif_id = sp.write_notification_sim_result(
        run_id=run_id,
        critical_alert_preview="critical alert preview",
        run_summary_preview="run summary preview",
        payload={"note": "smoke-test"},
    )

    print({"run_id": run_id, "jira_sim_results.id": jira_id, "notification_sim_results.id": notif_id})


if __name__ == "__main__":
    app()
