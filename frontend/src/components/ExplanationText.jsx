/**
 * Minimal renderer for the sectioned explanation text produced by the backend.
 * It intentionally avoids raw HTML / dangerouslySetInnerHTML.
 */

function InlineText({ text }) {
  // Render **bold** spans without interpreting any other markup.
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={index} className="font-semibold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <span key={index}>{part}</span>
  })
}

export default function ExplanationText({ text }) {
  if (!text) return null

  const lines = text.split('\n')
  return (
    <div className="space-y-2 text-sm leading-relaxed text-slate-700">
      {lines.map((line, index) => {
        const trimmed = line.trim()
        if (!trimmed) return null

        const heading = trimmed.match(/^\*\*(.+)\*\*$/)
        if (heading) {
          return (
            <h4 key={index} className="pt-2 text-[13px] font-semibold uppercase tracking-wide text-medical-800">
              {heading[1]}
            </h4>
          )
        }

        if (/^[-*•]\s+/.test(trimmed)) {
          return (
            <p key={index} className="flex gap-2 pl-1">
              <span aria-hidden="true" className="text-medical-600">
                •
              </span>
              <span>
                <InlineText text={trimmed.replace(/^[-*•]\s+/, '')} />
              </span>
            </p>
          )
        }

        return (
          <p key={index}>
            <InlineText text={trimmed} />
          </p>
        )
      })}
    </div>
  )
}
