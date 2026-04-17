"""MVP database models — simplified from the full app."""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, Text, DateTime, ForeignKey,
    Enum as SAEnum, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import enum


class UserRole(str, enum.Enum):
    driver = "driver"
    owner = "owner"
    both = "both"


class BookingStatus(str, enum.Enum):
    ongoing = "ongoing"
    completed = "completed"
    cancelled = "cancelled"


class SpotStatus(str, enum.Enum):
    active = "active"
    paused = "paused"
    archived = "archived"


# ─── Models ───────────────────────────────────────────

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    phone = Column(String(50), default="")
    role = Column(SAEnum(UserRole), default=UserRole.driver)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    vehicles = relationship("Vehicle", back_populates="user")
    spots = relationship("ParkingSpot", back_populates="owner")
    bookings = relationship("Booking", back_populates="driver", foreign_keys="Booking.driver_user_id")


class Vehicle(Base):
    __tablename__ = "vehicles"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    plate = Column(String(20), nullable=False)
    make_model = Column(String(100), default="")
    color = Column(String(50), default="")
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="vehicles")


class ParkingSpot(Base):
    __tablename__ = "parking_spots"
    id = Column(Integer, primary_key=True, index=True)
    owner_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, default="")
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    address = Column(String(500), nullable=False)
    city = Column(String(100), nullable=False)
    price_per_hour = Column(Float, nullable=False, default=30)
    status = Column(SAEnum(SpotStatus), default=SpotStatus.active)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User", back_populates="spots")
    amenities = relationship("SpotAmenity", back_populates="spot", cascade="all, delete-orphan")
    bookings = relationship("Booking", back_populates="spot")


AMENITY_CATALOG = {
    "ev_charging": "EV charging",
    "covered": "Covered",
    "surveillance": "Surveillance cameras",
    "accessible": "Handicap accessible",
    "garage": "Garage",
    "well_lit": "Well-lit",
}


class SpotAmenity(Base):
    __tablename__ = "spot_amenities"
    id = Column(Integer, primary_key=True, index=True)
    spot_id = Column(Integer, ForeignKey("parking_spots.id"), nullable=False)
    amenity_code = Column(String(50), nullable=False)
    spot = relationship("ParkingSpot", back_populates="amenities")
    __table_args__ = (UniqueConstraint("spot_id", "amenity_code", name="uq_spot_amenity"),)


class PricingTier(Base):
    __tablename__ = "pricing_tiers"
    id = Column(Integer, primary_key=True, index=True)
    spot_id = Column(Integer, ForeignKey("parking_spots.id"), nullable=False)
    unit = Column(String(20), nullable=False, default="hour")
    price_nok = Column(Float, nullable=False)


class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True, index=True)
    spot_id = Column(Integer, ForeignKey("parking_spots.id"), nullable=False)
    driver_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    start_ts = Column(DateTime(timezone=True), server_default=func.now())
    end_ts = Column(DateTime(timezone=True), nullable=True)
    status = Column(SAEnum(BookingStatus), default=BookingStatus.ongoing)
    price_per_hour = Column(Float, nullable=False)
    total_price_nok = Column(Float, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    spot = relationship("ParkingSpot", back_populates="bookings")
    driver = relationship("User", back_populates="bookings", foreign_keys=[driver_user_id])
    vehicle = relationship("Vehicle")
