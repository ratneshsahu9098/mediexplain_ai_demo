import { AlertCircle, Check, Loader2, X } from 'lucide-react'
import { useState } from 'react'

function toFieldValue(value) {
  if (value === null || value === undefined) return ''
  return String(value)
}

function parseNumber(text, label) {
  const trimmed = text.trim()
  if (!trimmed) return null
  const parsed = Number(trimmed)
  if (!Number.isFinite(parsed)) {
    throw new Error(`${label} must be a number, or left blank.`)
  }
  return parsed
}

export function buildCorrection(result, form) {
  const patch = {}
  const testName = form.testName.trim()
  if (testName && testName !== result.test_name) patch.test_name = testName

  const unit = form.unit.trim()
  if (unit !== (result.unit || '')) {
    patch.unit = unit
    // The analyser compares the value unit with the range unit. If they were
    // the same unit before the edit, keep them in step.
    if (result.range_unit && result.range_unit === result.unit) {
      patch.range_unit = unit
    }
  }

  const value = form.value.trim()
  // The field is pre-filled from value_text, which can be qualitative
  // ("Positive"), so only parse it when the user actually changed it.
  if (value !== toFieldValue(result.value ?? result.value_text).trim()) {
    patch.value = parseNumber(value, 'Result value')
  }

  const rangeLow = parseNumber(form.rangeLow, 'Lower bound')
  const rangeHigh = parseNumber(form.rangeHigh, 'Upper bound')
  if (rangeLow !== (result.range_low ?? null)) patch.range_low = rangeLow
  if (rangeHigh !== (result.range_high ?? null)) patch.range_high = rangeHigh

  const effectiveLow = 'range_low' in patch ? patch.range_low : result.range_low
  const effectiveHigh = 'range_high' in patch ? patch.range_high : result.range_high
  if (effectiveLow !== null && effectiveHigh !== null && effectiveLow > effectiveHigh) {
    throw new Error('The lower bound cannot be greater than the upper bound.')
  }

  return patch
}

export default function ResultEditor({ result, saving, error, onCancel, onSave }) {
  const [form, setForm] = useState({
    testName: result.test_name,
    value: toFieldValue(result.value ?? result.value_text),
    unit: result.unit || '',
    rangeLow: toFieldValue(result.range_low),
    rangeHigh: toFieldValue(result.range_high),
  })
  const [localError, setLocalError] = useState('')

  function update(key, value) {
    setForm((current) => ({ ...current, [key]: value }))
    setLocalError('')
  }

  function submit(event) {
    event.preventDefault()
    try {
      const patch = buildCorrection(result, form)
      if (Object.keys(patch).length === 0) {
        setLocalError('No changes to save.')
        return
      }
      onSave(patch)
    } catch (exception) {
      setLocalError(exception.message)
    }
  }

  const message = localError || error

  return (
    <form onSubmit={submit} className="rounded-2xl border border-medical-200 bg-medical-50/40 p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-medical-700">
        Correct extracted values
      </p>
      <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
        Compare against the original report before saving. The status is recalculated
        automatically, and any previous explanation for this test is cleared.
      </p>

      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block text-xs font-medium text-slate-600">
          Test name
          <input
            className="input mt-1 py-2"
            value={form.testName}
            onChange={(event) => update('testName', event.target.value)}
            maxLength={150}
            required
          />
        </label>
        <label className="block text-xs font-medium text-slate-600">
          Result value
          <input
            className="input mt-1 py-2"
            inputMode="decimal"
            value={form.value}
            onChange={(event) => update('value', event.target.value)}
            placeholder="e.g. 10.5"
          />
        </label>
        <label className="block text-xs font-medium text-slate-600">
          Unit
          <input
            className="input mt-1 py-2"
            value={form.unit}
            onChange={(event) => update('unit', event.target.value)}
            maxLength={40}
            placeholder="e.g. g/dL"
          />
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="block text-xs font-medium text-slate-600">
            Range low
            <input
              className="input mt-1 py-2"
              inputMode="decimal"
              value={form.rangeLow}
              onChange={(event) => update('rangeLow', event.target.value)}
              placeholder="13"
            />
          </label>
          <label className="block text-xs font-medium text-slate-600">
            Range high
            <input
              className="input mt-1 py-2"
              inputMode="decimal"
              value={form.rangeHigh}
              onChange={(event) => update('rangeHigh', event.target.value)}
              placeholder="17"
            />
          </label>
        </div>
      </div>

      {message ? (
        <p className="mt-3 flex items-start gap-1.5 text-xs text-rose-700">
          <AlertCircle size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span>{message}</span>
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="submit" disabled={saving} className="btn-primary py-2">
          {saving ? (
            <Loader2 size={15} className="animate-spin" aria-hidden="true" />
          ) : (
            <Check size={15} aria-hidden="true" />
          )}
          {saving ? 'Saving…' : 'Save correction'}
        </button>
        <button type="button" onClick={onCancel} disabled={saving} className="btn-ghost py-2">
          <X size={15} aria-hidden="true" />
          Cancel
        </button>
      </div>
    </form>
  )
}
