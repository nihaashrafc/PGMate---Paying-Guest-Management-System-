from extensions import db
from flask_login import UserMixin
from datetime import datetime


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="tenant")
    verification_status = db.Column(db.String(20), nullable=False, default="Pending")
    dob = db.Column(db.Date, nullable=True)        # Date of Birth
    age = db.Column(db.Integer, nullable=True)     # Age
    address = db.Column(db.Text, nullable=True)    # Address

    # Relationships
    rooms = db.relationship("Room", backref="owner", lazy=True)
    
    properties = db.relationship("Property", backref="owner", lazy=True)  # ✅ Added for owner to manage properties
    # This goes here
    bookings = db.relationship(
        'Booking',
        backref='user',
        lazy=True,
        foreign_keys='Booking.user_id'
    )



class Tenant(db.Model):
    __tablename__ = 'tenants'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.Text)
    occupation = db.Column(db.String(100))
    dob = db.Column(db.Date)
    age = db.Column(db.Integer)


    # relationship with bookings (specify foreign_keys)
    bookings = db.relationship(
        'Booking',
        backref='tenant',
        lazy=True,
        foreign_keys='Booking.tenant_id'  # <-- this resolves ambiguity
    )
class Property(db.Model):
    __tablename__ = "properties"

    id = db.Column(db.Integer, primary_key=True)
    
    # Basic Info
    name = db.Column(db.String(100), nullable=False)
    property_type = db.Column(db.String(50), nullable=False)  # e.g. PG / Hostel / Apartment
    description = db.Column(db.Text, nullable=False)

    # Address Details
    address = db.Column(db.String(200), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), nullable=False)
    pincode = db.Column(db.String(10), nullable=False)
    
    # 🌍 Location (new fields)
    lat = db.Column(db.Float, nullable=True)
    lng = db.Column(db.Float, nullable=True)

    # Other Info
    num_rooms = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="available")  # available/full
    
    amenities = db.Column(db.String(300))
    image = db.Column(db.String(200))  # Optional image filename

    # ✅ Owner link
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # ✅ Relationships
    # Explicit foreign key for relationship
    rooms = db.relationship(
        "Room",
        backref="property",
        lazy=True,
        cascade="all, delete-orphan",
        foreign_keys='Room.property_id'
    )
    reviews = db.relationship("Review", backref="property", lazy=True)



class Room(db.Model):
    __tablename__ = 'rooms'

    id = db.Column(db.Integer, primary_key=True)

    # Basic Info
    room_no = db.Column(db.String(20), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # Single / Double / Shared / etc.
    capacity = db.Column(db.Integer, nullable=False, default=1)

    # Pricing Details
    daily_rate = db.Column(db.Float, nullable=True)
    monthly_rate = db.Column(db.Float, nullable=True)
    security_deposit = db.Column(db.Float, nullable=True)

    # Availability
    occupancy = db.Column(db.String(20), nullable=False, default="available")  # available/booked

    # Facilities (Boolean fields)
    attached_bathroom = db.Column(db.Boolean, default=False)
    balcony = db.Column(db.Boolean, default=False)

    # Foreign Keys
    property_id = db.Column(db.Integer, db.ForeignKey('properties.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Relationships
    bookings = db.relationship(
        'Booking',
        backref='room',
        lazy=True,
        foreign_keys='Booking.room_id'
    )


class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.Integer, primary_key=True)

    room_id = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)

    status = db.Column(db.String(20), default='pending')
    date = db.Column(db.DateTime, default=datetime.utcnow)
    booking_type = db.Column(db.String(50))
    check_in = db.Column(db.DateTime)
    check_out = db.Column(db.DateTime)
    guests = db.Column(db.Integer)
    special_requests = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)



class Review(db.Model):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    tenant_name = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)

    # Link review to property
    property_id = db.Column(db.Integer, db.ForeignKey('properties.id'), nullable=False)

