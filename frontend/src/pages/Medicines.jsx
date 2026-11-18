import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  Camera,
  CheckCircle2,
  ExternalLink,
  Info,
  Languages,
  Loader2,
  Pill,
  Search,
  ShieldCheck,
  Sparkles,
  Stethoscope,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import Disclaimer from '../components/Disclaimer.jsx'
import ExplanationText from '../components/ExplanationText.jsx'
import MedicineChat from '../components/MedicineChat.jsx'
import Spinner from '../components/Spinner.jsx'
import { api } from '../services/api.js'

const LANGUAGES = [
  { value: 'en', label: 'English' },
  { value: 'hi', label: 'हिन्दी (Hindi)' },
  { value: 'hinglish', label: 'Hinglish' },
]

function confidenceLabel(value) {
  return `${Math.round((value || 0) * 100)}% match`
}

function Chip({ children }) {
  return (
    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
      {children}
    </span>
  )
}

function Badge({ verified }) {
  return verified ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200">
      <ShieldCheck size={11} aria-hidden="true" />
      Verified label
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 ring-1 ring-inset ring-amber-200">
      Curated summary
    </span>
  )
}

function InfoBlock({ icon: Icon, title, children, tone = 'slate' }) {
  const palette = {
    slate: 'text-slate-500',
    rose: 'text-rose-600',
    amber: 'text-amber-600',
    medical: 'text-medical-600',
  }
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <p className={`flex items-center gap-2 text-sm font-semibold text-slate-900`}>
        <Icon size={16} className={palette[tone] || palette.slate} aria-hidden="true" />
        {title}
      </p>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{children}</p>
    </div>
  )
}

export default function Medicines() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [browsing, setBrowsing] = useState(true)
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState('')
  const [searched, setSearched] = useState(false)

  const [selected, setSelected] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

  const [verifying, setVerifying] = useState(false)
  const [verifyMessage, setVerifyMessage] = useState(null)

  const [explainLanguage, setExplainLanguage] = useState('en')
  const [explanation, setExplanation] = useState(null)
  const [explaining, setExplaining] = useState(false)
  const [explainError, setExplainError] = useState('')

  const [scanning, setScanning] = useState(false)
  const [scanResult, setScanResult] = useState(null)
  const [scanError, setScanError] = useState('')
  const fileInput = useRef(null)

  useEffect(() => {
    let active = true
    api
      .listMedicines()
      .then((data) => {
        if (active) setResults(data.results)
      })
      .catch((error) => {
        if (active) setSearchError(error.message || 'Could not load the medicine reference set.')
      })
      .finally(() => {
        if (active) setBrowsing(false)
      })
    return () => {
      active = false
    }
  }, [])

  async function selectMedicine(id) {
    setDetailLoading(true)
    setDetailError('')
    setVerifyMessage(null)
    setExplanation(null)
    setExplainError('')
    try {
      const data = await api.getMedicine(id)
      setSelected(data)
    } catch (error) {
      setDetailError(error.message || 'Could not load this medicine.')
    } finally {
      setDetailLoading(false)
    }
  }

  async function runSearch(event) {
    event?.preventDefault()
    const term = query.trim()
    if (!term) return

    setSearching(true)
    setSearchError('')
    setSearched(true)
    try {
      const data = await api.searchMedicines(term)
      setResults(data.results)
      if (data.results.length > 0) {
        await selectMedicine(data.results[0].id)
      } else {
        setSelected(null)
      }
    } catch (error) {
      setSearchError(error.message || 'Search failed.')
    } finally {
      setSearching(false)
    }
  }

  async function verifySelected() {
    if (!selected) return
    setVerifying(true)
    setVerifyMessage(null)
    try {
      const data = await api.verifyMedicine(selected.id)
      setSelected(data)
      setVerifyMessage({
        tone: data.verification?.status === 'unavailable' ? 'warn' : 'ok',
        text: data.verification?.message || 'Verification finished.',
      })
      if (data.verification?.status !== 'unavailable') {
        setResults((current) =>
          current.map((item) =>
            item.id === data.id ? { ...item, verified: data.verified } : item,
          ),
        )
      }
    } catch (error) {
      setVerifyMessage({
        tone: 'error',
        text: error.message || 'Could not reach the verification service.',
      })
    } finally {
      setVerifying(false)
    }
  }

  async function explainSelected() {
    if (!selected) return
    setExplaining(true)
    setExplainError('')
    try {
      const data = await api.explainMedicine(selected.id, explainLanguage)
      setExplanation(data.explanation)
    } catch (error) {
      setExplainError(error.message || 'Could not generate an explanation.')
    } finally {
      setExplaining(false)
    }
  }

  async function handlePhoto(event) {
    const file = event.target.files?.[0]
    if (!file) return

    setScanning(true)
    setScanError('')
    setScanResult(null)
    try {
      const data = await api.scanMedicinePhoto(file)
      setScanResult(data)
      if (data.candidates.length > 0) {
        setResults(data.candidates)
        setSearched(true)
        await selectMedicine(data.candidates[0].id)
      }
    } catch (error) {
      setScanError(error.message || 'Could not read this photo.')
    } finally {
      setScanning(false)
      if (fileInput.current) fileInput.current.value = ''
    }
  }

  const listTitle = searched ? 'Search results' : 'Medicine reference set'

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-medical-700">
          Phase 5–6 · Medicine AI · RAG chat
        </p>
        <h1 className="mt-1 flex items-center gap-2 text-2xl font-bold tracking-tight text-slate-900">
          <Pill size={24} className="text-medical-600" aria-hidden="true" />
          Medicine intelligence
        </h1>
        <p className="muted mt-1 max-w-2xl">
          Search a medicine by brand or generic name, or photograph the packaging. Answers
          explain what the medicine is used for and what to watch out for. The assistant
          never recommends a dose.
        </p>
      </div>

      <section className="card p-5">
        <form onSubmit={runSearch} className="flex flex-col gap-2 sm:flex-row">
          <label htmlFor="medicine-search" className="sr-only">
            Medicine name
          </label>
          <div className="relative flex-1">
            <Search
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="medicine-search"
              className="input pl-9"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="e.g. Crocin, Dolo 650, metformin, Telma"
              autoComplete="off"
            />
          </div>
          <button type="submit" className="btn-primary" disabled={searching || !query.trim()}>
            {searching ? (
              <Loader2 size={16} className="animate-spin" aria-hidden="true" />
            ) : (
              <Search size={16} aria-hidden="true" />
            )}
            {searching ? 'Searching…' : 'Search'}
          </button>
          <button
            type="button"
            className="btn-ghost"
            onClick={() => fileInput.current?.click()}
            disabled={scanning}
          >
            {scanning ? (
              <Loader2 size={16} className="animate-spin" aria-hidden="true" />
            ) : (
              <Camera size={16} aria-hidden="true" />
            )}
            {scanning ? 'Reading photo…' : 'Scan a photo'}
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="image/jpeg,image/png"
            className="hidden"
            onChange={handlePhoto}
          />
        </form>
        <p className="mt-2 text-[11px] text-slate-400">
          Matches are text-based and rule-driven. A photo is processed only for this
          request and is not stored.
        </p>

        {searchError ? (
          <p className="mt-3 flex items-start gap-1.5 text-sm text-rose-700">
            <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
            {searchError}
          </p>
        ) : null}
        {scanError ? (
          <p className="mt-3 flex items-start gap-1.5 text-sm text-rose-700">
            <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
            {scanError}
          </p>
        ) : null}
      </section>

      {scanResult ? (
        <section className="card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="section-title">Text read from the photo</h2>
            <span className="text-xs text-slate-500">
              OCR confidence {scanResult.ocr_confidence}%
            </span>
          </div>
          {scanResult.warning ? (
            <p className="mt-3 flex items-start gap-1.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
              {scanResult.warning}
            </p>
          ) : null}
          <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap rounded-xl bg-slate-900 p-3 text-[11px] leading-relaxed text-slate-100">
            {scanResult.ocr_text || '(no text found)'}
          </pre>
        </section>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <section className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5">
            <h2 className="section-title">{listTitle}</h2>
            <span className="text-xs text-slate-400">{results.length} shown</span>
          </div>

          {browsing ? (
            <div className="px-5 py-10">
              <Spinner label="Loading medicines…" />
            </div>
          ) : results.length === 0 ? (
            <div className="px-5 py-10 text-center">
              <Pill size={24} className="mx-auto text-slate-300" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-slate-700">No medicine matched</p>
              <p className="mx-auto mt-1 max-w-xs text-xs text-slate-500">
                Check the spelling on the packet, or try the generic name.
              </p>
            </div>
          ) : (
            <ul className="divide-y divide-slate-100">
              {results.map((item) => {
                const active = selected?.id === item.id
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => selectMedicine(item.id)}
                      className={`flex w-full flex-col gap-1 px-5 py-3.5 text-left transition ${
                        active ? 'bg-medical-50/70' : 'hover:bg-slate-50'
                      }`}
                    >
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">
                          {item.generic_name}
                        </span>
                        <Badge verified={item.verified} />
                        {item.confidence < 1 ? (
                          <span className="ml-auto text-[11px] text-slate-400">
                            {confidenceLabel(item.confidence)}
                          </span>
                        ) : null}
                      </span>
                      {item.brand_names.length > 0 ? (
                        <span className="text-xs text-slate-500">
                          Brands: {item.brand_names.join(', ')}
                        </span>
                      ) : null}
                      {item.matched_text && item.confidence < 1 ? (
                        <span className="text-[11px] text-slate-400">
                          Matched “{item.matched_text}” · {item.match_type}
                        </span>
                      ) : null}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        <section className="card p-5">
          {detailLoading ? (
            <Spinner label="Loading medicine…" />
          ) : detailError ? (
            <p className="flex items-start gap-2 text-sm text-rose-700">
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              {detailError}
            </p>
          ) : !selected ? (
            <div className="py-10 text-center">
              <Stethoscope size={26} className="mx-auto text-slate-300" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-slate-700">
                Choose a medicine to see details
              </p>
              <p className="mx-auto mt-1 max-w-xs text-xs text-slate-500">
                Uses, precautions and side effects are shown with their source, so you can
                check them against the packet.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-bold tracking-tight text-slate-900">
                    {selected.generic_name}
                  </h2>
                  <Badge verified={selected.verified} />
                </div>
                {selected.brand_names.length > 0 ? (
                  <p className="mt-1 text-sm text-slate-600">
                    Common brands: {selected.brand_names.join(', ')}
                  </p>
                ) : null}
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {selected.strengths.map((strength) => (
                    <Chip key={strength}>{strength}</Chip>
                  ))}
                  {selected.forms.map((form) => (
                    <Chip key={form}>{form}</Chip>
                  ))}
                  <Chip>{selected.region}</Chip>
                </div>
              </div>

              <div className="space-y-3">
                <InfoBlock icon={BookOpen} title="What it is used for" tone="medical">
                  {selected.uses}
                </InfoBlock>
                <InfoBlock icon={AlertTriangle} title="Precautions" tone="amber">
                  {selected.precautions}
                </InfoBlock>
                <InfoBlock icon={Info} title="Possible side effects" tone="rose">
                  {selected.side_effects}
                </InfoBlock>
                <InfoBlock icon={Stethoscope} title="Reading your prescription">
                  {selected.prescription_notes}
                </InfoBlock>
              </div>

              <div className="rounded-2xl border border-medical-200 bg-medical-50/40 p-4">
                <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                      <Sparkles size={15} className="text-medical-600" aria-hidden="true" />
                      AI explanation
                    </p>
                    <p className="mt-0.5 max-w-sm text-xs text-slate-600">
                      Generated only from the stored reference above. It explains your
                      prescription; it never gives a dose or schedule.
                    </p>
                  </div>
                  <div className="flex shrink-0 flex-col gap-2 sm:flex-row sm:items-center">
                    <label htmlFor="medicine-explain-language" className="sr-only">
                      Explanation language
                    </label>
                    <div className="relative">
                      <Languages
                        size={14}
                        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                        aria-hidden="true"
                      />
                      <select
                        id="medicine-explain-language"
                        value={explainLanguage}
                        onChange={(event) => setExplainLanguage(event.target.value)}
                        className="input py-2 pl-9 pr-8"
                      >
                        {LANGUAGES.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <button
                      type="button"
                      onClick={explainSelected}
                      disabled={explaining}
                      className="btn-primary"
                    >
                      {explaining ? (
                        <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                      ) : (
                        <Sparkles size={15} aria-hidden="true" />
                      )}
                      {explaining ? 'Explaining…' : 'Explain with AI'}
                    </button>
                  </div>
                </div>

                {explainError ? (
                  <p className="mt-3 flex items-start gap-1.5 text-sm text-rose-700">
                    <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                    {explainError}
                  </p>
                ) : null}

                {explanation ? (
                  <div className="mt-3 rounded-xl border border-slate-200 bg-white p-4">
                    <ExplanationText text={explanation.text} />
                    <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-slate-100 pt-3 text-[11px] text-slate-500">
                      <span className="font-medium text-slate-600">
                        {explanation.source === 'template'
                          ? 'Template answer (AI offline)'
                          : `Generated by ${explanation.model}`}
                      </span>
                      <span aria-hidden="true">·</span>
                      <span>Language: {explanation.language.toUpperCase()}</span>
                      {explanation.source !== 'template' ? (
                        <>
                          <span aria-hidden="true">·</span>
                          <span>Provider: {explanation.source}</span>
                        </>
                      ) : null}
                    </div>
                    {(explanation.sources || []).length > 0 ? (
                      <ul className="mt-2 space-y-1">
                        {explanation.sources.map((source) => (
                          <li
                            key={`${source.kind}-${source.name}`}
                            className="text-[11px] text-slate-500"
                          >
                            Source:{' '}
                            {source.url ? (
                              <a
                                href={source.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-medium text-medical-700 hover:underline"
                              >
                                {source.name}
                                <ExternalLink size={10} aria-hidden="true" />
                              </a>
                            ) : (
                              <span className="font-medium text-slate-600">{source.name}</span>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    <p className="mt-2 flex items-start gap-1.5 text-[11px] leading-relaxed text-slate-400">
                      <Info size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
                      {explanation.disclaimer}
                    </p>
                  </div>
                ) : null}
              </div>

              <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Source and verification
                  </p>
                  <button
                    type="button"
                    onClick={verifySelected}
                    disabled={verifying}
                    className="btn-ghost px-2.5 py-1 text-xs"
                  >
                    {verifying ? (
                      <Loader2 size={13} className="animate-spin" aria-hidden="true" />
                    ) : (
                      <ShieldCheck size={13} aria-hidden="true" />
                    )}
                    {verifying ? 'Checking…' : 'Verify against openFDA'}
                  </button>
                </div>
                <p className="mt-1.5 text-xs text-slate-600">
                  {selected.source_name || 'Curated educational summary'}
                  {selected.region ? ` · ${selected.region}` : ''}
                </p>
                {selected.source_url ? (
                  <a
                    href={selected.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-medical-700 hover:underline"
                  >
                    Open the source
                    <ExternalLink size={11} aria-hidden="true" />
                  </a>
                ) : null}

                {verifyMessage ? (
                  <p
                    className={`mt-2 flex items-start gap-1.5 text-xs ${
                      verifyMessage.tone === 'ok'
                        ? 'text-emerald-700'
                        : verifyMessage.tone === 'warn'
                          ? 'text-amber-800'
                          : 'text-rose-700'
                    }`}
                  >
                    {verifyMessage.tone === 'ok' ? (
                      <CheckCircle2 size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
                    ) : (
                      <AlertCircle size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
                    )}
                    {verifyMessage.text}
                  </p>
                ) : null}

                {selected.external ? (
                  <div className="mt-3 space-y-3 border-t border-slate-200 pt-3">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                      Label excerpt
                    </p>
                    {selected.external.indications ? (
                      <div>
                        <p className="text-xs font-semibold text-slate-700">Indications</p>
                        <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                          {selected.external.indications}
                        </p>
                      </div>
                    ) : null}
                    {selected.external.warnings ? (
                      <div>
                        <p className="text-xs font-semibold text-slate-700">Warnings</p>
                        <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                          {selected.external.warnings}
                        </p>
                      </div>
                    ) : null}
                    {selected.external.adverse_reactions ? (
                      <div>
                        <p className="text-xs font-semibold text-slate-700">
                          Reported adverse reactions
                        </p>
                        <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
                          {selected.external.adverse_reactions}
                        </p>
                      </div>
                    ) : null}
                    {selected.external.related_names.length > 0 ? (
                      <p className="text-[11px] text-slate-500">
                        Also listed as: {selected.external.related_names.join(', ')}
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>

              <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-slate-400">
                <Info size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
                {selected.disclaimer}
              </p>
            </div>
          )}
        </section>
      </div>

      {selected ? (
        <MedicineChat
          medicine={selected}
          language={explainLanguage}
          onLanguageChange={setExplainLanguage}
        />
      ) : null}

      <Disclaimer />
    </div>
  )
}
