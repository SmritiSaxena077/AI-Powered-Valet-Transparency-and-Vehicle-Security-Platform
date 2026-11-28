import React, { createContext, useContext, useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { authService } from '../services/api';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(localStorage.getItem('valet_token'));
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    const initializeAuth = async () => {
      const savedToken = localStorage.getItem('valet_token');
      const savedUser = localStorage.getItem('valet_user');
      if (savedToken && savedUser) {
        setToken(savedToken);
        setUser(JSON.parse(savedUser));
      }
      setLoading(false);
    };
    initializeAuth();
  }, []);

  const login = async (email, password) => {
    try {
      const response = await authService.login({ email, password });
      const { access_token, role, user_id, full_name } = response.data;
      const userData = { id: user_id, email, full_name, role };

      localStorage.setItem('valet_token', access_token);
      localStorage.setItem('valet_user', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      // Role-based navigation
      if (role === 'admin') navigate('/admin/dashboard');
      else if (role === 'valet_staff') navigate('/staff/dashboard');
      else navigate('/customer/dashboard');

      return { success: true };
    } catch (error) {
      const message = error.response?.data?.detail || 'Failed to authenticate. Please check your credentials.';
      return { success: false, error: message };
    }
  };

  const register = async (formData) => {
    try {
      const response = await authService.register(formData);
      const { access_token, role, user_id, full_name, email } = response.data;
      const userData = { id: user_id, email, full_name, role };

      localStorage.setItem('valet_token', access_token);
      localStorage.setItem('valet_user', JSON.stringify(userData));

      setToken(access_token);
      setUser(userData);

      if (role === 'admin') navigate('/admin/dashboard');
      else if (role === 'valet_staff') navigate('/staff/dashboard');
      else navigate('/customer/dashboard');

      return { success: true };
    } catch (error) {
      const message = error.response?.data?.detail || 'Registration failed.';
      return { success: false, error: message };
    }
  };

  const logout = () => {
    localStorage.removeItem('valet_token');
    localStorage.removeItem('valet_user');
    setUser(null);
    setToken(null);
    navigate('/login');
  };

  const quickLogin = async (targetRole) => {
    const credentials = {
      admin: { email: 'admin@valetai.com', password: 'admin123' },
      staff: { email: 'staff@valetai.com', password: 'staff123' },
      customer: { email: 'john@example.com', password: 'customer123' },
    };
    const creds = credentials[targetRole];
    if (creds) {
      return await login(creds.email, creds.password);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        isAuthenticated: !!token,
        role: user?.role,
        login,
        register,
        logout,
        quickLogin,
      }}
    >
      {!loading && children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
