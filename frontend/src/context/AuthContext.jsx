import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import * as api from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  // true finché non sappiamo se il token salvato è ancora valido
  const [checking, setChecking] = useState(Boolean(api.getToken()));

  const logout = useCallback(() => {
    api.setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    api.onUnauthorized(logout);
    if (!api.getToken()) return;

    api.getMe()
      .then(setUser)
      .catch(() => api.setToken(null))
      .finally(() => setChecking(false));
  }, [logout]);

  const authenticate = async (action, email, password) => {
    const { access_token: token, user: loggedUser } = await action(email, password);
    api.setToken(token);
    setUser(loggedUser);
  };

  const value = {
    user,
    checking,
    login: (email, password) => authenticate(api.login, email, password),
    register: (email, password) => authenticate(api.register, email, password),
    logout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
