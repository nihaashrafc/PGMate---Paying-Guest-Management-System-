from flask import Flask, render_template, redirect, url_for, flash, request
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from extensions import db   # ✅ import db from extensions
from models import User   # ✅ now safe to import
from forms import LoginForm, RegisterForm
from models import Booking  # or from app import Booking if defined there
from flask_migrate import Migrate 
from models import Property, Room, Tenant, Booking ,Review
from datetime import timedelta
import os
from werkzeug.utils import secure_filename
from sqlalchemy.orm import joinedload
from datetime import datetime 

app = Flask(__name__)
app.config['SECRET_KEY'] = 'something-static-and-secure'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:your_password@localhost/pgmate'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# ✅ Keep user logged in until manual logout
app.config['SESSION_PERMANENT'] = True
app.config['REMEMBER_COOKIE_DURATION'] = 60 * 60 * 24 * 7  # 7 days
db.init_app(app)
migrate = Migrate(app, db)


@app.context_processor
def inject_current_year():
    return {'current_year': datetime.now().year}


UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Flask-Login setup
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))



@app.route('/')
def home():
    # Fetch distinct cities from Property table
    from models import Property
    all_cities = [city[0] for city in db.session.query(Property.city).distinct().all()]
    return render_template('home.html', all_cities=all_cities)



@app.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()

    if form.validate_on_submit():
        email = form.email.data
        password = form.password.data

        user = User.query.filter_by(email=email).first()

        # Case 1: user not found
        if not user:
            flash("No account found with those credentials.", "danger")
            return redirect(url_for("login"))

        # Case 2: wrong password
        if not check_password_hash(user.password, password):
            flash("Invalid email or password.", "danger")
            return redirect(url_for("login"))

        # Case 3: verified owners only
        if user.role == "owner" and user.verification_status != "Approved":
            flash("Your account is pending verification by admin.", "warning")
            return redirect(url_for("login"))
        
        

        # Prevent tenant login if not approved
        if user.role == "tenant" and user.verification_status != "Approved":
            flash("Your tenant account is pending admin approval.", "warning")
            return redirect(url_for("login"))

        # All good → log in
        login_user(user)
   
        

        if user.role == "admin":
            return redirect(url_for("admin_dashboard"))
        elif user.role == "owner":
            return redirect(url_for("owner_dashboard"))
        elif user.role == "tenant":
            return redirect(url_for("tenant_dashboard"))
        else:
            return redirect(url_for("home"))

    return render_template("login.html", form=form)


@app.route("/forgot-password")
def forgot_password():
    return render_template("forgot_password.html")
# ✅ Paste logout route right here
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for('login'))

@app.route("/admin/verify_owner/<int:owner_id>", methods=["POST"])
@login_required
def admin_verify_owner(owner_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    owner = User.query.get_or_404(owner_id)
    if owner.role == "owner":
        owner.verification_status = "Approved"
        db.session.commit()
        flash(f"Owner {owner.name} has been verified successfully!", "success")
    else:
        flash("Invalid user type.", "warning")

    return redirect(url_for("pending_owners"))


@app.route("/admin/reject_owner/<int:owner_id>", methods=["POST"])
@login_required
def admin_reject_owner(owner_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    owner = User.query.get_or_404(owner_id)
    if owner.role == "owner":
        owner.verification_status = "Rejected"
        db.session.commit()
        flash(f"Owner {owner.name} has been rejected.", "warning")

    return redirect(url_for("pending_owners"))

@app.route("/admin/verify_tenant/<int:tenant_id>", methods=["POST"])
@login_required
def admin_verify_tenant(tenant_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    tenant = User.query.get_or_404(tenant_id)
    if tenant.role == "tenant":
        tenant.verification_status = "Approved"
        db.session.commit()
        flash(f"Tenant {tenant.name} has been verified successfully!", "success")
    else:
        flash("Invalid user type.", "warning")

    return redirect(url_for("admin_pending_tenants"))


@app.route("/admin/reject_tenant/<int:tenant_id>", methods=["POST"])
@login_required
def admin_reject_tenant(tenant_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    tenant = User.query.get_or_404(tenant_id)
    if tenant.role == "tenant":
        tenant.verification_status = "Rejected"
        db.session.commit()
        flash(f"Tenant {tenant.name} has been rejected.", "warning")

    return redirect(url_for("admin_pending_tenants"))




@app.route('/register', methods=['GET','POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        # email unique?
        if User.query.filter_by(email=form.email.data.lower()).first():
            flash("Email already registered.", "warning")
            return render_template('register.html', form=form)
        user = User(
            name=form.name.data.strip(),
            email=form.email.data.lower().strip(),
            password=generate_password_hash(form.password.data),
            role=form.role.data
        )
        db.session.add(user)
        db.session.commit()
        flash("Account created! Please log in.", "success")
        return redirect(url_for('login'))
    return render_template('register.html', form=form)








@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))
    return render_template("admin/dashboard.html")  # loads dashboard.html from templates/admin/
   
# Show list of owners pending verification
@app.route("/admin/owners/pending")
@login_required
def pending_owners():
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))
    owners = User.query.filter_by(role="owner", verification_status="Pending").all()
    return render_template("admin/pending_owners.html", owners=owners)

# Detail page for an owner
@app.route("/admin/owners/<int:owner_id>", methods=["GET", "POST"])
@login_required
def owner_detail(owner_id):
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    owner = User.query.get_or_404(owner_id)

    if request.method == "POST":
        new_status = request.form.get("status")
        owner.verification_status = new_status
        db.session.commit()
        flash(f"Owner {owner.name}'s status updated to {new_status}", "success")
        return redirect(url_for("pending_owners"))

    return render_template("admin/owner_detailed.html", owner=owner)
 
# Show list of all owners (for editing/removing)
@app.route("/admin/owners/manage", methods=["GET", "POST"])
@login_required
def manage_owners():
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    owners = User.query.filter_by(role="owner").all()
    return render_template("admin/manage_owners.html", owners=owners)


# Remove an owner
@app.route("/admin/owners/<int:owner_id>/delete", methods=["POST"])
@login_required
def delete_owner(owner_id):
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    owner = User.query.get_or_404(owner_id)
    db.session.delete(owner)
    db.session.commit()
    flash(f"Owner {owner.name} has been removed.", "success")
    return redirect(url_for("manage_owners"))



# ----------------- Tenant Verification -----------------

# Show list of pending tenants
@app.route("/admin/tenants/pending")
@login_required
def admin_pending_tenants():
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    tenants = User.query.filter_by(role="tenant", verification_status="Pending").all()
    
    # Debug
    print("DEBUG: Pending tenants =", tenants)
    
    return render_template("admin/pending_tenants.html", tenants=tenants)



# Tenant detail + verification update
@app.route("/admin/tenants/<int:tenant_id>", methods=["GET", "POST"])
@login_required
def admin_tenant_detail(tenant_id):
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    tenant = User.query.get_or_404(tenant_id)

    if request.method == "POST":
        new_status = request.form.get("status")
        tenant.verification_status = new_status
        db.session.commit()
        flash(f"Tenant {tenant.name}'s status updated to {new_status}", "success")
        return redirect(url_for("admin_pending_tenants"))

    return render_template("admin/tenant_detail.html", tenant=tenant)




# Show list of all tenants (for editing/removing)
@app.route("/admin/tenants/manage", methods=["GET", "POST"])
@login_required
def manage_tenants():
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    tenants = User.query.filter_by(role="tenant").all()
    return render_template("admin/manage_tenants.html", tenants=tenants)


@app.route("/admin/tenants/<int:tenant_id>/delete", methods=["POST"])
@login_required
def admin_delete_tenant(tenant_id):
    if current_user.role != "admin":
        flash("Unauthorized", "danger")
        return redirect(url_for("home"))

    tenant = User.query.get_or_404(tenant_id)  # fixed variable name
    db.session.delete(tenant)
    db.session.commit()
    flash(f"Tenant {tenant.name} has been removed.", "success")
    return redirect(url_for("manage_tenants"))




@app.route('/admin/bookings')
def admin_bookings():
    registered_bookings = Booking.query.filter_by(status='confirmed').all()
    pending_bookings = Booking.query.filter_by(status='pending').all()
    all_bookings = Booking.query.all()   # 👈 Needed for Edit Bookings tab

    return render_template(
        'admin/bookings.html',
        registered_bookings=registered_bookings,
        pending_bookings=pending_bookings,
        all_bookings=all_bookings   # 👈 Pass this to template
    )


# --- Admin Bookings: View only ---

from sqlalchemy.orm import joinedload

@app.route('/admin/bookings/view')
@login_required
def admin_bookings_view():
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    pending = Booking.query.options(
        joinedload(Booking.tenant),
        joinedload(Booking.room).joinedload('property'),
        joinedload(Booking.room).joinedload('owner')
    ).filter_by(status='pending').all()

    registered = Booking.query.options(
        joinedload(Booking.tenant),
        joinedload(Booking.room).joinedload('property'),
        joinedload(Booking.room).joinedload('owner')
    ).filter_by(status='confirmed').all()

    return render_template(
        'admin/bookings.html',
        pending_bookings=pending,
        registered_bookings=registered
    )



# --- Admin Bookings: Edit (with reject option) ---
@app.route('/admin/bookings/edit')
@login_required
def admin_bookings_edit():
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    registered_bookings = Booking.query.filter_by(status='confirmed').all()
    pending_bookings = Booking.query.filter_by(status='pending').all()

    return render_template(
        'admin/bookings_edit.html',
        registered_bookings=registered_bookings,
        pending_bookings=pending_bookings
    )

# --- Admin Reject Booking ---
@app.route('/admin/bookings/reject/<int:booking_id>')
@login_required
def admin_reject_booking(booking_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    booking = Booking.query.get_or_404(booking_id)
    if booking.status == "rejected":
        flash("This booking has already been rejected.", "info")
    else:
        booking.status = "rejected"
        db.session.commit()
        flash(f"Booking ID {booking.id} has been rejected successfully.", "success")

    # 👇 Redirect back to the edit page
    return redirect(url_for('admin_bookings_edit'))



# ---------------- ADMIN: PROPERTIES MAIN PAGE ----------------
@app.route("/admin/properties")
@login_required
def admin_properties():
    properties = Property.query.all()
    rooms = Room.query.all()
    return render_template("admin/properties.html", properties=properties, rooms=rooms)



# ---------------- ADMIN: ADD PROPERTY ----------------
@app.route("/admin/add_property", methods=["GET", "POST"])
@login_required
def admin_add_property():
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("name")
        property_type = request.form.get("property_type")
        description = request.form.get("description")
        address = request.form.get("address")
        city = request.form.get("city")
        state = request.form.get("state")
        pincode = request.form.get("pincode")

        # Facilities
        amenities = ", ".join([
            amenity for amenity, enabled in {
                "WiFi": 'wifi' in request.form,
                "Meals": 'meals' in request.form,
                "AC": 'ac' in request.form,
                "Laundry": 'laundry' in request.form,
                "Parking": 'parking' in request.form,
                "Security": 'security' in request.form,
            }.items() if enabled
        ])

        new_property = Property(
            name=name,
            property_type=property_type,
            description=description,
            address=address,
            city=city,
            state=state,
            pincode=pincode,
            amenities=amenities,
            status="available",
            owner_id=None,
            num_rooms=0
        )

        db.session.add(new_property)
        db.session.commit()

        flash("Property added successfully! Now add rooms.", "success")
        return redirect(url_for("admin_add_room", property_id=new_property.id))

    return render_template("admin/add_property.html")


# ---------------- ADMIN: ADD ROOM ----------------
@app.route("/admin/add_room/<int:property_id>", methods=["GET", "POST"])
@login_required
def admin_add_room(property_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    property_obj = Property.query.get_or_404(property_id)

    if request.method == "POST":
        room_no = request.form.get("room_no")
        room_type = request.form.get("room_type")
        monthly_rate = request.form.get("monthly_rate")

        new_room = Room(
            room_no=room_no,
            type=room_type,
            price=monthly_rate,
            occupancy="available",
            property_id=property_id,
            owner_id=None
        )

        db.session.add(new_room)
        property_obj.num_rooms += 1
        db.session.commit()

        flash("Room added successfully!", "success")
        return redirect(url_for("admin_properties_edit"))

    return render_template("admin/add_room.html", property=property_obj)


# ---------------- ADMIN: EDIT PROPERTIES/ROOMS ----------------
@app.route("/admin/properties/edit")
@login_required
def admin_properties_edit():
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    properties = Property.query.all()
    rooms = Room.query.all()
    return render_template("admin/properties_edit.html", properties=properties, rooms=rooms)





# ---------------- ADMIN: DELETE PROPERTY ----------------
@app.route("/admin/property/<int:property_id>/delete", methods=["POST"])
@login_required
def admin_delete_property(property_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    property_obj = Property.query.get_or_404(property_id)
    db.session.delete(property_obj)
    db.session.commit()
    flash("Property deleted successfully!", "danger")
    return redirect(url_for("admin_properties_edit"))


# ---------------- ADMIN: DELETE ROOM ----------------
@app.route("/admin/room/<int:room_id>/delete", methods=["POST"])
@login_required
def admin_delete_room(room_id):
    if current_user.role != "admin":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    room = Room.query.get_or_404(room_id)
    db.session.delete(room)
    db.session.commit()
    flash("Room deleted successfully!", "danger")
    return redirect(url_for("admin_properties_edit"))




# ---------- Tenant pages ----------
@app.route("/tenant/dashboard", methods=['GET'])
@login_required
def tenant_dashboard():
    from models import Property, Booking
    from flask_login import current_user
    from extensions import db

    # Recent bookings for this tenant
    tenant = Tenant.query.filter_by(email=current_user.email).first()

    recent_bookings = []
    if tenant:
        recent_bookings = Booking.query.filter_by(tenant_id=tenant.id) \
                               .order_by(Booking.date.desc()) \
                               .limit(5) \
                               .all()

  

    # Get search inputs
    location = request.args.get('location', '').strip()
    property_type = request.args.get('property_type', '').strip()

    # Base query
    query = Property.query

    # Apply filters correctly
    if location:
        query = query.filter(
            (Property.city.ilike(f"%{location}%")) |
            (Property.address.ilike(f"%{location}%")) |
            (Property.state.ilike(f"%{location}%")) |
            (Property.pincode.ilike(f"%{location}%"))
        )
    if property_type:
        query = query.filter(Property.property_type.ilike(f"%{property_type}%"))

    # Get the filtered properties
    filtered_properties = query.all()

    return render_template(
        "tenant/dashboard.html",
        recent_bookings=recent_bookings,
        filtered_properties=filtered_properties,
        location=location,
        property_type=property_type
    )
    

  
#----- bookings list----
@app.route("/tenant/bookings")
@login_required
def tenant_bookings():
    from models import Booking, Tenant
    from flask_login import current_user

    # Get the tenant object for the current user
    tenant = Tenant.query.filter_by(email=current_user.email).first()

    if not tenant:
        flash("Tenant profile not found.", "danger")
        return redirect(url_for("tenant_dashboard"))

    # Get all bookings (both confirmed and pending)
    all_bookings = (
        Booking.query
        .filter_by(tenant_id=tenant.id)
        .order_by(Booking.date.desc())
        .all()
    )

    return render_template(
        "tenant/bookings.html",
        bookings=all_bookings
    )

# ---------- Tenant Booking Cancel Route ----------
@app.route('/cancel_booking/<int:booking_id>', methods=['POST'])
@login_required
def tenant_cancel_booking(booking_id):
    from models import Booking, Tenant
    from extensions import db
    from flask_login import current_user

    # Find the current tenant based on logged-in user
    tenant = Tenant.query.filter_by(email=current_user.email).first()

    if not tenant:
        flash("Tenant profile not found.", "danger")
        return redirect(url_for('tenant_dashboard'))

    # Get the booking
    booking = Booking.query.get_or_404(booking_id)

    # Check if this booking belongs to the logged-in tenant
    if booking.tenant_id != tenant.id:
        flash("You are not authorized to cancel this booking.", "danger")
        return redirect(url_for('tenant_bookings'))

    # Only allow cancel if not already cancelled/rejected
    if booking.status.lower() not in ['cancelled', 'rejected']:
        booking.status = 'Cancelled'
        db.session.commit()
        flash("Your booking has been cancelled successfully.", "success")
    else:
        flash("This booking cannot be cancelled.", "warning")

    return redirect(url_for('tenant_bookings'))





# ---------- TENANT PROFILE (view / edit / create) ----------
@app.route('/tenant/profile', methods=['GET', 'POST'])
@login_required
def tenant_profile():
    from models import Tenant
    from extensions import db
    from flask_login import current_user
    from datetime import datetime

    # Only tenants can access
    if current_user.role != "tenant":
        flash("Only tenants can access this page.", "danger")
        return redirect(url_for('home'))

    tenant = Tenant.query.filter_by(email=current_user.email).first()

    # ---------- Handle form submission ----------
    if request.method == 'POST':
        name = request.form.get('name')
        dob_str = request.form.get('dob')
        age = request.form.get('age')
        phone = request.form.get('phone')
        address = request.form.get('address')
        occupation = request.form.get('occupation')

        dob = datetime.strptime(dob_str, "%Y-%m-%d").date() if dob_str else None
        age = int(age) if age else None

        if tenant:
            # Update existing tenant
            tenant.name = name
            tenant.dob = dob
            tenant.age = age
            tenant.phone = phone
            tenant.address = address
            tenant.occupation = occupation
            
        else:
            # Create new tenant
            tenant = Tenant(
                email=current_user.email,
                name=name,
                dob=dob,
                age=age,
                phone=phone,
                address=address,
                occupation=occupation
            )
            db.session.add(tenant)
            flash("Tenant profile created successfully!", "success")
            
        # 🔹 Also update User Table (for synced info)
        current_user.name = name
        current_user.dob = dob
        current_user.age = age
        current_user.address = address

        db.session.commit()
        db.session.refresh(current_user)
        flash("Tenant profile updated successfully!", "success")
        return redirect(url_for('tenant_profile'))

    # ---------- GET request ----------
    edit_mode = request.args.get('edit') == '1'

    if tenant and not edit_mode:
        # Tenant exists and not editing → show view
        return render_template('tenant/tenant_profile_view.html', tenant=tenant)
    else:
        # Tenant doesn’t exist or editing → show form
        return render_template('tenant/tenant_profile.html', tenant=tenant)

# ---------- Main / Home Route ----------
@app.route('/')
def index():
    return redirect(url_for('properties'))

from sqlalchemy import func


#-----browse properties----------
@app.route('/properties')
def properties():
    city = request.args.get('location', '').strip()
    prop_type = request.args.get('property_type', '').strip()
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    


    query = Property.query

    # Apply city filter
    if city:
        query = query.filter(Property.city.ilike(f"%{city}%"))

    # Apply property type filter
    if prop_type and prop_type != "All Types":
        query = query.filter(Property.property_type == prop_type)

    # 🔹 Price filtering logic
    if min_price is not None or max_price is not None:
        min_rate_subq = (
            db.session.query(
                Room.property_id,
                func.min(Room.monthly_rate).label('min_rate')
            )
            .group_by(Room.property_id)
            .subquery()
        )

        query = query.outerjoin(min_rate_subq, Property.id == min_rate_subq.c.property_id)

        if min_price is not None:
            query = query.filter(min_rate_subq.c.min_rate >= min_price)
        if max_price is not None:
            query = query.filter(min_rate_subq.c.min_rate <= max_price)

    properties_list = query.order_by(Property.id.desc()).all()

    # 🔹 Compute and attach starting price
    for prop in properties_list:
        min_room = (
            Room.query
            .filter(Room.property_id == prop.id, Room.monthly_rate.isnot(None))
            .order_by(Room.monthly_rate.asc())
            .first()
        )
        prop.starting_price = min_room.monthly_rate if min_room else None
        print(f"{prop.name}: starting_price = {prop.starting_price}")  # Debug log

    # For dropdown list of cities
    all_cities = [c[0] for c in Property.query.with_entities(Property.city).distinct() if c[0]]

    return render_template(
        'properties.html',
        properties=properties_list,
        all_cities=all_cities
    )


@app.route('/properties/<int:property_id>/rooms')
def property_rooms(property_id):
    prop = Property.query.get_or_404(property_id)
    rooms = (
        Room.query
        .filter_by(property_id=property_id)
        .order_by(Room.monthly_rate.asc())  # cheapest first
        .all()
    )
    return render_template('rooms.html', rooms=rooms, property=prop)

from flask import request, redirect, flash, url_for


#-------review----------
@app.route('/properties/<int:property_id>/reviews', methods=['POST'])
@login_required
def submit_review(property_id):
    if current_user.role != 'tenant':
        flash("Only tenants can submit reviews.", "danger")
        return redirect(url_for('property_detail', property_id=property_id))
    
    rating = int(request.form.get('rating'))
    comment = request.form.get('comment')
    tenant_name = current_user.name

    new_review = Review(
        tenant_name=tenant_name,
        rating=rating,
        comment=comment,
        property_id=property_id
    )
    db.session.add(new_review)
    db.session.commit()
    flash("Review submitted successfully!", "success")
    return redirect(url_for('property_detail', property_id=property_id))


#--------to fetch all reviews dynamically-----
@app.route('/properties/<int:property_id>/reviews/all')
def get_all_reviews(property_id):
    property_obj = Property.query.get_or_404(property_id)
    reviews = property_obj.reviews

    review_html = ""
    for review in reviews:
        # Repeat gold stars visually instead of just showing the number
        stars_html = ''.join('<i class="fa fa-star text-warning"></i>' for _ in range(review.rating))
        stars_html += ''.join('<i class="fa fa-star text-secondary"></i>' for _ in range(5 - review.rating))

        review_html += f"""
        <div class="mb-3 p-3 rounded" style="background: rgba(255,255,255,0.15);">
            <strong>{review.tenant_name}</strong><br>
            {stars_html}
            <p>{review.comment}</p>
            <small class="text-light">{review.date.strftime('%d %b %Y')}</small>
        </div>
        """
    return review_html




# ----------room pages ----------
# ---------- Room Listing Page ----------
@app.route('/rooms')
def rooms():
    rooms_list = (
        db.session.query(Room, Property)
        .join(Property, Room.property_id == Property.id)
        .order_by(Room.monthly_rate.asc())
        .all()
    )
    # rooms_list is a list of tuples: (room, property)
    return render_template('rooms.html', rooms=rooms_list)
 

## ---------- Property Details Page ----------
@app.route('/property/<int:property_id>')
def property_detail(property_id):
    from models import Property, Room, User, Booking
    prop = Property.query.get_or_404(property_id)
    rooms = Room.query.filter_by(property_id=property_id).order_by(Room.id.desc()).all()
    
    # ✅ You can directly access the owner using the relationship
    owner = prop.owner

    # -----------------------------
    # Calculate availability for each room
    for room in rooms:
        # Count only confirmed bookings that overlap with current date
        # Convert both sides to DATE for consistent comparison
        today = datetime.utcnow().date()
        active_bookings_count = db.session.query(func.count(Booking.id)).filter(
            Booking.room_id == room.id,
            Booking.status == 'confirmed',
            func.date(Booking.check_in) <= today,
            func.date(Booking.check_out) >= today
        ).scalar()


        # Available slots
        room.available_slots = max(room.capacity - active_bookings_count, 0)

        # Determine occupancy status for template
        room.occupancy = 'available' if room.available_slots > 0 else 'full'
    # -----------------------------

    # Assuming Property has 'owner_id' -> User.id relationship
    owner = None
    if hasattr(prop, 'owner_id'):
        owner = User.query.get(prop.owner_id)

    return render_template('property_detail.html', property=prop, rooms=rooms, owner=owner)


# ---------- Booking Page ----------
@app.route('/book/<int:room_id>', methods=['GET', 'POST'])
@login_required
def book_room(room_id):
    from models import Room, Property, Booking, Tenant
    from datetime import datetime
    from extensions import db
    from flask_login import current_user
    from flask import flash, redirect, url_for, render_template

    room = Room.query.get_or_404(room_id)
    property = Property.query.get(room.property_id)

    # --- CASE 1: If not a tenant ---
    if current_user.role != "tenant":
        flash("Only tenants are allowed to book rooms.", "danger")
        return redirect(url_for('tenant_profile'))

    # --- CASE 2: Tenant but no profile found ---
    tenant = Tenant.query.filter_by(email=current_user.email).first()
    if not tenant:
        flash("Please complete your tenant profile before booking.", "warning")
        return redirect(url_for('tenant_profile'))

    # --- CASE 3: Tenant with profile, proceed with booking ---
    if request.method == 'POST':
        booking_type = request.form.get('booking_type')
        check_in = request.form.get('check_in')
        check_out = request.form.get('check_out')
        guests = int(request.form.get('guests'))
        special_requests = request.form.get('special_requests')

        # --- CHECK AVAILABILITY ---
        today = datetime.utcnow().date()

        # Count only active confirmed bookings overlapping today
        active_bookings_count = db.session.query(func.count(Booking.id)).filter(
        Booking.room_id == room.id,
        Booking.status == 'confirmed',
        func.date(Booking.check_in) <= today,
        func.date(Booking.check_out) >= today
         ).scalar()

        # Available slots
        available_slots = max(room.capacity - active_bookings_count, 0)

        if guests > available_slots:
            flash(f"Cannot book {guests} guest(s). Only {available_slots} slot(s) available in this room.", "danger")
            return redirect(url_for('property_detail', property_id=room.property_id))

        # Convert date strings to datetime objects
        check_in_date = datetime.strptime(check_in, '%Y-%m-%d')
        check_out_date = datetime.strptime(check_out, '%Y-%m-%d')

        # Create and save booking record
        new_booking = Booking(
            room_id=room.id,
            user_id=current_user.id,
            tenant_id=tenant.id,
            status='pending',
            date=datetime.utcnow(),
            booking_type=booking_type,
            check_in=check_in_date,
            check_out=check_out_date,
            guests=guests,
            special_requests=special_requests
        )

        db.session.add(new_booking)
        db.session.commit()

        flash('Booking request submitted successfully!', 'success')
        return redirect(url_for('booking_details', booking_id=new_booking.id))

    return render_template('tenant/book_room.html', room=room, property=property)

 
 # ---------- Booking Details ----------
@app.route("/tenant/booking/<int:booking_id>")
@login_required
def booking_details(booking_id):
    from models import Booking, Room, Property, User, Tenant
    from flask_login import current_user
    from flask import flash, redirect, url_for, render_template

    # ✅ Get current tenant
    tenant = Tenant.query.filter_by(email=current_user.email).first()
    if not tenant:
        flash("Tenant profile not found.", "danger")
        return redirect(url_for("tenant_dashboard"))

    # ✅ Fetch the booking
    booking = Booking.query.get_or_404(booking_id)

    # ✅ Ensure that this booking belongs to the current tenant
    if booking.tenant_id != tenant.id:
        flash("You are not authorized to view this booking.", "danger")
        return redirect(url_for("tenant_bookings"))

    # ✅ Get related room and property info
    room = Room.query.get(booking.room_id)
    property = Property.query.get(room.property_id) if room else None
    owner = User.query.get(property.owner_id) if property and property.owner_id else None

    return render_template(
        "tenant/booking_details.html",
        booking=booking,
        room=room,
        property=property,
        owner=owner,
    )
# ---------- Cancel Booking ----------
@app.route("/tenant/booking/<int:booking_id>/cancel", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    from models import Booking, Tenant
    from flask_login import current_user
    from flask import flash, redirect, url_for

    tenant = Tenant.query.filter_by(email=current_user.email).first()
    if not tenant:
        flash("Tenant profile not found.", "danger")
        return redirect(url_for("tenant_dashboard"))

    booking = Booking.query.get_or_404(booking_id)

    # Ensure the booking belongs to this tenant
    if booking.tenant_id != tenant.id:
        flash("You are not authorized to cancel this booking.", "danger")
        return redirect(url_for("tenant_dashboard"))

    # Update the booking status
    booking.status = "cancelled"
    from app import db
    db.session.commit()
    db.session.refresh(booking)

    flash("Your booking has been cancelled successfully.", "success")
    return redirect(url_for("tenant_dashboard"))


# ---------- OWNER DASHBOARD ----------
@app.route('/owner/dashboard')
@login_required
def owner_dashboard():
    # Only owners can access
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    # Fetch all properties for the logged-in owner
    properties = Property.query.filter_by(owner_id=current_user.id).all()

    return render_template('owner/dashboard.html', properties=properties)

@app.route('/owner/profile/edit', methods=['GET', 'POST'])
@login_required
def owner_edit_profile():
    from extensions import db
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    if request.method == "POST":
        current_user.name = request.form.get("name")
        current_user.email = request.form.get("email")
        current_user.dob = request.form.get("dob")
        current_user.age = request.form.get("age")
        current_user.address = request.form.get("address")
        db.session.commit()
        db.session.refresh(current_user) # 🔹 Ensure fresh values
        flash("Profile updated successfully!", "success")
        return redirect(url_for("owner_profile"))

    return render_template("owner/owner_profile.html", owner=current_user)

@app.route("/owner/profile")
@login_required
def owner_profile():
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))
    
    # Render a page that just displays the profile attributes
    return render_template("owner/owner_profile_view.html", owner=current_user)


# ---------- ADD PROPERTY PAGE (Owner) ----------
@app.route("/owner/add_property", methods=["GET", "POST"])
@login_required
def owner_add_property():
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    if request.method == "POST":
        # Retrieve form data
        name = request.form.get("name")
        property_type = request.form.get("property_type")
        description = request.form.get("description")
        address = request.form.get("address")
        city = request.form.get("city")
        state = request.form.get("state")
        pincode = request.form.get("pincode")
        
        try:
           lat = float(request.form.get("lat")) if request.form.get("lat") else None
           lng = float(request.form.get("lng")) if request.form.get("lng") else None
        except ValueError:
            flash("Invalid latitude or longitude values.", "danger")
            return redirect(url_for("owner_add_property"))



        # Facilities (checkbox values)
        wifi = 'wifi' in request.form
        meals = 'meals' in request.form
        ac = 'ac' in request.form
        laundry = 'laundry' in request.form
        parking = 'parking' in request.form
        security = 'security' in request.form

        # ✅ Save property to database
        new_property = Property(
            name=name,
            property_type=property_type,
            description=description,
            address=address,
            city=city,
            state=state,
            pincode=pincode,
            lat=lat,
            lng=lng,
            num_rooms=0,
            owner_id=current_user.id,
            amenities=", ".join([
                amenity for amenity, enabled in {
                    "WiFi": wifi,
                    "Meals": meals,
                    "AC": ac,
                    "Laundry": laundry,
                    "Parking": parking,
                    "Security": security
                }.items() if enabled
            ]),
            status="available"
        )

        db.session.add(new_property)
        db.session.commit()

        flash("Property added successfully! Now add your rooms.", "success")

        # ✅ Redirect to Add Room page with this property's ID
        return redirect(url_for("owner_add_room", property_id=new_property.id))
    
    # ✅ Show Add Property form
    return render_template("owner/add_property.html")
# ---------- ADD ROOM PAGE (Owner) ----------
@app.route("/owner/add_room/<int:property_id>", methods=["GET", "POST"])
@login_required
def owner_add_room(property_id):
    # Ensure only owners can access
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    property_obj = Property.query.get_or_404(property_id)

    if request.method == "POST":
        room_no = request.form.get("room_no")
        room_type = request.form.get("room_type")
        capacity = request.form.get("capacity")
        daily_rate = request.form.get("daily_rate")
        monthly_rate = request.form.get("monthly_rate")
        security_deposit = request.form.get("security_deposit")

        attached_bathroom = 'attached_bathroom' in request.form
        balcony = 'balcony' in request.form

        new_room = Room(
            room_no=room_no,
            type=room_type,
            capacity=int(capacity),
            daily_rate=float(daily_rate),
            monthly_rate=float(monthly_rate),
            security_deposit=float(security_deposit),
            occupancy="available",
            attached_bathroom=attached_bathroom,
            balcony=balcony,
            property_id=property_id,
            owner_id=current_user.id
)


        db.session.add(new_room)
        property_obj.num_rooms += 1
        db.session.commit()

        flash("Room added successfully!", "success")
        return redirect(url_for("owner_dashboard"))

    return render_template("owner/add_room.html", property=property_obj)

# ---------------- OWNER PROPERTY DETAILS PAGE ----------------
@app.route("/owner/property/<int:property_id>")
@login_required
def owner_property_details(property_id):
    from sqlalchemy import func
    from datetime import datetime

    # ✅ Fetch property and check access
    property_obj = Property.query.get_or_404(property_id)
    if property_obj.owner_id != current_user.id:
        flash("Unauthorized access!", "danger")
        return redirect(url_for("owner_dashboard"))

    # ✅ Get all rooms under that property
    rooms = (
        Room.query
        .filter_by(property_id=property_id)
        .order_by(Room.monthly_rate.asc())
        .all()
    )

    # ✅ Calculate available slots for each room
    today = datetime.utcnow().date()
    for room in rooms:
        active_bookings_count = (
            db.session.query(func.count(Booking.id))
            .filter(
                Booking.room_id == room.id,
                Booking.status == 'confirmed',
                func.date(Booking.check_in) <= today,
                func.date(Booking.check_out) >= today
            )
            .scalar()
        )

        # Compute available slots and occupancy
        room.available_slots = max(room.capacity - active_bookings_count, 0)
        room.occupancy = "available" if room.available_slots > 0 else "full"

    # ✅ Render the template
    return render_template(
        "owner/property_details.html",
        property=property_obj,
        rooms=rooms
    )

    
@app.route("/owner/edit_property/<int:property_id>", methods=["GET", "POST"])
@login_required
def owner_edit_property(property_id):
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    property_obj = Property.query.get_or_404(property_id)

    if property_obj.owner_id != current_user.id:
        flash("You are not authorized to edit this property.", "danger")
        return redirect(url_for("owner_dashboard"))

    if request.method == "POST":
        # Update the property with submitted form data
        property_obj.name = request.form["name"]
        property_obj.property_type = request.form["property_type"]
        property_obj.description = request.form["description"]
        property_obj.address = request.form["address"]
        property_obj.city = request.form["city"]
        property_obj.state = request.form["state"]
        property_obj.pincode = request.form["pincode"]
        property_obj.lat = request.form.get("lat")
        property_obj.lng = request.form.get("lng")
        # Add facilities if you are storing them as a CSV string
        amenities = []
        for amenity in ['wifi','meals','ac','laundry','parking','security']:
            if amenity in request.form:
                amenities.append(amenity)
        property_obj.amenities = ",".join(amenities)

        db.session.commit()
        flash("Property updated successfully!", "success")
        return redirect(url_for("owner_property_details", property_id=property_id))

    # Render the same add_property template
    return render_template("owner/edit_property.html", property=property_obj)


@app.route("/owner/property/<int:property_id>/add_room", methods=["GET", "POST"])
@login_required
def add_room_to_property(property_id):
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    property_obj = Property.query.get_or_404(property_id)

    if property_obj.owner_id != current_user.id:
        flash("You are not authorized to add rooms to this property.", "danger")
        return redirect(url_for("owner_dashboard"))

    if request.method == "POST":
        room_no = request.form["room_no"]
        room_type = request.form["room_type"]  # ✅ fixed here
        capacity = request.form["capacity"]
        daily_rate = request.form["daily_rate"]
        monthly_rate = request.form["monthly_rate"]
        security_deposit = request.form["security_deposit"]
        attached_bathroom = "attached_bathroom" in request.form
        balcony = "balcony" in request.form

        new_room = Room(
            room_no=room_no,
            type=room_type,
            capacity=capacity,
            daily_rate=daily_rate,
            monthly_rate=monthly_rate,
            security_deposit=security_deposit,
            attached_bathroom=attached_bathroom,
            balcony=balcony,
            occupancy="available",
            property_id=property_id,
            owner_id=current_user.id  # ✅ add owner link
        )
        db.session.add(new_room)
        db.session.commit()
        flash("Room added successfully!", "success")
        return redirect(url_for("owner_property_details", property_id=property_id))

    return render_template("owner/add_room.html", property=property_obj)
@app.route("/owner/room/<int:room_id>/edit", methods=["GET", "POST"])
@login_required
def owner_edit_room(room_id):
    if current_user.role != "owner":
        flash("Unauthorized access!", "danger")
        return redirect(url_for("home"))

    room = Room.query.get_or_404(room_id)
    property_obj = Property.query.get_or_404(room.property_id)

    if property_obj.owner_id != current_user.id:
        flash("You are not authorized to edit this room.", "danger")
        return redirect(url_for("owner_dashboard"))

    if request.method == "POST":
        room.room_no = request.form["room_no"]
        room.type = request.form["type"]
        room.capacity = request.form.get("capacity", room.capacity)
        room.daily_rate = request.form.get("daily_rate", room.daily_rate)
        room.monthly_rate = request.form.get("monthly_rate", room.monthly_rate)
        room.security_deposit = request.form.get("security_deposit", room.security_deposit)
        room.attached_bathroom = 'attached_bathroom' in request.form
        room.balcony = 'balcony' in request.form
        db.session.commit()
        flash("Room updated successfully!", "success")
        return redirect(url_for("owner_property_details", property_id=room.property_id))

    return render_template("owner/edit_room.html", room=room)

@app.route("/owner/property/<int:property_id>/upload_image", methods=["POST"])
@login_required
def owner_upload_property_image(property_id):
    property_obj = Property.query.get_or_404(property_id)
    if current_user.id != property_obj.owner_id:
        flash("Unauthorized!", "danger")
        return redirect(url_for("owner_property_details", property_id=property_id))

    if 'property_image' not in request.files:
        flash("No file selected!", "warning")
        return redirect(url_for("owner_property_details", property_id=property_id))

    file = request.files['property_image']
    if file.filename == "":
        flash("No file selected!", "warning")
        return redirect(url_for("owner_property_details", property_id=property_id))

    # Save file
    filename = secure_filename(file.filename)
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

    # Update property
    property_obj.image = filename
    db.session.commit()
    flash("Property image updated successfully!", "success")
    return redirect(url_for("owner_property_details", property_id=property_id))


# ---------- OWNER BOOKINGS PAGE ----------
@app.route('/owner/bookings')
@login_required
def owner_bookings():
    if current_user.role != 'owner':
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    # Get all bookings for rooms owned by this owner
    bookings = (
        Booking.query
        .join(Room)
        .join(Property)
        .filter(Room.owner_id == current_user.id)
        .order_by(Booking.id.desc())
        .all()
    )

    return render_template('owner/bookings.html', bookings=bookings)

# ---------- OWNER: Pending Booking Requests ----------
@app.route('/owner/bookings/pending')
@login_required
def owner_pending_bookings():
    if current_user.role != 'owner':
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    bookings = (
        Booking.query
        .join(Room)
        .join(Property)
        .filter(Room.owner_id == current_user.id, Booking.status == 'pending')
        .order_by(Booking.id.desc())
        .all()
    )
    return render_template('owner/pending_bookings.html', bookings=bookings)


# ---------- OWNER: Confirm Booking ----------
@app.route('/owner/bookings/<int:booking_id>/confirm')
@login_required
def owner_confirm_booking(booking_id):
    if current_user.role != 'owner':
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    booking = Booking.query.get_or_404(booking_id)

    # Ensure the booking belongs to the owner’s room
    if booking.room.owner_id != current_user.id:
        flash("Unauthorized booking access.", "danger")
        return redirect(url_for('owner_pending_bookings'))

    booking.status = 'confirmed'
    db.session.commit()
    flash(f"Booking #{booking.id} confirmed successfully!", "success")
    return redirect(url_for('owner_pending_bookings'))


# ---------- OWNER: Reject Booking ----------
@app.route('/owner/bookings/<int:booking_id>/reject')
@login_required
def owner_reject_booking(booking_id):
    if current_user.role != 'owner':
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    booking = Booking.query.get_or_404(booking_id)
    if booking.room.owner_id != current_user.id:
        flash("Unauthorized booking access.", "danger")
        return redirect(url_for('owner_pending_bookings'))

    booking.status = 'rejected'
    db.session.commit()
    flash(f"Booking #{booking.id} has been rejected.", "warning")
    return redirect(url_for('owner_pending_bookings'))


# ---------- OWNER: Confirmed Bookings ----------
@app.route('/owner/bookings/confirmed')
@login_required
def owner_confirmed_bookings():
    if current_user.role != 'owner':
        flash("Unauthorized access!", "danger")
        return redirect(url_for('home'))

    bookings = (
        Booking.query
        .join(Room)
        .join(Property)
        .filter(Room.owner_id == current_user.id, Booking.status == 'confirmed')
        .order_by(Booking.id.desc())
        .all()
    )
    return render_template('owner/confirmed_bookings.html', bookings=bookings)



@app.context_processor
def inject_current_year():
    from datetime import datetime
    return {'current_year': datetime.now().year}


if __name__ == '__main__':
    app.run(debug=True)

