from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
from collections import defaultdict

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Configuration
SECRET_KEY = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

security = HTTPBearer()

# Create the main app
app = FastAPI()
api_router = APIRouter(prefix="/api")

# ============ MODELS ============

class UserRegister(BaseModel):
    email: EmailStr
    password: str
    name: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: str
    name: str
    role: str = "customer"  # customer or admin
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    category: str  # mum, bal, sabun, kumas
    price: float
    image: str
    stock: int = 100
    names: Dict[str, str]  # {"tr": "Arı Mumu", "en": "Beeswax Candle", "ru": "..."}
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ProductCreate(BaseModel):
    category: str
    price: float
    image: str
    stock: int = 100
    names: Dict[str, str]

class OrderItem(BaseModel):
    product_id: str
    quantity: int
    price: float

class Order(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    items: List[OrderItem]
    total: float
    coupon: Optional[str] = None
    discount: float = 0.0
    status: str = "pending"  # pending, processing, completed, cancelled
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderCreate(BaseModel):
    items: List[OrderItem]
    total: float
    coupon: Optional[str] = None
    discount: float = 0.0

class Coupon(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    code: str
    discount_percent: float
    active: bool = True
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CouponCreate(BaseModel):
    code: str
    discount_percent: float

class CouponValidate(BaseModel):
    code: str
    total: float

# ============ AUTH HELPERS ============

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_admin_user(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

# ============ AUTH ROUTES ============

@api_router.post("/auth/register")
async def register(data: UserRegister):
    # Check if user exists
    existing = await db.users.find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    user = User(
        email=data.email,
        name=data.name,
        role="customer"
    )
    user_dict = user.model_dump()
    user_dict["password"] = hash_password(data.password)
    user_dict["created"] = user_dict["created"].isoformat()
    
    await db.users.insert_one(user_dict)
    
    # Create token
    token = create_access_token({"sub": user.id})
    
    return {
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "role": user.role
        }
    }

@api_router.post("/auth/login")
async def login(data: UserLogin):
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    if not user or not verify_password(data.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token({"sub": user["id"]})
    
    return {
        "token": token,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "role": user["role"]
        }
    }

@api_router.get("/auth/me")
async def get_me(user: Dict[str, Any] = Depends(get_current_user)):
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"]
    }

# ============ PRODUCT ROUTES ============

@api_router.get("/products")
async def get_products(category: Optional[str] = None):
    query = {}
    if category and category != "all":
        query["category"] = category
    
    products = await db.products.find(query, {"_id": 0}).to_list(1000)
    return products

@api_router.get("/products/{product_id}")
async def get_product(product_id: str):
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@api_router.post("/products")
async def create_product(product: ProductCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    prod = Product(**product.model_dump())
    prod_dict = prod.model_dump()
    prod_dict["created"] = prod_dict["created"].isoformat()
    
    await db.products.insert_one(prod_dict)
    return prod_dict

@api_router.put("/products/{product_id}")
async def update_product(product_id: str, product: ProductCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    result = await db.products.update_one(
        {"id": product_id},
        {"$set": product.model_dump()}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product updated"}

@api_router.delete("/products/{product_id}")
async def delete_product(product_id: str, user: Dict[str, Any] = Depends(get_admin_user)):
    result = await db.products.delete_one({"id": product_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deleted"}

# ============ ORDER ROUTES ============

@api_router.post("/orders")
async def create_order(order: OrderCreate, user: Dict[str, Any] = Depends(get_current_user)):
    ord = Order(
        user_id=user["id"],
        **order.model_dump()
    )
    ord_dict = ord.model_dump()
    ord_dict["created"] = ord_dict["created"].isoformat()
    
    await db.orders.insert_one(ord_dict)
    return ord_dict

@api_router.get("/orders")
async def get_orders(user: Dict[str, Any] = Depends(get_current_user)):
    query = {"user_id": user["id"]}
    if user["role"] == "admin":
        query = {}  # Admin sees all orders
    
    orders = await db.orders.find(query, {"_id": 0}).sort("created", -1).to_list(1000)
    return orders

@api_router.get("/orders/{order_id}")
async def get_order(order_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check ownership
    if user["role"] != "admin" and order["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    return order

@api_router.patch("/orders/{order_id}/status")
async def update_order_status(order_id: str, status: str, user: Dict[str, Any] = Depends(get_admin_user)):
    result = await db.orders.update_one(
        {"id": order_id},
        {"$set": {"status": status}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"message": "Order status updated"}

# ============ COUPON ROUTES ============

@api_router.post("/coupons/validate")
async def validate_coupon(data: CouponValidate):
    coupon = await db.coupons.find_one({"code": data.code.lower(), "active": True}, {"_id": 0})
    if not coupon:
        raise HTTPException(status_code=404, detail="Invalid coupon code")
    
    discount = data.total * (coupon["discount_percent"] / 100)
    return {
        "valid": True,
        "discount_percent": coupon["discount_percent"],
        "discount_amount": round(discount, 2),
        "final_total": round(data.total - discount, 2)
    }

@api_router.get("/coupons")
async def get_coupons(user: Dict[str, Any] = Depends(get_admin_user)):
    coupons = await db.coupons.find({}, {"_id": 0}).to_list(1000)
    return coupons

@api_router.post("/coupons")
async def create_coupon(coupon: CouponCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    # Check if code exists
    existing = await db.coupons.find_one({"code": coupon.code.lower()})
    if existing:
        raise HTTPException(status_code=400, detail="Coupon code already exists")
    
    coup = Coupon(code=coupon.code.lower(), discount_percent=coupon.discount_percent)
    coup_dict = coup.model_dump()
    coup_dict["created"] = coup_dict["created"].isoformat()
    
    await db.coupons.insert_one(coup_dict)
    return coup_dict

@api_router.patch("/coupons/{coupon_id}")
async def toggle_coupon(coupon_id: str, active: bool, user: Dict[str, Any] = Depends(get_admin_user)):
    result = await db.coupons.update_one(
        {"id": coupon_id},
        {"$set": {"active": active}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Coupon not found")
    return {"message": "Coupon updated"}

# ============ ADMIN ROUTES ============

@api_router.get("/admin/stats")
async def get_stats(user: Dict[str, Any] = Depends(get_admin_user)):
    # Total users
    total_users = await db.users.count_documents({"role": "customer"})
    
    # Total products
    total_products = await db.products.count_documents({})
    
    # Total orders
    total_orders = await db.orders.count_documents({})
    
    # Total revenue
    orders = await db.orders.find({}, {"_id": 0, "total": 1, "discount": 1}).to_list(10000)
    total_revenue = sum(order["total"] - order.get("discount", 0) for order in orders)
    
    # Orders by status
    orders_full = await db.orders.find({}, {"_id": 0}).to_list(10000)
    orders_by_status = defaultdict(int)
    for order in orders_full:
        orders_by_status[order["status"]] += 1
    
    # Recent orders (last 7 days)
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_orders = []
    for order in orders_full:
        order_date = datetime.fromisoformat(order["created"].replace('Z', '+00:00')) if isinstance(order["created"], str) else order["created"]
        if order_date >= seven_days_ago:
            recent_orders.append(order)
    
    # Sales by day (last 7 days)
    sales_by_day = defaultdict(float)
    for order in recent_orders:
        order_date = datetime.fromisoformat(order["created"].replace('Z', '+00:00')) if isinstance(order["created"], str) else order["created"]
        day_key = order_date.strftime("%Y-%m-%d")
        sales_by_day[day_key] += order["total"] - order.get("discount", 0)
    
    return {
        "total_users": total_users,
        "total_products": total_products,
        "total_orders": total_orders,
        "total_revenue": round(total_revenue, 2),
        "orders_by_status": dict(orders_by_status),
        "sales_by_day": dict(sales_by_day),
        "recent_orders_count": len(recent_orders)
    }

@api_router.get("/admin/users")
async def get_all_users(user: Dict[str, Any] = Depends(get_admin_user)):
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    return users

# ============ ROOT ROUTE ============

@api_router.get("/")
async def root():
    return {"message": "Doğal Market API"}

# Include router
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

# ============ INIT DATA ============

@app.on_event("startup")
async def startup_init():
    """Initialize database with default data if empty"""
    
    # Check if products exist
    product_count = await db.products.count_documents({})
    if product_count == 0:
        logger.info("Initializing products...")
        products = [
            {"id": str(uuid.uuid4()), "category": "mum", "price": 49.90, "stock": 100, "image": "https://images.unsplash.com/photo-1587049352846-4a222e784c38?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Arı Mumu", "en": "Beeswax Candle", "ru": "Пчелиная Свеча"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "mum", "price": 39.90, "stock": 100, "image": "https://images.unsplash.com/photo-1602864074361-45a6c71c3c0a?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Soya Mum", "en": "Soy Candle", "ru": "Соевые Свечи"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "bal", "price": 129.90, "stock": 50, "image": "https://images.unsplash.com/photo-1474979261284-0f5d5b6f3f3f?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Çiçek Balı 450 g", "en": "Flower Honey 450 g", "ru": "Цветочный Мёд 450 г"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "bal", "price": 149.90, "stock": 50, "image": "https://images.unsplash.com/photo-1559598467-8b5d8e5c6f1f?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Çam Balı 450 g", "en": "Pine Honey 450 g", "ru": "Сосновый Мёд 450 г"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "sabun", "price": 59.90, "stock": 200, "image": "https://images.unsplash.com/photo-1556909114-f6a00b3c5b9d?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Sabun Lavanta", "en": "Lavender Soap", "ru": "Мыло Лаванда"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "sabun", "price": 59.90, "stock": 200, "image": "https://images.unsplash.com/photo-1556909114-03c7345b3d1d?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Sabun Gül", "en": "Rose Soap", "ru": "Мыло Роза"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "kumas", "price": 79.90, "stock": 150, "image": "https://images.unsplash.com/photo-1559305615-026161a9d6c6?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Keten Kumaş", "en": "Linen Fabric", "ru": "Льняная Ткань"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "kumas", "price": 69.90, "stock": 150, "image": "https://images.unsplash.com/photo-1559305615-026161a9d6c7?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Pamuk Kumaş", "en": "Cotton Fabric", "ru": "Хлопковая Ткань"}, "created": datetime.now(timezone.utc).isoformat()},
        ]
        await db.products.insert_many(products)
        logger.info(f"Initialized {len(products)} products")
    
    # Check if default coupon exists
    coupon_count = await db.coupons.count_documents({"code": "doğal10"})
    if coupon_count == 0:
        logger.info("Creating default coupon...")
        coupon = {
            "id": str(uuid.uuid4()),
            "code": "doğal10",
            "discount_percent": 10.0,
            "active": True,
            "created": datetime.now(timezone.utc).isoformat()
        }
        await db.coupons.insert_one(coupon)
        logger.info("Default coupon created")
    
    # Check if admin user exists
    admin_count = await db.users.count_documents({"role": "admin"})
    if admin_count == 0:
        logger.info("Creating default admin user...")
        admin = {
            "id": str(uuid.uuid4()),
            "email": "admin@dogalmarket.com",
            "password": hash_password("admin123"),
            "name": "Admin",
            "role": "admin",
            "created": datetime.now(timezone.utc).isoformat()
        }
        await db.users.insert_one(admin)
        logger.info("Default admin created: admin@dogalmarket.com / admin123")
