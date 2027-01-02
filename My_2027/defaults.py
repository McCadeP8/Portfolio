"""Starter goals. They seed the store once; after that, edit them inside the app."""

AREAS = ["Self-care", "Faith", "Personal", "Work", "Financial"]
CADENCES = ["Daily", "Weekly", "Monthly", "Yearly"]

GOOD_MOODS = ["Happy", "Grateful", "Calm", "Motivated", "Proud", "Confident", "Loved", "Excited"]
HARD_MOODS = ["Tired", "Stressed", "Anxious", "Frustrated", "Sad", "Lonely", "Bored", "Distracted"]

GOAL_FIELDS = ["id", "name", "area", "cadence", "measure", "target", "unit", "habit_id", "days", "active"]


def _daily(id, name, area, days="every"):
    return dict(id=id, name=name, area=area, cadence="Daily", measure="check",
                target="", unit="", habit_id="", days=days, active=1)


def _count(id, name, area, cadence, habit_id, target):
    """Progress comes from how many days a daily habit was done."""
    return dict(id=id, name=name, area=area, cadence=cadence, measure="habit",
                target=target, unit="days", habit_id=habit_id, days="", active=1)


def _number(id, name, area, cadence, target, unit):
    """Progress comes from amounts logged in the nightly check-in. Target 0 means not set."""
    return dict(id=id, name=name, area=area, cadence=cadence, measure="number",
                target=target, unit=unit, habit_id="", days="", active=1)


STARTER_GOALS = [
    _daily("teeth_am", "Brushed teeth, morning", "Self-care"),
    _daily("teeth_pm", "Brushed teeth, night", "Self-care"),
    _daily("floss", "Flossed", "Self-care"),
    _daily("shower", "Showered", "Self-care"),
    _daily("made_bed", "Made my bed", "Self-care"),
    _daily("scriptures", "Read scriptures", "Faith"),
    _daily("prayer_am", "Morning prayer", "Faith"),
    _daily("prayer_pm", "Evening prayer", "Faith"),
    _daily("workout", "Moved 30+ min", "Personal"),
    _daily("ate_well", "Ate well", "Personal"),
    _daily("water", "Drank enough water", "Personal"),
    _daily("read", "Read 20+ min", "Personal"),
    _daily("quality_time", "Quality time with someone", "Personal"),
    _daily("reach_out", "Reached out to someone", "Personal"),
    _daily("deep_work", "90+ min deep work", "Work", "weekdays"),
    _daily("top_priority", "Moved my top priority", "Work", "weekdays"),
    _daily("skill", "Built a skill", "Work", "weekdays"),
    _daily("in_budget", "Stayed in budget", "Financial"),
    _daily("no_spend", "No-spend day", "Financial"),

    _count("w_scriptures", "Scripture days", "Faith", "Weekly", "scriptures", 6),
    _count("w_workout", "Workouts", "Personal", "Weekly", "workout", 4),
    _count("w_reach_out", "Reach out to people", "Personal", "Weekly", "reach_out", 2),
    _count("w_deep_work", "Deep work days", "Work", "Weekly", "deep_work", 4),
    _count("w_no_spend", "No-spend days", "Financial", "Weekly", "no_spend", 2),

    _count("m_read", "Reading days", "Personal", "Monthly", "read", 20),
    _number("m_milestones", "Key project milestones", "Work", "Monthly", 2, "milestones"),
    _count("m_in_budget", "Days in budget", "Financial", "Monthly", "in_budget", 25),

    _count("y_workout", "Workouts", "Personal", "Yearly", "workout", 200),
    _number("y_books", "Books finished", "Personal", "Yearly", 12, "books"),
    _number("y_wins", "Wins for my review", "Work", "Yearly", 50, "wins"),
    _number("y_saved", "Money saved", "Financial", "Yearly", 0, "$"),
    _number("y_invested", "Money invested", "Financial", "Yearly", 0, "$"),
]
