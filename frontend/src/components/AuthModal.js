import React, { useState } from 'react';
import { X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { toast } from 'sonner';

const translations = {
  tr: {
    loginTitle: 'Giriş Yap',
    registerTitle: 'Kayıt Ol',
    email: 'E-posta',
    password: 'Şifre',
    name: 'Adınız',
    login: 'Giriş',
    register: 'Kayıt Ol',
    switchToRegister: 'Hesabınız yok mu? Kayıt olun',
    switchToLogin: 'Hesabınız var mı? Giriş yapın',
  },
  en: {
    loginTitle: 'Login',
    registerTitle: 'Register',
    email: 'Email',
    password: 'Password',
    name: 'Your Name',
    login: 'Login',
    register: 'Register',
    switchToRegister: 'No account? Register',
    switchToLogin: 'Have an account? Login',
  },
  ru: {
    loginTitle: 'Войти',
    registerTitle: 'Регистрация',
    email: 'Email',
    password: 'Пароль',
    name: 'Ваше имя',
    login: 'Войти',
    register: 'Зарегистрироваться',
    switchToRegister: 'Нет аккаунта? Зарегистрируйтесь',
    switchToLogin: 'Есть аккаунт? Войдите',
  }
};

const AuthModal = ({ open, onClose, lang = 'tr' }) => {
  const [isLogin, setIsLogin] = useState(true);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const { login, register } = useAuth();

  const t = translations[lang];

  if (!open) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      if (isLogin) {
        await login(email, password);
        toast.success('Login successful!');
      } else {
        await register(email, password, name);
        toast.success('Registration successful!');
      }
      onClose();
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Authentication failed');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm" data-testid="auth-modal">
      <div className="bg-white rounded-lg shadow-2xl w-full max-w-md p-6 relative">
        <button
          onClick={onClose}
          className="absolute top-4 right-4 text-gray-500 hover:text-gray-700"
        >
          <X className="w-6 h-6" />
        </button>
        
        <h2 className="text-2xl font-bold mb-6">
          {isLogin ? t.loginTitle : t.registerTitle}
        </h2>
        
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t.email}
              required
              className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-cyan-400"
              data-testid="email-input"
            />
          </div>
          <div>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.password}
              required
              className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-cyan-400"
              data-testid="password-input"
            />
          </div>
          {!isLogin && (
            <div>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t.name}
                required
                className="w-full px-4 py-2 border rounded-lg focus:ring-2 focus:ring-cyan-400"
                data-testid="name-input"
              />
            </div>
          )}
          <button
            type="submit"
            className="w-full bg-cyan-400 text-black py-3 rounded-lg font-bold hover:bg-cyan-300 transition"
            data-testid="auth-submit-button"
          >
            {isLogin ? t.login : t.register}
          </button>
        </form>
        
        <div className="mt-4 text-center">
          <button
            onClick={() => setIsLogin(!isLogin)}
            className="text-cyan-600 hover:underline"
          >
            {isLogin ? t.switchToRegister : t.switchToLogin}
          </button>
        </div>
      </div>
    </div>
  );
};

export default AuthModal;
