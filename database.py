from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost/parx_mvp")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL, pool_size=10, max_overflow=20, pool_timeout=60, pool_recycle=3600)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from models import Base as MB
    MB.metadata.create_all(bind=engine)
    _seed_if_empty()


def _seed_if_empty():
    """Seed demo data for testing."""
    import json, os as _os
    from models import User, Vehicle, ParkingSpot, SpotAmenity, PricingTier
    from auth import hash_password

    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            return

        data_dir = _os.path.join(_os.path.dirname(__file__), "data")

        # Seed users with hashed passwords
        users_path = _os.path.join(data_dir, "users.json")
        if _os.path.exists(users_path):
            with open(users_path) as f:
                for u in json.load(f):
                    db.add(User(
                        id=u["id"], name=u["name"], email=u["email"],
                        phone=u.get("phone", ""), role=u.get("role", "driver"),
                        hashed_password=hash_password(u.get("password", "demo1234")),
                    ))
            db.commit()

        # Seed vehicles
        vehicles_path = _os.path.join(data_dir, "vehicles.json")
        if _os.path.exists(vehicles_path):
            with open(vehicles_path) as f:
                for v in json.load(f):
                    db.add(Vehicle(
                        id=v["id"], user_id=v["user_id"],
                        plate=v["plate"], make_model=v.get("make_model", ""),
                        color=v.get("color", ""), is_default=v.get("is_default", False),
                    ))
            db.commit()

        # Seed spots
        spots_path = _os.path.join(data_dir, "spots.json")
        if _os.path.exists(spots_path):
            with open(spots_path) as f:
                for s in json.load(f):
                    db.add(ParkingSpot(
                        id=s["id"], owner_user_id=s["owner_user_id"],
                        title=s["title"], description=s.get("description", ""),
                        latitude=s["latitude"], longitude=s["longitude"],
                        address=s["address"], city=s["city"],
                        price_per_hour=s.get("price_per_hour", 30),
                    ))
            db.commit()

        # Seed amenities
        amenities_path = _os.path.join(data_dir, "amenities.json")
        if _os.path.exists(amenities_path):
            with open(amenities_path) as f:
                for a in json.load(f):
                    db.add(SpotAmenity(spot_id=a["spot_id"], amenity_code=a["code"]))
            db.commit()

        print("Demo data seeded successfully.")
    except Exception as e:
        db.rollback()
        print(f"Seed error: {e}")
    finally:
        db.close()
