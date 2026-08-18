# Delta for chat-query

## ADDED Requirements

### Requirement: aggregate-refusal-renders-decline-with-neutral-badge

When the backend returns the aggregate-over-tabular-source refusal shape (`answer` = explicit
decline, `sources == []`, `confidence === null`), the UI MUST render the `answer` text
unmodified (the decline and its suggested reformulation), MUST render zero `SourceCitation`
elements, and MUST render `ConfidenceBadge` with `confidence={null}` — the existing "Sin dato"
gray badge path. The UI MUST NOT show a toast or error state for this response: it is a valid,
explicit decline from the backend, not an HTTP error. This is the same badge path already
defined for `confidence === null` (`confidence-badge-mapea-float-a-color-y-label`); this
requirement pins that the aggregate-refusal case renders through it correctly and does not
receive special-cased treatment that could reintroduce a misleading numeric badge.

#### Scenario: aggregate refusal renders the backend decline with a neutral badge

- GIVEN `ChatPanel` with `useQueryKnowledge` mocked returning `{ answer: 'Esta pregunta
  requeriría sumar todas las filas del período; no puedo calcular un total confiable con los
  fragmentos recuperados. Probá preguntando por una fila o un período acotado.', sources: [],
  confidence: null, status: 'ok' }`
- WHEN it renders
- THEN the decline text is visible
- AND `ConfidenceBadge` shows "Sin dato" in gray
- AND no citation link is in the DOM
- AND no toast or error element is in the DOM

## MODIFIED Requirements

### Requirement: confidence-badge-mapea-float-a-color-y-label

The `ConfidenceBadge` component MUST remain a pure atom receiving `confidence: number | null`
and mapping it to a color and a text label, keeping the same numeric thresholds as before
(`>= 0.7`, `>= 0.4`, `< 0.4`, `null`). The label wording MUST disclose what the number actually
measures — retrieval agreement between the semantic and lexical search results — and MUST NOT
read as an assessment of answer quality or correctness (e.g. MUST NOT be worded as "Alta/Media/
Baja confianza"). `confidence === 0.0` MUST still map to the same branch as any other value
below 0.4 (not to the `null` branch); `confidence === null` MUST still map to "Sin dato" gray.
The numeric value MUST still be shown alongside the label. The component MUST NOT read any
store or perform any side effect.

(Previously: labels read "Alta/Media/Baja confianza", presenting the retrieval-agreement number
as an assessment of the answer's confidence/quality.)

#### Scenario: confidence >= 0.7 shows the top label in green, worded as retrieval agreement

- GIVEN `<ConfidenceBadge confidence={0.82} />`
- WHEN it renders
- THEN the label wording names retrieval/search agreement, not "confianza" in the answer-quality
  sense
- AND the badge has a green color indicator
- AND "0.82" is visible

#### Scenario: confidence >= 0.4 and < 0.7 shows the mid label in yellow (unchanged mapping)

- GIVEN `<ConfidenceBadge confidence={0.55} />`
- WHEN it renders
- THEN the badge has a yellow color indicator and shows "0.55"

#### Scenario: confidence < 0.4 (not null) shows the low label in red (unchanged mapping)

- GIVEN `<ConfidenceBadge confidence={0.25} />`
- WHEN it renders
- THEN the badge has a red color indicator

#### Scenario: confidence === 0.0 maps to the low-value branch, not to "Sin dato" (unchanged)

- GIVEN `<ConfidenceBadge confidence={0.0} />`
- WHEN it renders
- THEN the badge shows the low-value branch's color (NOT the gray "Sin dato" branch)

#### Scenario: confidence === null shows "Sin dato" in gray (unchanged)

- GIVEN `<ConfidenceBadge confidence={null} />`
- WHEN it renders
- THEN the text "Sin dato" is in the DOM
- AND the badge has a gray color indicator
