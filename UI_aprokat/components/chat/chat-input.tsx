"use client"

import type React from "react"
import { useRef, useState, useCallback } from "react"
import TextareaAutosize from "react-textarea-autosize"
import { Button } from "@/components/ui/button"
import { Paperclip, ArrowUp, X, FileText, Loader2, Mic } from "lucide-react"
import { cn } from "@/lib/utils"
import type { FileWithProgress } from "@/lib/types"
import { Progress } from "@/components/ui/progress"
import { toast } from "sonner"

interface ChatInputProps {
  input: string
  setInput: (value: string) => void
  onSendMessage: () => void
  isSending: boolean
  onFilesSelected: (files: FileList | null) => void
  uploadedFiles: FileWithProgress[]
  removeFile: (fileId: string) => void
}

const MAX_FILES = 5
const MAX_FILE_SIZE_MB = 10

export default function ChatInput({
  input,
  setInput,
  onSendMessage,
  isSending,
  onFilesSelected,
  uploadedFiles,
  removeFile,
}: ChatInputProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const [isDragging, setIsDragging] = useState(false)

  const handleTextareaKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault()
      if (!isSending && (input.trim() !== "" || uploadedFiles.length > 0)) {
        onSendMessage()
      }
    }
  }

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files
    if (files && files.length + uploadedFiles.length > MAX_FILES) {
      toast.error(`Можно загрузить не более ${MAX_FILES} файлов.`)
      return
    }
    if (files) {
      for (let i = 0; i < files.length; i++) {
        if (files[i].size > MAX_FILE_SIZE_MB * 1024 * 1024) {
          toast.error(`Файл ${files[i].name} слишком большой. Максимальный размер: ${MAX_FILE_SIZE_MB}MB.`)
          return
        }
      }
    }
    onFilesSelected(files)
    if (fileInputRef.current) fileInputRef.current.value = ""
  }

  const handleDragOver = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragging(true)
  }, [])

  const handleDragLeave = useCallback((event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.stopPropagation()
    setIsDragging(false)
  }, [])

  const handleDrop = useCallback(
    (event: React.DragEvent<HTMLDivElement>) => {
      event.preventDefault()
      event.stopPropagation()
      setIsDragging(false)
      const files = event.dataTransfer.files
      if (files && files.length) {
        if (files.length + uploadedFiles.length > MAX_FILES) {
          toast.error(`Можно загрузить не более ${MAX_FILES} файлов.`)
          return
        }
        for (let i = 0; i < files.length; i++) {
          if (files[i].size > MAX_FILE_SIZE_MB * 1024 * 1024) {
            toast.error(`Файл ${files[i].name} слишком большой. Максимальный размер: ${MAX_FILE_SIZE_MB}MB.`)
            return
          }
        }
        onFilesSelected(files)
      }
    },
    [onFilesSelected, uploadedFiles.length],
  )

  const canSendMessage = (input.trim() !== "" || uploadedFiles.length > 0) && !isSending

  return (
    <div
      ref={containerRef}
      className={cn(
        "border border-ap-border rounded-2xl shadow-sm bg-white transition-colors relative flex flex-col",
        "focus-within:border-ap-accent-blue focus-within:ring-1 focus-within:ring-ap-accent-blue/50",
        isDragging ? "border-ap-accent-blue ring-1 ring-ap-accent-blue" : "",
        "w-full max-w-full min-w-0",
      )}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {uploadedFiles.length > 0 && (
        <div className="px-3 pt-3 pb-1 border-b border-ap-border">
          <p className="text-xs font-medium mb-2 text-ap-text-secondary">
            Прикрепленные файлы ({uploadedFiles.length}/{MAX_FILES}):
          </p>
          <div className="space-y-2 max-h-32 overflow-y-auto pr-1">
            {uploadedFiles.map((file) => (
              <div key={file.id} className="flex items-center justify-between text-xs p-2 bg-gray-50 rounded">
                <div className="flex items-center gap-2 overflow-hidden min-w-0">
                  <FileText size={16} className="text-ap-text-secondary flex-shrink-0" />
                  <span className="truncate" title={file.name}>
                    {file.name} ({(file.size / 1024).toFixed(1)} KB)
                  </span>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0">
                  {file.progress !== undefined && file.progress < 100 && (
                    <Progress value={file.progress} className="w-16 h-1.5" />
                  )}
                  {file.progress === 100 && <span className="text-green-600 text-xs">Загружено</span>}
                  <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => removeFile(file.id)}>
                    <X size={14} />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="flex-grow pl-4 pr-2 py-2 flex items-start">
        <TextareaAutosize
          ref={textareaRef}
          placeholder="Спросите что-нибудь..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleTextareaKeyDown}
          minRows={1}
          maxRows={6}
          className={cn(
            "w-full resize-none border-none focus-visible:ring-0 focus:ring-0 focus:outline-none outline-none shadow-none",
            "p-2 text-sm bg-transparent placeholder:text-gray-400",
            "min-w-0",
            "chat-input-textarea",
          )}
          disabled={isSending}
        />
      </div>

      <div className="flex items-center px-3 pb-2 pt-1 gap-2">
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 flex-shrink-0 rounded-full hover:bg-gray-200"
          onClick={() => fileInputRef.current?.click()}
          disabled={isSending || uploadedFiles.length >= MAX_FILES}
        >
          <Paperclip size={18} className="text-ap-text-secondary" />
          <span className="sr-only">Прикрепить файл</span>
        </Button>
        <input
          type="file"
          ref={fileInputRef}
          multiple
          onChange={handleFileChange}
          className="hidden"
          accept="image/*,application/pdf,.doc,.docx,.xls,.xlsx,.txt,.csv"
        />
        <div className="flex-grow"></div>
        <Button
          variant="ghost"
          size="icon"
          className="h-8 w-8 flex-shrink-0 rounded-full hover:bg-gray-200"
          disabled={isSending}
        >
          <Mic size={18} className="text-ap-text-secondary" />
          <span className="sr-only">Голосовой ввод</span>
        </Button>
        <Button
          size="icon"
          onClick={onSendMessage}
          disabled={!canSendMessage}
          className={cn(
            "h-8 w-8 flex-shrink-0 rounded-full transition-colors duration-200 ease-in-out",
            canSendMessage
              ? "bg-ap-text-primary text-white hover:bg-ap-text-primary/90"
              : "bg-gray-200 text-gray-400 cursor-not-allowed",
            isSending ? "bg-gray-400" : "",
          )}
        >
          {isSending ? <Loader2 size={18} className="animate-spin" /> : <ArrowUp size={18} />}
          <span className="sr-only">Отправить</span>
        </Button>
      </div>

      {isDragging && (
        <div className="absolute inset-0 bg-ap-accent-blue/10 rounded-2xl flex items-center justify-center pointer-events-none">
          <p className="text-ap-accent-blue font-medium">Перетащите файлы сюда</p>
        </div>
      )}
    </div>
  )
}
