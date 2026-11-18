import RagChatPanel from './RagChatPanel.jsx'

/**
 * Report-scoped retrieval-augmented chat.
 *
 * The panel indexes the report (idempotently) before every question, then asks
 * the RAG endpoint, which searches only chunks that belong to this user and
 * report. Sources are shown with their page reference.
 */
export default function ReportChat({ reportId, language, onLanguageChange, results = [] }) {
  const suggestions = [
    'Which results are outside the reference range?',
    results[0] ? `What does ${results[0].test_name} mean?` : 'Summarise this report',
    'Which result should I discuss with my doctor?',
  ]

  return (
    <RagChatPanel
      source={{ kind: 'report', id: reportId }}
      title="Ask about this report"
      description="Answers are grounded in passages retrieved from this report only — values, reference ranges and the original page. It cannot diagnose a condition or recommend medicines."
      suggestions={suggestions}
      emptyMessage="Ask a question about your report"
      placeholder="e.g. What was my haemoglobin result?"
      language={language}
      onLanguageChange={onLanguageChange}
      languageSelectId="report-rag-language"
      busyLabel="Retrieving report passages and writing the answer…"
      footerNote="Retrieval-augmented educational conversation, not verified medical advice. It cannot diagnose or prescribe. Critical results and severe symptoms need urgent professional care — do not rely on this chat for an emergency decision."
    />
  )
}
