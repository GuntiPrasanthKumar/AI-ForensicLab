import { useState, useEffect } from "react";
import axios from "axios";
import { AuthContext } from "./authContextInstance";
import { API_BASE } from "../config/api";

// Ensure axios sends cookies with every request
axios.defaults.withCredentials = true;

// Interceptor to attach Authorization header if token is stored in localStorage
axios.interceptors.request.use(
  (config) => {
    try {
      const token = localStorage.getItem("auth_token");
      if (token) {
        config.headers = config.headers || {};
        config.headers.Authorization = `Bearer ${token}`;
      }
    } catch (err) {
      console.warn("Unable to read auth token from storage:", err);
    }
    return config;
  },
  (error) => Promise.reject(error)
);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchUser = async () => {
    try {
      const res = await axios.get(`${API_BASE}/auth/me`, { timeout: 8000 });
      setUser(res.data);
    } catch (_err) {
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUser();
  }, []);

  const login = (userData, token = null) => {
    if (token) {
      try {
        localStorage.setItem("auth_token", token);
      } catch (err) {
        console.warn("Unable to persist auth token:", err);
      }
    }
    setUser(userData);
  };

  const logout = async () => {
    try {
      await axios.post(`${API_BASE}/auth/logout`);
    } catch (err) {
      console.error("Logout error", err);
    } finally {
      try {
        localStorage.removeItem("auth_token");
      } catch (err) {
        console.warn("Unable to remove auth token:", err);
      }
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, login, logout, loading, fetchUser }}>
      {children}
    </AuthContext.Provider>
  );
};
