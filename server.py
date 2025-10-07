from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timedelta, timezone
import jwt
from passlib.context import CryptContext
import json
from decimal import Decimal
import secrets
import re

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Security
SECRET_KEY = os.environ.get('SECRET_KEY', secrets.token_urlsafe(32))
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
security = HTTPBearer()

# Create the main app
app = FastAPI(title="MycoMart API", description="Premium Mushroom E-commerce Platform")

# Add session middleware
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)

# Create API router
api_router = APIRouter(prefix="/api")

# Pydantic Models
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    full_name: str
    email: EmailStr
    mobile_number: str
    password_hash: str
    date_joined: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True

class UserCreate(BaseModel):
    full_name: str
    email: EmailStr
    mobile_number: str
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    mobile_number: str
    date_joined: datetime
    is_active: bool

class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    slug: str
    category: str  # Fresh/Dried/Powder/Supplements/Extracts/Kits
    mushroom_type: str
    description: str
    price: float
    original_price: Optional[float] = None
    stock_quantity: int
    weight: str
    image_url: str
    rating: float = 5.0
    review_count: int = 0
    is_featured: bool = False
    health_benefits: List[str] = []
    nutritional_info: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Address(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    full_name: str
    mobile_number: str
    pincode: str
    address_line1: str
    address_line2: Optional[str] = ""
    landmark: Optional[str] = ""
    city: str
    state: str
    address_type: str  # Home/Office
    is_default: bool = False

class AddressCreate(BaseModel):
    full_name: str
    mobile_number: str
    pincode: str
    address_line1: str
    address_line2: Optional[str] = ""
    landmark: Optional[str] = ""
    city: str
    state: str
    address_type: str
    is_default: bool = False

class Order(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order_number: str
    user_id: str
    address_id: str
    subtotal: float
    discount_amount: float = 0.0
    shipping_charges: float = 0.0
    gst_amount: float
    total_amount: float
    payment_method: str  # UPI/Card/NetBanking/COD/Wallet
    payment_status: str = "Pending"
    order_status: str = "Confirmed"
    coupon_code: Optional[str] = None
    special_instructions: Optional[str] = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expected_delivery: datetime

class OrderItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order_id: str
    product_id: str
    product_name: str
    product_image: str
    quantity: int
    price: float
    subtotal: float

class CartItem(BaseModel):
    product_id: str
    product_name: str
    product_image: str
    price: float
    quantity: int
    subtotal: float

class Coupon(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    code: str
    discount_type: str  # percentage/fixed
    discount_value: float
    min_order_value: float
    valid_from: datetime
    valid_until: datetime
    is_active: bool = True

class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    product_id: str
    user_id: str
    user_name: str
    rating: int
    review_text: str
    is_verified_purchase: bool = False
    helpful_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ReviewCreate(BaseModel):
    product_id: str
    rating: int
    review_text: str

class Wishlist(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    product_id: str
    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# Utility Functions
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def calculate_gst(subtotal: float) -> float:
    return round(subtotal * 0.05, 2)

def calculate_shipping(subtotal: float) -> float:
    return 0.0 if subtotal >= 999 else 50.0

def generate_order_number() -> str:
    import random
    return f"MYC{random.randint(100000000, 999999999)}"

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = await db.users.find_one({"id": user_id})
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return User(**user)

# Initialize sample data
async def init_sample_data():
    # Check if products already exist
    existing_products = await db.products.count_documents({})
    if existing_products > 0:
        return
    
    # Sample products with Indian pricing
    sample_products = [
        {
            "id": str(uuid.uuid4()),
            "name": "Fresh Organic Shiitake Mushrooms",
            "slug": "fresh-organic-shiitake-500g",
            "category": "Fresh",
            "mushroom_type": "Shiitake",
            "description": "Premium quality fresh shiitake mushrooms, organically grown. Rich in umami flavor and packed with nutrients. Perfect for stir-fries, soups, and gourmet cooking.",
            "price": 299.0,
            "original_price": 349.0,
            "stock_quantity": 50,
            "weight": "500g",
            "image_url": "https://images.unsplash.com/photo-1620582708067-9f6ba1e2fc1c?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwxfHxzaGlpdGFrZSUyMG11c2hyb29tc3xlbnwwfHx8fDE3NTk3NjM2NjN8MA&ixlib=rb-4.1.0&q=85",
            "rating": 4.8,
            "review_count": 127,
            "is_featured": True,
            "health_benefits": ["Immune Support", "Heart Health", "Rich in Protein"],
            "nutritional_info": "High in protein, vitamin D, selenium, and antioxidants",
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Lion's Mane Mushroom Supplement",
            "slug": "lions-mane-supplement-60-capsules",
            "category": "Supplements",
            "mushroom_type": "Lion's Mane",
            "description": "Premium Lion's Mane extract capsules for cognitive support and brain health. Each capsule contains 500mg of pure extract.",
            "price": 899.0,
            "stock_quantity": 30,
            "weight": "60 capsules",
            "image_url": "https://images.unsplash.com/photo-1634194405074-e1f9f172543a?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1NzZ8MHwxfHNlYXJjaHwxfHxsaW9uJTIwbWFuZSUyMG11c2hyb29tfGVufDB8fHx8MTc1OTc2MzY4MHww&ixlib=rb-4.1.0&q=85",
            "rating": 4.7,
            "review_count": 89,
            "is_featured": True,
            "health_benefits": ["Cognitive Support", "Brain Health", "Memory Enhancement"],
            "nutritional_info": "500mg Lion's Mane extract per capsule",
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Dried Reishi Mushroom Slices",
            "slug": "dried-reishi-slices-100g",
            "category": "Dried",
            "mushroom_type": "Reishi",
            "description": "Premium dried Reishi mushroom slices, perfect for making teas and tinctures. Known as the 'mushroom of immortality'.",
            "price": 649.0,
            "stock_quantity": 25,
            "weight": "100g",
            "image_url": "https://images.unsplash.com/photo-1630623081968-3d73bc9b39ff?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDQ2NDN8MHwxfHNlYXJjaHwxfHxyZWlzaGl8ZW58MHx8fHwxNzU5NzYzNjc1fDA&ixlib=rb-4.1.0&q=85",
            "rating": 4.6,
            "review_count": 73,
            "is_featured": False,
            "health_benefits": ["Stress Relief", "Immune Support", "Sleep Quality"],
            "nutritional_info": "Rich in triterpenes and polysaccharides",
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Fresh Oyster Mushrooms",
            "slug": "fresh-oyster-mushrooms-250g",
            "category": "Fresh",
            "mushroom_type": "Oyster",
            "description": "Fresh, tender oyster mushrooms with a delicate flavor. Great for everyday cooking and rich in nutrients.",
            "price": 149.0,
            "stock_quantity": 60,
            "weight": "250g",
            "image_url": "https://images.unsplash.com/photo-1611281404780-95799250d540?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzB8MHwxfHNlYXJjaHwxfHxveXN0ZXIlMjBtdXNocm9vbXN8ZW58MHx8fHwxNzU5NzYzNjcwfDA&ixlib=rb-4.1.0&q=85",
            "rating": 4.5,
            "review_count": 156,
            "is_featured": True,
            "health_benefits": ["Low Calories", "High Protein", "Vitamin B"],
            "nutritional_info": "Low calorie, high protein, rich in vitamin B and minerals",
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Cordyceps Mushroom Powder",
            "slug": "cordyceps-powder-100g",
            "category": "Powder",
            "mushroom_type": "Cordyceps",
            "description": "Premium Cordyceps mushroom powder for energy and stamina. Add to smoothies, coffee, or cooking.",
            "price": 1099.0,
            "stock_quantity": 20,
            "weight": "100g",
            "image_url": "https://images.unsplash.com/photo-1630623093190-166d69e55f41?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1Nzl8MHwxfHNlYXJjaHwxfHxjb3JkeWNlcHMlMjBtdXNocm9vbXxlbnwwfHx8fDE3NTk3NjM2ODZ8MA&ixlib=rb-4.1.0&q=85",
            "rating": 4.9,
            "review_count": 45,
            "is_featured": False,
            "health_benefits": ["Energy Boost", "Stamina", "Athletic Performance"],
            "nutritional_info": "High in cordycepin and adenosine",
            "created_at": datetime.now(timezone.utc)
        }
    ]
    
    await db.products.insert_many(sample_products)
    
    # Sample coupons
    sample_coupons = [
        {
            "id": str(uuid.uuid4()),
            "code": "FIRST10",
            "discount_type": "percentage",
            "discount_value": 10.0,
            "min_order_value": 500.0,
            "valid_from": datetime.now(timezone.utc),
            "valid_until": datetime.now(timezone.utc) + timedelta(days=30),
            "is_active": True
        },
        {
            "id": str(uuid.uuid4()),
            "code": "MUSHROOM20",
            "discount_type": "percentage",
            "discount_value": 20.0,
            "min_order_value": 1000.0,
            "valid_from": datetime.now(timezone.utc),
            "valid_until": datetime.now(timezone.utc) + timedelta(days=30),
            "is_active": True
        },
        {
            "id": str(uuid.uuid4()),
            "code": "FRESH15",
            "discount_type": "percentage", 
            "discount_value": 15.0,
            "min_order_value": 750.0,
            "valid_from": datetime.now(timezone.utc),
            "valid_until": datetime.now(timezone.utc) + timedelta(days=30),
            "is_active": True
        }
    ]
    
    await db.coupons.insert_many(sample_coupons)

# Routes

# Health check
@api_router.get("/")
async def root():
    return {"message": "MycoMart API is running"}

# Auth Routes
@api_router.post("/auth/register", response_model=UserResponse)
async def register(user_data: UserCreate):
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Validate mobile number
    if not re.match(r'^[6-9]\d{9}$', user_data.mobile_number):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid mobile number format"
        )
    
    # Create new user
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        full_name=user_data.full_name,
        email=user_data.email,
        mobile_number=user_data.mobile_number,
        password_hash=hashed_password
    )
    
    await db.users.insert_one(new_user.dict())
    return UserResponse(**new_user.dict())

@api_router.post("/auth/login")
async def login(login_data: UserLogin):
    user = await db.users.find_one({"email": login_data.email})
    if not user or not verify_password(login_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    
    access_token = create_access_token(data={"sub": user["id"]})
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": UserResponse(**user)
    }

@api_router.get("/auth/me", response_model=UserResponse)
async def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return UserResponse(**current_user.dict())

# Product Routes
@api_router.get("/products", response_model=List[Product])
async def get_products(
    category: Optional[str] = None,
    mushroom_type: Optional[str] = None,
    search: Optional[str] = None,
    featured: Optional[bool] = None,
    limit: int = 20,
    skip: int = 0
):
    query = {}
    
    if category:
        query["category"] = category
    if mushroom_type:
        query["mushroom_type"] = mushroom_type
    if featured is not None:
        query["is_featured"] = featured
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
            {"mushroom_type": {"$regex": search, "$options": "i"}}
        ]
    
    products = await db.products.find(query).skip(skip).limit(limit).to_list(length=None)
    return [Product(**product) for product in products]

@api_router.get("/products/{slug}", response_model=Product)
async def get_product_by_slug(slug: str):
    product = await db.products.find_one({"slug": slug})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return Product(**product)

@api_router.get("/products/{product_id}/reviews", response_model=List[Review])
async def get_product_reviews(product_id: str, limit: int = 10, skip: int = 0):
    reviews = await db.reviews.find({"product_id": product_id}).skip(skip).limit(limit).to_list(length=None)
    return [Review(**review) for review in reviews]

@api_router.post("/products/{product_id}/reviews", response_model=Review)
async def create_review(product_id: str, review_data: ReviewCreate, current_user: User = Depends(get_current_user)):
    # Check if product exists
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if user already reviewed this product
    existing_review = await db.reviews.find_one({"product_id": product_id, "user_id": current_user.id})
    if existing_review:
        raise HTTPException(status_code=400, detail="You have already reviewed this product")
    
    new_review = Review(
        product_id=product_id,
        user_id=current_user.id,
        user_name=current_user.full_name,
        rating=review_data.rating,
        review_text=review_data.review_text
    )
    
    await db.reviews.insert_one(new_review.dict())
    
    # Update product rating
    reviews = await db.reviews.find({"product_id": product_id}).to_list(length=None)
    avg_rating = sum(r["rating"] for r in reviews) / len(reviews)
    await db.products.update_one(
        {"id": product_id},
        {"$set": {"rating": round(avg_rating, 1), "review_count": len(reviews)}}
    )
    
    return new_review

# Cart Routes (Session-based)
@api_router.post("/cart/add")
async def add_to_cart(request: Request, product_id: str, quantity: int = 1):
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Initialize cart in session if it doesn't exist
    if "cart" not in request.session:
        request.session["cart"] = []
    
    cart = request.session["cart"]
    
    # Check if product already in cart
    for item in cart:
        if item["product_id"] == product_id:
            item["quantity"] += quantity
            item["subtotal"] = item["quantity"] * item["price"]
            break
    else:
        # Add new item to cart
        cart_item = {
            "product_id": product_id,
            "product_name": product["name"],
            "product_image": product["image_url"],
            "price": product["price"],
            "quantity": quantity,
            "subtotal": product["price"] * quantity
        }
        cart.append(cart_item)
    
    request.session["cart"] = cart
    return {"success": True, "cart_count": len(cart), "message": "Product added to cart"}

@api_router.get("/cart")
async def get_cart(request: Request):
    cart = request.session.get("cart", [])
    subtotal = sum(item["subtotal"] for item in cart)
    gst = calculate_gst(subtotal)
    shipping = calculate_shipping(subtotal)
    total = subtotal + gst + shipping
    
    return {
        "items": cart,
        "subtotal": subtotal,
        "gst": gst,
        "shipping": shipping,
        "total": total,
        "count": len(cart)
    }

@api_router.put("/cart/update")
async def update_cart_item(request: Request, product_id: str, quantity: int):
    if "cart" not in request.session:
        raise HTTPException(status_code=404, detail="Cart is empty")
    
    cart = request.session["cart"]
    
    for item in cart:
        if item["product_id"] == product_id:
            if quantity <= 0:
                cart.remove(item)
            else:
                item["quantity"] = quantity
                item["subtotal"] = item["quantity"] * item["price"]
            break
    else:
        raise HTTPException(status_code=404, detail="Product not in cart")
    
    request.session["cart"] = cart
    return {"success": True, "message": "Cart updated"}

@api_router.delete("/cart/remove/{product_id}")
async def remove_from_cart(request: Request, product_id: str):
    if "cart" not in request.session:
        raise HTTPException(status_code=404, detail="Cart is empty")
    
    cart = request.session["cart"]
    cart = [item for item in cart if item["product_id"] != product_id]
    
    request.session["cart"] = cart
    return {"success": True, "message": "Product removed from cart"}

@api_router.delete("/cart/clear")
async def clear_cart(request: Request):
    request.session["cart"] = []
    return {"success": True, "message": "Cart cleared"}

# Coupon Routes
@api_router.post("/cart/apply-coupon")
async def apply_coupon(request: Request, coupon_code: str):
    cart = request.session.get("cart", [])
    if not cart:
        raise HTTPException(status_code=400, detail="Cart is empty")
    
    coupon = await db.coupons.find_one({
        "code": coupon_code.upper(),
        "is_active": True,
        "valid_from": {"$lte": datetime.now(timezone.utc)},
        "valid_until": {"$gte": datetime.now(timezone.utc)}
    })
    
    if not coupon:
        raise HTTPException(status_code=404, detail="Invalid or expired coupon code")
    
    subtotal = sum(item["subtotal"] for item in cart)
    
    if subtotal < coupon["min_order_value"]:
        raise HTTPException(
            status_code=400,
            detail=f"Minimum order value of ₹{coupon['min_order_value']} required"
        )
    
    if coupon["discount_type"] == "percentage":
        discount = subtotal * (coupon["discount_value"] / 100)
    else:
        discount = coupon["discount_value"]
    
    discount = min(discount, subtotal)  # Discount cannot exceed subtotal
    
    request.session["coupon_code"] = coupon_code.upper()
    request.session["discount"] = discount
    
    return {
        "success": True,
        "discount": discount,
        "message": f"Coupon applied! ₹{discount:.2f} discount"
    }

# Address Routes
@api_router.get("/addresses", response_model=List[Address])
async def get_user_addresses(current_user: User = Depends(get_current_user)):
    addresses = await db.addresses.find({"user_id": current_user.id}).to_list(length=None)
    return [Address(**address) for address in addresses]

@api_router.post("/addresses", response_model=Address)
async def create_address(address_data: AddressCreate, current_user: User = Depends(get_current_user)):
    # Validate pincode
    if not re.match(r'^\d{6}$', address_data.pincode):
        raise HTTPException(status_code=400, detail="Invalid pincode format")
    
    new_address = Address(
        user_id=current_user.id,
        **address_data.dict()
    )
    
    await db.addresses.insert_one(new_address.dict())
    return new_address

# Order Routes
@api_router.post("/orders/create")
async def create_order(
    request: Request,
    address_id: str,
    payment_method: str,
    special_instructions: str = "",
    current_user: User = Depends(get_current_user)
):
    cart = request.session.get("cart", [])
    if not cart:
        raise HTTPException(status_code=400, detail="Cart is empty")
    
    # Validate address
    address = await db.addresses.find_one({"id": address_id, "user_id": current_user.id})
    if not address:
        raise HTTPException(status_code=404, detail="Address not found")
    
    # Calculate totals
    subtotal = sum(item["subtotal"] for item in cart)
    discount = request.session.get("discount", 0.0)
    gst = calculate_gst(subtotal - discount)
    shipping = calculate_shipping(subtotal)
    cod_fee = 40.0 if payment_method == "COD" else 0.0
    total = subtotal - discount + gst + shipping + cod_fee
    
    # Generate order number
    order_number = generate_order_number()
    
    # Create order
    new_order = Order(
        order_number=order_number,
        user_id=current_user.id,
        address_id=address_id,
        subtotal=subtotal,
        discount_amount=discount,
        shipping_charges=shipping,
        gst_amount=gst,
        total_amount=total,
        payment_method=payment_method,
        payment_status="Paid" if payment_method != "COD" else "Pending",
        coupon_code=request.session.get("coupon_code"),
        special_instructions=special_instructions,
        expected_delivery=datetime.now(timezone.utc) + timedelta(days=7)
    )
    
    await db.orders.insert_one(new_order.dict())
    
    # Create order items
    order_items = []
    for item in cart:
        order_item = OrderItem(
            order_id=new_order.id,
            product_id=item["product_id"],
            product_name=item["product_name"],
            product_image=item["product_image"],
            quantity=item["quantity"],
            price=item["price"],
            subtotal=item["subtotal"]
        )
        order_items.append(order_item.dict())
    
    await db.order_items.insert_many(order_items)
    
    # Clear cart and session data
    request.session.pop("cart", None)
    request.session.pop("coupon_code", None)
    request.session.pop("discount", None)
    
    return {
        "success": True,
        "order_number": order_number,
        "message": "Order placed successfully"
    }

@api_router.get("/orders", response_model=List[Order])
async def get_user_orders(current_user: User = Depends(get_current_user)):
    orders = await db.orders.find({"user_id": current_user.id}).sort("created_at", -1).to_list(length=None)
    return [Order(**order) for order in orders]

@api_router.get("/orders/{order_number}")
async def get_order_details(order_number: str, current_user: User = Depends(get_current_user)):
    order = await db.orders.find_one({"order_number": order_number, "user_id": current_user.id})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    order_items = await db.order_items.find({"order_id": order["id"]}).to_list(length=None)
    address = await db.addresses.find_one({"id": order["address_id"]})
    
    return {
        "order": Order(**order),
        "items": [OrderItem(**item) for item in order_items],
        "address": Address(**address) if address else None
    }

# Wishlist Routes
@api_router.get("/wishlist", response_model=List[Dict])
async def get_wishlist(current_user: User = Depends(get_current_user)):
    wishlist_items = await db.wishlists.find({"user_id": current_user.id}).to_list(length=None)
    
    result = []
    for item in wishlist_items:
        product = await db.products.find_one({"id": item["product_id"]})
        if product:
            result.append({
                "wishlist_id": item["id"],
                "product": Product(**product),
                "added_at": item["added_at"]
            })
    
    return result

@api_router.post("/wishlist/add/{product_id}")
async def add_to_wishlist(product_id: str, current_user: User = Depends(get_current_user)):
    # Check if product exists
    product = await db.products.find_one({"id": product_id})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Check if already in wishlist
    existing = await db.wishlists.find_one({"user_id": current_user.id, "product_id": product_id})
    if existing:
        raise HTTPException(status_code=400, detail="Product already in wishlist")
    
    wishlist_item = Wishlist(user_id=current_user.id, product_id=product_id)
    await db.wishlists.insert_one(wishlist_item.dict())
    
    return {"success": True, "message": "Product added to wishlist"}

@api_router.delete("/wishlist/remove/{product_id}")
async def remove_from_wishlist(product_id: str, current_user: User = Depends(get_current_user)):
    result = await db.wishlists.delete_one({"user_id": current_user.id, "product_id": product_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not in wishlist")
    
    return {"success": True, "message": "Product removed from wishlist"}

# Search Routes
@api_router.get("/search/suggestions")
async def get_search_suggestions(q: str, limit: int = 5):
    if len(q) < 2:
        return []
    
    products = await db.products.find({
        "$or": [
            {"name": {"$regex": q, "$options": "i"}},
            {"mushroom_type": {"$regex": q, "$options": "i"}}
        ]
    }).limit(limit).to_list(length=None)
    
    return [{"name": product["name"], "slug": product["slug"]} for product in products]

# Include the router in the main app
app.include_router(api_router)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def startup_event():
    await init_sample_data()
    logger.info("MycoMart API started successfully")

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()