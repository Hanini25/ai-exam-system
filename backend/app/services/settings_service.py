"""Admin-configurable settings with sensible defaults (nothing is hard-coded in logic)."""
from sqlalchemy.orm import Session

from ..models import Setting

DEFAULTS: dict[str, str] = {
    "college_name": "P.T. Lee Chengalvaraya Naicker Polytechnic College",
    "college_address": "EVK Sampath Salai, Vepery, Chennai - 600007",
    "department_name": "Department of Computer Engineering",
    # CO attainment (M12)
    "co_target_percent": "60",          # a student attains a CO if they score >= this % of its marks
    "attainment_level_bands": "70,60,50",  # % of students attaining -> level 3, 2, 1
    # Similarity (M16)
    "similarity_duplicate": "0.92",
    "similarity_similar": "0.88",
    # Validation (M5)
    "mix_tolerance_percent": "10",
    "repeat_lookback_papers": "5",
    # Analytics (M14)
    "weak_topic_threshold": "50",
    "support_threshold": "40",
}

DESCRIPTIONS: dict[str, str] = {
    "college_name": "Printed on question papers and reports",
    "college_address": "Printed under the college name",
    "department_name": "Printed on question papers",
    "co_target_percent": "A student attains a CO when they score at least this % of the marks mapped to it",
    "attainment_level_bands": "Percent of students attaining a CO needed for level 3, 2 and 1 (comma separated)",
    "similarity_duplicate": "Cosine similarity at or above this is a 'likely duplicate' (0-1)",
    "similarity_similar": "Cosine similarity at or above this is 'similar' (0-1)",
    "mix_tolerance_percent": "Allowed deviation (in % points) from the blueprint's difficulty/Bloom mix",
    "repeat_lookback_papers": "How many previous approved papers to check for repeated questions",
    "weak_topic_threshold": "Topics with a class average below this % are marked weak",
    "support_threshold": "Students scoring below this % are flagged as 'may need support'",
}


def get_all(db: Session) -> dict[str, str]:
    values = dict(DEFAULTS)
    for row in db.query(Setting).all():
        values[row.key] = row.value
    return values


def get(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    return row.value if row else DEFAULTS.get(key, "")


def get_float(db: Session, key: str) -> float:
    try:
        return float(get(db, key))
    except ValueError:
        return float(DEFAULTS[key])


def level_bands(db: Session) -> list[float]:
    try:
        bands = [float(x) for x in get(db, "attainment_level_bands").split(",")]
        if len(bands) == 3:
            return bands
    except ValueError:
        pass
    return [70.0, 60.0, 50.0]


def update(db: Session, values: dict[str, str]) -> None:
    for key, value in values.items():
        if key not in DEFAULTS:
            continue
        row = db.get(Setting, key)
        if row:
            row.value = str(value)
        else:
            db.add(Setting(key=key, value=str(value)))
    db.commit()
