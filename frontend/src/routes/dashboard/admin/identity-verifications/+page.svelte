<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import Navbar from '$lib/components/Navbar.svelte';

  const API = 'http://localhost:5000';
  type Verification = {
    id: number;
    national_id: string;
    submitted_at: string;
    user: {
      id: number;
      full_name: string;
      username: string;
      phone: string;
      email: string;
      role: string;
    };
    frontUrl?: string;
    backUrl?: string;
  };
  type AdminUser = { full_name?: string; is_superuser: boolean };

  let currentUser: AdminUser | null = null;
  let submissions: Verification[] = [];
  let rejectionReasons: Record<number, string> = {};
  let isLoading = true;
  let reviewingId: number | null = null;
  let error = '';
  let message = '';
  const documentUrls: string[] = [];

  function authHeaders(): Record<string, string> {
    return { Authorization: `Bearer ${localStorage.getItem('token')}` };
  }

  function clearDocumentUrls() {
    documentUrls.forEach((url) => URL.revokeObjectURL(url));
    documentUrls.length = 0;
  }

  async function loadSubmissions() {
    clearDocumentUrls();
    const response = await fetch(`${API}/api/admin/identity-verifications`, {
      headers: authHeaders()
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Could not load ID submissions.');

    submissions = await Promise.all(data.map(async (submission: Verification) => {
      const [frontResponse, backResponse] = await Promise.all([
        fetch(`${API}/api/admin/identity-verifications/${submission.id}/documents/front`, {
          headers: authHeaders()
        }),
        fetch(`${API}/api/admin/identity-verifications/${submission.id}/documents/back`, {
          headers: authHeaders()
        })
      ]);
      if (!frontResponse.ok || !backResponse.ok) {
        throw new Error(`Could not load ID images for ${submission.user.full_name}.`);
      }
      const frontUrl = URL.createObjectURL(await frontResponse.blob());
      const backUrl = URL.createObjectURL(await backResponse.blob());
      documentUrls.push(frontUrl, backUrl);
      return { ...submission, frontUrl, backUrl };
    }));
  }

  async function initialize() {
    isLoading = true;
    error = '';
    try {
      const response = await fetch(`${API}/api/user/me`, { headers: authHeaders() });
      if (!response.ok) {
        goto('/login');
        return;
      }
      const userData: AdminUser = await response.json();
      currentUser = userData;
      if (!userData.is_superuser) {
        goto('/dashboard');
        return;
      }
      await loadSubmissions();
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not load ID submissions.';
    } finally {
      isLoading = false;
    }
  }

  async function review(submission: Verification, decision: 'verified' | 'rejected') {
    const reason = rejectionReasons[submission.id]?.trim() || '';
    if (decision === 'rejected' && !reason) {
      error = 'Enter a reason before rejecting an ID submission.';
      return;
    }
    reviewingId = submission.id;
    error = '';
    message = '';
    try {
      const response = await fetch(`${API}/api/admin/identity-verifications/${submission.id}/review`, {
        method: 'POST',
        headers: { ...authHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision, reason })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not review this ID.');
      message = `${submission.user.full_name}: ${decision === 'verified' ? 'verified' : 'rejected'}.`;
      await loadSubmissions();
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not review this ID.';
    } finally {
      reviewingId = null;
    }
  }

  function formatDate(value: string) {
    return value ? new Date(value).toLocaleString() : 'Unknown';
  }

  onMount(initialize);
  onDestroy(clearDocumentUrls);
</script>

<svelte:head>
  <title>National ID Review - LandLock Admin</title>
</svelte:head>

<div class="page-wrapper">
  <Navbar userType="admin" activeLink="/dashboard/admin/identity-verifications" userName={currentUser?.full_name || 'Administrator'} />
  <main class="main-content">
    <header class="page-header">
      <div>
        <h1>National ID review</h1>
        <p>Review submitted National IDs. Approving verifies identity only; it does not confirm land ownership.</p>
      </div>
      <span class="queue-count">{submissions.length} awaiting review</span>
    </header>

    {#if error}<p class="notice error" role="alert">{error}</p>{/if}
    {#if message}<p class="notice success" role="status">{message}</p>{/if}

    {#if isLoading}
      <p class="empty-state">Loading ID submissions...</p>
    {:else if submissions.length === 0}
      <section class="empty-state">
        <h2>No pending ID submissions</h2>
        <p>New submissions will appear here for administrator review.</p>
      </section>
    {:else}
      <div class="submission-list">
        {#each submissions as submission (submission.id)}
          <article class="submission-card">
            <header class="submission-header">
              <div class="submission-identity">
                <div class="avatar">{(submission.user.full_name || '?').trim().split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</div>
                <div>
                  <h2>{submission.user.full_name || 'Name not provided'}</h2>
                  <p>{submission.user.role || 'citizen'} · {submission.user.phone || 'No phone'}</p>
                </div>
              </div>
              <div class="submission-meta">
                <span class="id-chip">National ID: <strong>{submission.national_id}</strong></span>
                <small>Submitted {formatDate(submission.submitted_at)}</small>
              </div>
            </header>

            <span class="documents-label">Submitted ID documents</span>
            <div class="document-grid">
              <figure>
                <img src={submission.frontUrl} alt={`Front of ${submission.user.full_name}'s National ID`} />
                <figcaption>Front of ID</figcaption>
              </figure>
              <figure>
                <img src={submission.backUrl} alt={`Back of ${submission.user.full_name}'s National ID`} />
                <figcaption>Back of ID</figcaption>
              </figure>
            </div>

            <label class="reason-field">
              Review note <span>(required when rejecting)</span>
              <textarea bind:value={rejectionReasons[submission.id]} rows="2" disabled={reviewingId === submission.id}></textarea>
            </label>
            <div class="review-actions">
              <button class="button approve" on:click={() => review(submission, 'verified')} disabled={reviewingId === submission.id}>
                {reviewingId === submission.id ? 'Saving...' : 'Approve ID'}
              </button>
              <button class="button reject" on:click={() => review(submission, 'rejected')} disabled={reviewingId === submission.id}>
                Reject ID
              </button>
            </div>
          </article>
        {/each}
      </div>
    {/if}
  </main>
</div>

<style>
  .page-wrapper { min-height: 100vh; background: var(--bg-primary); }
  .main-content { max-width: 1100px; margin: auto; padding: 2rem 1.5rem 3rem; }

  /* ── Page header ── */
  .page-header {
    display: flex; justify-content: space-between; align-items: flex-start; gap: 1.25rem;
    padding: 1.5rem 1.75rem; margin-bottom: 1.5rem;
    background: linear-gradient(135deg, var(--color-land-public) 0%, var(--color-primary-hover) 100%);
    border-radius: 14px;
    box-shadow: 0 4px 14px rgba(0, 51, 102, 0.18);
  }
  .page-header h1 { margin: 0; color: var(--text-on-primary); font-size: 1.5rem; letter-spacing: -0.01em; }
  .page-header p { margin: .45rem 0 0; color: rgba(255, 255, 255, 0.82); font-size: .95rem; max-width: 56ch; }
  .queue-count {
    display: inline-flex; align-items: center; gap: .45rem;
    padding: .45rem .9rem; border-radius: 999px;
    background: rgba(255, 255, 255, 0.14); border: 1px solid rgba(255, 255, 255, 0.28);
    color: var(--text-on-primary); font-size: .85rem; font-weight: 600; white-space: nowrap;
    backdrop-filter: blur(4px);
  }
  .queue-count::before { content: ''; width: 8px; height: 8px; border-radius: 50%; background: var(--color-warning); box-shadow: 0 0 0 3px rgba(255, 193, 7, 0.3); }

  /* ── Notices ── */
  .notice {
    display: flex; align-items: center; gap: .6rem;
    margin: 0 0 1rem; padding: .8rem 1rem; border-radius: 10px; font-size: .92rem; font-weight: 500;
    border: 1px solid transparent;
  }
  .notice.error { background: var(--color-error-soft); border-color: var(--color-error-border); color: var(--color-danger-hover); }
  .notice.success { background: var(--color-success-soft); border-color: var(--color-success-border); color: var(--color-primary-hover); }

  /* ── Loading / empty states ── */
  .empty-state {
    margin-top: 1.5rem; padding: 3rem 1.5rem; text-align: center;
    border: 1.5px dashed var(--color-border); border-radius: 14px; background: var(--surface-card);
  }
  .empty-state h2 { margin: 0 0 .5rem; color: var(--text-primary); font-size: 1.15rem; }
  .empty-state p { margin: 0; color: var(--color-disabled); }

  /* ── Submission cards ── */
  .submission-list { display: grid; gap: 1.25rem; }
  .submission-card {
    padding: 1.5rem; border: 1px solid var(--color-border); border-radius: 14px;
    background: var(--color-card-bg, var(--surface-card));
    box-shadow: 0 1px 3px rgba(16, 24, 40, 0.06), 0 1px 2px rgba(16, 24, 40, 0.04);
    transition: box-shadow 0.15s ease;
  }
  .submission-card:hover { box-shadow: 0 4px 12px rgba(16, 24, 40, 0.1); }

  .submission-header {
    display: flex; justify-content: space-between; align-items: flex-start; gap: 1.25rem;
    padding-bottom: 1.25rem; margin-bottom: 1.25rem;
    border-bottom: 1px solid var(--surface-canvas);
  }
  .submission-identity { display: flex; align-items: center; gap: .9rem; }
  .avatar {
    display: flex; align-items: center; justify-content: center;
    width: 46px; height: 46px; flex-shrink: 0; border-radius: 12px;
    background: linear-gradient(135deg, var(--color-primary-soft) 0%, var(--surface-strong) 100%);
    color: var(--color-primary-hover); font-weight: 700; font-size: 1.05rem;
    border: 1px solid var(--color-success-border);
  }
  .submission-identity h2 { margin: 0; color: var(--text-primary); font-size: 1.1rem; }
  .submission-identity p { margin: .25rem 0 0; color: var(--color-disabled); font-size: .875rem; }

  .submission-meta { display: grid; gap: .45rem; justify-items: end; text-align: right; }
  .id-chip {
    display: inline-flex; align-items: center; gap: .45rem;
    padding: .35rem .7rem; border-radius: 8px;
    background: var(--surface-canvas); border: 1px solid var(--surface-stronger);
    color: var(--text-strong); font-size: .82rem; font-variant-numeric: tabular-nums;
  }
  .id-chip strong { color: var(--color-land-public); font-weight: 700; letter-spacing: .02em; }
  .submission-meta small { color: var(--color-disabled); font-size: .78rem; }

  /* ── ID document previews ── */
  .documents-label {
    display: block; margin: 0 0 .6rem; color: var(--text-secondary); font-size: .78rem; font-weight: 700;
    text-transform: uppercase; letter-spacing: .06em;
  }
  .document-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
  figure {
    margin: 0; overflow: hidden;
    border: 1px solid var(--color-border); border-radius: 10px;
    background: var(--surface-canvas); box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.02);
  }
  figure img { display: block; width: 100%; height: 280px; object-fit: contain; background: var(--surface-subtle); }
  figcaption {
    padding: .55rem .75rem; background: var(--surface-card); border-top: 1px solid var(--surface-canvas);
    color: var(--text-secondary); font-size: .8rem; font-weight: 600;
  }

  /* ── Reason field ── */
  .reason-field { display: grid; gap: .45rem; margin-top: 1.25rem; color: #343a40; font-size: .875rem; font-weight: 600; }
  .reason-field span { color: var(--color-disabled); font-size: .8rem; font-weight: 400; font-style: italic; }
  textarea {
    width: 100%; box-sizing: border-box; resize: vertical;
    padding: .7rem .85rem; border: 1px solid var(--color-border); border-radius: 8px;
    font: inherit; font-size: .9rem; color: var(--text-primary);
    background: var(--surface-card); transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }
  textarea:focus {
    outline: none; border-color: var(--color-primary);
    box-shadow: 0 0 0 3px rgba(0, 122, 61, 0.15); background: var(--surface-card);
  }

  /* ── Actions ── */
  .review-actions { display: flex; justify-content: flex-end; align-items: center; gap: .75rem; margin-top: 1.25rem; padding-top: 1.1rem; border-top: 1px solid var(--surface-canvas); }
  .button {
    display: inline-flex; align-items: center; gap: .45rem;
    padding: .6rem 1.15rem; border: 1px solid transparent; border-radius: var(--radius-pill);
    color: var(--text-on-primary); font: inherit; font-size: .875rem; font-weight: 600;
    cursor: pointer; transition: background 0.15s ease, transform 0.1s ease;
  }
  .button:active:not(:disabled) { transform: translateY(1px); }
  .button:disabled { opacity: .55; cursor: not-allowed; }
  .approve { background: var(--color-primary); }
  .approve:hover:not(:disabled) { background: var(--color-primary-hover); }
  .reject { background: var(--color-danger); }
  .reject:hover:not(:disabled) { background: var(--color-danger-hover); }

  @media (max-width: 650px) {
    .main-content { padding: 1rem 1rem 2rem; }
    .page-header { flex-direction: column; align-items: flex-start; padding: 1.25rem; }
    .submission-header { flex-direction: column; gap: .9rem; }
    .submission-meta { justify-items: start; text-align: left; }
    .document-grid { grid-template-columns: 1fr; }
    figure img { height: 240px; }
    .review-actions { flex-direction: column-reverse; }
    .button { width: 100%; justify-content: center; }
  }
</style>
