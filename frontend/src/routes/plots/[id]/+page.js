// Loaded on the server for the first visit (so link previews get real meta
// tags, FR-1.8) and in the browser on client-side navigation.
import { fetchPublicPlot } from '$lib/marketplace.js';

export async function load({ params, fetch }) {
  const plotId = Number(params.id);
  if (!Number.isInteger(plotId) || plotId <= 0) {
    return { plotId: params.id, data: { available: false, reason: 'not_found' } };
  }
  return { plotId, data: await fetchPublicPlot(plotId, fetch) };
}
