import os
import secrets
import sqlite3

from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort
)

from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from flask_wtf.csrf import CSRFProtect

from database import get_db, init_db


app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY", secrets.token_hex(32)
)

CSRFProtect(app)


ORDER_STATUSES = [
    "Pending",
    "Confirmed",
    "Preparing",
    "Out for Delivery",
    "Delivered",
    "Cancelled"
]


# ---------------- HOME ----------------

@app.route("/")
def home():
    if "user_id" in session:
        if session.get("role") == "admin":
            return redirect(url_for("admin_dashboard"))

        return redirect(url_for("customer_dashboard"))

    return redirect(url_for("login"))


# ---------------- AUTHENTICATION ----------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not email or not password:
            flash("All fields are required.", "error")

        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")

        elif password != confirm_password:
            flash("Passwords do not match.", "error")

        else:

            conn = get_db()

            try:
                conn.execute("""
                    INSERT INTO users
                    (username, email, password, role)
                    VALUES (?, ?, ?, 'customer')
                """, (
                    username,
                    email,
                    generate_password_hash(password)
                ))

                conn.commit()
                flash("Account created successfully! Please login.", "success")
                return redirect(url_for("login"))

            except sqlite3.IntegrityError:
                flash("Email already registered.", "error")

            finally:
                conn.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()

        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        conn.close()

        if user and check_password_hash(user["password"], password):

            session.clear()

            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]

            flash("Welcome back!", "success")

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("customer_dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()
    flash("You have logged out successfully.", "success")

    return redirect(url_for("login"))


# ---------------- ACCESS CONTROL ----------------

def login_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login first.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            abort(403)

        return function(*args, **kwargs)

    return wrapper


def customer_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "customer":
            abort(403)

        return function(*args, **kwargs)

    return wrapper


# ---------------- CUSTOMER DASHBOARD ----------------

@app.route("/customer/dashboard")
@customer_required
def customer_dashboard():

    conn = get_db()

    restaurants = conn.execute("""
        SELECT * FROM restaurants
        WHERE available = 1
        ORDER BY id DESC LIMIT 4
    """).fetchall()

    conn.close()

    return render_template(
        "customer/dashboard.html",
        restaurants=restaurants
    )


# ---------------- RESTAURANTS ----------------

@app.route("/customer/restaurants")
@customer_required
def customer_restaurants():

    search = request.args.get("search", "").strip()

    conn = get_db()

    restaurants = conn.execute("""
        SELECT * FROM restaurants
        WHERE available = 1
        AND (name LIKE ? OR description LIKE ?)
        ORDER BY name
    """, (f"%{search}%", f"%{search}%")).fetchall()

    conn.close()

    return render_template(
        "customer/restaurants.html",
        restaurants=restaurants,
        search=search
    )


# ---------------- FOOD MENU ----------------

@app.route("/customer/menu/<int:restaurant_id>")
@customer_required
def customer_menu(restaurant_id):

    conn = get_db()

    restaurant = conn.execute("""
        SELECT * FROM restaurants
        WHERE id = ? AND available = 1
    """, (restaurant_id,)).fetchone()

    if not restaurant:
        conn.close()
        abort(404)

    search = request.args.get("search", "").strip()

    foods = conn.execute("""
        SELECT * FROM food_items
        WHERE restaurant_id = ?
        AND available = 1
        AND (name LIKE ? OR description LIKE ?)
    """, (
        restaurant_id,
        f"%{search}%",
        f"%{search}%"
    )).fetchall()

    conn.close()

    return render_template(
        "customer/menu.html",
        restaurant=restaurant,
        foods=foods,
        search=search
    )


# ---------------- ADD TO CART ----------------

@app.route("/customer/add-to-cart/<int:food_id>", methods=["POST"])
@customer_required
def add_to_cart(food_id):

    conn = get_db()

    food = conn.execute("""
        SELECT * FROM food_items
        WHERE id = ? AND available = 1
    """, (food_id,)).fetchone()

    if not food:
        conn.close()
        flash("Food item is unavailable.", "error")
        return redirect(url_for("customer_restaurants"))

    existing = conn.execute("""
        SELECT id FROM cart
        WHERE user_id = ? AND food_id = ?
    """, (session["user_id"], food_id)).fetchone()

    if existing:

        conn.execute("""
            UPDATE cart SET quantity = quantity + 1
            WHERE id = ?
        """, (existing["id"],))

    else:

        conn.execute("""
            INSERT INTO cart (user_id, food_id, quantity)
            VALUES (?, ?, 1)
        """, (session["user_id"], food_id))

    conn.commit()
    conn.close()

    flash("Food added to cart!", "success")

    return redirect(request.referrer or url_for("customer_restaurants"))


# ---------------- CART ----------------

@app.route("/customer/cart")
@customer_required
def customer_cart():

    conn = get_db()

    items = conn.execute("""
        SELECT cart.id, cart.quantity,
               food_items.name,
               food_items.price,
               food_items.image,
               (cart.quantity * food_items.price) AS subtotal
        FROM cart
        JOIN food_items ON cart.food_id = food_items.id
        WHERE cart.user_id = ?
    """, (session["user_id"],)).fetchall()

    total = sum(item["subtotal"] for item in items)

    conn.close()

    return render_template(
        "customer/cart.html",
        items=items,
        total=total
    )


@app.route("/customer/cart/update/<int:cart_id>", methods=["POST"])
@customer_required
def update_cart(cart_id):

    quantity = request.form.get("quantity", type=int)

    if quantity is None or quantity < 1 or quantity > 50:
        flash("Enter a valid quantity.", "error")
        return redirect(url_for("customer_cart"))

    conn = get_db()

    conn.execute("""
        UPDATE cart SET quantity = ?
        WHERE id = ? AND user_id = ?
    """, (quantity, cart_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Cart updated.", "success")

    return redirect(url_for("customer_cart"))


@app.route("/customer/cart/remove/<int:cart_id>", methods=["POST"])
@customer_required
def remove_cart(cart_id):

    conn = get_db()

    conn.execute("""
        DELETE FROM cart
        WHERE id = ? AND user_id = ?
    """, (cart_id, session["user_id"]))

    conn.commit()
    conn.close()

    flash("Item removed from cart.", "success")

    return redirect(url_for("customer_cart"))


# ---------------- CHECKOUT ----------------

@app.route("/customer/checkout", methods=["GET", "POST"])
@customer_required
def checkout():

    conn = get_db()

    items = conn.execute("""
        SELECT cart.food_id, cart.quantity,
               food_items.name, food_items.price,
               food_items.available
        FROM cart
        JOIN food_items ON cart.food_id = food_items.id
        WHERE cart.user_id = ?
    """, (session["user_id"],)).fetchall()

    if not items:
        conn.close()
        flash("Your cart is empty.", "error")
        return redirect(url_for("customer_cart"))

    total = sum(item["price"] * item["quantity"] for item in items)

    if request.method == "POST":

        address = request.form.get("address", "").strip()
        phone = request.form.get("phone", "").strip()

        if not address or not phone:
            flash("Please enter delivery details.", "error")

        elif not phone.isdigit() or len(phone) != 10:
            flash("Enter a valid 10-digit phone number.", "error")

        elif any(not item["available"] for item in items):
            flash("Some food items are unavailable.", "error")

        else:

            # Verify prices and totals again on the backend.

            order_total = sum(
                item["price"] * item["quantity"]
                for item in items
            )

            cursor = conn.execute("""
                INSERT INTO orders
                (user_id, total, address, phone, payment_method)
                VALUES (?, ?, ?, ?, 'Cash on Delivery')
            """, (
                session["user_id"],
                order_total,
                address,
                phone
            ))

            order_id = cursor.lastrowid

            for item in items:

                conn.execute("""
                    INSERT INTO order_items
                    (order_id, food_name, price, quantity)
                    VALUES (?, ?, ?, ?)
                """, (
                    order_id,
                    item["name"],
                    item["price"],
                    item["quantity"]
                ))

            conn.execute(
                "DELETE FROM cart WHERE user_id = ?",
                (session["user_id"],)
            )

            conn.commit()
            conn.close()

            flash("Your order has been placed successfully!", "success")

            return redirect(url_for("customer_orders"))

    conn.close()

    return render_template(
        "customer/checkout.html",
        items=items,
        total=total
    )


# ---------------- ORDER HISTORY ----------------

@app.route("/customer/orders")
@customer_required
def customer_orders():

    conn = get_db()

    orders = conn.execute("""
        SELECT * FROM orders
        WHERE user_id = ?
        ORDER BY created_at DESC
    """, (session["user_id"],)).fetchall()

    conn.close()

    return render_template(
        "customer/orders.html",
        orders=orders
    )


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():

    conn = get_db()

    stats = {
        "users": conn.execute(
            "SELECT COUNT(*) FROM users WHERE role='customer'"
        ).fetchone()[0],

        "restaurants": conn.execute(
            "SELECT COUNT(*) FROM restaurants"
        ).fetchone()[0],

        "foods": conn.execute(
            "SELECT COUNT(*) FROM food_items"
        ).fetchone()[0],

        "orders": conn.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]
    }

    conn.close()

    return render_template("admin/dashboard.html", stats=stats)


# ---------------- ADMIN RESTAURANTS ----------------

@app.route("/admin/restaurants")
@admin_required
def admin_restaurants():

    conn = get_db()

    restaurants = conn.execute(
        "SELECT * FROM restaurants ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "admin/restaurants.html",
        restaurants=restaurants
    )


@app.route("/admin/restaurants/add", methods=["GET", "POST"])
@admin_required
def add_restaurant():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        image = request.form.get("image", "🍽️").strip()

        if not name:
            flash("Restaurant name is required.", "error")

        else:

            conn = get_db()

            conn.execute("""
                INSERT INTO restaurants (name, description, image)
                VALUES (?, ?, ?)
            """, (name, description, image))

            conn.commit()
            conn.close()

            flash("Restaurant added successfully!", "success")

            return redirect(url_for("admin_restaurants"))

    return render_template("admin/add_restaurant.html", restaurant=None)


@app.route("/admin/restaurants/edit/<int:restaurant_id>", methods=["GET", "POST"])
@admin_required
def edit_restaurant(restaurant_id):

    conn = get_db()

    restaurant = conn.execute(
        "SELECT * FROM restaurants WHERE id = ?",
        (restaurant_id,)
    ).fetchone()

    if not restaurant:
        conn.close()
        abort(404)

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        image = request.form.get("image", "🍽️").strip()
        available = 1 if request.form.get("available") else 0

        if not name:
            flash("Restaurant name is required.", "error")
        else:
            conn.execute("""
                UPDATE restaurants
                SET name=?, description=?, image=?, available=?
                WHERE id=?
            """, (name, description, image, available, restaurant_id))

            conn.commit()
            conn.close()

            flash("Restaurant updated successfully!", "success")

            return redirect(url_for("admin_restaurants"))

    conn.close()

    return render_template(
        "admin/add_restaurant.html",
        restaurant=restaurant
    )


@app.route("/admin/restaurants/delete/<int:restaurant_id>", methods=["POST"])
@admin_required
def delete_restaurant(restaurant_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM restaurants WHERE id = ?",
        (restaurant_id,)
    )

    conn.commit()
    conn.close()

    flash("Restaurant deleted.", "success")

    return redirect(url_for("admin_restaurants"))


# ---------------- ADMIN FOOD ITEMS ----------------

@app.route("/admin/food-items")
@admin_required
def admin_food_items():

    conn = get_db()

    foods = conn.execute("""
        SELECT food_items.*, restaurants.name AS restaurant_name
        FROM food_items
        JOIN restaurants ON food_items.restaurant_id = restaurants.id
        ORDER BY food_items.id DESC
    """).fetchall()

    conn.close()

    return render_template("admin/food_items.html", foods=foods)


@app.route("/admin/food/add", methods=["GET", "POST"])
@admin_required
def add_food():

    conn = get_db()

    restaurants = conn.execute(
        "SELECT * FROM restaurants"
    ).fetchall()

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        image = request.form.get("image", "🍽️").strip()
        restaurant_id = request.form.get("restaurant_id", type=int)
        price = request.form.get("price", type=float)

        restaurant = conn.execute(
            "SELECT id FROM restaurants WHERE id = ?",
            (restaurant_id,)
        ).fetchone()

        if not name or price is None or price <= 0 or not restaurant:
            flash("Enter valid food details.", "error")

        else:

            conn.execute("""
                INSERT INTO food_items
                (restaurant_id, name, description, price, image)
                VALUES (?, ?, ?, ?, ?)
            """, (restaurant_id, name, description, price, image))

            conn.commit()
            conn.close()

            flash("Food item added successfully!", "success")

            return redirect(url_for("admin_food_items"))

    conn.close()

    return render_template(
        "admin/add_food.html",
        restaurants=restaurants,
        food=None
    )


@app.route("/admin/food/edit/<int:food_id>", methods=["GET", "POST"])
@admin_required
def edit_food(food_id):

    conn = get_db()

    food = conn.execute(
        "SELECT * FROM food_items WHERE id = ?",
        (food_id,)
    ).fetchone()

    if not food:
        conn.close()
        abort(404)

    restaurants = conn.execute(
        "SELECT * FROM restaurants"
    ).fetchall()

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        image = request.form.get("image", "🍽️").strip()
        restaurant_id = request.form.get("restaurant_id", type=int)
        price = request.form.get("price", type=float)
        available = 1 if request.form.get("available") else 0

        restaurant = conn.execute(
            "SELECT id FROM restaurants WHERE id = ?",
            (restaurant_id,)
        ).fetchone()

        if not name or price is None or price <= 0 or not restaurant:
            flash("Enter valid food details.", "error")

        else:

            conn.execute("""
                UPDATE food_items
                SET restaurant_id=?, name=?, description=?,
                    price=?, image=?, available=?
                WHERE id=?
            """, (
                restaurant_id, name, description,
                price, image, available, food_id
            ))

            conn.commit()
            conn.close()

            flash("Food item updated successfully!", "success")

            return redirect(url_for("admin_food_items"))

    conn.close()

    return render_template(
        "admin/add_food.html",
        restaurants=restaurants,
        food=food
    )


@app.route("/admin/food/delete/<int:food_id>", methods=["POST"])
@admin_required
def delete_food(food_id):

    conn = get_db()

    conn.execute(
        "DELETE FROM food_items WHERE id = ?",
        (food_id,)
    )

    conn.commit()
    conn.close()

    flash("Food item deleted.", "success")

    return redirect(url_for("admin_food_items"))


# ---------------- ADMIN ORDERS ----------------

@app.route("/admin/orders")
@admin_required
def admin_orders():

    conn = get_db()

    orders = conn.execute("""
        SELECT orders.*, users.username
        FROM orders
        JOIN users ON orders.user_id = users.id
        ORDER BY orders.created_at DESC
    """).fetchall()

    conn.close()

    return render_template(
        "admin/orders.html",
        orders=orders,
        statuses=ORDER_STATUSES
    )


@app.route("/admin/orders/update/<int:order_id>", methods=["POST"])
@admin_required
def update_order(order_id):

    status = request.form.get("status")

    if status not in ORDER_STATUSES:
        flash("Invalid order status.", "error")
        return redirect(url_for("admin_orders"))

    conn = get_db()

    conn.execute("""
        UPDATE orders SET status = ?
        WHERE id = ?
    """, (status, order_id))

    conn.commit()
    conn.close()

    flash("Order status updated!", "success")

    return redirect(url_for("admin_orders"))


# ---------------- ERROR HANDLERS ----------------

@app.errorhandler(403)
def forbidden(error):
    return "<h1>403 - Access Denied</h1><p>You cannot access this page.</p>", 403


@app.errorhandler(404)
def not_found(error):
    return "<h1>404 - Page Not Found</h1>", 404


# ---------------- START APPLICATION ----------------

if __name__ == "__main__":

    init_db()

    print("Foodie Hub Database Ready!")
    print("Starting Food Delivery Application...")

    app.run(debug=True)