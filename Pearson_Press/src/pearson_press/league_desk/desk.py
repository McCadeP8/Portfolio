"""The overnight league desk run: plan today's story, write it with Claude, fact-check it, store it.

``pearson-press league-desk`` runs this once a night (GitHub Actions, after the SBC data
refresh). ``--dry-run`` prints the plan and the fact sheet without calling Claude.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from pearson_press.editorial.fact_check import check_story, numbers_in
from pearson_press.league_desk import planner
from pearson_press.league_desk.facts import PROJECT, SBC_ROOT, LeagueFacts, load, team_info
from pearson_press.league_desk.store import LEDGER, STORE, ArticleStore, slug
from pearson_press.writing.costs import Ledger, usage_from_response

CONFIG = PROJECT / "config" / "league_desk.yaml"
KICKERS = {"power_rankings": "Power Rankings", "period_recap": "Period Recap", "team_spotlight": "Team Spotlight",
           "playoff_race": "Playoff Race", "awards_watch": "Awards Watch", "ist": "In-Season Tournament",
           "playoffs": "SBCFBL Playoffs", "trade": "Trade Grades"}
WORDS = {"power_rankings": (800, 1100)}
DEFAULT_WORDS = (500, 800)
MIN_PARAGRAPHS = 4
MAX_DROPPED_SHARE = 0.3  # a story that loses more than this to the fact check does not run

SYSTEM = """You write for the SBC League Desk, the newsroom of the SBCFBL, a 30-team head-to-head fantasy
basketball league. Your readers are the league's managers: they know the league, the teams and the
NBA players on their rosters, and they read the league site and the Pearson Press newspaper. Teams are
fantasy franchises named for a city and a nickname (the Lansing Lugnuts are "Lansing" for short).

You are writing as a columnist with a set voice (given below). Write with a point of view: what is real,
what is a mirage, who is under pressure, what to watch next. Opinion is welcome, framed as opinion and
grounded in the facts. Be fair to all 30 teams; needle teams, never the people who run them.

Accuracy rules (a fact checker deletes any paragraph that breaks them, and a story that loses too many
paragraphs does not run):
- Use only facts in the data provided. Never invent quotes, injuries, trades, history, records, streaks,
  or anything else not in the data. You have no quotes; do not write any.
- Every number you print must appear in the data exactly as given. Do not compute new numbers (no sums,
  differences or percentages of your own); say 'more than double' or 'nearly half' instead.
- Players are named exactly as in the data, and only for the teams the data lists them with.
- The current period may still be in progress; only finished periods have results.

Form:
- Plain text. Paragraphs of 1-3 sentences, most important first. No headings, lists, markdown or emoji
  (power rankings: one paragraph per team, starting with its rank, e.g. "1. Lansing Lugnuts (26-2): ...").
- Headline: present tense, under 12 words, with a point of view. Deck: one sentence. Kicker: 1-3 words.
- 'teams': the keys (city names, e.g. "Lansing") of the one to three teams the story is most about,
  most important first; empty for a league-wide story."""

SCHEMA = {
    "type": "object",
    "properties": {
        "kicker": {"type": "string"},
        "headline": {"type": "string"},
        "deck": {"type": "string"},
        "paragraphs": {"type": "array", "items": {"type": "string"}},
        "teams": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["kicker", "headline", "deck", "paragraphs", "teams"],
    "additionalProperties": False,
}


def load_env(project: Path = PROJECT) -> None:
    """KEY=value lines from Pearson_Press/.env (local runs; Actions passes secrets as env)."""

    env_file = project / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def settings(cfg: dict[str, Any]) -> planner.Settings:
    return planner.Settings(int(cfg.get("monthly_target", 10)), int(cfg.get("monthly_max", 12)),
                            int(cfg.get("cadence_days", 3)))


def budget(cfg: dict[str, Any]) -> float:
    try:
        return float(os.environ.get("LEAGUE_DESK_MONTHLY_BUDGET", cfg.get("monthly_budget", 5.0)))
    except ValueError:
        return float(cfg.get("monthly_budget", 5.0))


def persona_for(story_type: str, cfg: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    for key, persona in cfg["personas"].items():
        if story_type in persona.get("types", []):
            return key, persona
    key = next(iter(cfg["personas"]))
    return key, cfg["personas"][key]


def _spotlighted(store: ArticleStore, year: int) -> list[str]:
    teams = team_info()
    done = []
    for article in store.all():
        if article.get("type") == "team_spotlight" and str(year) in article.get("event_key", ""):
            done += [f"{key} {teams[key]['nickname']}" for key in article.get("teams", [])[:1] if key in teams]
    return done


def today_plan(facts: LeagueFacts, store: ArticleStore, cfg: dict[str, Any], *,
               force: str = "") -> planner.Plan | None:
    events, routine = planner.triggers(facts), planner.routine_options(facts)
    if force:
        options = [p for p in events + routine if p.type == force]
        if not options:
            return None
        return replace(options[0], reason=f"forced: --type {force}")
    return planner.plan(facts.today, events, routine, store.history(), settings(cfg))


def run(today: date | None = None, *, dry_run: bool = False, force: str = "", root: Path = SBC_ROOT,
        store_path: Path = STORE, ledger_path: Path = LEDGER, log: Callable[[str], None] = print) -> dict | None:
    """Write today's article if one is due. Returns the stored article, or None."""

    today = today or date.today()
    cfg = config()
    store = ArticleStore(store_path)
    with tempfile.TemporaryDirectory() as cache:
        facts = load(today, root, trades_cache=Path(cache), recent_articles=store.recent_headlines())
    facts.spotlighted = _spotlighted(store, facts.year)
    plan = today_plan(facts, store, cfg, force=force)
    month = sum(1 for h in store.history() if h["date"][:7] == today.isoformat()[:7])
    log(f"League desk {today}: {facts.phase}, last finished period {facts.last_period}, "
        f"{month} of {cfg.get('monthly_target', 10)} articles this month")
    if plan is None:
        log("Nothing due today.")
        return None
    persona_key, persona = persona_for(plan.type, cfg)
    model = cfg["models"]["big_event" if plan.big else "routine"]
    log(f"Plan: {plan.type} ({plan.reason})\n  key: {plan.key}\n  writer: {persona['name']}, "
        f"{persona['title']}\n  model: {model}\n  brief: {plan.brief}")
    if dry_run:
        log("\nFact sheet:\n" + json.dumps(facts.sheet, indent=1, ensure_ascii=False))
        return None

    ledger = Ledger(ledger_path)
    spent, cap = ledger.month_to_date(today), budget(cfg)
    if spent >= cap:
        log(f"Skipped: monthly budget reached (${spent:.2f} of ${cap:.2f}).")
        return None
    payload, cost = write(plan, persona, model, facts, ledger, log=log)
    if payload is None:
        return None
    article = finish(payload, plan, persona_key, persona, model, cost, facts, log=log)
    if article is None:
        return None
    store.add(article)
    log(f"Stored: {article['headline']} ({len(article['paragraphs'])} paragraphs) -> {store.path}")
    return article


def request_text(plan: planner.Plan, persona: dict[str, Any], facts: LeagueFacts) -> str:
    low, high = WORDS.get(plan.type, DEFAULT_WORDS)
    return (f"Your byline: {persona['name']}, {persona['title']}.\nYour voice: {persona['voice']}\n\n"
            f"Assignment ({KICKERS.get(plan.type, plan.type)}): {plan.brief}\n"
            f"Length: {low}-{high} words.\n"
            "Do not repeat the angle of the recent league desk articles listed in the facts.\n\n"
            f"Facts:\n{json.dumps(facts.sheet, separators=(',', ':'), ensure_ascii=False)}")


def write(plan: planner.Plan, persona: dict[str, Any], model: str, facts: LeagueFacts, ledger: Ledger, *,
          log: Callable[[str], None] = print) -> tuple[dict | None, float]:
    try:
        import anthropic
    except ImportError:
        log("Skipped: the anthropic package is not installed.")
        return None, 0.0
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        log("Skipped: no ANTHROPIC_API_KEY.")
        return None, 0.0
    workspace = os.environ.get("ANTHROPIC_WORKSPACE_ID", "").strip()
    client = anthropic.Anthropic(default_headers={"anthropic-workspace-id": workspace} if workspace else None)
    effort = "medium" if plan.big else "low"
    try:
        with client.beta.messages.stream(
                model=model, max_tokens=16000, system=SYSTEM,
                messages=[{"role": "user", "content": request_text(plan, persona, facts)}],
                output_config={"effort": effort, "format": {"type": "json_schema", "schema": SCHEMA}},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default") as stream:
            response = stream.get_final_message()
    except anthropic.APIError as exc:
        log(f"Writing failed: {type(exc).__name__}: {str(getattr(exc, 'message', exc))[:300]}")
        return None, 0.0
    usage = usage_from_response(response)
    ledger.record(facts.today, usage)
    log(f"Cost ({usage.model or model}): {usage.summary()} (month to date "
        f"${ledger.month_to_date(facts.today):.2f})")
    if response.stop_reason == "refusal":
        log("Writing declined.")
        return None, usage.cost
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    text = text[text.find("{"):text.rfind("}") + 1] if "{" in text else text
    try:
        return json.loads(text), usage.cost
    except json.JSONDecodeError:
        log("Writing failed: the response was not valid JSON.")
        return None, usage.cost


def finish(payload: dict[str, Any], plan: planner.Plan, persona_key: str, persona: dict[str, Any], model: str,
           cost: float, facts: LeagueFacts, *, log: Callable[[str], None] = print) -> dict | None:
    """Fact-check the written story and shape it for the store. None when it should not run."""

    paragraphs = tuple(p.strip() for p in payload.get("paragraphs", []) if p.strip())
    checked = check_story(paragraphs, numbers_in(facts.sheet), facts.today)
    if checked.dropped:
        log(f"Fact check dropped {len(checked.dropped)} of {len(paragraphs)} paragraphs:")
        for paragraph in checked.dropped:
            log(f"  - {paragraph[:160]}")
    if len(checked.paragraphs) < MIN_PARAGRAPHS or len(checked.dropped) > MAX_DROPPED_SHARE * len(paragraphs):
        log("Not stored: too much of the story failed the fact check.")
        return None
    names = team_info()
    teams = [t for t in payload.get("teams", []) if t in names][:3]
    headline = payload["headline"].strip()
    return {
        "id": f"{facts.today.isoformat()}-{slug(headline)}",
        "date": facts.today.isoformat(),
        "type": plan.type,
        "event_key": plan.key,
        "author": persona["name"],
        "byline": f"{persona['name']}, {persona['title']}",
        "persona": persona_key,
        "kicker": payload.get("kicker", "").strip() or KICKERS.get(plan.type, ""),
        "headline": headline,
        "deck": payload.get("deck", "").strip(),
        "paragraphs": list(checked.paragraphs),
        "teams": teams,
        "model": model,
        "cost_usd": round(cost, 4),
        "status": "published",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
