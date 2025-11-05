# 🌊 Streaming Guide - Reiseregning Agent

Denne guiden viser hvordan du bruker den nye streaming-funksjonaliteten.

## 🚀 Hva er implementert?

### Backend (FastAPI + LangGraph)

- ✅ Async streaming support i LangGraph agent (`ainvoke` i stedet for `invoke`)
- ✅ To nye streaming endpoints:
  - `POST /runs/stream` - Start ny streaming run
  - `POST /runs/{thread_id}/stream` - Resume interrupted run med streaming
- ✅ Server-Sent Events (SSE) format for real-time updates
- ✅ CORS support for webgrensesnitt
- ✅ Multiple stream modes: `messages` (tokens), `updates` (nodes), `values` (state)

### Frontend Demo

- ✅ HTML test-side med moderne UI
- ✅ Real-time event display
- ✅ Live statistikk (tokens, events, varighet)
- ✅ EventSource API for SSE

## 📦 Start serveren

### 1. Via FastAPI direkte (anbefalt for testing)

```bash
# Fra root directory
uvicorn api.main:app --reload --port 8000
```

### 2. Via LangGraph CLI

```bash
langgraph dev
# Kjører på port 2024 som standard
```

## 🧪 Test streaming

### Metode 1: HTML Test Interface (enklest!)

1. Start FastAPI server på port 8000
2. Åpne `test_streaming.html` i nettleser
3. Skriv inn navn og melding
4. Klikk "🚀 Start Streaming"
5. Se tokens og events streame i sanntid!

### Metode 2: cURL

```bash
# Start streaming run
curl -N -X POST http://localhost:8000/runs/stream \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hjelp meg med reiseregning til Bergen. Fly 2500 NOK, hotell 1200 NOK.",
    "navn": "Ola Nordmann"
  }'
```

### Metode 3: Python client

```python
import httpx
import json

async def stream_example():
    async with httpx.AsyncClient() as client:
        async with client.stream(
            "POST",
            "http://localhost:8000/runs/stream",
            json={
                "message": "Hjelp meg med reiseregning",
                "navn": "Test User"
            },
            timeout=60.0
        ) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = json.loads(line[6:])
                    print(data)

# Run it
import asyncio
asyncio.run(stream_example())
```

### Metode 4: JavaScript (EventSource)

```javascript
const eventSource = new EventSource("http://localhost:8000/runs/stream", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    message: "Hjelp meg med reiseregning",
    navn: "Test User",
  }),
});

eventSource.addEventListener("token", (event) => {
  const data = JSON.parse(event.data);
  console.log("Token:", data.content);
});

eventSource.addEventListener("node_update", (event) => {
  const data = JSON.parse(event.data);
  console.log("Node:", data.node);
});

eventSource.addEventListener("report", (event) => {
  const data = JSON.parse(event.data);
  console.log("Report generated!", data.report);
});

eventSource.addEventListener("done", (event) => {
  console.log("Streaming complete!");
  eventSource.close();
});
```

## 📊 Event Types

Streaming API returnerer disse event types:

### 1. `start`

```json
{
  "thread_id": "uuid",
  "status": "started"
}
```

### 2. `token`

LLM tokens i sanntid

```json
{
  "type": "token",
  "content": "Jeg skal hjelpe deg med...",
  "node": "agent"
}
```

### 3. `node_update`

Node execution progress

```json
{
  "type": "node_update",
  "node": "agent",
  "data": "..."
}
```

### 4. `interrupt`

Agent pauses for user input

```json
{
  "question": "Hva var formålet med reisen?",
  "options": ["Kundemøte", "Konferanse", "Opplæring", "Annet"]
}
```

### 5. `report`

Final report generated

```json
{
  "report": "# Reiseregning\n\n..."
}
```

### 6. `done`

Streaming complete

```json
{
  "thread_id": "uuid",
  "has_report": true
}
```

### 7. `error`

Error occurred

```json
{
  "error": "Error message"
}
```

## 🔄 Resume interrupted runs

Hvis agenten stopper for å spørre brukeren:

```bash
curl -N -X POST http://localhost:8000/runs/THREAD_ID/stream \
  -H "Content-Type: application/json" \
  -d '{
    "answer": "Formålet var kundemøte med Acme Corp"
  }'
```

## 🎨 Bygg ditt eget UI

### React Example (med hooks)

```tsx
import { useState, useEffect } from "react";

function ExpenseReportStream() {
  const [events, setEvents] = useState([]);
  const [report, setReport] = useState(null);

  const startStream = (message: string) => {
    const eventSource = new EventSource("http://localhost:8000/runs/stream", {
      method: "POST",
      body: JSON.stringify({ message, navn: "User" }),
    });

    eventSource.addEventListener("token", (e) => {
      const data = JSON.parse(e.data);
      setEvents((prev) => [...prev, data]);
    });

    eventSource.addEventListener("report", (e) => {
      const data = JSON.parse(e.data);
      setReport(data.report);
    });

    eventSource.addEventListener("done", () => {
      eventSource.close();
    });
  };

  return (
    <div>
      <button onClick={() => startStream("Hjelp meg...")}>Start Stream</button>
      {events.map((e, i) => (
        <div key={i}>{e.content}</div>
      ))}
      {report && <pre>{report}</pre>}
    </div>
  );
}
```

### Vue Example

```vue
<template>
  <div>
    <button @click="startStream">Start Stream</button>
    <div v-for="(event, i) in events" :key="i">
      {{ event.content }}
    </div>
    <pre v-if="report">{{ report }}</pre>
  </div>
</template>

<script setup>
import { ref } from "vue";

const events = ref([]);
const report = ref(null);

const startStream = () => {
  const eventSource = new EventSource("...");

  eventSource.addEventListener("token", (e) => {
    const data = JSON.parse(e.data);
    events.value.push(data);
  });

  eventSource.addEventListener("report", (e) => {
    report.value = JSON.parse(e.data).report;
  });
};
</script>
```

## 🔧 Tips for produksjon

### 1. Timeout handling

```python
# I FastAPI endpoint
from fastapi import Request

@app.post("/runs/stream")
async def stream_run(body: StreamRunRequest, request: Request):
    async def event_generator():
        # Check if client disconnected
        if await request.is_disconnected():
            return
        # ... streaming logic
```

### 2. Error recovery

```javascript
const eventSource = new EventSource("/runs/stream");

eventSource.onerror = (error) => {
  console.error("Stream error:", error);
  // Implement reconnection logic
  setTimeout(() => {
    // Retry connection
  }, 5000);
};
```

### 3. Progress indicators

```javascript
let tokenCount = 0;
let lastTokenTime = Date.now();

eventSource.addEventListener("token", (e) => {
  tokenCount++;
  const tokensPerSecond = tokenCount / ((Date.now() - startTime) / 1000);
  updateProgressUI(tokensPerSecond);
});
```

## 🎯 Best Practices

1. **Bruk streaming for interaktiv UX** - Vis progress i sanntid
2. **Håndter disconnects** - Bruk thread_id for å resume
3. **Batch updates** - Ikke oppdater DOM for hver token (bruk requestAnimationFrame)
4. **Show meaningful progress** - Vis hvilken node som kjøres
5. **Timeout protection** - Sett rimelige timeouts (30-60s)
6. **Error handling** - Vis feilmeldinger og retry-mulighet

## 📚 Videre lesning

- [LangGraph Streaming Docs](https://docs.langchain.com/oss/python/langgraph/streaming)
- [Server-Sent Events (SSE)](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events)
- [EventSource API](https://developer.mozilla.org/en-US/docs/Web/API/EventSource)

## 🐛 Troubleshooting

### Problem: Events ikke synlige i browser

**Løsning**: Sjekk at CORS er konfigurert riktig:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### Problem: Connection timeout

**Løsning**: Øk timeout i både client og server:

```python
# Server
@app.post("/runs/stream")
async def stream_run(...):
    # Set keep-alive
    headers = {"Connection": "keep-alive"}
```

### Problem: Buffering issues

**Løsning**: Disable buffering i nginx/proxy:

```nginx
location /runs/stream {
    proxy_buffering off;
    proxy_cache off;
}
```

## 💡 Neste steg

Du kan nå:

1. ✅ Stream LLM tokens i sanntid
2. ✅ Vise node execution progress
3. ✅ Håndtere interrupts med streaming
4. ✅ Bygge responsive chat interfaces

Vil du bygge et React/Vue frontend? Jeg kan hjelpe! 🚀
