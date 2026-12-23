"""A household's own first-foods plan. Days move only on explicit actions."""

import json
from dataclasses import asdict, dataclass, field

from elay_home.household.shopping import add_items
from elay_home.storage import enabled, get, put


@dataclass
class Plan:
    days: list = field(default_factory=list)
    day: int = 0
    status: str = "ready"
    tried: dict = field(default_factory=dict)
    held: dict = field(default_factory=dict)
    version: int = 0

    @property
    def current(self):
        return self.days[self.day - 1] if self.day else []

    def week(self):
        start = max(0, self.day - 1)
        return enumerate(self.days[start : start + 7], start + 1)

    def labels(self, foods):
        return ", ".join(
            f"⚠ {food} (on hold)" if food.casefold() in self.held else food for food in foods
        )

    def log(self):
        return [("hold", food) for food in self.held.values()] + [
            ("tried", food) for food in self.tried.values()
        ]

    def shopping(self):
        unique = {}
        for _, foods in self.week():
            for food in foods:
                if food.casefold() not in self.held:
                    unique.setdefault(food.casefold(), food)
        return list(unique.values())


def load(db):
    raw = get(db, "first-foods")
    return Plan(**json.loads(raw)) if raw else Plan()


def save(db, plan):
    plan.version += 1
    put(db, "first-foods", json.dumps(asdict(plan), ensure_ascii=False))


def add_day(db, text):
    foods = [" ".join(item.split()) for item in text.split(",")]
    if (
        len(foods) > 6
        or len({food.casefold() for food in foods}) != len(foods)
        or any(
            not 1 <= len(food) <= 32
            or ";" in food
            or "?" in food
            or not any(c.isalpha() for c in food)
            for food in foods
        )
    ):
        raise ValueError("Send 1–6 different foods separated by commas, up to 32 characters each.")
    plan = load(db)
    plan.days.append(foods)
    if plan.status == "complete":
        plan.day += 1
        plan.status = "paused"
    save(db, plan)
    return plan


def apply(db, plan, action, index=None):
    if action == "start" and plan.days and not plan.day:
        plan.day, plan.status = 1, "active"
    elif action == "pause" and plan.status == "active":
        plan.status = "paused"
    elif action == "resume" and plan.status == "paused":
        plan.status = "active"
    elif action == "next" and plan.status == "active":
        if plan.day == len(plan.days):
            plan.status = "complete"
        else:
            plan.day += 1
    elif action == "back" and plan.status == "complete":
        plan.status = "active"
    elif action == "back" and plan.day > 1:
        plan.day -= 1
    elif action in ("tried", "hold") and index is not None and 0 <= index < len(plan.current):
        food = plan.current[index]
        key = food.casefold()
        if action == "hold":
            plan.held[key] = food
        elif key not in plan.held:
            plan.tried[key] = food
        else:
            return False
    elif action == "clear" and index is not None and 0 <= index < len(plan.log()):
        mark, food = plan.log()[index]
        del (plan.held if mark == "hold" else plan.tried)[food.casefold()]
    elif action == "shop" and "shopping" in enabled(db) and plan.status != "complete":
        for food in plan.shopping():
            add_items(db, food)
    else:
        return False
    save(db, plan)
    return True


def digest(db):
    plan = load(db)
    if plan.status == "active":
        return f"🥄 First foods · Day {plan.day}\n{plan.labels(plan.current)}"
