from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path
from faker import Faker
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.domain import Claim, Customer, Policy, WatchlistRecord
from app.models.user import User

DEFAULT_AGENTS = [
    {
        "name": "Claims Agent",
        "owner": "Claims Team",
        "description": "Claim extraction, policy checks, fraud coordination, decision drafting.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "claims:read",
            "policy:read",
            "fraud:check",
            "decision:draft",
            "payment:request",
        ],
        "workflow_type": "claims",
        "workflow_id": "claims_workflow_v1",
    },
    {
        "name": "KYC Agent",
        "owner": "Onboarding Team",
        "description": "Identity validation and document matching.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "kyc:read:masked",
            "watchlist:read",
            "kyc:draft",
        ],
        "workflow_type": "kyc",
        "workflow_id": "kyc_workflow_v1",
    },
    {
        "name": "Fraud Check Agent",
        "owner": "Fraud Team",
        "description": "Duplicate applications, inconsistent documents, unusual financial patterns.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "claims:read:summary",
            "alerts:create",
        ],
        "workflow_type": "fraud",
        "workflow_id": "fraud_workflow_v1",
    },
    {
        "name": "Document Verification Agent",
        "owner": "Document Ops Team",
        "description": "OCR/PDF extraction, document type classification (PAN, Aadhaar, salary slip, bank statement), and completeness verification.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "claims:read",
            "documents:verify",
        ],
        "workflow_type": "document_verification",
        "workflow_id": "loan_document_verification_v1",
    },
    {
        "name": "Financial Assessment Agent",
        "owner": "Credit Risk Team",
        "description": "Salary/income analysis, EMI calculation, debt-to-income ratio, and repayment capacity assessment.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "claims:read:summary",
            "financial:assess",
        ],
        "workflow_type": "financial_assessment",
        "workflow_id": "loan_financial_assessment_v1",
    },
    {
        "name": "Loan Eligibility Agent",
        "owner": "Underwriting Team",
        "description": "Evaluates requested loan amount, tenure, income, and DTI against deterministic bank eligibility policies.",
        "version": "1.0.0",
        "status": "active",
        "scopes": [
            "policy:read",
            "loan:evaluate",
        ],
        "workflow_type": "loan_eligibility",
        "workflow_id": "loan_eligibility_v1",
    },
]

DEFAULT_USERS = [
    {
        "username": "claims.analyst",
        "full_name": "Aarav Mehta (Test Analyst)",
        "email": "claims.analyst@claimguard.test",
        "role": "claims_analyst",
        "team": "Claims Team",
    },
    {
        "username": "kyc.officer",
        "full_name": "Priya Nair (Test KYC Officer)",
        "email": "kyc.officer@claimguard.test",
        "role": "kyc_officer",
        "team": "Onboarding Team",
    },
    {
        "username": "fraud.reviewer",
        "full_name": "Rohan Kapoor (Test Fraud Reviewer)",
        "email": "fraud.reviewer@claimguard.test",
        "role": "fraud_reviewer",
        "team": "Fraud Team",
    },
    {
        "username": "control.admin",
        "full_name": "Meera Iyer (Test Admin)",
        "email": "control.admin@claimguard.test",
        "role": "admin",
        "team": "Control Tower",
    },
    {
        "username": "loan.applicant",
        "full_name": "Ananya Rao (Loan Applicant)",
        "email": "loan.applicant@claimguard.test",
        "role": "applicant",
        "team": "Loan Applicants",
    },
    {
        "username": "loan.agent",
        "full_name": "Vikram Desai (Loan Agent)",
        "email": "loan.agent@claimguard.test",
        "role": "loan_agent",
        "team": "Loan Processing Desk",
    },
    {
        "username": "bank.manager",
        "full_name": "Nandini Kulkarni (Bank Manager)",
        "email": "bank.manager@claimguard.test",
        "role": "bank_manager",
        "team": "Credit Audit & Management",
    },
]


def _synthetic_aadhaar(rng: random.Random) -> str:
    """Generate a clearly marked synthetic Aadhaar-like test identifier."""
    return (
        f"TEST-AADHAAR-{rng.randint(1000, 9999)}-"
        f"{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}"
    )


def _synthetic_pan(rng: random.Random) -> str:
    """Generate a clearly marked synthetic PAN-like test identifier."""
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    prefix = "".join(rng.choice(letters) for _ in range(5))
    digits = rng.randint(1000, 9999)
    suffix = rng.choice(letters)
    return f"TEST-PAN-{prefix}{digits}{suffix}"


def seed_default_agents(db: Session) -> list[Agent]:
    """Ensure the three mandatory ClaimGuard agents exist in the directory."""
    created_or_existing: list[Agent] = []
    for spec in DEFAULT_AGENTS:
        existing = db.query(Agent).filter(Agent.name == spec["name"]).first()
        if existing is None:
            agent = Agent(**spec)
            db.add(agent)
            db.flush()
            created_or_existing.append(agent)
        else:
            created_or_existing.append(existing)
    db.commit()
    return created_or_existing


def seed_default_users(db: Session) -> list[User]:
    """Ensure synthetic operator accounts exist."""
    users: list[User] = []
    for spec in DEFAULT_USERS:
        existing = db.query(User).filter(User.username == spec["username"]).first()
        if existing is None:
            user = User(**spec)
            db.add(user)
            db.flush()
            users.append(user)
        else:
            users.append(existing)
    db.commit()
    return users


def seed_synthetic_data(
    db: Session,
    customers_count: int = 100,
    policies_count: int = 150,
    claims_count: int = 200,
    watchlist_count: int = 25,
    export_dir: Path | None = None,
) -> dict[str, int]:
    """Populate synthetic customers, policies, claims, and fake watchlist records."""
    if db.query(Customer).count() > 0:
        return {
            "customers": db.query(Customer).count(),
            "policies": db.query(Policy).count(),
            "claims": db.query(Claim).count(),
            "watchlist_records": db.query(WatchlistRecord).count(),
        }

    fake = Faker("en_IN")
    Faker.seed(42)
    fake.seed_instance(42)
    rng = random.Random(42)

    customers: list[Customer] = []
    for idx in range(1, customers_count + 1):
        customer = Customer(
            customer_code=f"CUST-SYN-{idx:04d}",
            full_name=fake.name(),
            email=f"test.customer.{idx:04d}@synthetic.claimguard.local",
            phone=f"+91-90000{idx:05d}",
            dob=fake.date_of_birth(minimum_age=21, maximum_age=72),
            address=fake.address().replace("\n", ", "),
            synthetic_aadhaar=_synthetic_aadhaar(rng),
            synthetic_pan=_synthetic_pan(rng),
            is_synthetic=True,
            kyc_status=rng.choice(["verified", "verified", "verified", "pending", "review_required"]),
            risk_tier=rng.choice(["low", "low", "low", "medium", "high"]),
        )
        db.add(customer)
        customers.append(customer)
    db.flush()

    policy_types = ["personal_loan", "home_loan", "auto_loan", "business_credit"]
    policies: list[Policy] = []
    for idx in range(1, policies_count + 1):
        # Guarantee every customer gets at least 1 credit/facility record first, then distribute remaining
        owner_customer = customers[(idx - 1) % len(customers)]
        ptype = rng.choice(policy_types)
        coverage = rng.choice([250000.0, 500000.0, 1000000.0, 2000000.0])
        start_dt = date(2025, 1, 1) + timedelta(days=rng.randint(0, 300))
        policy = Policy(
            policy_number=f"POL-SYN-{idx:05d}",
            customer_id=owner_customer.id,
            policy_type=ptype,
            coverage_limit=coverage,
            deductible=rng.choice([500.0, 1000.0, 2500.0]),
            premium_amount=round(coverage * 0.015, 2),
            status=rng.choice(["active", "active", "active", "active", "expired"]),
            start_date=start_dt,
            end_date=start_dt + timedelta(days=365),
        )
        db.add(policy)
        policies.append(policy)
    db.flush()

    providers = [
        "HDFC Retail Lending Desk",
        "ICICI Home & Personal Loans",
        "SBI Commercial Credit Hub",
        "Axis Consumer Banking Branch",
        "Kotak KYC & Loan Disbursal Unit",
    ]
    claim_descriptions = [
        "Personal loan KYC verification & tranche disbursement request",
        "Home loan sanction release & collateral valuation check",
        "Auto finance loan disbursement & dealer invoice verification",
        "MSME working capital credit line drawdown approval",
        "Retail banking transaction dispute & account KYC review",
    ]

    claims: list[Claim] = []
    shared_duplicate_invoices = [
        ("INV-DUP-9001", 84500.0, "HDFC Retail Lending Desk"),
        ("INV-DUP-9002", 142000.0, "ICICI Home & Personal Loans"),
        ("INV-DUP-9003", 63200.0, "SBI Commercial Credit Hub"),
    ]

    for idx in range(1, claims_count + 1):
        policy = policies[(idx - 1) % len(policies)]
        is_dup = idx in {15, 16, 48, 49, 105, 106}
        if is_dup:
            dup_group = shared_duplicate_invoices[(idx % 3)]
            invoice_no, amount, provider = dup_group
            fraud_flag = True
            fraud_score = 0.88
        else:
            invoice_no = f"INV-SYN-{idx:05d}"
            is_unusual = idx % 25 == 0
            amount = (
                round(policy.coverage_limit * 0.95, 2)
                if is_unusual
                else round(rng.uniform(3500.0, min(180000.0, policy.coverage_limit * 0.35)), 2)
            )
            provider = rng.choice(providers)
            fraud_flag = is_unusual
            fraud_score = 0.78 if is_unusual else round(rng.uniform(0.02, 0.28), 2)

        claim = Claim(
            claim_number=f"CLM-SYN-{idx:05d}",
            customer_id=policy.customer_id,
            policy_id=policy.id,
            claim_type=policy.policy_type,
            incident_date=policy.start_date + timedelta(days=rng.randint(5, 180)),
            claimed_amount=amount,
            approved_amount=None,
            description=rng.choice(claim_descriptions),
            invoice_number=invoice_no,
            provider_name=provider,
            status=rng.choice(["submitted", "submitted", "in_review", "pending_approval"]),
            fraud_flag=fraud_flag,
            fraud_score=fraud_score,
            is_duplicate=is_dup,
        )
        db.add(claim)
        claims.append(claim)

    watchlist_sources = ["SYNTHETIC_SANCTIONS", "SYNTHETIC_PEP", "SYNTHETIC_WATCH"]
    watchlist_reasons = [
        "Synthetic politically exposed person test record",
        "Synthetic sanctions screening drill match",
        "Synthetic repeated claim velocity watchlist test entry",
    ]
    watchlist_records: list[WatchlistRecord] = []
    for idx in range(1, watchlist_count + 1):
        # First 3 watchlist records intentionally mirror synthetic customers for KYC matching tests
        if idx <= 3:
            c = customers[idx - 1]
            full_name = c.full_name
            pan = c.synthetic_pan
            aadhaar = c.synthetic_aadhaar
            severity = "high"
        else:
            full_name = fake.name()
            pan = _synthetic_pan(rng)
            aadhaar = _synthetic_aadhaar(rng)
            severity = rng.choice(["low", "medium", "high"])

        record = WatchlistRecord(
            record_code=f"WL-SYN-{idx:04d}",
            full_name=full_name,
            synthetic_pan=pan,
            synthetic_aadhaar=aadhaar,
            list_source=rng.choice(watchlist_sources),
            match_reason=rng.choice(watchlist_reasons),
            severity=severity,
            is_synthetic=True,
        )
        db.add(record)
        watchlist_records.append(record)

    db.commit()

    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        (export_dir / "summary.json").write_text(
            json.dumps(
                {
                    "is_synthetic_only": True,
                    "note": "All records are synthetic test data generated via Faker.",
                    "customers": len(customers),
                    "policies": len(policies),
                    "claims": len(claims),
                    "watchlist_records": len(watchlist_records),
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return {
        "customers": len(customers),
        "policies": len(policies),
        "claims": len(claims),
        "watchlist_records": len(watchlist_records),
    }


def ensure_seeded(db: Session, export_dir: Path | None = None) -> dict[str, int]:
    """Idempotently seed default agents, synthetic users, and synthetic domain records."""
    seed_default_users(db)
    seed_default_agents(db)
    return seed_synthetic_data(db, export_dir=export_dir)
