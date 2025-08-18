"use client"

// @ts-nocheck

import * as React from "react"
import Image from "next/image"

export default function WelcomeScreen() {
  return (
    <div className="flex flex-col items-center justify-center h-full text-center text-ap-text-secondary">
      <Image src="/logo.svg" alt="Sibneurosnab" width={196} height={196} priority className="mb-4" />
      <p className="mt-2 max-w-xs">Выберите чат из списка слева или создайте новый, чтобы начать общение.</p>
    </div>
  )
}
