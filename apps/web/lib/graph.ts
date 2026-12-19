export async function graph(action: string, body: object) {
  const response = await fetch(`/api/graph/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Graph request unavailable.");
  return data;
}
