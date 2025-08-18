"use client"
import React, { createContext, useContext, useState, useEffect, PropsWithChildren } from "react"
import { fetchWithAuth } from "@/lib/auth"

interface UserInfo {
  username: string
  scopes: string[]
}

interface AuthContextValue {
  user: UserInfo | null
  isAuthenticated: boolean
  isAdmin: boolean
  isLoading: boolean
  // signIn: (token: string) => void // Больше не передаем токен
  refetchUser: () => Promise<void>
  signOut: () => void
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export const AuthProvider: React.FC<PropsWithChildren> = ({ children }) => {
  const [user, setUser] = useState<UserInfo | null>(null)
  const [isAuthenticated, setIsAuthenticated] = useState(false)
  const [isAdmin, setIsAdmin] = useState(false)
  const [isLoading, setIsLoading] = useState(true)

  const fetchUser = async () => {
    setIsLoading(true)
    try {
      const response = await fetchWithAuth('/api/auth/me', { credentials: 'include' })
      if (response.ok) {
        const data: UserInfo = await response.json()
        setUser(data)
        setIsAuthenticated(true)
        setIsAdmin(data.scopes?.includes('admin') || false)
      } else {
        // Если 401, fetchWithAuth уже перенаправит на логин
        // Если другая ошибка, просто сбрасываем статус
        setUser(null)
        setIsAuthenticated(false)
        setIsAdmin(false)
      }
    } catch (error) {
      console.error("Failed to fetch user info:", error)
      setUser(null)
      setIsAuthenticated(false)
      setIsAdmin(false)
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    // В момент монтирования компонента, пытаемся получить информацию о пользователе
    fetchUser()
  }, [])

  const signOut = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
    } catch (error) {
      console.error("Logout failed:", error)
    }
    setUser(null)
    setIsAuthenticated(false)
    setIsAdmin(false)
    setIsLoading(false)
  }
  
  const refetchUser = fetchUser

  return (
    <AuthContext.Provider value={{ user, isAuthenticated, isAdmin, isLoading, refetchUser, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error("useAuth must be used within AuthProvider")
  return ctx
}