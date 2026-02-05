from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import random
import string

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///mehek.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- DATABASE MODELS ---

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(10), default='customer') # 'admin' or 'customer'
    orders = db.relationship('Order', backref='user', lazy=True)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text, nullable=True)
    image = db.Column(db.String(500), nullable=False)
    category = db.Column(db.String(50), default='General')

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='Pending')
    shipping_address = db.Column(db.Text, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    message = db.Column(db.Text, nullable=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('OrderItem', backref='order', lazy=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)

# NEW: Message Model for Contact Form
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)

# --- ROUTES ---

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/products', methods=['GET'])
def get_products():
    products = Product.query.all()
    output = []
    for p in products:
        output.append({
            'id': p.id,
            'name': p.name,
            'price': p.price,
            'image': p.image,
            'description': p.description
        })
    return jsonify(output)

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    # FIXED: Using pbkdf2:sha256
    hashed_pw = generate_password_hash(data['password'], method='pbkdf2:sha256')
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'message': 'User already exists'}), 400
        
    new_user = User(email=data['email'], password=hashed_pw)
    db.session.add(new_user)
    db.session.commit()
    return jsonify({'message': 'User created successfully'})

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = User.query.filter_by(email=data['email']).first()
    
    if user and check_password_hash(user.password, data['password']):
        session['user_id'] = user.id
        session['role'] = user.role
        return jsonify({
            'message': 'Login successful', 
            'role': user.role, 
            'email': user.email
        })
    return jsonify({'message': 'Invalid credentials'}), 401

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})

@app.route('/api/orders', methods=['GET', 'POST'])
def handle_orders():
    # POST (Customer places order)
    if request.method == 'POST':
        data = request.json
        
        # Generate Order ID
        order_num = 'ORD-' + ''.join(random.choices(string.digits, k=6))
        
        # Get User ID if logged in, else None
        user_id = session.get('user_id')
        
        new_order = Order(
            order_number=order_num,
            user_id=user_id,
            total_amount=data['total'],
            shipping_address=data['address'],
            payment_method=data['payment'],
            message=data['message']
        )
        
        db.session.add(new_order)
        db.session.flush() # To get ID before adding items
        
        # Add items
        for item in data['items']:
            order_item = OrderItem(
                order_id=new_order.id,
                product_name=item['name'],
                price=item['price']
            )
            db.session.add(order_item)
            
        db.session.commit()
        return jsonify({'message': 'Order placed', 'order_number': order_num})

    # GET (Admin fetches orders)
    if request.method == 'GET':
        if session.get('role') != 'admin':
            return jsonify({'message': 'Unauthorized'}), 403
        
        orders = Order.query.order_by(Order.date.desc()).all()
        output = []
        for o in orders:
            items_list = [{'name': i.product_name, 'price': i.price} for i in o.items]
            output.append({
                'id': o.id,
                'order_number': o.order_number,
                'customer_email': o.user.email if o.user else 'Guest',
                'total': o.total_amount,
                'status': o.status,
                'address': o.shipping_address,
                'payment': o.payment_method,
                'message': o.message,
                'date': o.date.strftime('%Y-%m-%d %H:%M'),
                'items': items_list
            })
        return jsonify(output)

@app.route('/api/orders/update', methods=['POST'])
def update_order():
    if session.get('role') != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    
    data = request.json
    order = Order.query.filter_by(id=data['order_id']).first()
    if order:
        order.status = data['status']
        db.session.commit()
        return jsonify({'message': 'Status updated'})
    return jsonify({'message': 'Order not found'}), 404

# NEW: Contact Route
@app.route('/api/contact', methods=['POST'])
def submit_contact():
    data = request.json
    
    new_message = Message(
        name=data['name'],
        email=data['email'],
        message=data['message']
    )
    db.session.add(new_message)
    db.session.commit()
    
    return jsonify({'message': 'Message sent successfully'})

# NEW: Fetch Messages for Admin
@app.route('/api/messages', methods=['GET'])
def get_messages():
    if session.get('role') != 'admin':
        return jsonify({'message': 'Unauthorized'}), 403
    
    messages = Message.query.order_by(Message.date.desc()).all()
    output = []
    for m in messages:
        output.append({
            'id': m.id,
            'name': m.name,
            'email': m.email,
            'message': m.message,
            'date': m.date.strftime('%Y-%m-%d %H:%M')
        })
    return jsonify(output)

# --- INITIALIZE DB & SEED DATA ---
with app.app_context():
    db.create_all()
    
    # Create Admin User if not exists
    if not User.query.filter_by(email='admin@mehek.com').first():
        # FIXED: Using pbkdf2:sha256 for consistency
        admin = User(email='admin@mehek.com', password=generate_password_hash('admin', method='pbkdf2:sha256'), role='admin')
        db.session.add(admin)
        
    # Seed Products if empty
    if Product.query.count() == 0:
        products = [
            Product(name="MIZAAJ NOIR", price=120.00, description="Mysterious. Intense. Unforgettable. A dark square bottle.", image="https://z-cdn-media.chatglm.cn/files/fb0640fd-74b5-449d-89f7-c8e75ee5946e.jpeg?auth_key=1870286797-d7c466693f544142a184ee01717c4089-0-4fd5be0daf650e7b02bef878bddb2d98"),
            Product(name="COREX 7", price=95.00, description="Tech & Fresh. Futuristic vibes with clear glass.", image="https://z-cdn-media.chatglm.cn/files/14555272-6141-44e7-8acd-d629bc4492ae.jpeg?auth_key=1870286797-c0a66abc0aaa4456b6a3138b2f704fc1-0-74aa83b2946a271003b582fe2c68dec7"),
            Product(name="Aventro", price=110.00, description="Crafted with nature's finest. Citrus and lavender notes.", image="https://z-cdn-media.chatglm.cn/files/67c18779-f1ba-4b3a-b550-9e92e7298cf7.jpeg?auth_key=1870286797-e397d7fee50a4a8fbcfc47e6a020f4e9-0-de9ab28bed4544221f07ed3e7ee0d33a"),
            Product(name="URBAN VAULT", price=85.00, description="Night City Vibes. Street style luxury.", image="https://z-cdn-media.chatglm.cn/files/1968c451-f83a-417a-bb60-237d5bab3540.jpeg?auth_key=1870286797-779e6d1cb6a544329a8d7162b8dee63a-0-b55c1d8c9b4d258ebb8af774c5e971ba"),
            Product(name="MIZAAJ BLUE", price=90.00, description="Oceanic Depth. Cool blue aesthetics.", image="https://z-cdn-media.chatglm.cn/files/c98634b4-48ef-4835-b14c-a9c22c109e72.jpeg?auth_key=1870286797-5d69f3e04cf24686826b139190a7244c-0-8115bf9bbac5033b3531c8b8c5782f0b"),
            Product(name="Icenox", price=100.00, description="Frozen Elegance. Marble and ice.", image="https://z-cdn-media.chatglm.cn/files/54297d47-8d63-4fb2-8bf4-5cb4bffd9903.jpeg?auth_key=1870286797-c8ed994cee4a4d1c89a20514af0c8b6e-0-1d9b12aea64b05c4425af8ba344d90d6"),
            Product(name="Crown Mist", price=135.00, description="Royal Luxury. Gold and black elegance.", image="https://z-cdn-media.chatglm.cn/files/b294552c-de90-43b6-a5bd-833e845c52e7.jpeg?auth_key=1870286797-be16539744de42c8bd08dedfe2e4f72e-0-73cda8e3eb2290fc23508a03408fa33e"),
            Product(name="Arosa Bloom", price=115.00, description="Floral Bliss. Garden fresh notes.", image="https://z-cdn-media.chatglm.cn/files/3b49f862-3e36-4e6e-86d5-335b65d32075.jpeg?auth_key=1870286797-211bb55b98244ec0b292b20f3d91f708-0-b3bf4e1949088bfe7652751872ed5293"),
        ]
        db.session.add_all(products)
        db.session.commit()

if __name__ == '__main__':
    app.run(debug=True)