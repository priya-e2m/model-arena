import json
from pathlib import Path

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Prompt

SEED_PATH = Path(__file__).with_name("prompts.json")


def seed_prompts() -> int:
    data = json.loads(SEED_PATH.read_text(encoding="utf-8-sig"))
    created = 0
    db = SessionLocal()
    try:
        for item in data:
            existing = db.execute(select(Prompt).where(Prompt.seed_key == item["seed_key"])).scalar_one_or_none()
            if existing:
                # keep idempotent; optionally update text/guidelines to stay in sync
                existing.title = item["title"]
                existing.category = item["category"]
                existing.prompt_text = item["prompt_text"]
                existing.evaluation_guidelines = item["evaluation_guidelines"]
                existing.is_seeded = True
                continue
            db.add(Prompt(
                seed_key=item["seed_key"],
                title=item["title"],
                category=item["category"],
                prompt_text=item["prompt_text"],
                evaluation_guidelines=item["evaluation_guidelines"],
                is_seeded=True,
            ))
            created += 1
        db.commit()
        return created
    finally:
        db.close()


def main():
    created = seed_prompts()
    print(f"Seed complete. New prompts inserted: {created}")


if __name__ == "__main__":
    main()
