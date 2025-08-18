"use client"
import React, { useState, useEffect } from "react";
import { v4 as uuidv4 } from "uuid";
import { toast } from "sonner";

import { authHeaders, fetchWithAuth } from "@/lib/auth";
import ChatMessages from "@/components/chat/chat-messages";
import ChatInput from "@/components/chat/chat-input";
import WelcomeScreen from "@/components/chat/welcome-screen"
import type { Message, FileWithProgress } from "@/lib/types";
import { Button } from "@/components/ui/button"
import * as smd from "streaming-markdown";
import DOMPurify from "dompurify";

async function waitForContainer(id: string, timeout = 3000): Promise<Element> {
  const start = performance.now();
  while (performance.now() - start < timeout) {
    const el = document.querySelector(`[data-msgid="${id}"] .markdown-output`);
    if (el) return el;
    await new Promise(requestAnimationFrame);
  }
  throw new Error("Bot message container not found");
}

export default function AprokatBotPageContent() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const [isBotThinking, setIsBotThinking] = useState(false)
  const [botStatus, setBotStatus] = useState<string | null>(null)
  const [uploadedFiles, setUploadedFiles] = useState<FileWithProgress[]>([])

  const handleSendMessage = async () => {
    if (input.trim() === "" && uploadedFiles.length === 0) return

    const userMessageId = uuidv4()
    const sessionId = uuidv4() // Генерируем session_id для каждого диалога
    const correlationId = uuidv4()
    const userText = input.trim()

    const newUserMessage: Message = {
      id: userMessageId,
      text: userText,
      sender: "user",
      timestamp: new Date(),
      files: uploadedFiles.map((f) => f as File),
      correlationId,
    }
    setMessages((prev) => [...prev, newUserMessage])
    setInput("")
    setUploadedFiles([])

    setIsBotThinking(true)
    setBotStatus("Подключаюсь к ассистенту...")

    try {
      // Отправляем POST запрос к LangChain Bot через прокси
      const response = await fetchWithAuth('/api/chat', {
        method: "POST",
        headers: authHeaders(true, correlationId),
        body: JSON.stringify({
          session_id: sessionId,
          message: userText,
        }),
      })

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: ${response.statusText}`)
      }

      // Читаем SSE поток
      const reader = response.body?.getReader()
      const decoder = new TextDecoder()
      let botResponseText = ""
      let buffer = "" // Буфер для неполных строк

      setBotStatus("Получаю ответ...")

      const botMessageId = uuidv4()
      let botMessage: Message = {
        id: botMessageId,
        text: "",
        sender: "bot",
        timestamp: new Date(),
        correlationId,
      }

      // Добавляем пустое сообщение бота для стриминга
      setMessages((prev) => [...prev, botMessage])
      await new Promise(requestAnimationFrame);
      const container = await waitForContainer(botMessageId);
      const renderer = smd.default_renderer(container);
      const parser = smd.parser(renderer);
      let fullMarkdown = "";
      let firstChunk = true;  // ← новый флаг

      // ВАЖНО: если когда-либо будет реализована история (например, localStorage),
      // сообщения должны храниться в Markdown (или plain text), и isHtml выставлять только для стриминга.
      // Сейчас isHtml выставляется только для стриминговых сообщений.

      if (!reader) {
        throw new Error("Нет данных для чтения")
      }

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const chunk = line.slice(6);
          if (chunk === "[DONE]") {
            smd.parser_end(parser);
            const finalHTML = container.innerHTML;
            setMessages((prev: Message[]) =>
              prev.map((m: Message) => m.id === botMessageId ? { ...m, text: finalHTML, isHtml: true } : m)
            );
            await reader.cancel().catch(() => {});
            setIsBotThinking(false);
            setBotStatus(null);
            toast.success("Бот ответил!");
            return;
          }
          // Пропускаем служебный блок token_usage – он нужен только в логах
          if (chunk.includes("token_usage")) {
            continue;
          }

          fullMarkdown += chunk;
          DOMPurify.sanitize(fullMarkdown);
          if (DOMPurify.removed?.length) {
            console.error("Очищен потенциально опасный контент, вывод прерван");
            smd.parser_end(parser);
            setIsBotThinking(false);
            setBotStatus("Ответ прерван (небезопасный контент)");
            await reader.cancel().catch(() => {});
            return;
          }
          smd.parser_write(parser, chunk);

          // сброс botStatus после первого чанка
          if (firstChunk) {
            setBotStatus(null);
            firstChunk = false;
          }
        }
      }
      // На случай завершения без маркера [DONE] – завершаем парсер и поток
      smd.parser_end(parser);
      await reader.cancel().catch(() => {});
      setIsBotThinking(false);
      setBotStatus(null);

    } catch (error) {
      console.error("Ошибка чата:", error)
      setIsBotThinking(false)
      setBotStatus(null)
      toast.error(`Ошибка: ${error instanceof Error ? error.message : 'Неизвестная ошибка'}`)
    }
  }

  const handleFilesSelected = (files: FileList | null) => {
    if (files) {
      const newFiles: FileWithProgress[] = Array.from(files).map(
        (file: File) =>
          ({
            ...file,
            id: uuidv4(),
            name: file.name,
            size: file.size,
            type: file.type,
            lastModified: file.lastModified,
            progress: 0,
          }) as FileWithProgress,
      )
      setUploadedFiles((prev: FileWithProgress[]) => [...prev, ...newFiles])
      newFiles.forEach((nf: FileWithProgress) => {
        let progress = 0
        const interval = setInterval(() => {
          progress += 10
          if (progress <= 100) {
            setUploadedFiles((prev: FileWithProgress[]) => prev.map((f: FileWithProgress) => (f.id === nf.id ? { ...f, progress } : f)))
          } else {
            clearInterval(interval)
            setUploadedFiles((prev: FileWithProgress[]) => prev.map((f: FileWithProgress) => (f.id === nf.id ? { ...f, progress: 100 } : f)))
          }
        }, 200)
      })
      toast.info(`${newFiles.length} файл(ов) добавлено.`)
    }
  }

  const removeFile = (fileId: string) => {
    setUploadedFiles((prev: FileWithProgress[]) => prev.filter((f: FileWithProgress) => f.id !== fileId))
  }

  return (
    <div className="w-full max-w-[49rem] mx-auto flex flex-col h-full relative">
      {messages.length === 0 ? (
        <div className="flex-1 flex items-center justify-center">
          <WelcomeScreen />
        </div>
      ) : (
        <>
          {/* Увеличиваем нижний отступ, чтобы последнее сообщение не перекрывалось панелью ввода */}
          <div className="flex-1 pb-[calc(5rem+36px)]">
            <ChatMessages messages={messages} botStatus={botStatus} />
          </div>
          <div className="px-6 py-1 sticky bottom-0 bg-white z-20">
            <ChatInput
              input={input}
              setInput={setInput}
              onSendMessage={handleSendMessage}
              isSending={isBotThinking}
              onFilesSelected={handleFilesSelected}
              uploadedFiles={uploadedFiles}
              removeFile={removeFile}
            />
          </div>
        </>
      )}
    </div>
  )
}