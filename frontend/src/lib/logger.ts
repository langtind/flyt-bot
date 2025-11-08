/**
 * Frontend logger that sends all console logs to backend
 * for centralized debugging via thread ID
 */

let currentThreadId: string | null = null;

// Store original console methods
const originalConsole = {
	log: console.log,
	info: console.info,
	warn: console.warn,
	error: console.error,
	debug: console.debug,
};

// Queue for batching logs (send every 2 seconds or when queue reaches 10 items)
let logQueue: Array<{
	level: string;
	message: string;
	data?: any;
	timestamp: string;
}> = [];

let flushTimer: NodeJS.Timeout | null = null;

/**
 * Send logs to backend
 */
async function flushLogs() {
	if (logQueue.length === 0 || !currentThreadId) {
		return;
	}

	const logsToSend = [...logQueue];
	logQueue = [];

	try {
		// Send each log individually to preserve order
		for (const log of logsToSend) {
			await fetch("/api/log/frontend", {
				method: "POST",
				headers: {
					"Content-Type": "application/json",
				},
				body: JSON.stringify({
					thread_id: currentThreadId,
					...log,
				}),
			});
		}
	} catch (error) {
		// Silently fail - don't log errors about logging to avoid infinite loop
	}
}

/**
 * Add log to queue and schedule flush
 */
function queueLog(
	level: string,
	message: string,
	data?: any,
	timestamp?: string,
) {
	logQueue.push({
		level,
		message,
		data,
		timestamp: timestamp || new Date().toISOString(),
	});

	// Auto-flush if queue is large
	if (logQueue.length >= 10) {
		if (flushTimer) {
			clearTimeout(flushTimer);
			flushTimer = null;
		}
		flushLogs();
	} else {
		// Schedule flush in 2 seconds
		if (!flushTimer) {
			flushTimer = setTimeout(() => {
				flushTimer = null;
				flushLogs();
			}, 2000);
		}
	}
}

/**
 * Format arguments to string
 */
function formatArgs(args: any[]): string {
	return args
		.map((arg) => {
			if (typeof arg === "string") {
				return arg;
			}
			try {
				return JSON.stringify(arg);
			} catch {
				return String(arg);
			}
		})
		.join(" ");
}

/**
 * Extract data from arguments (skip first string message)
 */
function extractData(args: any[]): any {
	if (args.length <= 1) {
		return undefined;
	}

	const data = args.slice(1);
	if (data.length === 1) {
		return data[0];
	}
	return data;
}

/**
 * Set the current thread ID for logging
 */
export function setThreadId(threadId: string) {
	currentThreadId = threadId;
}

/**
 * Initialize console logging interception
 */
export function initLogger() {
	// Intercept console.log
	console.log = (...args: any[]) => {
		originalConsole.log(...args);
		if (currentThreadId) {
			queueLog("log", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.info
	console.info = (...args: any[]) => {
		originalConsole.info(...args);
		if (currentThreadId) {
			queueLog("info", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.warn
	console.warn = (...args: any[]) => {
		originalConsole.warn(...args);
		if (currentThreadId) {
			queueLog("warn", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.error
	console.error = (...args: any[]) => {
		originalConsole.error(...args);
		if (currentThreadId) {
			queueLog("error", formatArgs(args), extractData(args));
		}
	};

	// Intercept console.debug
	console.debug = (...args: any[]) => {
		originalConsole.debug(...args);
		if (currentThreadId) {
			queueLog("debug", formatArgs(args), extractData(args));
		}
	};

	// Intercept unhandled errors
	window.addEventListener("error", (event) => {
		if (currentThreadId) {
			queueLog(
				"error",
				`Unhandled error: ${event.message}`,
				{
					filename: event.filename,
					lineno: event.lineno,
					colno: event.colno,
					error: event.error?.stack,
				},
				new Date().toISOString(),
			);
		}
	});

	// Intercept unhandled promise rejections
	window.addEventListener("unhandledrejection", (event) => {
		if (currentThreadId) {
			queueLog(
				"error",
				`Unhandled promise rejection: ${event.reason}`,
				{
					reason: event.reason,
				},
				new Date().toISOString(),
			);
		}
	});

	// Flush on page unload
	window.addEventListener("beforeunload", () => {
		flushLogs();
	});
}

/**
 * Manually flush pending logs (useful before navigation)
 */
export function flushPendingLogs() {
	if (flushTimer) {
		clearTimeout(flushTimer);
		flushTimer = null;
	}
	flushLogs();
}
