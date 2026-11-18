import RagChatPanel from './RagChatPanel.jsx'

/**
 * Medicine-scoped retrieval-augmented chat.
 *
 * Only the selected medicine's reference chunks are searched. The answer must
 * stay inside the curated / label-verified catalogue text and can never give a
 * dose or treatment decision.
 */
export default function MedicineChat({ medicine, language, onLanguageChange }) {
  if (!medicine) return null

  const name = medicine.generic_name || 'this medicine'
  const suggestions = [
    `What is ${name} used for?`,
    `What side effects are listed for ${name}?`,
    `What precautions are listed for ${name}?`,
  ]

  return (
    <RagChatPanel
      source={{ kind: 'medicine', id: medicine.id }}
      title={`Ask about ${name}`}
      description="Answers are retrieved from this medicine's stored reference text and cited with the source. The assistant never recommends a dose, frequency or treatment."
      suggestions={suggestions}
      emptyMessage={`Ask a question about ${name}`}
      placeholder={`e.g. What is ${name} used for?`}
      language={language}
      onLanguageChange={onLanguageChange}
      languageSelectId="medicine-rag-language"
      busyLabel="Retrieving medicine reference passages and writing the answer…"
      footerNote="Retrieval-augmented educational information, not medical advice. It explains the stored reference and your prescription; it never recommends a dose or treatment. Confirm everything with your doctor or pharmacist."
    />
  )
}
