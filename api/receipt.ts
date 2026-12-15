type Receipt = {
  status: "pending" | "done" | "rejected";
  receipt_id: number; operation_id: number | null; processed: boolean;
};

export async function pollReceipt(id: number): Promise<Receipt> {
  const base = process.env.GESTO_BASE?.replace(/\/$/, "");
  const key = process.env.GESTO_API_KEY;
  if (!base?.startsWith("https://") || !key || !Number.isSafeInteger(id) || id < 1)
    throw new Error("Invalid configuration");
  for (const delay of [0, 2000, 4000, 8000, 16000]) {
    await new Promise(resolve => setTimeout(resolve, delay));
    const r = await fetch(`${base}/receipts/${id}/`, {
      headers: {"X-API-Key": key}, redirect: "error", signal: AbortSignal.timeout(10000)
    });
    if (!r.ok) throw new Error(`${r.status} ${r.headers.get("X-Request-ID")}`);
    const value = await r.json() as Receipt;
    if (value.receipt_id !== id) throw new Error("Unexpected receipt");
    if (value.status === "done" && value.processed && value.operation_id) return value;
    if (value.status === "rejected") throw new Error("Reconcile rejected receipt");
    if (value.status !== "pending") throw new Error("Unexpected state");
  }
  throw new Error("Still pending. Schedule another GET.");
}
