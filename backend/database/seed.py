from sqlalchemy import select

from database.connection import SessionLocal
from database.models.policy import Policy
from database.models.user import User

DEMO_USER_EMAIL = "demo@vericlaim.local"


def seed() -> None:
    db = SessionLocal()
    try:
        user = db.execute(
            select(User).where(User.email == DEMO_USER_EMAIL)
        ).scalar_one_or_none()

        if user is None:
            user = User(email=DEMO_USER_EMAIL, full_name="Demo Policyholder")
            db.add(user)
            db.flush()

        policies = [
            {
                "policy_number": "POL-AUTO-001",
                "policy_type": "auto",
                "coverage_details": {
                    "collision": True,
                    "liability_limit": 50000,
                    "deductible": 500,
                },
            },
            {
                "policy_number": "POL-HEALTH-001",
                "policy_type": "health",
                "coverage_details": {
                    "hospitalization": True,
                    "annual_limit": 100000,
                },
            },
        ]

        for item in policies:
            existing = db.execute(
                select(Policy).where(
                    Policy.policy_number == item["policy_number"]
                )
            ).scalar_one_or_none()
            if existing is None:
                db.add(Policy(user_id=user.id, **item))

        db.commit()
        db.refresh(user)

        print(f"User ID: {user.id}")
        for policy in user.policies:
            print(
                f"Policy: {policy.policy_number} "
                f"(id={policy.id}, type={policy.policy_type})"
            )
    finally:
        db.close()


if __name__ == "__main__":
    seed()
