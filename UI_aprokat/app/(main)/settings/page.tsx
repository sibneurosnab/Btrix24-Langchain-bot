"use client"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { useEffect } from "react"
import { fetchWithAuth, authHeaders } from "@/lib/auth"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { toast } from "sonner"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
  DialogClose,
} from "@/components/ui/dialog"
import { Edit3, Info, Settings, Briefcase, RefreshCw } from "lucide-react"
import { cn } from "@/lib/utils"

// Список доступных LLM-моделей для выбора в UI
const llmModels = [
  { id: "gpt-4o-mini", name: "GPT 4o-mini (Дешевая)" },
  { id: "o4-mini", name: "GPT o4-mini (Сбалансированная)" },
  { id: "o3", name: "GPT o3 (Лучшая/Дорогая)" },
]

const memoryOptions = [
  { id: "5", name: "5 сообщений" },
  { id: "10", name: "10 сообщений" },
  { id: "20", name: "20 сообщений" },
  { id: "all", name: "Вся история" },
]

/**
 * Отдельный компонент редактируемого промпта.
 * Выделен наружу, чтобы идентичность компонента сохранялась между рендерами SettingsPage,
 * иначе локальный state (isOpen) сбрасывался и диалог закрывался при каждом наборе символа.
 */
function PromptDisplayEditable({
  id,
  label,
  currentPrompt,
  tempPrompt,
  setTempPrompt,
  onSave,
  dialogTitle,
  dialogDescription,
  helpText,
}: {
  id: string
  label: string
  currentPrompt: string
  tempPrompt: string
  setTempPrompt: (value: string) => void
  onSave: () => void
  dialogTitle: string
  dialogDescription: string
  helpText: string
}) {
  const [isOpen, setIsOpen] = useState(false)

  return (
    <div className="space-y-2 pl-6">
      {" "}
      {/* Indented content */}
      <Label htmlFor={id} className="font-medium text-ap-text-primary">
        {label}
      </Label>
      <Dialog
        open={isOpen}
        onOpenChange={(open) => {
          setIsOpen(open)
          if (open) setTempPrompt(currentPrompt)
        }}
      >
        <DialogTrigger asChild>
          <div
            id={id}
            className="relative text-sm text-ap-text-secondary p-3 pr-10 border border-ap-border rounded-md bg-gray-50/50 min-h-[100px] max-h-40 overflow-hidden whitespace-pre-wrap cursor-pointer hover:border-ap-accent-blue/50 transition-colors group"
          >
            {currentPrompt}
            <Edit3
              size={16}
              className="absolute top-2 right-2 text-gray-400 group-hover:text-ap-accent-blue transition-colors"
            />
          </div>
        </DialogTrigger>
        <DialogContent
          className="sm:max-w-2xl"
          onPointerDownOutside={(event) => {
            if ((event.target as HTMLElement).closest("[data-sonner-toast]")) {
              return
            }
            event.preventDefault()
          }}
        >
          <DialogHeader>
            <DialogTitle>{dialogTitle}</DialogTitle>
            <DialogDescription>{dialogDescription}</DialogDescription>
          </DialogHeader>
          <Textarea
            value={tempPrompt}
            onChange={(e) => setTempPrompt(e.target.value)}
            rows={12}
            className="mt-2 text-sm"
          />
          <DialogFooter className="mt-4">
            <DialogClose asChild>
              <Button type="button" variant="outline" className="bg-white hover:bg-gray-50">
                Отмена
              </Button>
            </DialogClose>
            <DialogClose asChild>
              <Button
                type="button"
                onClick={onSave}
                className="bg-ap-accent-yellow text-ap-text-primary hover:bg-ap-accent-yellow/90"
              >
                Сохранить
              </Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <p className="text-xs text-ap-text-secondary flex items-center pt-1">
        <Info size={12} className="mr-1 flex-shrink-0" />
        {helpText}
      </p>
    </div>
  )
}

export default function SettingsPage() {
  const router = useRouter()

  // Права доступа
  const [isAdmin, setIsAdmin] = useState(false)
  const [canEditModel, setCanEditModel] = useState(false) // admin OR director

  // Проверяем права доступа
  useEffect(() => {
    const checkAccess = async () => {
      try {
        const response = await fetchWithAuth("/api/auth/me", {
          headers: authHeaders(false),
        })
        if (response.ok) {
          const data = await response.json()
          const scopes: string[] = data.scopes || []
          const allowed = scopes.includes("admin") || scopes.includes("director")
          if (!allowed) {
            router.replace("/aprokat-bot")
            return
          }

          // сохраняем флаг admin
          setIsAdmin(scopes.includes("admin"))
          setCanEditModel(allowed)

          // ─── Загружаем текущую конфигурацию (модель, память и т.д.) ──
          try {
            const cfgRes = await fetchWithAuth("/api/config", {
              headers: authHeaders(false),
            })
            if (cfgRes.ok) {
              const cfgData = await cfgRes.json()
              if (cfgData.openai_model) {
                setSelectedModel(cfgData.openai_model)
              }
              if (cfgData.system_prompt) {
                setSystemPrompt(cfgData.system_prompt)
                setTempSystemPrompt(cfgData.system_prompt)
              }
            }
          } catch (err) {
            console.warn("Не удалось загрузить конфигурацию", err)
          }

          // ─── Загружаем глобальный промпт ────────────────────────────────
          try {
            const promptRes = await fetchWithAuth("/api/prompts/global_prompt", {
              headers: authHeaders(false),
            })
            if (promptRes.ok) {
              const promptData = await promptRes.json()
              setGlobalPrompt(promptData.content || "")
              setTempGlobalPrompt(promptData.content || "")
            } else {
              console.warn(`Failed to load global prompt: HTTP ${promptRes.status}`)
            }
          } catch (err) {
            console.error("Failed to load global prompt", err)
          }
        } else {
          // если не удалось получить пользователя – отправляем на логин
          router.replace("/login")
        }
      } catch (err) {
        console.error("Failed to verify access", err)
        router.replace("/login")
      }
    }

    checkAccess()
  }, [router])

  // Изначально промпты пустые, чтобы не показывать старые значения до загрузки
  const [globalPrompt, setGlobalPrompt] = useState("")
  const [systemPrompt, setSystemPrompt] = useState("")
  const [selectedModel, setSelectedModel] = useState(llmModels[0].id)
  const [modelDirty, setModelDirty] = useState(false)
  const [selectedMemory, setSelectedMemory] = useState(memoryOptions[1].id)
  const [memoryDirty, setMemoryDirty] = useState(false)

  const [tempGlobalPrompt, setTempGlobalPrompt] = useState("")
  const [tempSystemPrompt, setTempSystemPrompt] = useState("")

  const handleSaveGlobalPrompt = async () => {
    try {
      const response = await fetchWithAuth("/api/prompts/global_prompt", {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({ content: tempGlobalPrompt }),
      })
      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.detail || `HTTP ${response.status}`)
      }
      const data = await response.json()
      setGlobalPrompt(data.content || tempGlobalPrompt)
      toast.success("Глобальный промпт сохранен!")
    } catch (err: any) {
      console.error("Failed to save global prompt", err)
      toast.error(err?.message || "Ошибка сохранения промпта")
    }
  }

  const handleSaveSystemPrompt = async () => {
    try {
      const res = await fetchWithAuth("/api/config", {
        method: "PATCH",
        headers: authHeaders(),
        body: JSON.stringify({ system_prompt: tempSystemPrompt }),
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || `HTTP ${res.status}`)
      }
      setSystemPrompt(tempSystemPrompt)
      toast.success("Системный промпт сохранен!")
    } catch (err: any) {
      toast.error(err?.message || "Ошибка сохранения системного промпта")
    }
  }

  const handleUpdateBitrixToken = () => {
    toast.info("Запрос на обновление токена Битрикс отправлен.", {
      description: "Это действие может занять некоторое время.",
    })
  }

  return (
    <div className="space-y-8 max-w-5xl mx-auto pt-8">
      <div className="flex items-center justify-between">
        <h1 className="text-3xl font-bold text-ap-text-primary">Настройки</h1>
      </div>
      <Tabs defaultValue="global" className="w-full">
        <TabsList
          className={
            cn(
              "bg-ap-sidebar",
              isAdmin
                ? "grid w-full grid-cols-2 max-w-md"
                : "inline-flex max-w-fit"
            )
          }
        >
          <TabsTrigger value="global">
            <Briefcase size={16} className="mr-2" />
            Глобальные настройки
          </TabsTrigger>
          {isAdmin && (
            <TabsTrigger value="system">
              <Settings size={16} className="mr-2" />
              Системные настройки
            </TabsTrigger>
          )}
        </TabsList>

        <div className="mt-6 max-w-2xl">
          <TabsContent value="global">
            <Card className="border-ap-border shadow-sm">
              <CardHeader className="pb-4">
                <CardTitle>Параметры глобальной логики</CardTitle>
                <CardDescription>
                  Настройте промпты и модели, определяющие поведение бота в глобальном контексте.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6 pt-2">
                <PromptDisplayEditable
                  id="global-prompt-display"
                  label="Общий промпт"
                  currentPrompt={globalPrompt}
                  tempPrompt={tempGlobalPrompt}
                  setTempPrompt={setTempGlobalPrompt}
                  onSave={handleSaveGlobalPrompt}
                  dialogTitle="Редактировать глобальный промпт"
                  dialogDescription="Измените основной промпт, который используется для глобальных задач."
                  helpText="Этот промпт определяет, на какие критерии опирается бот при оценке сделок."
                />
                <div className="space-y-2 pl-6">
                  {" "}
                  {/* Indented content */}
                  <Label htmlFor="llm-model" className="font-medium text-ap-text-primary">
                    Выбор LLM модели
                  </Label>
                  <Select
                    value={selectedModel}
                    onValueChange={(val) => {
                      setSelectedModel(val)
                      setModelDirty(true)
                    }}
                    disabled={!canEditModel}
                  >
                    <SelectTrigger id="llm-model" className="bg-white">
                      <SelectValue placeholder="Выберите модель" />
                    </SelectTrigger>
                    <SelectContent>
                      {llmModels.map((model) => (
                        <SelectItem key={model.id} value={model.id}>
                          {model.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {canEditModel && modelDirty && (
                    <Button
                      size="sm"
                      onClick={async () => {
                        try {
                          const res = await fetchWithAuth("/api/config", {
                            method: "PATCH",
                            headers: authHeaders(),
                            body: JSON.stringify({ openai_model: selectedModel }),
                          })
                          if (!res.ok) {
                            const data = await res.json().catch(() => ({}))
                            throw new Error(data.detail || `HTTP ${res.status}`)
                          }
                          toast.success("Модель успешно обновлена")
                          setModelDirty(false)
                        } catch (err: any) {
                          toast.error(err?.message || "Ошибка обновления модели")
                        }
                      }}
                      className="ml-2 bg-ap-accent-yellow text-ap-text-primary hover:bg-ap-accent-yellow/90"
                    >
                      Сохранить
                    </Button>
                  )}
                  <p className="text-xs text-ap-text-secondary flex items-center">
                    <Info size={12} className="mr-1 flex-shrink-0" />
                    LLM модель, используемая для генерации ответов.
                  </p>

                  {/* ───────────── Блок расходов токенов ───────────── */}
                  <div className="space-y-2 pl-6">
                    <Label className="font-medium text-ap-text-primary">Расходы токенов</Label>
                    <Card className="border-ap-border bg-gray-50/50">
                      <CardContent className="p-4">
                        <p className="text-sm text-ap-text-primary">
                          Информация о расходах токенов будет отображаться здесь.
                        </p>
                        <p className="text-xs text-ap-text-secondary mt-1">
                          (Например: 15000 токенов за последние 7 дней)
                        </p>
                      </CardContent>
                    </Card>
                  </div>
                </div>
              </CardContent>
            </Card>
          </TabsContent>
          {isAdmin && (
            <TabsContent value="system">
              <Card className="border-ap-border shadow-sm">
                <CardHeader className="pb-4">
                  <CardTitle>Параметры системы</CardTitle>
                  <CardDescription className="font-medium text-orange-600">
                    Системный промпт и память.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-6 pt-2">
                  <PromptDisplayEditable
                    id="system-prompt-display"
                    label="Системный промпт"
                    currentPrompt={systemPrompt}
                    tempPrompt={tempSystemPrompt}
                    setTempPrompt={setTempSystemPrompt}
                    onSave={handleSaveSystemPrompt}
                    dialogTitle="Редактировать системный промпт"
                    dialogDescription="Измените системный промпт, который определяет общее поведение бота."
                    helpText="Этот промпт задает базовые инструкции и ограничения для LLM."
                  />
                  <div className="space-y-2 pl-6">
                    {" "}
                    {/* Indented content */}
                    <Label htmlFor="memory-options" className="font-medium text-ap-text-primary">
                      Память бота
                    </Label>
                    <Select
                      value={selectedMemory}
                      onValueChange={(val) => {
                        setSelectedMemory(val)
                        setMemoryDirty(true)
                      }}
                    >
                      <SelectTrigger id="memory-options" className="bg-white">
                        <SelectValue placeholder="Выберите объем памяти" />
                      </SelectTrigger>
                      <SelectContent>
                        {memoryOptions.map((option) => (
                          <SelectItem key={option.id} value={option.id}>
                            {option.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    {memoryDirty && (
                      <Button
                        size="sm"
                        onClick={async () => {
                          try {
                            const num = selectedMemory === "all" ? 10 : parseInt(selectedMemory)
                            const res = await fetchWithAuth("/api/config", {
                              method: "PATCH",
                              headers: authHeaders(),
                              body: JSON.stringify({ memory_keep_pairs: num }),
                            })
                            if (!res.ok) {
                              const data = await res.json().catch(() => ({}))
                              throw new Error(data.detail || `HTTP ${res.status}`)
                            }
                            toast.success("Параметр памяти обновлён")
                            setMemoryDirty(false)
                          } catch (err: any) {
                            toast.error(err?.message || "Ошибка обновления памяти")
                          }
                        }}
                        className="ml-2 bg-ap-accent-yellow text-ap-text-primary hover:bg-ap-accent-yellow/90"
                      >
                        Сохранить
                      </Button>
                    )}
                    <p className="text-xs text-ap-text-secondary flex items-center">
                      <Info size={12} className="mr-1 flex-shrink-0" />
                      Количество предыдущих сообщений, которые бот будет помнить в диалоге.
                    </p>
                  </div>
                  <div className="space-y-2">
                    {" "}
                    {/* NOT Indented */}
                    <Button
                      onClick={handleUpdateBitrixToken}
                      className="bg-ap-accent-yellow text-ap-text-primary hover:bg-ap-accent-yellow/90 w-full sm:w-auto"
                    >
                      <RefreshCw size={16} className="mr-2" />
                      Обновить Битрикс токен
                    </Button>
                    <p className="text-xs text-ap-text-secondary flex items-center pt-1">
                      <Info size={12} className="mr-1 flex-shrink-0" />
                      Обновляет токен доступа для взаимодействия с API Битрикс24.
                    </p>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>
          )}
        </div>
      </Tabs>
    </div>
  )
}
