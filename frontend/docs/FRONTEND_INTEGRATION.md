# Frontend Integration Guide - Strukturerte HIL-spørsmål

## Oversikt

Agenten kan stille strukturerte spørsmål som web-frontend kan rendre som interaktive komponenter (checkboxes, radio buttons, etc.).

## API Response Format

Når agenten venter på brukerinput, får du dette fra `/runs/{run_id}/status`:

```json
{
  "status": "waiting_user",
  "run_id": "...",
  "interrupt": {
    "question": "Stemmer informasjonen jeg har samlet?",
    "context": "Jeg ser dette er en reise til San Francisco 27-29 okt...",
    "clarifications": [
      {
        "id": "payment_method",
        "kind": "multi_select",
        "prompt": "Hvilke kvitteringer ble betalt privat?",
        "options": [
          {"id": "blue_bottle", "label": "Blue Bottle Coffee – 11.14 USD (28.10)"},
          {"id": "hotel", "label": "Hotel Zephyr – 455.92 USD (29.10)"}
        ],
        "required": true,
        "help_text": "Velg alle som skal refunderes"
      },
      {
        "id": "diett",
        "kind": "yes_no",
        "prompt": "Ønsker du diettsatser for 2 døgn?",
        "options": [
          {"id": "yes", "label": "Ja"},
          {"id": "no", "label": "Nei"}
        ],
        "help_text": "2025-sats: 532 kr per døgn"
      }
    ]
  }
}
```

## Question Types (kind)

### `yes_no`
Ja/Nei-spørsmål med to knapper.

**UI Suggestion:** To buttons side-by-side

**Options format:**
```json
[
  {"id": "yes", "label": "Ja"},
  {"id": "no", "label": "Nei"}
]
```

### `single_select`
Velg ett alternativ fra en liste.

**UI Suggestion:** Radio buttons

**Options format:**
```json
[
  {"id": "option1", "label": "Alternativ 1"},
  {"id": "option2", "label": "Alternativ 2"}
]
```

### `multi_select`
Velg flere alternativer fra en liste.

**UI Suggestion:** Checkboxes

**Options format:**
```json
[
  {"id": "item1", "label": "Item 1 beskrivelse"},
  {"id": "item2", "label": "Item 2 beskrivelse"}
]
```

### `freetext`
Fritekst-input.

**UI Suggestion:** Text input / textarea

**Options:** Tom liste

## Sending Svar Tilbake

POST til `/runs/{run_id}/answer` med:

### Alternativ 1: Strukturert JSON (anbefalt)

```json
{
  "answer": {
    "payment_method": ["blue_bottle", "hotel", "uber"],
    "diett": "yes"
  }
}
```

Eller som JSON-string:
```json
{
  "answer": "{\"payment_method\": [\"blue_bottle\", \"hotel\"], \"diett\": \"yes\"}"
}
```

### Alternativ 2: Fritekst

Agenten kan også parse fritekst-svar:

```json
{
  "answer": "Alt utom konferansen var privat. Ja til diettsatser."
}
```

## React Example

```tsx
interface Clarification {
  id: string;
  kind: 'yes_no' | 'single_select' | 'multi_select' | 'freetext';
  prompt: string;
  options: Array<{id: string; label: string}>;
  required?: boolean;
  help_text?: string;
}

function QuestionCard({ clarification }: { clarification: Clarification }) {
  const [value, setValue] = useState<string | string[]>('');

  switch (clarification.kind) {
    case 'yes_no':
      return (
        <div className="question-card">
          <h3>{clarification.prompt}</h3>
          {clarification.help_text && <p className="help">{clarification.help_text}</p>}
          <div className="button-group">
            {clarification.options.map(opt => (
              <button
                key={opt.id}
                onClick={() => setValue(opt.id)}
                className={value === opt.id ? 'selected' : ''}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      );

    case 'multi_select':
      return (
        <div className="question-card">
          <h3>{clarification.prompt}</h3>
          {clarification.help_text && <p className="help">{clarification.help_text}</p>}
          <div className="checkbox-group">
            {clarification.options.map(opt => (
              <label key={opt.id}>
                <input
                  type="checkbox"
                  checked={(value as string[]).includes(opt.id)}
                  onChange={(e) => {
                    const selected = new Set(value as string[]);
                    if (e.target.checked) {
                      selected.add(opt.id);
                    } else {
                      selected.delete(opt.id);
                    }
                    setValue(Array.from(selected));
                  }}
                />
                {opt.label}
              </label>
            ))}
          </div>
        </div>
      );

    // ... single_select, freetext cases
  }
}
```

## Validation

Frontend bør validere:
- Required fields må ha svar
- `yes_no` og `single_select` må ha nøyaktig ett valg
- `multi_select` må ha minst ett valg (hvis required)
- Option IDs må være gyldige (finnes i options-listen)

Backend validerer også, men frontend-validering gir bedre UX.

## Testing

CLI-verktøyet (`cli/run.py`) støtter strukturert input for testing:

```bash
uv run python cli/run.py --test-fixtures --navn "Test"

# Når promptet for svar:
1: blue_bottle,hotel,uber, 2: yes
```

Dette simulerer eksakt det frontend vil sende.

## Error Handling

Hvis API returnerer 400/500 ved `/answer`:
- Vis feilmelding til bruker
- La bruker redigere svaret
- Retry med korrigert svar

CLI-en har referanse-implementasjon av retry-logikk.
