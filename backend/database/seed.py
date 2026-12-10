import uuid

from sqlalchemy import select

from database.connection import SessionLocal
from database.models.policy import Policy
from database.models.user import User

DEMO_USER_EMAIL = "demo@vericlaim.local"
DEMO_USER_ID = uuid.UUID("97cc5e23-e576-4ce0-8fa0-89d51f4399c9")
DEMO_AUTO_POLICY_ID = uuid.UUID("92c53e7b-6015-473c-9e29-adebe6891509")
DEMO_HEALTH_POLICY_ID = uuid.UUID("1d575c49-f1cb-4447-9c46-02e0167e6611")


def _synthetic_policy_id(policy_number: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"vericlaim:{policy_number}")


SYNTHETIC_AUTO_POLICIES = [
    {
        "id": _synthetic_policy_id("POL-SYN-AUTO-001"),
        "policy_number": "POL-SYN-AUTO-001",
        "policy_type": "auto",
        "coverage_details": {
            "product": "auto-premium",
            "coverage": ["collision_damage", "theft", "glass"],
            "deductible_eur": 300,
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
        },
    },
    {
        "id": _synthetic_policy_id("POL-SYN-AUTO-002"),
        "policy_number": "POL-SYN-AUTO-002",
        "policy_type": "auto",
        "coverage_details": {
            "product": "auto-premium",
            "coverage": ["collision_damage", "theft", "glass"],
            "deductible_eur": 500,
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
        },
    },
    {
        "id": _synthetic_policy_id("POL-SYN-AUTO-003"),
        "policy_number": "POL-SYN-AUTO-003",
        "policy_type": "auto",
        "coverage_details": {
            "product": "auto-standard",
            "coverage": ["collision_damage"],
            "deductible_eur": 750,
            "effective_from": "2026-06-01",
            "effective_to": "2026-12-31",
        },
    },
    {
        "id": _synthetic_policy_id("POL-SYN-AUTO-004"),
        "policy_number": "POL-SYN-AUTO-004",
        "policy_type": "auto",
        "coverage_details": {
            "product": "auto-basic",
            "coverage": ["third_party_liability"],
            "deductible_eur": 0,
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
        },
    },
]


def seed() -> None:
    db = SessionLocal()
    try:
        user = db.get(User, DEMO_USER_ID)
        if user is None:
            user = db.execute(
                select(User).where(User.email == DEMO_USER_EMAIL)
            ).scalar_one_or_none()

        if user is None:
            user = User(
                id=DEMO_USER_ID,
                email=DEMO_USER_EMAIL,
                full_name="Demo Policyholder",
            )
            db.add(user)
            db.flush()

        policies = [
            {
                "id": DEMO_AUTO_POLICY_ID,
                "policy_number": "POL-AUTO-001",
                "policy_type": "auto",
                "coverage_details": {
                    "collision": True,
                    "liability_limit": 50000,
                    "deductible": 500,
                    "effective_from": "2026-01-01",
                    "effective_to": "2026-12-31",
                },
            },
            {
                "id": DEMO_HEALTH_POLICY_ID,
                "policy_number": "POL-HEALTH-001",
                "policy_type": "health",
                "coverage_details": {
                    "hospitalization": True,
                    "annual_limit": 100000,
                },
            },
            *SYNTHETIC_AUTO_POLICIES,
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
