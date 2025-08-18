"use client"

import React, { useState, useEffect, useRef } from "react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { MessageSquare, Settings, PlusCircle, Edit2, ChevronDown, ChevronUp, Trash2, User, LogOut } from "lucide-react"
import Image from "next/image"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { v4 as uuidv4 } from "uuid"
import { fetchWithAuth, authHeaders } from "@/lib/auth"
import { toast } from "sonner"

interface Chat {
  id: string
  name: string
}

interface UserInfo {
  username: string
  scopes: string[]
}

export default function Sidebar() {
  const pathname = usePathname()
  const router = useRouter()
  const [chats, setChats] = useState<Chat[]>([])
  const [editingChatId, setEditingChatId] = useState<string | null>(null)
  const [tempChatName, setTempChatName] = useState("")
  const [isChatListExpanded, setIsChatListExpanded] = useState(true)
  const [chatToDelete, setChatToDelete] = useState<Chat | null>(null)
  const [userInfo, setUserInfo] = useState<UserInfo | null>(null)
  const [isAdmin, setIsAdmin] = useState(false)
  // Счётчик для уникальных имён "Чат N"
  const nextChatNumberRef = useRef<number>(1)
  
  // Пользователь имеет доступ к настройкам, если у него scope admin или director
  const hasSettingsAccess = userInfo?.scopes?.includes("admin") || userInfo?.scopes?.includes("director")

  // Ключ localStorage теперь включает username
  const getStorageKey = () => {
    return userInfo ? `aprokat_chats_${userInfo.username}` : null
  }

  // Загружаем информацию о пользователе
  useEffect(() => {
    const fetchUserInfo = async () => {
      try {
        const response = await fetchWithAuth('/api/auth/me')
        if (response.ok) {
          const data = await response.json()
          setUserInfo(data)
        }
      } catch (error) {
        console.error("Failed to fetch user info:", error)
      }
    }
    fetchUserInfo()
  }, [])

  // Проверка админских прав
  useEffect(() => {
    const checkAdmin = async () => {
      try {
        const response = await fetchWithAuth('/api/auth/me')
        
        if (response.ok) {
          const data = await response.json()
          setIsAdmin(data.scopes?.includes('admin') || false)
        }
      } catch (error) {
        console.error('Failed to check admin status:', error)
      }
    }
    
    checkAdmin()
  }, [])

  // Загружаем чаты пользователя
  useEffect(() => {
    const storageKey = getStorageKey()
    if (!storageKey) return
    
    try {
      const stored = localStorage.getItem(storageKey)
      if (stored) {
        const parsed = JSON.parse(stored) as Chat[]
        if (Array.isArray(parsed)) {
          setChats(parsed)
          // Обновляем счётчик nextChatNumberRef на основе существующих имён
          const maxNum = parsed.reduce((max, c) => {
            const m = /^Чат\s+(\d+)$/i.exec((c.name || "").trim())
            if (m) {
              const n = parseInt(m[1], 10)
              if (!Number.isNaN(n)) return Math.max(max, n)
            }
            return max
          }, 0)
          if (maxNum + 1 > nextChatNumberRef.current) {
            nextChatNumberRef.current = maxNum + 1
          }
        }
      }
    } catch (err) {
      console.error("Failed to load chats from localStorage", err)
    }
  }, [userInfo])

  // Сохраняем чаты при изменении, даже если список пуст
  useEffect(() => {
    const storageKey = getStorageKey()
    if (!storageKey) return

    try {
      localStorage.setItem(storageKey, JSON.stringify(chats))
    } catch (err) {
      console.error("Failed to save chats to localStorage", err)
    }
  }, [chats, userInfo])

  useEffect(() => {
    // Если открытый в URL чат отсутствует в списке, добавляем его (один раз)
    if (!pathname.startsWith("/aprokat-bot/")) return
    const idFromPath = pathname.split("/")[2]
    // Пропускаем системные маршруты (например, /aprokat-bot/settings)
    if (!idFromPath || idFromPath === "settings") return
    // Дополнительно убеждаемся, что id выглядит как UUID v4
    const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
    if (!uuidRegex.test(idFromPath)) return

    setChats((prev: Chat[]) => {
      if (prev.some((c: Chat) => c.id === idFromPath)) return prev
      const name = `Чат ${Math.max(1, nextChatNumberRef.current)}`
      nextChatNumberRef.current += 1
      return [{ id: idFromPath, name }, ...prev]
    })
  }, [pathname])

  // ─── Загружаем список сессий пользователя из backend ────────────────
  useEffect(() => {
    const fetchSessions = async () => {
      if (!userInfo) return
      try {
        const res = await fetchWithAuth('/api/sessions')
        if (!res.ok) return
        const data = await res.json()
        const sessions: { session_id: string; name?: string; last_active?: string }[] = data.sessions || []

        // Явная сортировка по времени активности (desc) на клиенте
        sessions.sort((a, b) => {
          const ta = Date.parse(a.last_active || "") || 0
          const tb = Date.parse(b.last_active || "") || 0
          return tb - ta
        })

        // Собираем имена: сохраняем заданные сервером, для пустых — генерируем уникальные "Чат N"
        const usedNames = new Set<string>()
        for (const s of sessions) {
          const nm = (s.name || "").trim()
          if (nm) usedNames.add(nm)
        }
        const mapped = sessions.map((s) => {
          let name = (s.name || "").trim()
          if (!name) {
            let n = Math.max(1, nextChatNumberRef.current)
            while (usedNames.has(`Чат ${n}`)) n += 1
            name = `Чат ${n}`
            usedNames.add(name)
          }
          return { id: s.session_id, name }
        })

        setChats(mapped)

        // Обновляем nextChatNumberRef по максимальному N
        const maxNum = Array.from(usedNames).reduce((max, nm) => {
          const m = /^Чат\s+(\d+)$/i.exec(nm)
          if (m) {
            const n = parseInt(m[1], 10)
            if (!Number.isNaN(n)) return Math.max(max, n)
          }
          return max
        }, 0)
        if (maxNum + 1 > nextChatNumberRef.current) {
          nextChatNumberRef.current = maxNum + 1
        }
      } catch (error) {
        console.error('Failed to fetch sessions', error)
      }
    }

    fetchSessions()
  }, [userInfo])

  const handleNewChat = () => {
    const newChatId = uuidv4()
    const defaultName = `Чат ${Math.max(1, nextChatNumberRef.current)}`
    nextChatNumberRef.current += 1
    const newChat: Chat = {
      id: newChatId,
      name: defaultName,
    }
    setChats((prev: Chat[]) => [newChat, ...prev]) // Add to the top
    setIsChatListExpanded(true) // Expand list when new chat is created
    // Сразу сохраняем название на сервере
    fetchWithAuth(`/api/sessions/${newChatId}`, {
      method: "PATCH",
      headers: authHeaders(),
      body: JSON.stringify({ name: defaultName }),
    }).catch(() => {})
    router.push(`/aprokat-bot/${newChatId}`)
  }

  const handleStartEdit = (chat: Chat) => {
    setEditingChatId(chat.id)
    setTempChatName(chat.name)
  }

  const handleSaveEdit = async () => {
    if (editingChatId && tempChatName.trim() !== "") {
      const newName = tempChatName.trim()
      setChats(chats.map((chat: Chat) => (chat.id === editingChatId ? { ...chat, name: newName } : chat)))
      // Сохраняем на сервере
      try {
        await fetchWithAuth(`/api/sessions/${editingChatId}`, {
          method: "PATCH",
          headers: authHeaders(),
          body: JSON.stringify({ name: newName }),
        })
      } catch (err) {
        console.error("Failed to rename session", err)
      }
    }
    setEditingChatId(null)
    setTempChatName("")
  }

  const handleEditKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      handleSaveEdit()
    }
    if (e.key === "Escape") {
      setEditingChatId(null)
      setTempChatName("")
    }
  }

  const handleConfirmDelete = async () => {
    if (!chatToDelete) return

    try {
      const response = await fetchWithAuth(`/api/history?session_id=${chatToDelete.id}`, {
        method: 'DELETE',
      })
      
      if (!response.ok) throw new Error('Failed to delete history')

      // Обновляем локальный список чатов и, как следствие, localStorage
      setChats((prev: Chat[]) => prev.filter((c) => c.id !== chatToDelete.id))

      if (pathname === `/aprokat-bot/${chatToDelete.id}`) {
        router.push("/aprokat-bot")
      }
      setChatToDelete(null)
    } catch (error) {
      console.error('Failed to delete history:', error)
    }
  }

  const toggleChatList = () => {
    if (chats.length > 5) {
      setIsChatListExpanded(!isChatListExpanded)
    } else {
      router.push("/aprokat-bot")
    }
  }

  const handleLogout = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
    } catch (error) {
      console.error("Logout failed:", error)
    }
    window.location.href = "/login?logout=true"
  }

  const loadChats = async () => {
    const storageKey = getStorageKey()
    if (!storageKey) return
    
    try {
      const stored = localStorage.getItem(storageKey)
      if (stored) {
        const parsed = JSON.parse(stored) as Chat[]
        if (Array.isArray(parsed)) {
          setChats(parsed)
        }
      }
    } catch (err) {
      console.error("Failed to load chats from localStorage", err)
    }
  }

  return (
    <>
      <aside className="w-64 bg-ap-sidebar border-r border-ap-border p-4 flex flex-col">
        {/* Логотип без фона/рамки и с меньшим отступом */}
        <div className="flex items-center justify-center mb-2 mt-4">
          <Image src="/logo.svg" alt="Sibneurosnab" width={160} height={40} priority />
        </div>

        {/* Информация о пользователе */}
        {userInfo && (
          <div className="mb-4 p-3 bg-gray-100 rounded-md">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <User size={16} className="text-ap-text-secondary" />
                <span className="text-sm font-medium text-ap-text-primary">{userInfo.username}</span>
                {isAdmin && (
                  <span className="text-xs bg-ap-accent-yellow px-2 py-0.5 rounded">Admin</span>
                )}
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-6 w-6"
                onClick={handleLogout}
                title="Выйти"
              >
                <LogOut size={14} />
              </Button>
            </div>
          </div>
        )}

        <nav className="flex-grow flex flex-col overflow-y-auto">
          <ul className="flex-grow">
            {/* Aprokat-Bot (collapsible trigger) */}
            <li className="mb-2">
              <div
                onClick={toggleChatList}
                className={cn(
                  "flex items-center justify-between gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors cursor-pointer",
                  pathname.startsWith("/aprokat-bot")
                    ? "bg-ap-accent-blue/10 text-ap-accent-blue"
                    : "text-ap-text-secondary hover:bg-gray-200 hover:text-ap-text-primary",
                )}
              >
                <div className="flex items-center gap-3">
                  <MessageSquare className="h-5 w-5" />
                  Продажи
                </div>
                <div className="flex items-center gap-1">
                  {hasSettingsAccess && (
                    <Settings
                      size={16}
                      className={cn(
                        "text-current hover:text-ap-accent-blue",
                        pathname === '/aprokat-bot/settings' ? 'text-ap-text-secondary' : ''
                      )}
                      onClick={(e) => {
                        e.stopPropagation();
                        router.push('/aprokat-bot/settings');
                      }}
                    />
                  )}
                  <PlusCircle
                    size={16}
                    className="text-current hover:text-ap-accent-blue"
                    onClick={(e) => {
                      e.stopPropagation()
                      handleNewChat()
                    }}
                  />
                </div>
              </div>
            </li>

            {/* Indented and Collapsible Chat List */}
            {isChatListExpanded && (
              <ul className="pl-4 mt-2 border-l border-ap-border ml-4">
                {chats.map((chat) => (
                  <li key={chat.id} className="mb-1">
                    {editingChatId === chat.id ? (
                      <Input
                        type="text"
                        value={tempChatName}
                        onChange={(e) => setTempChatName(e.target.value)}
                        onBlur={handleSaveEdit}
                        onKeyDown={handleEditKeyDown}
                        className="h-8 text-sm"
                        autoFocus
                      />
                    ) : (
                      <div
                        className={cn(
                          "group flex items-center justify-between px-2 rounded-md text-sm font-medium transition-colors",
                          pathname === `/aprokat-bot/${chat.id}` ? "bg-ap-accent-blue/5" : "hover:bg-gray-200",
                        )}
                      >
                        <Link
                          href={`/aprokat-bot/${chat.id}`}
                          className={cn(
                            "flex-grow py-1.5 truncate",
                            pathname === `/aprokat-bot/${chat.id}`
                              ? "text-ap-accent-blue"
                              : "text-ap-text-secondary group-hover:text-ap-text-primary",
                          )}
                        >
                          {chat.name}
                        </Link>
                        <div className="flex items-center opacity-0 group-hover:opacity-100 transition-opacity">
                          <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => handleStartEdit(chat)}>
                            <Edit2 size={14} />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="h-6 w-6 text-red-500 hover:text-red-600"
                            onClick={() => setChatToDelete(chat)}
                          >
                            <Trash2 size={14} />
                          </Button>
                        </div>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </ul>

          {/* Settings */}
          <ul className="flex-shrink-0">
            <li className="mb-2 pt-4">
              {hasSettingsAccess ? (
                <Link
                  href="/settings"
                  className={cn(
                    "flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors",
                    pathname === "/settings"
                      ? "bg-ap-accent-blue/10 text-ap-accent-blue"
                      : "text-ap-text-secondary hover:bg-gray-200 hover:text-ap-text-primary",
                  )}
                >
                  <Settings className="h-5 w-5" />
                  Настройки
                </Link>
              ) : (
                <div
                  className="flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium text-gray-400 cursor-not-allowed select-none bg-gray-100"
                >
                  <Settings className="h-5 w-5" />
                  Настройки
                </div>
              )}
            </li>
          </ul>
        </nav>
        <div className="mt-auto p-2 text-xs text-ap-text-secondary">© {new Date().getFullYear()} Sibneurosnab</div>
      </aside>

      <AlertDialog open={!!chatToDelete} onOpenChange={() => setChatToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Вы уверены?</AlertDialogTitle>
            <AlertDialogDescription>
              Вы собираетесь удалить чат "{chatToDelete?.name}". Это действие нельзя будет отменить.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction onClick={handleConfirmDelete} className="bg-red-600 hover:bg-red-700 text-white">
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  )
}
