/* -------------------------------------------------------------------------- */
/*  app/(main)/aprokat-bot/[chatId]/page.tsx                                  */
/* -------------------------------------------------------------------------- */
/* eslint-disable @typescript-eslint/ban-ts-comment */
/* @ts-nocheck */
"use client";

import { useState, useEffect, useCallback } from "react";
import { v4 as uuidv4 } from "uuid";
import { toast } from "sonner";

import { authHeaders, fetchWithAuth } from "@/lib/auth";
import ChatMessages from "@/components/chat/chat-messages";
import ChatInput from "@/components/chat/chat-input";
import type { Message, FileWithProgress } from "@/lib/types";

import * as smd from "streaming-markdown";
import DOMPurify from "dompurify";

/* ⬇️ парсер SSE v3 */
import { createParser, type EventSourceMessage } from "eventsource-parser";

/* ---------------- helpers ---------------- */

async function waitForContainer(id: string, timeout = 10_000): Promise<Element> {
  const start = performance.now();
  while (performance.now() - start < timeout) {
    const el = document.querySelector(`[data-msgid="${id}"] .markdown-output`);
    if (el) return el;
    await new Promise(requestAnimationFrame);
  }
  throw new Error("Bot message container not found");
}

const HideTail = () => (
  <div className="fixed bottom-0 left-0 right-0 h-5 bg-white pointer-events-none z-10" />
);

/* конвертация Markdown → безопасный HTML (используем ту же streaming-markdown) */
function markdownToHtml(md: string): string {
  // Удаляем блок token_usage, если он присутствует (например, JSON-объект или строка)
  const cleaned = md
    .split("\n")
    .filter((line) => !line.includes("token_usage"))
    .join("\n");

  const tmp = document.createElement("div");
  const renderer = smd.default_renderer(tmp);
  const parser = smd.parser(renderer, {
    transform: (html) => DOMPurify.sanitize(html),
  });
  smd.parser_write(parser, cleaned);
  smd.parser_end(parser);
  return tmp.innerHTML;
}

/* ---------------- main component ---------------- */

export default function ChatPage({ params }: { params: { chatId: string } }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isBotThinking, setIsBotThinking] = useState(false);
  const [botStatus, setBotStatus] = useState<string | null>(null);
  const [uploadedFiles, setUploadedFiles] = useState<FileWithProgress[]>([]);

  /* ---------- history ---------- */
  const loadHistory = useCallback(async () => {
    try {
      const res = await fetchWithAuth(
        `/api/history?session_id=${params.chatId}`,
        { headers: authHeaders(false) },
      );
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (data.messages) {
        setMessages(
          data.messages.map((m: any) => ({
            id: uuidv4(),
            text: m.role === "user" ? m.message : markdownToHtml(m.message),
            sender: m.role === "user" ? "user" : "bot",
            timestamp: new Date(m.created_at || Date.now()),
            isHtml: m.role !== "user", // все ответы ассистента в виде HTML
          })),
        );
      }
    } catch (err) {
      console.error("Load history error", err);
    }
  }, [params.chatId]);

  useEffect(() => {
    if (typeof window !== "undefined" && !localStorage.getItem("access_token")) {
      window.location.href = "/login";
      return;
    }
    loadHistory();
  }, [loadHistory]);

  /* ---------- files ---------- */
  const handleFilesSelected = (files: FileList | null) => {
    if (!files) return;
    const added: FileWithProgress[] = Array.from(files).map(
      (f) => ({ ...f, id: uuidv4(), progress: 0 }) as FileWithProgress,
    );
    setUploadedFiles((p) => [...p, ...added]);
    toast.info(`${added.length} файл(ов) добавлено.`);

    /* псевдо-прогресс */
    added.forEach((f) => {
      let pr = 0;
      const t = setInterval(() => {
        pr += 10;
        setUploadedFiles((p) =>
          p.map((x) => (x.id === f.id ? { ...x, progress: pr } : x)),
        );
        if (pr >= 100) clearInterval(t);
      }, 200);
    });
  };
  const removeFile = (id: string) =>
    setUploadedFiles((p) => p.filter((f) => f.id !== id));

  /* ---------- send ---------- */
  const handleSendMessage = async () => {
    if (input.trim() === "" && uploadedFiles.length === 0) return;

    const corrId = uuidv4();

    /* 1. пользовательское сообщение */
    const userMsg: Message = {
      id: uuidv4(),
      text: input.trim(),
      sender: "user",
      timestamp: new Date(),
      files: uploadedFiles.map((f) => f as File),
      correlationId: corrId,
    };
    setMessages((p) => [...p, userMsg]);
    setInput("");
    setUploadedFiles([]);
    setIsBotThinking(true);
    setBotStatus("Ассистент думает...");

    /* 2. placeholder для стрима */
    const botId = uuidv4();
    setMessages((p) => [
      ...p,
      {
        id: botId,
        text: "",
        sender: "bot",
        timestamp: new Date(),
        isHtml: true,
        correlationId: corrId,
      },
    ]);

    try {
      await new Promise(requestAnimationFrame);
      const container = await waitForContainer(botId);
      const renderer = smd.default_renderer(container);
      const mdParser = smd.parser(renderer, {
        transform: (html) => DOMPurify.sanitize(html),
      });

      /* 3. запрос к API */
      const res = await fetchWithAuth("/api/chat", {
        method: "POST",
        headers: authHeaders(true, corrId),
        body: JSON.stringify({
          session_id: params.chatId,
          message: userMsg.text,
        }),
      });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

      /* 4. парсер SSE v3 + финализация потока */
      let fullMarkdown = "";
      let finished = false;                     // ← флаг «поток завершён»
      let firstChunk = true;                    // ← новый флаг для первого чанка

      const finalize = () => {
        if (finished) return;                   // вызываем один раз
        finished = true;

        smd.parser_end(mdParser);               // закрываем парсер

        /* финальный HTML из контейнера → сохраняем и помечаем как HTML */
        const finalHTML = container.innerHTML;
        setMessages(prev =>
          prev.map(m =>
            m.id === botId
              ? { ...m, text: finalHTML, isHtml: true }
              : m,
          ),
        );

        setIsBotThinking(false);
        setBotStatus(null);
        toast.success("Бот ответил!");
      };

      // client TTFT отключён
      const sseParser = createParser({
        onEvent(event: EventSourceMessage) {
          /* сервер сигнализирует конец ответа */
          if (event.data.trim() === "[DONE]") {
            finalize();
            return;
          }

          /* пропускаем статистику token_usage (нужна только в логах) */
          if (event.data.includes("token_usage")) {
            return;
          }

          /* обычный токен */
          fullMarkdown += event.data;
          smd.parser_write(mdParser, event.data);

          /* сброс botStatus после первого чанка */
          if (firstChunk) {
            setBotStatus(null);
            firstChunk = false;
          }
        },

        onError(err) {
          console.error("SSE parse error:", err);
          finalize();                           // аварийная финализация
        },
      });

      /* 5. читаем поток */
      const reader = res.body.getReader();
      while (true) {
        const { value, done } = await reader.read();
        if (done) {                             // поток закрыт без [DONE]
          finalize();                           // всё-равно завершаем
          break;
        }
        sseParser.feed(new TextDecoder().decode(value));
      }

    } catch (err) {
      console.error("Stream error:", err);
      setIsBotThinking(false);
      setBotStatus(null);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                text: "_Ошибка при получении ответа_",
                isHtml: false,
              }
            : m,
        ),
      );
      toast.error("Ошибка при получении ответа");
    }
  };

  /* ---------- UI ---------- */
  return (
    <>
      <main className="flex justify-center min-h-screen">
        <div className="w-full max-w-[49rem] pt-6 pb-[calc(5rem+36px)] mx-auto">
          <ChatMessages messages={messages} botStatus={botStatus} />
        </div>
      </main>

      {/* панель ввода */}
      <div className="fixed bottom-5 left-64 right-0 z-20 flex justify-center pointer-events-none">
        <div className="mx-auto w-full max-w-[49rem] pointer-events-auto">
          <div className="bg-white border border-ap-border shadow-sm rounded-2xl overflow-hidden">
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
        </div>
      </div>

      <HideTail />
    </>
  );
}
