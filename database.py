import sqlite3
from werkzeug.security import generate_password_hash

DATABASE = "users.db"


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():

    conn = get_db()

    conn.executescript("""

    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'customer'
    );

    CREATE TABLE IF NOT EXISTS restaurants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT,
        image TEXT,
        available INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS food_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        restaurant_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        description TEXT,
        price REAL NOT NULL,
        image TEXT,
        available INTEGER DEFAULT 1,
        FOREIGN KEY (restaurant_id)
            REFERENCES restaurants(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS cart (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        food_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        UNIQUE(user_id, food_id),
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (food_id) REFERENCES food_items(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        total REAL NOT NULL,
        address TEXT NOT NULL,
        phone TEXT NOT NULL,
        payment_method TEXT DEFAULT 'Cash on Delivery',
        status TEXT DEFAULT 'Pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        food_name TEXT NOT NULL,
        price REAL NOT NULL,
        quantity INTEGER NOT NULL,
        FOREIGN KEY (order_id)
            REFERENCES orders(id) ON DELETE CASCADE
    );

    """)

    # Create default admin account

    admin = conn.execute(
        "SELECT id FROM users WHERE email = ?",
        ("admin@foodiehub.com",)
    ).fetchone()

    if not admin:
        conn.execute("""
            INSERT INTO users (username, email, password, role)
            VALUES (?, ?, ?, ?)
        """, (
            "Administrator",
            "admin@foodiehub.com",
            generate_password_hash("Admin@12345"),
            "admin"
        ))

    # Insert sample restaurants

    restaurant_count = conn.execute(
        "SELECT COUNT(*) FROM restaurants"
    ).fetchone()[0]

    if restaurant_count == 0:

        restaurants = [
            ("Spice Garden", "Authentic Indian flavours", "🍛"),
            ("Burger House", "Delicious burgers and fries", "🍔"),
            ("Pizza Paradise", "Freshly baked pizzas", "🍕"),
            ("Green Bowl", "Healthy and fresh food", "🥗")
        ]

        conn.executemany("""
            INSERT INTO restaurants (name, description, image)
            VALUES (?, ?, ?)
        """, restaurants)

        food_items = [
            (1, "Chicken Biryani", "Traditional aromatic biryani", 220, "🍗"),
            (1, "Paneer Biryani", "Delicious paneer rice", 180, "🍚"),
            (2, "Cheese Burger", "Burger with cheese and vegetables", 150, "🍔"),
            (2, "French Fries", "Crispy golden fries", 90, "🍟"),
            (3, "Margherita Pizza", "Classic cheese pizza", 200, "🍕"),
            (3, "Farmhouse Pizza", "Loaded vegetable pizza", 260, "🍕"),
            (4, "Healthy Salad", "Fresh vegetable salad", 130, "🥗"),
            (4, "Fruit Bowl", "Seasonal fresh fruits", 110, "🍓")
        ]

        conn.executemany("""
            INSERT INTO food_items
            (restaurant_id, name, description, price, image)
            VALUES (?, ?, ?, ?, ?)
        """, food_items)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")