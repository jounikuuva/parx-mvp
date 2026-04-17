"""ParX MVP — Backend API"""
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import os, math

from database import get_db, init_db
from models import (
    User, Vehicle, ParkingSpot, SpotAmenity, Booking,
    BookingStatus, SpotStatus, UserRole, AMENITY_CATALOG,
)
from auth import (
    hash_password, verify_password, create_token,
    require_auth, get_current_user_id,
)

app = FastAPI(title="ParX MVP", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


# ─── Request/Response Models ───────────────────────────

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    phone: str = ""

class LoginRequest(BaseModel):
    email: str
    password: str

class SpotCreateRequest(BaseModel):
    title: str
    description: str = ""
    latitude: float
    longitude: float
    address: str
    city: str
    price_per_hour: float = 30
    amenities: List[str] = []

class SpotUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    city: Optional[str] = None
    price_per_hour: Optional[float] = None
    amenities: Optional[List[str]] = None
    status: Optional[str] = None

class VehicleCreateRequest(BaseModel):
    plate: str
    make_model: str = ""
    color: str = ""

class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[str] = None


# ─── Helpers ───────────────────────────────────────────

def _spot_to_dict(spot: ParkingSpot) -> dict:
    return {
        "id": spot.id,
        "owner_user_id": spot.owner_user_id,
        "owner_name": spot.owner.name if spot.owner else "",
        "title": spot.title,
        "description": spot.description,
        "latitude": spot.latitude,
        "longitude": spot.longitude,
        "address": spot.address,
        "city": spot.city,
        "price_per_hour": spot.price_per_hour,
        "status": spot.status.value if spot.status else "active",
        "amenities": [a.amenity_code for a in spot.amenities],
        "created_at": spot.created_at.isoformat() if spot.created_at else None,
    }

def _booking_to_dict(b: Booking) -> dict:
    return {
        "id": b.id,
        "spot_id": b.spot_id,
        "spot_title": b.spot.title if b.spot else "",
        "spot_address": b.spot.address if b.spot else "",
        "driver_user_id": b.driver_user_id,
        "vehicle_id": b.vehicle_id,
        "vehicle_plate": b.vehicle.plate if b.vehicle else "",
        "start_ts": b.start_ts.isoformat() if b.start_ts else None,
        "end_ts": b.end_ts.isoformat() if b.end_ts else None,
        "status": b.status.value if b.status else "ongoing",
        "price_per_hour": b.price_per_hour,
        "total_price_nok": b.total_price_nok,
    }

def _user_to_dict(u: User) -> dict:
    return {
        "id": u.id, "name": u.name, "email": u.email,
        "phone": u.phone, "role": u.role.value if u.role else "driver",
    }


# ─── Auth Endpoints ───────────────────────────────────

@app.post("/api/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(400, "Email already registered")
    user = User(
        name=req.name, email=req.email, phone=req.phone,
        hashed_password=hash_password(req.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_token(user.id, user.email), "user": _user_to_dict(user)}


@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(401, "Invalid email or password")
    return {"token": create_token(user.id, user.email), "user": _user_to_dict(user)}


@app.get("/api/auth/me")
def get_me(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    user = db.query(User).get(user_id)
    if not user:
        raise HTTPException(404, "User not found")
    return _user_to_dict(user)


# ─── User Profile ────────────────────────────────────

@app.put("/api/users/{uid}")
def update_profile(uid: int, req: ProfileUpdateRequest, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    if uid != user_id:
        raise HTTPException(403, "Cannot edit another user")
    user = db.query(User).get(uid)
    if not user:
        raise HTTPException(404)
    if req.name is not None:
        user.name = req.name
    if req.phone is not None:
        user.phone = req.phone
    if req.role is not None and req.role in ("driver", "owner", "both"):
        user.role = req.role
    db.commit()
    db.refresh(user)
    return _user_to_dict(user)


# ─── Vehicles ────────────────────────────────────────

@app.get("/api/vehicles")
def list_vehicles(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    vehicles = db.query(Vehicle).filter(Vehicle.user_id == user_id).all()
    return [{"id": v.id, "plate": v.plate, "make_model": v.make_model, "color": v.color, "is_default": v.is_default} for v in vehicles]


@app.post("/api/vehicles")
def add_vehicle(req: VehicleCreateRequest, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    v = Vehicle(user_id=user_id, plate=req.plate, make_model=req.make_model, color=req.color)
    # Make first vehicle default
    if db.query(Vehicle).filter(Vehicle.user_id == user_id).count() == 0:
        v.is_default = True
    db.add(v)
    db.commit()
    db.refresh(v)
    return {"id": v.id, "plate": v.plate, "make_model": v.make_model, "color": v.color, "is_default": v.is_default}


@app.delete("/api/vehicles/{vid}")
def delete_vehicle(vid: int, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    v = db.query(Vehicle).filter(Vehicle.id == vid, Vehicle.user_id == user_id).first()
    if not v:
        raise HTTPException(404)
    db.delete(v)
    db.commit()
    return {"ok": True}


# ─── Spots ───────────────────────────────────────────

@app.get("/api/spots")
def list_spots(
    city: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    db: Session = Depends(get_db),
):
    q = db.query(ParkingSpot).filter(ParkingSpot.status == SpotStatus.active)
    if city:
        q = q.filter(ParkingSpot.city.ilike(f"%{city}%"))
    if min_price is not None:
        q = q.filter(ParkingSpot.price_per_hour >= min_price)
    if max_price is not None:
        q = q.filter(ParkingSpot.price_per_hour <= max_price)
    return [_spot_to_dict(s) for s in q.all()]


@app.get("/api/spots/{sid}")
def get_spot(sid: int, db: Session = Depends(get_db)):
    spot = db.query(ParkingSpot).get(sid)
    if not spot:
        raise HTTPException(404)
    return _spot_to_dict(spot)


@app.post("/api/spots")
def create_spot(req: SpotCreateRequest, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    # Update user role to owner or both
    user = db.query(User).get(user_id)
    if user and user.role == UserRole.driver:
        user.role = UserRole.both

    spot = ParkingSpot(
        owner_user_id=user_id,
        title=req.title, description=req.description,
        latitude=req.latitude, longitude=req.longitude,
        address=req.address, city=req.city,
        price_per_hour=req.price_per_hour,
    )
    db.add(spot)
    db.flush()

    for code in req.amenities:
        if code in AMENITY_CATALOG:
            db.add(SpotAmenity(spot_id=spot.id, amenity_code=code))

    db.commit()
    db.refresh(spot)
    return _spot_to_dict(spot)


@app.put("/api/spots/{sid}")
def update_spot(sid: int, req: SpotUpdateRequest, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    spot = db.query(ParkingSpot).filter(ParkingSpot.id == sid, ParkingSpot.owner_user_id == user_id).first()
    if not spot:
        raise HTTPException(404, "Spot not found or not yours")

    for field in ("title", "description", "latitude", "longitude", "address", "city", "price_per_hour"):
        val = getattr(req, field, None)
        if val is not None:
            setattr(spot, field, val)

    if req.status is not None:
        spot.status = req.status

    if req.amenities is not None:
        db.query(SpotAmenity).filter(SpotAmenity.spot_id == sid).delete()
        for code in req.amenities:
            if code in AMENITY_CATALOG:
                db.add(SpotAmenity(spot_id=sid, amenity_code=code))

    db.commit()
    db.refresh(spot)
    return _spot_to_dict(spot)


@app.delete("/api/spots/{sid}")
def delete_spot(sid: int, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    spot = db.query(ParkingSpot).filter(ParkingSpot.id == sid, ParkingSpot.owner_user_id == user_id).first()
    if not spot:
        raise HTTPException(404)
    spot.status = SpotStatus.archived
    db.commit()
    return {"ok": True}


@app.get("/api/spots/owner/mine")
def my_spots(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    spots = db.query(ParkingSpot).filter(
        ParkingSpot.owner_user_id == user_id,
        ParkingSpot.status != SpotStatus.archived,
    ).all()
    return [_spot_to_dict(s) for s in spots]


# ─── Bookings ────────────────────────────────────────

@app.post("/api/bookings/start")
def start_booking(
    spot_id: int,
    vehicle_id: Optional[int] = None,
    user_id: int = Depends(require_auth),
    db: Session = Depends(get_db),
):
    # Check for existing active booking
    existing = db.query(Booking).filter(
        Booking.driver_user_id == user_id,
        Booking.status == BookingStatus.ongoing,
    ).first()
    if existing:
        raise HTTPException(400, "You already have an active parking session")

    spot = db.query(ParkingSpot).get(spot_id)
    if not spot:
        raise HTTPException(404, "Spot not found")

    booking = Booking(
        spot_id=spot_id,
        driver_user_id=user_id,
        vehicle_id=vehicle_id,
        price_per_hour=spot.price_per_hour,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return _booking_to_dict(booking)


@app.post("/api/bookings/{bid}/stop")
def stop_booking(bid: int, user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(
        Booking.id == bid,
        Booking.driver_user_id == user_id,
        Booking.status == BookingStatus.ongoing,
    ).first()
    if not booking:
        raise HTTPException(404, "Active booking not found")

    booking.end_ts = func.now()
    booking.status = BookingStatus.completed

    # Calculate total
    db.flush()
    db.refresh(booking)
    if booking.start_ts and booking.end_ts:
        hours = (booking.end_ts - booking.start_ts).total_seconds() / 3600
        hours = max(hours, 0.25)  # minimum 15 min charge
        booking.total_price_nok = round(hours * booking.price_per_hour, 2)

    db.commit()
    db.refresh(booking)
    return _booking_to_dict(booking)


@app.get("/api/bookings/active")
def active_booking(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    booking = db.query(Booking).filter(
        Booking.driver_user_id == user_id,
        Booking.status == BookingStatus.ongoing,
    ).first()
    if not booking:
        return None
    return _booking_to_dict(booking)


@app.get("/api/bookings/history")
def booking_history(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    bookings = db.query(Booking).filter(
        Booking.driver_user_id == user_id,
    ).order_by(Booking.created_at.desc()).limit(50).all()
    return [_booking_to_dict(b) for b in bookings]


@app.get("/api/bookings/earnings")
def earnings(user_id: int = Depends(require_auth), db: Session = Depends(get_db)):
    """Get earnings summary for spot owner."""
    spots = db.query(ParkingSpot).filter(ParkingSpot.owner_user_id == user_id).all()
    spot_ids = [s.id for s in spots]
    if not spot_ids:
        return {"total_earned": 0, "total_bookings": 0, "spots": []}

    bookings = db.query(Booking).filter(
        Booking.spot_id.in_(spot_ids),
        Booking.status == BookingStatus.completed,
    ).all()

    total = sum(b.total_price_nok or 0 for b in bookings)
    return {
        "total_earned": round(total, 2),
        "total_bookings": len(bookings),
        "spots": [{"id": s.id, "title": s.title} for s in spots],
    }


# ─── Amenities Catalog ──────────────────────────────

@app.get("/api/amenities")
def list_amenities():
    return AMENITY_CATALOG


# ─── Health ──────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"status": "ok", "version": "mvp-1.0.0"}


# ─── Serve Frontend (production) ─────────────────────

frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
