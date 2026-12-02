// Chats now live in the Leads inbox; keep old links (notifications) working.
import { redirect } from '@sveltejs/kit';

export function load({ params }) {
  redirect(307, `/leads?c=${encodeURIComponent(params.interestId)}`);
}
