export interface Message {
  id: string
  text: string
  sender: "user" | "bot"
  timestamp: Date
  status?: "thinking" | "analyzing" | "done"
  isHtml?: boolean
  files?: File[]
  correlationId?: string
  streaming?: boolean;
}

export interface FileWithProgress extends File {
  progress?: number
  id: string
}
