"""Sample weekly lunches and pack sizes, in grams except for eggs."""

from collections import Counter
from datetime import timedelta

PACK = {
    "rice": 500,
    "tomatoes": 500,
    "beans": 400,
    "pasta": 400,
    "zucchini": 500,
    "cheese": 200,
    "potatoes": 1000,
    "mushrooms": 250,
    "eggs": 10,
    "lentils": 450,
    "carrots": 500,
    "onions": 300,
}
LUNCHES = (
    ("Rice and beans", {"rice": 80, "beans": 120, "tomatoes": 100}),
    ("Zucchini pasta", {"pasta": 100, "zucchini": 150, "cheese": 30}),
    ("Potatoes and mushrooms", {"potatoes": 250, "mushrooms": 120, "onions": 40}),
    ("Tomato omelet", {"eggs": 2, "tomatoes": 100, "cheese": 30}),
    ("Lentil soup", {"lentils": 80, "carrots": 70, "onions": 40}),
    ("Mushroom pasta", {"pasta": 100, "mushrooms": 120, "cheese": 30}),
    ("Vegetable rice", {"rice": 80, "carrots": 60, "zucchini": 120}),
)


def monday(day):
    return day - timedelta(days=day.weekday())


def demand(guests, people):
    portions = Counter()
    for i, (_, ingredients) in enumerate(LUNCHES):
        for item, amount in ingredients.items():
            portions[item] += amount * (people + int(i in guests))
    return portions


def build(guests, listed, people):
    return {
        name: (amount + PACK[name] - 1) // PACK[name]
        for name, amount in demand(guests, people).items()
        if name not in listed
    }
