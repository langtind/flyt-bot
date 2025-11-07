# Reiseregning Agent Architecture

## Hvordan agenten virker

```mermaid
flowchart TB
    Start(["🚀 Bruker laster opp kvitteringer"])

    subgraph Upload["📤 Upload & Parsing"]
        direction TB
        Upload1["📄 Motta filer<br/>(PDF, JPG, PNG)"]
        Upload2["🤖 Parse hver kvittering<br/>med GPT-4o Vision"]
        Upload3["📊 Ekstraher reiseinfo<br/>fra alle kvitteringer"]

        Upload1 --> Upload2
        Upload2 --> Upload3
    end

    subgraph Agent["🧠 LangGraph Agent"]
        direction TB

        AgentStart["💬 Motta parsede data<br/>+ ekstrahert kontekst"]

        subgraph First["🎯 Første Interaksjon"]
            direction TB
            Q1["❓ Still strukturerte spørsmål:<br/>• Hvilke kvitteringer skal refunderes?<br/>• Ønsker du diettsatser?"]
        end

        subgraph Validation["✅ Validering"]
            direction TB
            Check{"🔍 Har vi alt<br/>vi trenger?"}
            AskMore["❓ Spør om<br/>manglende data"]
            ValidateData["✔️ Valider data"]
        end

        subgraph Currency["💱 Valutakonvertering"]
            direction TB
            CheckCurrency{"💰 Utenlandsk<br/>valuta?"}
            ConvertAPI["🌍 Hent historiske<br/>kurser fra ECB"]
            ConvertAmount["💵 Konverter til NOK"]

            CheckCurrency -->|Ja| ConvertAPI
            ConvertAPI --> ConvertAmount
            CheckCurrency -->|Nei| ReportGen
        end

        subgraph Report["📝 Generering"]
            direction TB
            ReportGen["📄 Generer Markdown"]
            ReportReview["🔎 AI-gjennomgang<br/>av kvalitet"]
            ReportPDF["📑 Lag PDF"]
            ReportJSON["💾 Eksporter JSON"]

            ReportGen --> ReportReview
            ReportReview --> ReportPDF
            ReportPDF --> ReportJSON
        end

        AgentStart --> First
        First --> Check
        Check -->|Nei| AskMore
        AskMore --> Check
        Check -->|Ja| ValidateData
        ValidateData --> CheckCurrency
        ConvertAmount --> ReportGen
    end

    subgraph Output["✨ Output"]
        direction TB
        ShowMarkdown["📋 Vis rapport<br/>til bruker"]
        SaveFiles["💾 Lagre<br/>reiseregning.pdf<br/>reiseregning.json"]

        ShowMarkdown --> SaveFiles
    end

    Start --> Upload
    Upload --> Agent
    Agent --> Output

    Done(["✅ Ferdig!"])
    Output --> Done

    style Start fill:#4CAF50,stroke:#2E7D32,color:#fff
    style Done fill:#4CAF50,stroke:#2E7D32,color:#fff
    style Upload fill:#2196F3,stroke:#1565C0,color:#fff
    style Agent fill:#FF9800,stroke:#E65100,color:#fff
    style Output fill:#9C27B0,stroke:#6A1B9A,color:#fff

    style First fill:#FFE082,stroke:#F57C00
    style Validation fill:#FFE082,stroke:#F57C00
    style Currency fill:#FFE082,stroke:#F57C00
    style Report fill:#FFE082,stroke:#F57C00
```

## Hovedkomponenter

### 1. Upload & Parsing

- **Motta filer**: Støtter PDF, JPG, PNG
- **AI-parsing**: Bruker GPT-4o Vision til å ekstrahre:
  - Merchant/leverandør
  - Beløp og valuta
  - Dato
  - Type utgift
- **Kontekstutvinning**: Ekstraher reiseinformasjon fra alle kvitteringer samlet:
  - Destinasjon
  - Formål (konferanse, møte, etc.)
  - Reiseperiode
  - Transportmetode
  - Antall overnattinger

### 2. LangGraph Agent

Intelligent samtale-agent med flere faser:

#### Fase 1: Første Interaksjon

- Presenterer ekstrahert info til bruker
- Stiller strukturerte spørsmål med alternativer
- Samler inn brukerens valg

#### Fase 2: Validering

- Sjekker om all nødvendig informasjon er tilgjengelig
- Spør om manglende kritisk data (kun hvis virkelig nødvendig)
- Bruker smart kontekst for å unngå unødvendige spørsmål

#### Fase 3: Valutakonvertering

- Identifiserer utenlandsk valuta
- Henter historiske kurser fra European Central Bank
- Konverterer til NOK med riktig dato

#### Fase 4: Rapportgenerering

- Genererer Markdown-rapport
- AI-gjennomgang av kvalitet
- Lager PDF med profesjonell layout
- Eksporterer strukturert JSON

### 3. Output

- **Markdown**: Vises til bruker i CLI/frontend
- **PDF**: `reiseregning.pdf` for innsending
- **JSON**: `reiseregning.json` for maskinlesbar data

## Teknologier

- **LangGraph**: Orkestrer agent-flyten
- **GPT-4o**: Parsing, validering, generering
- **ReportLab**: PDF-generering
- **FastAPI**: REST API
- **Frankfurter API**: Valutakurser fra ECB

## Intelligente Funksjoner

### 🧠 Kontekstforståelse

- Bruker ekstrahert info for å unngå unødvendige spørsmål
- Forstår når bruker allerede har gitt informasjon
- Inferer manglende data fra kontekst

### 💬 Naturlig Samtale

- Ikke en rigid sjekkliste
- Tilpasser spørsmål basert på svar
- Strukturerte spørsmål + fritekst-fleksibilitet

### 📅 Smart Datohåndtering

- Bruker datoer fra kvitteringer
- Faller tilbake til reiseperiode når dato mangler
- Kun spør om dato når absolutt nødvendig

### 💱 Automatisk Valuta

- Detekterer norsk vs. utenlandsk kontekst
- Henter historiske kurser automatisk
- Bruker riktig dato for hver transaksjon
