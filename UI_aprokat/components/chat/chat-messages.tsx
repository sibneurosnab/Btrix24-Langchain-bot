/* -------------------------------------------------------------------------- */
/*  components/chat/chat-messages.tsx                                         */
/* -------------------------------------------------------------------------- */
/* eslint-disable @typescript-eslint/ban-ts-comment */
/* @ts-nocheck */
"use client";

import { useState, useRef, useEffect } from "react";
import { Loader2, ChevronDown, ChevronUp, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import type { Message } from "@/lib/types";
import * as React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";

interface ChatMessageBubbleProps {
  msg: Message;
}

function ChatMessageBubble({ msg }: ChatMessageBubbleProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const [isOverflowing, setIsOverflowing] = useState(false);
  const contentRef = useRef<HTMLParagraphElement>(null);
  const htmlContentRef = useRef<HTMLDivElement>(null);

  const MAX_LINES = 5;

  /* Проверяем, переполняет ли текст пользователя MAX_LINES.
     Для сообщений бота показываем всё сразу. */
  useEffect(() => {
    if (msg.sender === "user" && contentRef.current) {
      const element = contentRef.current;
      const computedStyle = window.getComputedStyle(element);
      const lineHeight = parseFloat(computedStyle.lineHeight);
      const maxHeight = lineHeight * MAX_LINES;

      if (element.scrollHeight > maxHeight + 2) {
        setIsOverflowing(true);
      } else {
        setIsOverflowing(false);
      }
    } else {
      /* Сообщения бота всегда развёрнуты */
      setIsOverflowing(false);
      setIsExpanded(true);
    }
  }, [msg.text, msg.sender]);

  /* Копируем сообщение в буфер */
  const handleCopy = async () => {
    try {
      const textToCopy = msg.isHtml && htmlContentRef.current
        ? htmlContentRef.current.innerText
        : msg.text;
      await navigator.clipboard.writeText(textToCopy);
      toast.success("Сообщение скопировано в буфер обмена");
    } catch {
      toast.error("Не удалось скопировать сообщение");
    }
  };

  const applyClamp = isOverflowing && !isExpanded;

  return (
    <div
      className={cn(
        "group flex flex-col gap-1",
        msg.sender === "user" ? "items-end" : "items-start"
      )}
      data-msgid={msg.id}
    >
      {/* Контейнер сообщения */}
      <div
        className={cn(
          "flex items-start w-full",
          msg.sender === "user" ? "justify-end" : "justify-start"
        )}
      >
        <div
          className={cn(
            "p-2 max-w-[85%] min-w-0 tracking-normal leading-normal mx-1 my-0 py-2 px-3 rounded-xl shadow-none opacity-100",
            msg.sender === "user"
              ? "bg-ap-accent-blue text-white rounded-br-none shadow-sm"
              : "bg-transparent text-ap-text-primary rounded-bl-none"
          )}
          style={{ wordBreak: "break-word", overflowWrap: "break-word" }}
        >
          {/* Содержимое сообщения */}
          {msg.sender === "user" ? (
            /* сообщение пользователя: обычный текст */
            <p
              ref={contentRef}
              className={cn(
                "text-sm whitespace-pre-wrap break-words",
                applyClamp && `line-clamp-${MAX_LINES}`
              )}
            >
              {msg.text}
            </p>
          ) : msg.isHtml ? (
            /* потоковое HTML-содержимое (или загруженное из истории) */
            <div
              ref={htmlContentRef}
              className="markdown-output whitespace-pre-wrap break-words"
              dangerouslySetInnerHTML={{ __html: msg.text }}
            />
          ) : (
            /* финальное сообщение бота: безопасный Markdown-рендер */
            <ReactMarkdown
              className="markdown-output whitespace-pre-wrap break-words"
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeSanitize]}
            >
              {msg.text}
            </ReactMarkdown>
          )}

          {/* «Читать далее / Свернуть» для длинных пользовательских сообщений */}
          {isOverflowing && (
            <Button
              variant="link"
              size="sm"
              onClick={() => setIsExpanded((p) => !p)}
              className="text-xs p-0 text-white hover:text-gray-200 mt-1 h-auto opacity-65"
            >
              {isExpanded ? (
                <>
                  Свернуть <ChevronUp size={14} className="ml-1" />
                </>
              ) : (
                <>
                  Читать&nbsp;далее <ChevronDown size={14} className="ml-1" />
                </>
              )}
            </Button>
          )}

          {/* Прикреплённые файлы (если есть) */}
          {msg.files?.length > 0 && (
            <div className="mt-2 text-xs">
              {msg.files.map((file) => (
                <div key={file.name}>Прикреплён файл: {file.name}</div>
              ))}
            </div>
          )}

          {/* Таймстамп */}
          <p className="text-xs opacity-50 mt-1.5">
            {new Date(msg.timestamp).toLocaleTimeString("ru-RU", {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </p>
        </div>
      </div>

      {/* Кнопка копирования (появляется при hover) */}
      <div
        className={cn(
          "flex",
          msg.sender === "user" ? "justify-end" : "justify-start"
        )}
      >
        <Button
          variant="ghost"
          size="sm"
          onClick={handleCopy}
          className="opacity-0 group-hover:opacity-100 transition-opacity duration-200 h-6 px-2 text-xs text-gray-500 hover:text-gray-700 hover:bg-gray-100"
        >
          <Copy size={12} className="mr-1" />
          Копировать
        </Button>
      </div>
    </div>
  );
}

interface ChatMessagesProps {
  messages: Message[];
  botStatus: string | null;
}

export default function ChatMessages({
  messages,
  botStatus,
}: ChatMessagesProps) {
  const viewportRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [userScrolledUp, setUserScrolledUp] = useState(false);

  /* Автоскролл к последнему сообщению */
  useEffect(() => {
    if (!userScrolledUp) {
      const onlyFirstUserMsg =
        messages.length === 1 && messages[0]?.sender === "user";
      if (!onlyFirstUserMsg) {
        messagesEndRef.current?.scrollIntoView({ behavior: "auto" });
      }
    }
  }, [messages, botStatus, userScrolledUp]);

  const handleScroll = () => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    /* пользователь прокрутил чат вверх? */
    const atBottom =
      viewport.scrollHeight - viewport.scrollTop <= viewport.clientHeight + 10;
    setUserScrolledUp(!atBottom);
  };

  return (
    <div
      /* Добавляем достаточный нижний отступ, чтобы последнее сообщение не перекрывалось фиксированной панелью ввода */
      className="space-y-5 pt-4 pb-36 overflow-y-auto"
      ref={viewportRef}
      onScroll={handleScroll}
    >
      {messages.map((msg) => {
        /* Потоковое сообщение бота (placeholder + лоадер) */
        if (msg.sender === "bot" && msg.text.trim() === "") {
          return (
            <div
              key={msg.id}
              className="flex items-start justify-start group"
              data-msgid={msg.id}
            >
              <div className="max-w-[85%] p-2 rounded-xl bg-transparent text-ap-text-primary">
                {/* Контейнер, куда streaming-markdown будет писать HTML */}
                <div className="markdown-output text-sm whitespace-pre-wrap break-words" />
                {/* Индикатор загрузки и статус */}
                {botStatus && (
                  <div className="flex items-center gap-2 text-sm mt-1">
                    <Loader2 className="h-4 w-4 animate-spin text-ap-accent-blue" />
                    <span>{botStatus}</span>
                  </div>
                )}
              </div>
            </div>
          );
        }
        /* Обычное сообщение (пользователь или финальный ответ бота) */
        return <ChatMessageBubble key={msg.id} msg={msg} />;
      })}

      {/* Якори для автоскролла */}
      <div ref={messagesEndRef} />
    </div>
  );
}
