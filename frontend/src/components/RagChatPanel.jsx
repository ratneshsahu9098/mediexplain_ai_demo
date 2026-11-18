import {
  AlertCircle,
  ExternalLink,
  FileSearch,
  Languages,
  Loader2,
  MessageCircle,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { api } from '../services/api.js'
import ExplanationText from './ExplanationText.jsx'

const LANGUAGES = [
  { value: 'en', label: 'English' },
  { value: 'hi', label: 'हिन्दी (Hindi)' },
  { value: 'hinglish', label: 'Hinglish' },
]

let counter = 0
function nextId(prefix) {
  counter += 1
  return `${prefix}-${Date.now()}-${counter}`
}

function providerLabel(message) {
  if (!message.provider || message.provider === 'template') return 'Evidence only · AI offline'
  return `AI · ${message.model || message.provider}`
}

function Sources({ sources }) {
  if (!sources || sources.length === 0) return null
  return (
    <div className="mt-3 border-t border-slate-100 pt-2.5">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
        Sources used
      </p>
      <ul className="mt-1.5 space-y-2">
        {sources.map((source) => (
          <li key={source.ref} className="flex items-start gap-2 text-[11px] leading-relaxed">
            <span className="mt-0.5 shrink-0 rounded bg-medical-50 px-1.5 py-0.5 font-semibold text-medical-700 ring-1 ring-inset ring-medical-200">
              [{source.ref}]
            </span>
            <span className="min-w-0 text-slate-600">
              <span className="font-medium text-slate-800">{source.title}</span>
              {source.page ? <span className="text-slate-500"> · page {source.page}</span> : null}
              {source.kind === 'medicine' ? (
                <span className="text-slate-500"> · medicine reference</span>
              ) : null}
              {typeof source.score === 'number' ? (
                <span className="text-slate-400">
                  {' '}
                  · {Math.round(source.score * 100)}% match
                </span>
              ) : null}
              {source.url ? (
                <a
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-1 inline-flex items-center gap-0.5 font-medium text-medical-700 hover:underline"
                >
                  source
                  <ExternalLink size={9} aria-hidden="true" />
                </a>
              ) : null}
              {source.snippet ? (
                <span className="mt-0.5 block line-clamp-2 text-slate-500">{source.snippet}</span>
              ) : null}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function RagChatPanel({
  source,
  title,
  description,
  suggestions = [],
  emptyMessage,
  placeholder = 'Ask a question…',
  language,
  onLanguageChange,
  languageSelectId = 'rag-chat-language',
  footerNote,
  busyLabel = 'Searching the retrieved evidence…',
}) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [stage, setStage] = useState('')
  const [error, setError] = useState('')
  const endRef = useRef(null)

  const sourceKey = `${source?.kind || 'none'}-${source?.id || 'none'}`

  useEffect(() => {
    // The RAG chat is stateless: switching source starts a fresh conversation.
    setMessages([])
    setInput('')
    setError('')
  }, [sourceKey])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'nearest' })
  }, [messages, sending])

  async function send(text) {
    const question = text.trim()
    if (!question || sending || !source?.id) return

    const history = messages
      .slice(-10)
      .map(({ role, content }) => ({ role, content }))

    const userMessage = { id: nextId('user'), role: 'user', content: question }
    setMessages((current) => [...current, userMessage])
    setInput('')
    setError('')
    setSending(true)
    setStage('Indexing the selected source…')

    try {
      if (source.kind === 'report') {
        await api.indexReport(source.id)
      } else {
        await api.indexMedicine(source.id)
      }

      setStage(busyLabel)
      const data = await api.ragChat({
        message: question,
        language,
        reportId: source.kind === 'report' ? source.id : undefined,
        medicineId: source.kind === 'medicine' ? source.id : undefined,
        history,
      })

      setMessages((current) => [
        ...current,
        {
          id: nextId('assistant'),
          role: 'assistant',
          content: data.answer,
          sources: data.sources || [],
          provider: data.provider,
          model: data.model,
        },
      ])
    } catch (err) {
      setMessages((current) => current.filter((message) => message.id !== userMessage.id))
      setInput(question)
      setError(err.message || 'Could not answer that question.')
    } finally {
      setSending(false)
      setStage('')
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    send(input)
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      send(input)
    }
  }

  function clearChat() {
    if (messages.length === 0) return
    const confirmed = window.confirm('Clear this conversation?')
    if (!confirmed) return
    setMessages([])
    setError('')
  }

  return (
    <section className="card p-5 sm:p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <MessageCircle size={18} className="text-medical-600" aria-hidden="true" />
            {title}
            <span className="rounded-full bg-medical-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-medical-700 ring-1 ring-inset ring-medical-200">
              RAG
            </span>
          </h2>
          <p className="muted mt-1 max-w-2xl">{description}</p>
        </div>

        <div className="flex shrink-0 flex-col items-start gap-2 sm:flex-row sm:items-center">
          <div className="relative">
            <Languages
              size={15}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <label htmlFor={languageSelectId} className="sr-only">
              Chat language
            </label>
            <select
              id={languageSelectId}
              value={language}
              onChange={(event) => onLanguageChange?.(event.target.value)}
              className="input py-2 pl-9 pr-8"
            >
              {LANGUAGES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          {messages.length > 0 ? (
            <button
              type="button"
              onClick={clearChat}
              disabled={sending}
              className="btn-ghost text-slate-500"
            >
              <Trash2 size={15} aria-hidden="true" />
              Clear chat
            </button>
          ) : null}
        </div>
      </div>

      <div className="mt-4 max-h-[32rem] space-y-3 overflow-y-auto rounded-2xl border border-slate-200 bg-slate-50/50 p-3 sm:p-4">
        {messages.length === 0 && !sending ? (
          <div className="px-2 py-8 text-center">
            <FileSearch size={24} className="mx-auto text-slate-300" aria-hidden="true" />
            <p className="mt-2 text-sm font-medium text-slate-700">{emptyMessage}</p>
            <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-slate-500">
              Your question is answered from retrieved passages only, and every answer lists the
              passages it used.
            </p>
            {suggestions.length > 0 ? (
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => send(suggestion)}
                    disabled={!source?.id}
                    className="rounded-full border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:border-medical-300 hover:text-medical-700 disabled:opacity-50"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {messages.map((message) => {
          const isUser = message.role === 'user'
          return (
            <div
              key={message.id}
              className={`max-w-[92%] rounded-2xl px-4 py-3 ${
                isUser
                  ? 'ml-auto bg-medical-700 text-sm text-white'
                  : 'border border-slate-200 bg-white shadow-sm'
              }`}
            >
              {isUser ? (
                <p className="whitespace-pre-wrap">{message.content}</p>
              ) : (
                <>
                  <ExplanationText text={message.content} />
                  <Sources sources={message.sources} />
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${
                        message.provider === 'template'
                          ? 'bg-slate-100 text-slate-600 ring-slate-200'
                          : 'bg-medical-50 text-medical-700 ring-medical-200'
                      }`}
                    >
                      {providerLabel(message)}
                    </span>
                    <span className="text-[10px] text-slate-400">
                      {message.sources?.length
                        ? `${message.sources.length} source${message.sources.length > 1 ? 's' : ''} used`
                        : 'No source matched'}
                    </span>
                  </div>
                </>
              )}
            </div>
          )
        })}

        {sending ? (
          <div className="flex max-w-[92%] items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500 shadow-sm">
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
            {stage || 'Working…'}
          </div>
        ) : null}

        <div ref={endRef} />
      </div>

      {error ? (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
          <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span>{error}</span>
        </div>
      ) : null}

      <form onSubmit={handleSubmit} className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="flex-1">
          <label htmlFor={`${languageSelectId}-input`} className="sr-only">
            {title}
          </label>
          <textarea
            id={`${languageSelectId}-input`}
            rows={2}
            maxLength={2000}
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            className="input resize-none"
          />
        </div>
        <button
          type="submit"
          disabled={sending || !input.trim() || !source?.id}
          className="btn-primary h-[46px] shrink-0"
        >
          {sending ? (
            <Loader2 size={16} className="animate-spin" aria-hidden="true" />
          ) : (
            <Send size={16} aria-hidden="true" />
          )}
          Send
        </button>
      </form>

      <p className="mt-3 flex items-start gap-1.5 text-[11px] leading-relaxed text-slate-400">
        <Sparkles size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
        {footerNote ||
          'Retrieval-augmented educational information, not verified medical advice. The answer is limited to the retrieved passages and cannot diagnose, prescribe or recommend a dose.'}
      </p>
    </section>
  )
}
