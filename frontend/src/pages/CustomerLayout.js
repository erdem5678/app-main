import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { ShoppingCart, User, Search, X, Plus, Minus, Trash2, Check } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { CartProvider, useCart } from '../context/CartContext';
import { toast } from 'sonner';
import AuthModal from '../components/AuthModal';
import ImageModal from '../components/ImageModal';

const API_URL = process.env.REACT_APP_BACKEND_URL + '/api';

const translations = {
  tr: {
    brand: 'Doğal Market',
    search: 'Ara...',
    login: 'Giriş',
    cart: 'Sepet',
    all: 'Tümü',
    mum: 'Mum',
    bal: 'Bal',
    sabun: 'Sabun',
    kumas: 'Kumaş',
    addToCart: 'Sepete Ekle',
    yourCart: 'Sepetiniz',
    coupon: 'Kupon kodu',
    apply: 'Uygula',
    discount: 'İndirim',
    total: 'Toplam',
    checkout: 'Ödeme Yap',
    emptyCart: 'Sepetiniz boş',
    orderSuccess: 'Sipariş başarıyla oluşturuldu!',
    pleaseLogin: 'Lütfen giriş yapın',
    added: 'adet sepete eklendi!',
    invalidCoupon: 'Geçersiz kupon kodu',
    couponApplied: 'Kupon uygulandı!',
    admin: 'Admin Panel',
  },
  en: {
    brand: 'Natural Market',
    search: 'Search...',
    login: 'Login',
    cart: 'Cart',
    all: 'All',
    mum: 'Candles',
    bal: 'Honey',
    sabun: 'Soap',
    kumas: 'Fabric',
    addToCart: 'Add to Cart',
    yourCart: 'Your Cart',
    coupon: 'Coupon code',
    apply: 'Apply',
    discount: 'Discount',
    total: 'Total',
    checkout: 'Checkout',
    emptyCart: 'Your cart is empty',
    orderSuccess: 'Order placed successfully!',
    pleaseLogin: 'Please login',
    added: 'added to cart!',
    invalidCoupon: 'Invalid coupon code',
    couponApplied: 'Coupon applied!',
    admin: 'Admin Panel',
  },
  ru: {
    brand: 'Натуральный Рынок',
    search: 'Поиск...',
    login: 'Войти',
    cart: 'Корзина',
    all: 'Все',
    mum: 'Свечи',
    bal: 'Мёд',
    sabun: 'Мыло',
    kumas: 'Ткань',
    addToCart: 'В корзину',
    yourCart: 'Ваша корзина',
    coupon: 'Код купона',
    apply: 'Применить',
    discount: 'Скидка',
    total: 'Итого',
    checkout: 'Оформить',
    emptyCart: 'Корзина пуста',
    orderSuccess: 'Заказ успешно оформлен!',
    pleaseLogin: 'Пожалуйста, войдите',
    added: 'добавлено в корзину!',
    invalidCoupon: 'Неверный код купона',
    couponApplied: 'Купон применен!',
    admin: 'Админ панель',
  }
};

const CustomerLayoutContent = () => {
  const [products, setProducts] = useState([]);
  const [filteredProducts, setFilteredProducts] = useState([]);
  const [category, setCategory] = useState('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [lang, setLang] = useState(localStorage.getItem('lang') || 'tr');
  const [quantities, setQuantities] = useState({});
  const [cartOpen, setCartOpen] = useState(false);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [couponCode, setCouponCode] = useState('');
  const [discount, setDiscount] = useState(0);
  const [imageModal, setImageModal] = useState(null);
  
  const { user, logout } = useAuth();
  const { cart, addToCart, removeFromCart, updateQuantity, clearCart, getTotal, getItemCount } = useCart();

  const t = translations[lang];

  useEffect(() => {
    fetchProducts();
  }, []);

  useEffect(() => {
    filterProducts();
  }, [products, category, searchTerm, lang]);

  const fetchProducts = async () => {
    try {
      const response = await axios.get(`${API_URL}/products`);
      setProducts(response.data);
    } catch (error) {
      console.error('Failed to fetch products:', error);
      toast.error('Failed to load products');
    }
  };

  const filterProducts = () => {
    let filtered = products;
    
    if (category !== 'all') {
      filtered = filtered.filter(p => p.category === category);
    }
    
    if (searchTerm) {
      filtered = filtered.filter(p =>
        p.names[lang]?.toLowerCase().includes(searchTerm.toLowerCase())
      );
    }
    
    setFilteredProducts(filtered);
  };

  const handleAddToCart = (product) => {
    const qty = quantities[product.id] || 1;
    addToCart(product, qty);
    toast.success(`${qty} ${product.names[lang]} ${t.added}`);
    setQuantities(prev => ({ ...prev, [product.id]: 1 }));
  };

  const changeQuantity = (productId, delta) => {
    setQuantities(prev => {
      const current = prev[productId] || 1;
      const newQty = Math.max(1, current + delta);
      return { ...prev, [productId]: newQty };
    });
  };

  const applyCoupon = async () => {
    if (!couponCode.trim()) return;
    
    try {
      const response = await axios.post(`${API_URL}/coupons/validate`, {
        code: couponCode,
        total: getTotal()
      });
      setDiscount(response.data.discount_amount);
      toast.success(t.couponApplied);
    } catch (error) {
      toast.error(t.invalidCoupon);
      setDiscount(0);
    }
  };

  const handleCheckout = async () => {
    if (!user) {
      toast.error(t.pleaseLogin);
      setAuthModalOpen(true);
      return;
    }

    if (cart.length === 0) {
      toast.error(t.emptyCart);
      return;
    }

    try {
      const orderItems = cart.map(item => ({
        product_id: item.id,
        quantity: item.quantity,
        price: item.price
      }));

      await axios.post(
        `${API_URL}/orders`,
        {
          items: orderItems,
          total: getTotal(),
          coupon: couponCode || null,
          discount: discount
        },
        {
          headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
        }
      );

      toast.success(t.orderSuccess);
      clearCart();
      setCouponCode('');
      setDiscount(0);
      setCartOpen(false);
    } catch (error) {
      console.error('Checkout failed:', error);
      toast.error('Checkout failed');
    }
  };

  const changeLang = (newLang) => {
    setLang(newLang);
    localStorage.setItem('lang', newLang);
  };

  return (
    <div className="min-h-screen" style={{
      background: 'url(https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?auto=format&fit=crop&w=1920&q=80) no-repeat center center/cover fixed',
    }}>
      {/* Navbar */}
      <nav className="sticky top-0 z-50 backdrop-blur-md bg-black/45 shadow-lg">
        <div className="container mx-auto px-4 py-3 flex items-center justify-between">
          <span className="text-white text-xl font-bold">🕯 {t.brand}</span>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setCartOpen(true)}
              className="relative bg-cyan-400 text-black px-4 py-2 rounded-lg font-bold hover:bg-cyan-300 transition"
              data-testid="cart-button"
            >
              <ShoppingCart className="inline w-5 h-5" />
              <span className="ml-2 bg-black text-white px-2 py-0.5 rounded-full text-sm">
                {getItemCount()}
              </span>
            </button>
            {user ? (
              <div className="flex items-center gap-2">
                {user.role === 'admin' && (
                  <a
                    href="/admin"
                    className="text-white hover:text-cyan-400 transition text-sm"
                  >
                    {t.admin}
                  </a>
                )}
                <span className="text-white text-sm">{user.name}</span>
                <button
                  onClick={logout}
                  className="text-white border border-white px-3 py-1 rounded hover:bg-white hover:text-black transition text-sm"
                >
                  Logout
                </button>
              </div>
            ) : (
              <button
                onClick={() => setAuthModalOpen(true)}
                className="text-white border border-white px-4 py-2 rounded-lg hover:bg-white hover:text-black transition"
                data-testid="login-button"
              >
                <User className="inline w-5 h-5 mr-1" /> {t.login}
              </button>
            )}
          </div>
        </div>
      </nav>

      {/* Tools */}
      <div className="container mx-auto px-4 pt-4 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder={t.search}
            className="w-full pl-10 pr-4 py-2 rounded-lg bg-white/85 backdrop-blur-sm border-0 focus:ring-2 focus:ring-cyan-400"
            data-testid="search-input"
          />
        </div>
        <select
          value={lang}
          onChange={(e) => changeLang(e.target.value)}
          className="px-4 py-2 rounded-lg bg-white/85 backdrop-blur-sm border-0 focus:ring-2 focus:ring-cyan-400"
        >
          <option value="tr">🇹🇷 TR</option>
          <option value="en">🇬🇧 EN</option>
          <option value="ru">🇷🇺 RU</option>
        </select>
      </div>

      {/* Categories */}
      <div className="container mx-auto px-4 py-4 flex gap-2 overflow-x-auto">
        {['all', 'mum', 'bal', 'sabun', 'kumas'].map(cat => (
          <button
            key={cat}
            onClick={() => setCategory(cat)}
            className={`px-6 py-2 rounded-lg font-medium whitespace-nowrap transition ${
              category === cat
                ? 'bg-cyan-400 text-black'
                : 'bg-white/75 hover:bg-white/90 text-gray-800'
            }`}
            data-testid={`category-${cat}`}
          >
            {t[cat]}
          </button>
        ))}
      </div>

      {/* Products Grid */}
      <main className="container mx-auto px-4 pb-8">
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4" data-testid="product-grid">
          {filteredProducts.map(product => (
            <div
              key={product.id}
              className="bg-white/85 backdrop-blur-sm rounded-lg overflow-hidden shadow-lg hover:shadow-xl transition"
              data-testid={`product-card-${product.id}`}
            >
              <img
                src={product.image}
                alt={product.names[lang]}
                className="w-full h-48 object-cover cursor-pointer hover:opacity-90 transition"
                onClick={() => setImageModal(product.image)}
              />
              <div className="p-4">
                <h3 className="font-semibold text-gray-800 mb-1">{product.names[lang]}</h3>
                <p className="text-lg font-bold text-cyan-600 mb-3">{product.price} ₺</p>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => changeQuantity(product.id, -1)}
                    className="w-8 h-8 flex items-center justify-center border border-gray-300 rounded hover:bg-gray-100"
                  >
                    <Minus className="w-4 h-4" />
                  </button>
                  <span className="w-8 text-center font-medium">
                    {quantities[product.id] || 1}
                  </span>
                  <button
                    onClick={() => changeQuantity(product.id, 1)}
                    className="w-8 h-8 flex items-center justify-center border border-gray-300 rounded hover:bg-gray-100"
                  >
                    <Plus className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => handleAddToCart(product)}
                    className="flex-1 bg-cyan-400 text-black px-4 py-2 rounded-lg font-bold hover:bg-cyan-300 transition"
                    data-testid={`add-to-cart-${product.id}`}
                  >
                    {t.addToCart}
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </main>

      {/* Cart Sidebar */}
      {cartOpen && (
        <div className="fixed inset-0 z-50 flex">
          <div
            className="flex-1 bg-black/50 backdrop-blur-sm"
            onClick={() => setCartOpen(false)}
          />
          <div className="w-full max-w-md bg-white shadow-2xl flex flex-col">
            <div className="flex items-center justify-between p-4 border-b">
              <h2 className="text-xl font-bold">{t.yourCart}</h2>
              <button onClick={() => setCartOpen(false)}>
                <X className="w-6 h-6" />
              </button>
            </div>
            
            <div className="flex-1 overflow-y-auto p-4">
              {cart.length === 0 ? (
                <p className="text-center text-gray-500 py-8">{t.emptyCart}</p>
              ) : (
                cart.map(item => (
                  <div key={item.id} className="flex items-center gap-3 mb-4 pb-4 border-b">
                    <img src={item.image} alt={item.names[lang]} className="w-16 h-16 object-cover rounded" />
                    <div className="flex-1">
                      <h4 className="font-medium">{item.names[lang]}</h4>
                      <p className="text-sm text-gray-600">{item.price} ₺ x {item.quantity}</p>
                      <div className="flex items-center gap-2 mt-1">
                        <button
                          onClick={() => updateQuantity(item.id, item.quantity - 1)}
                          className="w-6 h-6 flex items-center justify-center border rounded"
                        >
                          <Minus className="w-3 h-3" />
                        </button>
                        <span className="w-8 text-center text-sm">{item.quantity}</span>
                        <button
                          onClick={() => updateQuantity(item.id, item.quantity + 1)}
                          className="w-6 h-6 flex items-center justify-center border rounded"
                        >
                          <Plus className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                    <button
                      onClick={() => removeFromCart(item.id)}
                      className="text-red-500 hover:text-red-700"
                    >
                      <Trash2 className="w-5 h-5" />
                    </button>
                  </div>
                ))
              )}
            </div>

            {cart.length > 0 && (
              <div className="p-4 border-t space-y-3">
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={couponCode}
                    onChange={(e) => setCouponCode(e.target.value)}
                    placeholder={t.coupon}
                    className="flex-1 px-3 py-2 border rounded"
                    data-testid="coupon-input"
                  />
                  <button
                    onClick={applyCoupon}
                    className="px-4 py-2 bg-gray-800 text-white rounded hover:bg-gray-700"
                    data-testid="apply-coupon-button"
                  >
                    <Check className="w-5 h-5" />
                  </button>
                </div>
                {discount > 0 && (
                  <div className="flex justify-between text-green-600">
                    <span>{t.discount}</span>
                    <strong>-{discount.toFixed(2)} ₺</strong>
                  </div>
                )}
                <div className="flex justify-between text-lg font-bold">
                  <span>{t.total}</span>
                  <span data-testid="cart-total">{(getTotal() - discount).toFixed(2)} ₺</span>
                </div>
                <button
                  onClick={handleCheckout}
                  className="w-full bg-green-600 text-white py-3 rounded-lg font-bold hover:bg-green-700 transition"
                  data-testid="checkout-button"
                >
                  {t.checkout}
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modals */}
      <AuthModal open={authModalOpen} onClose={() => setAuthModalOpen(false)} lang={lang} />
      <ImageModal open={!!imageModal} src={imageModal} onClose={() => setImageModal(null)} />
    </div>
  );
};

const CustomerLayout = () => (
  <CartProvider>
    <CustomerLayoutContent />
  </CartProvider>
);

export default CustomerLayout;
