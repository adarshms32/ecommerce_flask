import os
import razorpay
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from flask_sqlalchemy import SQLAlchemy

load_dotenv()

app = Flask(__name__)
app.secret_key = "my_super_secret_key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///store.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, nullable=False)

with app.app_context():
    db.create_all()
    if Product.query.count() == 0:
        sample_products = [
            Product(name="Mechanical Keyboard", price=2499, stock=12),
            Product(name="Wireless Mouse", price=799, stock=25),
            Product(name="USB-C Hub", price=1299, stock=8),
        ]
        db.session.add_all(sample_products)
        db.session.commit()

@app.route("/")
def home():
    products = Product.query.all()
    # Count total items currently in the session cart
    cart_count = sum(session.get("cart", {}).values())
    return render_template("index.html", items=products, cart_count=cart_count)

@app.route("/add", methods=["GET", "POST"])
def add_product():
    if request.method == "POST":
        new_item = Product(
            name=request.form["name"],
            price=int(request.form["price"]),
            stock=int(request.form["stock"])
        )
        db.session.add(new_item)
        db.session.commit()
        return redirect(url_for("home"))
    return render_template("add_product.html")

# NEW: Add a product ID to the session cart
@app.route("/add_to_cart/<int:product_id>")
def add_to_cart(product_id):
    cart = session.get("cart", {})
    pid = str(product_id)  # Session keys must be strings
    cart[pid] = cart.get(pid, 0) + 1
    session["cart"] = cart
    return redirect(url_for("home"))

# NEW: View the shopping cart and calculate total price
''''@app.route("/cart")
def view_cart():
    cart = session.get("cart", {})
    cart_items = []
    grand_total = 0

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            subtotal = product.price * qty
            grand_total += subtotal
            cart_items.append({"product": product, "qty": qty, "subtotal": subtotal})

    return render_template("cart.html", cart_items=cart_items, grand_total=grand_total)'''
@app.route("/cart")
def view_cart():
    cart = session.get("cart", {})
    cart_items = []
    grand_total = 0

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            subtotal = product.price * qty
            grand_total += subtotal
            cart_items.append({"product": product, "qty": qty, "subtotal": subtotal})

    razorpay_order_id = None
    if grand_total > 0 and RAZORPAY_KEY_ID:
        order_data = {
            "amount": grand_total * 100,  # Razorpay expects amount in paise
            "currency": "INR",
            "payment_capture": 1
        }
        razorpay_order = razorpay_client.order.create(data=order_data)
        razorpay_order_id = razorpay_order["id"]

    return render_template(
        "cart.html",
        cart_items=cart_items,
        grand_total=grand_total,
        razorpay_key_id=RAZORPAY_KEY_ID,
        razorpay_order_id=razorpay_order_id
    )

@app.route("/payment_success", methods=["POST"])
def payment_success():
    data = request.get_json()
    try:
        # 1. Verify cryptographic signature from Razorpay
        razorpay_client.utility.verify_payment_signature({
            "razorpay_order_id": data["razorpay_order_id"],
            "razorpay_payment_id": data["razorpay_payment_id"],
            "razorpay_signature": data["razorpay_signature"]
        })

        # 2. Deduct purchased stock in SQLite
        cart = session.get("cart", {})
        for pid, qty in cart.items():
            product = Product.query.get(int(pid))
            if product and product.stock >= qty:
                product.stock -= qty
        db.session.commit()

        # 3. Clear the shopping cart
        session.pop("cart", None)
        return jsonify({"status": "verified"})

    except razorpay.errors.SignatureVerificationError:
        return jsonify({"status": "failed"}), 400
# NEW: Empty the cart
@app.route("/clear_cart")
def clear_cart():
    session.pop("cart", None)
    return redirect(url_for("view_cart"))


# Stage 6A: Your first JSON API endpoint
@app.route("/api/products")
def api_products():
    products = Product.query.all()

    # Convert database rows into a clean list of Python dictionaries
    product_list = []
    for p in products:
        product_list.append({
            "id": p.id,
            "name": p.name,
            "price_inr": p.price,
            "stock": p.stock
        })

    return jsonify({
        "status": "success",
        "total_items": len(product_list),
        "products": product_list
    })
if __name__ == "__main__":
    app.run(debug=True)
