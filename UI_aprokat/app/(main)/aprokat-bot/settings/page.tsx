"use client"
// @ts-nocheck

import { useState, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { Label } from '@/components/ui/label'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger, DialogClose } from '@/components/ui/dialog'
import { Edit3, Info } from 'lucide-react'
import { toast } from 'sonner'
import { fetchWithAuth, authHeaders } from '@/lib/auth'

function PromptDisplayEditable({ id, label, currentPrompt, tempPrompt, setTempPrompt, onSave, dialogTitle, dialogDescription, helpText }: {
  id: string;
  label: string;
  currentPrompt: string;
  tempPrompt: string;
  setTempPrompt: (value: string) => void;
  onSave: () => void;
  dialogTitle: string;
  dialogDescription: string;
  helpText: string;
}) {
  const [isOpen, setIsOpen] = useState(false)
  return (
    <div className="space-y-2 pl-6">
      <Label htmlFor={id} className="font-medium text-ap-text-primary">{label}</Label>
      <Dialog open={isOpen} onOpenChange={(open) => { setIsOpen(open); if (open) setTempPrompt(currentPrompt); }}>
        <DialogTrigger asChild>
          <div id={id} className="relative text-sm text-ap-text-secondary p-3 pr-10 border border-ap-border rounded-md bg-gray-50/50 min-h-[100px] max-h-40 overflow-hidden whitespace-pre-wrap cursor-pointer hover:border-ap-accent-blue/50 transition-colors group">
            {currentPrompt}
            <Edit3 size={16} className="absolute top-2 right-2 text-gray-400 group-hover:text-ap-accent-blue transition-colors" />
          </div>
        </DialogTrigger>
        <DialogContent className="sm:max-w-2xl" onPointerDownOutside={(event) => { if ((event.target).closest("[data-sonner-toast]")) return; event.preventDefault(); }}>
          <DialogHeader>
            <DialogTitle>{dialogTitle}</DialogTitle>
            <DialogDescription>{dialogDescription}</DialogDescription>
          </DialogHeader>
          <Textarea value={tempPrompt} onChange={(e) => setTempPrompt(e.target.value)} rows={12} className="mt-2 text-sm" />
          <DialogFooter className="mt-4">
            <DialogClose asChild><Button type="button" variant="outline" className="bg-white hover:bg-gray-50">Отмена</Button></DialogClose>
            <DialogClose asChild><Button type="button" onClick={onSave} className="bg-ap-accent-yellow text-ap-text-primary hover:bg-ap-accent-yellow/90">Сохранить</Button></DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <p className="text-xs text-ap-text-secondary flex items-center pt-1"><Info size={12} className="mr-1 flex-shrink-0" />{helpText}</p>
    </div>
  )
}

export default function ChatSettingsPage() {
  const [baseIntro, setBaseIntro] = useState('')
  const [tempBaseIntro, setTempBaseIntro] = useState('')
  const [productInfo, setProductInfo] = useState('')
  const [tempProductInfo, setTempProductInfo] = useState('')
  const [stageMap, setStageMap] = useState('')
  const [tempStageMap, setTempStageMap] = useState('')
  const [deepAnalysis, setDeepAnalysis] = useState('')
  const [tempDeepAnalysis, setTempDeepAnalysis] = useState('')

  useEffect(() => {
    const fetchPrompt = async (name: string, setter: (v: string) => void) => {
      try {
        const res = await fetchWithAuth(`/api/prompts/${name}`, {
          headers: authHeaders(false),
        })
        if (res.ok) {
          const data = await res.json()
          const content = data.content || ''
          setter(content)
        }
      } catch (err) {
        console.error(`Failed to load ${name} prompt`, err)
      }
    }

    fetchPrompt('basic_prompt', setBaseIntro)
    fetchPrompt('product_prompt', setProductInfo)
    fetchPrompt('stage_map', setStageMap)
    fetchPrompt('analytics_prompt', setDeepAnalysis)
  }, [])

  const handleSaveBase = async () => {
    try {
      const res = await fetchWithAuth('/api/prompts/basic_prompt', {
        method: 'PATCH',
        headers: authHeaders(),
        body: JSON.stringify({content: tempBaseIntro})
      });
      if (res.ok) {
        setBaseIntro(tempBaseIntro);
        toast.success('Промпт сохранен!');
      }
    } catch (err) {
      toast.error('Ошибка сохранения');
    }
  };

  // Добавляем универсальный генератор обработчиков сохранения
  const makeSaveHandler = (
    promptName: string,
    tempValue: string,
    setter: (v: string) => void,
  ) => async () => {
    try {
      const res = await fetchWithAuth(`/api/prompts/${promptName}`, {
        method: 'PATCH',
        headers: authHeaders(),
        body: JSON.stringify({ content: tempValue }),
      })
      if (res.ok) {
        setter(tempValue)
        toast.success('Промпт сохранен!')
      } else {
        toast.error('Ошибка сохранения')
      }
    } catch (err) {
      toast.error('Ошибка сохранения')
    }
  }

  return (
    <div className="space-y-8 max-w-5xl mx-auto pt-8">
      <h1 className="text-3xl font-bold text-ap-text-primary">Настройки (Продажи)</h1>
      <div className="mt-6 max-w-2xl">
        <Card className="border-ap-border shadow-sm">
          <CardHeader className="pb-4">
            <CardTitle>Общие</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6 pt-2">
            <PromptDisplayEditable id="base-intro" label="Базовые вводные" currentPrompt={baseIntro} tempPrompt={tempBaseIntro} setTempPrompt={setTempBaseIntro} onSave={handleSaveBase} dialogTitle="Редактировать базовые вводные" dialogDescription="Измените базовые вводные." helpText="Базовые вводные для каждого сообщения." />
            <PromptDisplayEditable id="product-info" label="О продукте" currentPrompt={productInfo} tempPrompt={tempProductInfo} setTempPrompt={setTempProductInfo} onSave={makeSaveHandler('product_prompt', tempProductInfo, setProductInfo)} dialogTitle="Редактировать информацию о продукте" dialogDescription="Измените информацию о продукте." helpText="Описание продукта." />
            <PromptDisplayEditable id="stage-map" label="Карта стадий сделок" currentPrompt={stageMap} tempPrompt={tempStageMap} setTempPrompt={setTempStageMap} onSave={makeSaveHandler('stage_map', tempStageMap, setStageMap)} dialogTitle="Редактировать карту стадий" dialogDescription="Измените карту стадий сделок." helpText="Карта стадий сделок из Битрикс24 по кодам." />
            <PromptDisplayEditable id="deep-analysis" label="Промпт глубокого анализа" currentPrompt={deepAnalysis} tempPrompt={tempDeepAnalysis} setTempPrompt={setTempDeepAnalysis} onSave={makeSaveHandler('analytics_prompt', tempDeepAnalysis, setDeepAnalysis)} dialogTitle="Редактировать промпт анализа" dialogDescription="Измените промпт глубокого анализа." helpText="Промп для инструмента глубокого анализа, на его основе оценивается вся сделка." />
          </CardContent>
        </Card>
      </div>
    </div>
  )
} 