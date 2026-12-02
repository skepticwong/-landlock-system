import { verifyPlotLink } from '$lib/marketplace.js';

export async function load({ params, url, fetch }) {
  const plotId = Number(params.id);
  const code = url.searchParams.get('code') || '';
  if (!Number.isInteger(plotId) || plotId <= 0 || !code) {
    return { plotId: params.id, result: { valid: false, reason: 'unknown' } };
  }
  return { plotId, result: await verifyPlotLink(plotId, code, fetch) };
}
