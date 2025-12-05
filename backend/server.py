# FastAPI, HTTP güvenlik ve bağımlılık yönetimi için gerekli kütüphaneleri içe aktar
from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv  # .env dosyasından çevre değişkenlerini yüklemek için
from starlette.middleware.cors import CORSMiddleware  # Farklı domainlerden API erişimi için
from motor.motor_asyncio import AsyncIOMotorClient  # MongoDB async bağlantısı için
import os  # İşletim sistemi işlemleri için
import logging  # Log kayıtları için
from pathlib import Path  # Dosya yolu işlemleri için
from pydantic import BaseModel, Field, EmailStr, ConfigDict  # Veri doğrulama modelleri için
from typing import List, Optional, Dict, Any  # Tip belirteçleri için
import uuid  # Benzersiz ID'ler oluşturmak için
from datetime import datetime, timezone, timedelta  # Tarih ve saat işlemleri için
import bcrypt  # Şifre hashleme için
import jwt  # JSON Web Token oluşturma ve doğrulama için
from collections import defaultdict  # Varsayılan değerli sözlük için

# Projenin ana dizinini belirle
ROOT_DIR = Path(__file__).parent
# .env dosyasını yükle (API anahtarları, veritabanı bağlantı bilgileri vb.)
load_dotenv(ROOT_DIR / '.env')

# ============ VERİTABANI BAĞLANTISI ============
# MongoDB bağlantı URL'sini çevre değişkeninden al
mongo_url = os.environ['MONGO_URL']
# Async MongoDB istemcisi oluştur
client = AsyncIOMotorClient(mongo_url)
# Veritabanını seç
db = client[os.environ['DB_NAME']]

# ============ JWT YAPILANDIRMASI ============
# Token oluşturmak için gizli anahtar (production'da mutlaka değiştirilmeli)
SECRET_KEY = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
# JWT algoritması
ALGORITHM = "HS256"
# Token geçerlilik süresi: 7 gün
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7

# HTTP Bearer token doğrulama şeması
security = HTTPBearer()

# ============ FASTAPI UYGULAMASI ============
# Ana FastAPI uygulamasını oluştur
app = FastAPI()
# API rotalarını gruplamak için router oluştur (tüm rotalar /api ile başlayacak)
api_router = APIRouter(prefix="/api")

# ============ PYDANTIC MODELLERİ ============
# Bu modeller API'ye gelen ve giden verilerin yapısını tanımlar

# Kullanıcı kayıt modeli
class UserRegister(BaseModel):
    email: EmailStr  # Email formatında olmalı
    password: str  # Şifre
    name: str  # Kullanıcı adı

# Kullanıcı giriş modeli
class UserLogin(BaseModel):
    email: EmailStr  # Email formatında olmalı
    password: str  # Şifre

# Kullanıcı modeli (veritabanında saklanacak)
class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # Otomatik UUID oluştur
    email: str  # Kullanıcı email'i
    name: str  # Kullanıcı adı
    role: str = "customer"  # Rol: customer (müşteri) veya admin (yönetici)
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))  # Oluşturulma tarihi

# Ürün modeli (veritabanında saklanacak)
class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # Otomatik UUID oluştur
    category: str  # Ürün kategorisi: mum, bal, sabun, kumas
    price: float  # Ürün fiyatı
    image: str  # Ürün resmi URL'si
    stock: int = 100  # Stok miktarı (varsayılan 100)
    names: Dict[str, str]  # Çoklu dil desteği: {"tr": "...", "en": "...", "ru": "..."}
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))  # Oluşturulma tarihi

# Ürün oluşturma modeli (API'den gelen veri)
class ProductCreate(BaseModel):
    category: str  # Kategori
    price: float  # Fiyat
    image: str  # Resim URL'si
    stock: int = 100  # Stok
    names: Dict[str, str]  # Çoklu dil isimleri

# Sipariş ürün modeli (siparişteki her ürün için)
class OrderItem(BaseModel):
    product_id: str  # Ürün ID'si
    quantity: int  # Miktar
    price: float  # Birim fiyat

# Sipariş modeli (veritabanında saklanacak)
class Order(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # Otomatik UUID oluştur
    user_id: str  # Siparişi veren kullanıcının ID'si
    items: List[OrderItem]  # Sipariş kalemleri listesi
    total: float  # Toplam tutar
    coupon: Optional[str] = None  # Kullanılan kupon kodu (opsiyonel)
    discount: float = 0.0  # İndirim miktarı
    status: str = "pending"  # Sipariş durumu: pending, processing, completed, cancelled
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))  # Oluşturulma tarihi

# Sipariş oluşturma modeli (API'den gelen veri)
class OrderCreate(BaseModel):
    items: List[OrderItem]  # Ürün listesi
    total: float  # Toplam tutar
    coupon: Optional[str] = None  # Kupon kodu
    discount: float = 0.0  # İndirim

# Kupon modeli (veritabanında saklanacak)
class Coupon(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # Otomatik UUID oluştur
    code: str  # Kupon kodu
    discount_percent: float  # İndirim yüzdesi
    active: bool = True  # Aktif mi? (True/False)
    created: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))  # Oluşturulma tarihi

# Kupon oluşturma modeli (API'den gelen veri)
class CouponCreate(BaseModel):
    code: str  # Kupon kodu
    discount_percent: float  # İndirim yüzdesi

# Kupon doğrulama modeli (kupon kontrol etmek için)
class CouponValidate(BaseModel):
    code: str  # Kupon kodu
    total: float  # Toplam tutar

# ============ KİMLİK DOĞRULAMA YARDIMCI FONKSİYONLARI ============

def hash_password(password: str) -> str:
    """Şifreyi güvenli bir şekilde hashle (bcrypt kullanarak)"""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    """Girilen şifrenin hashlenmiş şifre ile eşleşip eşleşmediğini kontrol et"""
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_access_token(data: dict) -> str:
    """JWT access token oluştur (kullanıcı giriş yaptıktan sonra)"""
    to_encode = data.copy()  # Veriyi kopyala
    # Token'ın son kullanma tarihini belirle (şu andan 7 gün sonra)
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})  # Son kullanma tarihini ekle
    # Token'ı oluştur ve döndür
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
    """Token'dan mevcut kullanıcıyı al ve doğrula"""
    token = credentials.credentials  # Bearer token'ı al
    try:
        # Token'ı decode et (çöz)
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")  # Kullanıcı ID'sini al
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        # Veritabanından kullanıcıyı bul
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if user is None:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        # Token süresi dolmuşsa
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.JWTError:
        # Token geçersizse
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_admin_user(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    """Kullanıcının admin olup olmadığını kontrol et"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

# ============ KİMLİK DOĞRULAMA ROTALARI ============

@api_router.post("/auth/register")
async def register(data: UserRegister):
    """Yeni kullanıcı kaydı oluştur"""
    # Email'in daha önce kullanılıp kullanılmadığını kontrol et
    existing = await db.users.find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Yeni kullanıcı oluştur
    user = User(
        email=data.email,
        name=data.name,
        role="customer"  # Varsayılan olarak müşteri rolü
    )
    user_dict = user.model_dump()  # Pydantic modelini dictionary'ye çevir
    user_dict["password"] = hash_password(data.password)  # Şifreyi hashle ve ekle
    user_dict["created"] = user_dict["created"].isoformat()  # Tarihi ISO formatına çevir
    
    # Veritabanına kullanıcıyı ekle
    await db.users.insert_one(user_dict)
    
    # Kullanıcı için JWT token oluştur
    token = create_access_token({"sub": user.id})
    
    # Token ve kullanıcı bilgilerini döndür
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
    """Kullanıcı girişi"""
    # Veritabanından kullanıcıyı email ile bul
    user = await db.users.find_one({"email": data.email}, {"_id": 0})
    # Kullanıcı yoksa veya şifre yanlışsa hata döndür
    if not user or not verify_password(data.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    # JWT token oluştur
    token = create_access_token({"sub": user["id"]})
    
    # Token ve kullanıcı bilgilerini döndür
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
    """Giriş yapmış kullanıcının bilgilerini al"""
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"]
    }

# ============ ÜRÜN ROTALARI ============

@api_router.get("/products")
async def get_products(category: Optional[str] = None):
    """Tüm ürünleri listele (opsiyonel kategori filtresi ile)"""
    query = {}  # Boş sorgu (tüm ürünler)
    # Eğer kategori belirtilmişse ve "all" değilse, filtrele
    if category and category != "all":
        query["category"] = category
    
    # Veritabanından ürünleri al (maksimum 1000 ürün)
    products = await db.products.find(query, {"_id": 0}).to_list(1000)
    return products

@api_router.get("/products/{product_id}")
async def get_product(product_id: str):
    """Belirli bir ürünün detaylarını al"""
    # Veritabanından ürünü ID ile bul
    product = await db.products.find_one({"id": product_id}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product

@api_router.post("/products")
async def create_product(product: ProductCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    """Yeni ürün oluştur (sadece admin)"""
    # Ürün modeli oluştur
    prod = Product(**product.model_dump())
    prod_dict = prod.model_dump()  # Dictionary'ye çevir
    prod_dict["created"] = prod_dict["created"].isoformat()  # Tarihi ISO formatına çevir
    
    # Veritabanına ürünü ekle
    await db.products.insert_one(prod_dict)
    return prod_dict

@api_router.put("/products/{product_id}")
async def update_product(product_id: str, product: ProductCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    """Ürünü güncelle (sadece admin)"""
    # Veritabanında ürünü güncelle
    result = await db.products.update_one(
        {"id": product_id},  # Hangi ürün
        {"$set": product.model_dump()}  # Yeni veriler
    )
    # Eğer ürün bulunamadıysa hata döndür
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product updated"}

@api_router.delete("/products/{product_id}")
async def delete_product(product_id: str, user: Dict[str, Any] = Depends(get_admin_user)):
    """Ürünü sil (sadece admin)"""
    # Veritabanından ürünü sil
    result = await db.products.delete_one({"id": product_id})
    # Eğer ürün bulunamadıysa hata döndür
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deleted"}

# ============ SİPARİŞ ROTALARI ============

@api_router.post("/orders")
async def create_order(order: OrderCreate, user: Dict[str, Any] = Depends(get_current_user)):
    """Yeni sipariş oluştur"""
    # Sipariş modeli oluştur (kullanıcı ID'si ile birlikte)
    ord = Order(
        user_id=user["id"],
        **order.model_dump()
    )
    ord_dict = ord.model_dump()  # Dictionary'ye çevir
    ord_dict["created"] = ord_dict["created"].isoformat()  # Tarihi ISO formatına çevir
    
    # Veritabanına siparişi ekle
    await db.orders.insert_one(ord_dict)
    return ord_dict

@api_router.get("/orders")
async def get_orders(user: Dict[str, Any] = Depends(get_current_user)):
    """Siparişleri listele (kullanıcı kendi siparişlerini, admin tüm siparişleri görür)"""
    query = {"user_id": user["id"]}  # Varsayılan: sadece kullanıcının siparişleri
    if user["role"] == "admin":
        query = {}  # Admin tüm siparişleri görebilir
    
    # Veritabanından siparişleri al (en yeniden eskiye sıralı)
    orders = await db.orders.find(query, {"_id": 0}).sort("created", -1).to_list(1000)
    return orders

@api_router.get("/orders/{order_id}")
async def get_order(order_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    """Belirli bir siparişin detaylarını al"""
    # Veritabanından siparişi ID ile bul
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Sahiplik kontrolü: admin değilse ve sipariş kendisine ait değilse erişim engelle
    if user["role"] != "admin" and order["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    return order

@api_router.patch("/orders/{order_id}/status")
async def update_order_status(order_id: str, status: str, user: Dict[str, Any] = Depends(get_admin_user)):
    """Sipariş durumunu güncelle (sadece admin)"""
    # Veritabanında sipariş durumunu güncelle
    result = await db.orders.update_one(
        {"id": order_id},
        {"$set": {"status": status}}
    )
    # Eğer sipariş bulunamadıysa hata döndür
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"message": "Order status updated"}

# ============ KUPON ROTALARI ============

@api_router.post("/coupons/validate")
async def validate_coupon(data: CouponValidate):
    """Kupon kodunu doğrula ve indirim hesapla"""
    # Veritabanından kuponu bul (küçük harfe çevirerek, sadece aktif kuponlar)
    coupon = await db.coupons.find_one({"code": data.code.lower(), "active": True}, {"_id": 0})
    if not coupon:
        raise HTTPException(status_code=404, detail="Invalid coupon code")
    
    # İndirim miktarını hesapla
    discount = data.total * (coupon["discount_percent"] / 100)
    return {
        "valid": True,
        "discount_percent": coupon["discount_percent"],
        "discount_amount": round(discount, 2),  # 2 ondalık basamağa yuvarla
        "final_total": round(data.total - discount, 2)  # İndirimli toplam
    }

@api_router.get("/coupons")
async def get_coupons(user: Dict[str, Any] = Depends(get_admin_user)):
    """Tüm kuponları listele (sadece admin)"""
    coupons = await db.coupons.find({}, {"_id": 0}).to_list(1000)
    return coupons

@api_router.post("/coupons")
async def create_coupon(coupon: CouponCreate, user: Dict[str, Any] = Depends(get_admin_user)):
    """Yeni kupon oluştur (sadece admin)"""
    # Aynı kupon kodunun daha önce kullanılıp kullanılmadığını kontrol et
    existing = await db.coupons.find_one({"code": coupon.code.lower()})
    if existing:
        raise HTTPException(status_code=400, detail="Coupon code already exists")
    
    # Yeni kupon oluştur (kod küçük harfe çevrilerek)
    coup = Coupon(code=coupon.code.lower(), discount_percent=coupon.discount_percent)
    coup_dict = coup.model_dump()  # Dictionary'ye çevir
    coup_dict["created"] = coup_dict["created"].isoformat()  # Tarihi ISO formatına çevir
    
    # Veritabanına kuponu ekle
    await db.coupons.insert_one(coup_dict)
    return coup_dict

@api_router.patch("/coupons/{coupon_id}")
async def toggle_coupon(coupon_id: str, active: bool, user: Dict[str, Any] = Depends(get_admin_user)):
    """Kuponun aktif/pasif durumunu değiştir (sadece admin)"""
    # Veritabanında kupon durumunu güncelle
    result = await db.coupons.update_one(
        {"id": coupon_id},
        {"$set": {"active": active}}
    )
    # Eğer kupon bulunamadıysa hata döndür
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Coupon not found")
    return {"message": "Coupon updated"}

# ============ ADMİN ROTALARI ============

@api_router.get("/admin/stats")
async def get_stats(user: Dict[str, Any] = Depends(get_admin_user)):
    """Admin dashboard istatistiklerini getir (sadece admin)"""
    # Toplam müşteri sayısı
    total_users = await db.users.count_documents({"role": "customer"})
    
    # Toplam ürün sayısı
    total_products = await db.products.count_documents({})
    
    # Toplam sipariş sayısı
    total_orders = await db.orders.count_documents({})
    
    # Toplam gelir hesapla (tüm siparişlerin toplam - indirim)
    orders = await db.orders.find({}, {"_id": 0, "total": 1, "discount": 1}).to_list(10000)
    total_revenue = sum(order["total"] - order.get("discount", 0) for order in orders)
    
    # Siparişleri durumlarına göre grupla
    orders_full = await db.orders.find({}, {"_id": 0}).to_list(10000)
    orders_by_status = defaultdict(int)  # Varsayılan değer 0 olan sözlük
    for order in orders_full:
        orders_by_status[order["status"]] += 1
    
    # Son 7 günün siparişlerini bul
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_orders = []
    for order in orders_full:
        # Tarih string ise datetime'a çevir
        order_date = datetime.fromisoformat(order["created"].replace('Z', '+00:00')) if isinstance(order["created"], str) else order["created"]
        if order_date >= seven_days_ago:
            recent_orders.append(order)
    
    # Günlük satışları hesapla (son 7 gün)
    sales_by_day = defaultdict(float)  # Varsayılan değer 0.0 olan sözlük
    for order in recent_orders:
        order_date = datetime.fromisoformat(order["created"].replace('Z', '+00:00')) if isinstance(order["created"], str) else order["created"]
        day_key = order_date.strftime("%Y-%m-%d")  # Tarihi "YYYY-MM-DD" formatına çevir
        sales_by_day[day_key] += order["total"] - order.get("discount", 0)
    
    # Tüm istatistikleri döndür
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
    """Tüm kullanıcıları listele (şifreler hariç, sadece admin)"""
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    return users

# ============ ANA ROTA ============

@api_router.get("/")
async def root():
    """API ana sayfası (health check)"""
    return {"message": "Doğal Market API"}

# Router'ı ana uygulamaya ekle
app.include_router(api_router)

# ============ CORS MİDDLEWARE ============
# Farklı domainlerden API erişimi için CORS ayarları
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,  # Credential (cookie, authorization header) gönderilmesine izin ver
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),  # İzin verilen originler
    allow_methods=["*"],  # Tüm HTTP metodlarına izin ver (GET, POST, PUT, DELETE vb.)
    allow_headers=["*"],  # Tüm header'lara izin ver
)

# ============ LOGLAMAYı YAPILANDIR ============
logging.basicConfig(
    level=logging.INFO,  # Log seviyesi: INFO
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'  # Log formatı
)
logger = logging.getLogger(__name__)

# ============ UYGULAMA OLAYLARI ============

@app.on_event("shutdown")
async def shutdown_db_client():
    """Uygulama kapanırken veritabanı bağlantısını kapat"""
    client.close()

@app.on_event("startup")
async def startup_init():
    """Uygulama başlarken veritabanını başlangıç verileriyle doldur"""
    
    # Veritabanında ürün var mı kontrol et
    product_count = await db.products.count_documents({})
    if product_count == 0:
        logger.info("Initializing products...")  # Log kaydı
        products = [
            {"id": str(uuid.uuid4()), "category": "mum", "price": 49.90, "stock": 100, "image": "https://images.unsplash.com/photo-1587049352846-4a222e784c38?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Arı Mumu", "en": "Beeswax Candle", "ru": "Пчелиная Свеча"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "mum", "price": 39.90, "stock": 100, "image": "https://images.unsplash.com/photo-1602864074361-45a6c71c3c0a?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Soya Mum", "en": "Soy Candle", "ru": "Соевые Свечи"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "bal", "price": 129.90, "stock": 50, "image": "https://images.unsplash.com/photo-1474979261284-0f5d5b6f3f3f?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Çiçek Balı 450 g", "en": "Flower Honey 450 g", "ru": "Цветочный Мёд 450 г"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "bal", "price": 149.90, "stock": 50, "image": "https://images.unsplash.com/photo-1559598467-8b5d8e5c6f1f?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Çam Balı 450 g", "en": "Pine Honey 450 g", "ru": "Сосновый Мёд 450 г"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "sabun", "price": 59.90, "stock": 200, "image": "https://images.unsplash.com/photo-1556909114-f6a00b3c5b9d?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Sabun Lavanta", "en": "Lavender Soap", "ru": "Мыло Лаванда"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "sabun", "price": 59.90, "stock": 200, "image": "https://images.unsplash.com/photo-1556909114-03c7345b3d1d?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Sabun Gül", "en": "Rose Soap", "ru": "Мыло Роза"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "kumas", "price": 79.90, "stock": 150, "image": "https://images.unsplash.com/photo-1559305615-026161a9d6c6?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Keten Kumaş", "en": "Linen Fabric", "ru": "Льняная Ткань"}, "created": datetime.now(timezone.utc).isoformat()},
            {"id": str(uuid.uuid4()), "category": "kumas", "price": 69.90, "stock": 150, "image": "https://images.unsplash.com/photo-1559305615-026161a9d6c7?auto=format&fit=crop&w=400&q=80", "names": {"tr": "Pamuk Kumaş", "en": "Cotton Fabric", "ru": "Хлопковая Ткань"}, "created": datetime.now(timezone.utc).isoformat()},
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
