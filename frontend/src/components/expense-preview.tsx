export function ExpensePreview() {
	return (
		<div className="max-w-4xl mx-auto">
			<div className="mb-8">
				<h2 className="text-3xl font-semibold mb-2">Reiseregning</h2>
				<p className="text-muted-foreground">
					Chat med assistenten til venstre for å bygge opp reiseregningen.
					Resultatet vil vises her.
				</p>
			</div>

			<div className="space-y-4">
				<div className="border rounded-lg p-6 bg-card">
					<h3 className="text-lg font-medium mb-2">Hvordan det fungerer</h3>
					<ul className="space-y-2 text-sm text-muted-foreground">
						<li>• Last opp kvitteringer via chat</li>
						<li>• Svar på spørsmål fra assistenten</li>
						<li>• Reiseregningen bygges opp automatisk</li>
						<li>• Forhåndsvisning vises her til høyre</li>
					</ul>
				</div>

				<div className="border rounded-lg p-6 bg-card opacity-50">
					<div className="h-32 flex items-center justify-center text-muted-foreground">
						<p>Ingen reiseregning ennå...</p>
					</div>
				</div>
			</div>
		</div>
	);
}
