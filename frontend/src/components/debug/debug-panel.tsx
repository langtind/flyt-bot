import { Button } from "@/components/ui/button";
import { Bug, MessageSquare, Wrench, AlertCircle } from "lucide-react";

interface DebugPanelProps {
	onFakeMessage?: (message: any) => void;
}

export function DebugPanel({ onFakeMessage }: DebugPanelProps) {
	const sendFakeTextMessage = () => {
		if (!onFakeMessage) return;

		const fakeMessage = {
			id: `fake-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: "Dette er en fake melding fra debug panelet. Jeg kan hjelpe deg med å registrere reiseregningen din. Last opp kvitteringer eller fortell meg om reisen.",
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	const sendFakeToolCall = () => {
		if (!onFakeMessage) return;

		const toolCallId = `call_${Date.now()}`;
		const fakeMessage = {
			id: `fake-tool-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: "Jeg skal parse kvitteringen for deg.",
				},
				{
					type: "tool-parse_receipt",
					toolCallId: toolCallId,
					state: "input-available",
					input: {
						receipt_data: "HOTELL GRAND\nDato: 11.06.2025\nTotal: $200.00",
					},
				},
				{
					type: "tool-parse_receipt",
					toolCallId: toolCallId,
					state: "output-available",
					output: {
						merchant: "HOTELL GRAND",
						date: "2025-06-11",
						total: 200.0,
						currency: "USD",
						category: "hotel",
					},
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	const sendFakeCurrencyConversion = () => {
		if (!onFakeMessage) return;

		const toolCallId = `call_convert_${Date.now()}`;
		const fakeMessage = {
			id: `fake-currency-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: "Jeg konverterer beløpet til NOK.",
				},
				{
					type: "tool-convert_currency",
					toolCallId: toolCallId,
					state: "input-available",
					input: {
						amount: 200,
						from_currency: "USD",
						to_currency: "NOK",
						date: "2025-06-11",
					},
				},
				{
					type: "tool-convert_currency",
					toolCallId: toolCallId,
					state: "output-available",
					output: {
						original_amount: 200,
						converted_amount: 2145.6,
						from_currency: "USD",
						to_currency: "NOK",
						rate: 10.728,
						date: "2025-06-11",
					},
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	const sendFakeValidation = () => {
		if (!onFakeMessage) return;

		const toolCallId = `call_validate_${Date.now()}`;
		const fakeMessage = {
			id: `fake-validate-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: "La meg validere utleggsdata.",
				},
				{
					type: "tool-validate_expense_data",
					toolCallId: toolCallId,
					state: "input-available",
					input: {},
				},
				{
					type: "tool-validate_expense_data",
					toolCallId: toolCallId,
					state: "output-available",
					output: {
						status: "ok",
						issues: [],
						warnings: [
							"Mangler reisemål (destinasjon)",
							"Mangler formål med reisen",
						],
					},
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	const sendFakeError = () => {
		if (!onFakeMessage) return;

		const fakeMessage = {
			id: `fake-error-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: "Beklager, jeg støtte på en feil.",
				},
				{
					type: "tool-parse_receipt",
					toolCallId: `call_error_${Date.now()}`,
					state: "output-error",
					input: {
						receipt_data: "ugyldig data",
					},
					errorText: "Failed to parse receipt: Invalid format",
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	const sendFakeLongMessage = () => {
		if (!onFakeMessage) return;

		const fakeMessage = {
			id: `fake-long-${Date.now()}`,
			role: "assistant",
			parts: [
				{
					type: "text",
					text: `# Reiseregning Sammendrag

Takk for informasjonen! Her er et sammendrag av reiseregningen din:

## Kvitteringer
1. **HOTELL GRAND** - $200.00 (2025-06-11)
   - Konvertert: 2,145.60 NOK

2. **RESTAURANT** - $50.00 (2025-06-12)
   - Konvertert: 536.40 NOK

## Total
- **Total USD:** $250.00
- **Total NOK:** 2,682.00 NOK

## Neste steg
For å fullføre reiseregningen trenger jeg:
- [ ] Reisemål (by/land)
- [ ] Formål med reisen
- [ ] Eventuell kjøregodtgjørelse

Har du mer informasjon å legge til?`,
				},
			],
		};
		onFakeMessage(fakeMessage);
	};

	return (
		<div className="border rounded-lg p-4 bg-background">
			<div className="flex items-center gap-2 mb-4">
				<Bug className="h-5 w-5 text-muted-foreground" />
				<h3 className="font-semibold">Debug Panel</h3>
			</div>

			<div className="space-y-2">
				<div>
					<p className="text-xs text-muted-foreground mb-2 font-medium">Tekst Meldinger</p>
					<div className="flex flex-col gap-2">
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeTextMessage}
							className="justify-start"
						>
							<MessageSquare className="h-4 w-4" />
							Kort melding
						</Button>
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeLongMessage}
							className="justify-start"
						>
							<MessageSquare className="h-4 w-4" />
							Lang melding (markdown)
						</Button>
					</div>
				</div>

				<div>
					<p className="text-xs text-muted-foreground mb-2 font-medium mt-4">Tool Calls</p>
					<div className="flex flex-col gap-2">
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeToolCall}
							className="justify-start"
						>
							<Wrench className="h-4 w-4" />
							Parse Receipt
						</Button>
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeCurrencyConversion}
							className="justify-start"
						>
							<Wrench className="h-4 w-4" />
							Convert Currency
						</Button>
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeValidation}
							className="justify-start"
						>
							<Wrench className="h-4 w-4" />
							Validate Data
						</Button>
					</div>
				</div>

				<div>
					<p className="text-xs text-muted-foreground mb-2 font-medium mt-4">Error Scenarios</p>
					<div className="flex flex-col gap-2">
						<Button
							variant="outline"
							size="sm"
							onClick={sendFakeError}
							className="justify-start"
						>
							<AlertCircle className="h-4 w-4" />
							Tool Error
						</Button>
					</div>
				</div>
			</div>
		</div>
	);
}
