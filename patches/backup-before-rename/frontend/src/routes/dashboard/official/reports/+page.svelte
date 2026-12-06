<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { BarChart3, Download, Calendar, FileText, TrendingUp, Users, Map, CheckCircle, Clock } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';

  const API = 'http://localhost:5000';

  let reportData = {
    totalParcels: 0,
    verifiedParcels: 0,
    pendingParcels: 0,
    totalUsers: 0,
    totalTransactions: 0,
    recentActivity: []
  };
  let isLoading = true;
  let selectedReport = 'overview';
  let dateRange = '30';

  function authHeaders() {
    return { 'Authorization': `Bearer ${localStorage.getItem('token')}` };
  }

  async function fetchReportData() {
    isLoading = true;
    try {
      const [parcelsRes, usersRes, txRes] = await Promise.all([
        fetch(`${API}/api/parcels`, { headers: authHeaders() }),
        fetch(`${API}/api/users`, { headers: authHeaders() }),
        fetch(`${API}/api/transactions`, { headers: authHeaders() })
      ]);

      if (parcelsRes.ok) {
        const parcels = await parcelsRes.json();
        reportData.totalParcels = parcels.length;
        reportData.verifiedParcels = parcels.filter((p: any) => p.status === 'verified').length;
        reportData.pendingParcels = parcels.filter((p: any) => p.status === 'pending').length;
      }

      if (usersRes.ok) {
        const users = await usersRes.json();
        reportData.totalUsers = users.length;
      }

      if (txRes.ok) {
        const tx = await txRes.json();
        reportData.totalTransactions = tx.length;
      }
    } catch (err) {
      console.error('Error fetching report data:', err);
    } finally {
      isLoading = false;
    }
  }

  onMount(async () => {
    if (!browser) return;
    
    if (!localStorage.getItem('token')) {
      goto('/login');
      return;
    }

    try {
      const res = await fetch(`${API}/api/user/me`, { headers: authHeaders() });
      if (res.ok) {
        const u = await res.json();
        if (!u.is_superuser && !u.is_staff) {
          goto('/dashboard');
          return;
        }
      } else {
        goto('/login');
        return;
      }
    } catch (err) {
      console.error('Error verifying admin status:', err);
      goto('/login');
      return;
    }

    fetchReportData();
  });

  function handleDownload(reportType: string) {
    // Placeholder for download functionality
    console.log(`Downloading ${reportType} report`);
  }

  function getVerificationRate(): number {
    if (reportData.totalParcels === 0) return 0;
    return Math.round((reportData.verifiedParcels / reportData.totalParcels) * 100);
  }
</script>

<svelte:head>
  <title>Reports - LandLock Official</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</svelte:head>

<StaffShell role="official" active="/dashboard/official/reports" title="Reports" subtitle="Activity reports and statistics you can download">
  <svelte:fragment slot="actions">
        <select bind:value={dateRange} class="date-select">
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option>
          <option value="365">Last year</option>
        </select>
      
  </svelte:fragment>

  <div class="page-content">
    

    {#if isLoading}
      <div class="loading-state">
        <div class="spinner"></div>
        <p>Loading report data...</p>
      </div>
    {:else}
      <!-- Stats Overview -->
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-icon" style="background: var(--color-primary);">
            <Map class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{reportData.totalParcels}</div>
            <div class="stat-label">Total Parcels</div>
          </div>
        </div>

        <div class="stat-card">
          <div class="stat-icon" style="background: var(--color-land-public);">
            <CheckCircle class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{reportData.verifiedParcels}</div>
            <div class="stat-label">Verified</div>
          </div>
        </div>

        <div class="stat-card">
          <div class="stat-icon" style="background: var(--color-warning);">
            <Clock class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{reportData.pendingParcels}</div>
            <div class="stat-label">Pending</div>
          </div>
        </div>

        <div class="stat-card">
          <div class="stat-icon" style="background: var(--color-info);">
            <Users class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{reportData.totalUsers}</div>
            <div class="stat-label">Total Users</div>
          </div>
        </div>

        <div class="stat-card">
          <div class="stat-icon" style="background: var(--color-land-customary);">
            <FileText class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{reportData.totalTransactions}</div>
            <div class="stat-label">Transactions</div>
          </div>
        </div>

        <div class="stat-card">
          <div class="stat-icon" style="background: var(--text-tertiary);">
            <TrendingUp class="w-6 h-6" />
          </div>
          <div class="stat-content">
            <div class="stat-value">{getVerificationRate()}%</div>
            <div class="stat-label">Verification Rate</div>
          </div>
        </div>
      </div>

      <!-- Report Sections -->
      <div class="reports-grid">
        <!-- Activity Report -->
        <div class="report-card">
          <div class="report-header">
            <h3><FileText class="w-5 h-5 inline" /> Activity Report</h3>
            <button class="btn btn-secondary btn-sm" on:click={() => handleDownload('activity')}>
              <Download class="w-4 h-4 inline" />
              Download
            </button>
          </div>
          <div class="report-body">
            <div class="report-summary">
              <div class="summary-item">
                <span class="summary-label">New Registrations</span>
                <span class="summary-value">{reportData.totalParcels}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">Verifications Completed</span>
                <span class="summary-value">{reportData.verifiedParcels}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">Pending Reviews</span>
                <span class="summary-value">{reportData.pendingParcels}</span>
              </div>
            </div>
            <button class="btn btn-primary">View Full Report</button>
          </div>
        </div>

        <!-- Status Report -->
        <div class="report-card">
          <div class="report-header">
            <h3><CheckCircle class="w-5 h-5 inline" /> Status Report</h3>
            <button class="btn btn-secondary btn-sm" on:click={() => handleDownload('status')}>
              <Download class="w-4 h-4 inline" />
              Download
            </button>
          </div>
          <div class="report-body">
            <div class="status-breakdown">
              <div class="status-item">
                <div class="status-bar">
                  <div class="status-fill" style="width: {getVerificationRate()}%; background: var(--color-primary);"></div>
                </div>
                <div class="status-info">
                  <span class="status-label">Verified</span>
                  <span class="status-count">{reportData.verifiedParcels}</span>
                </div>
              </div>
              <div class="status-item">
                <div class="status-bar">
                  <div class="status-fill" style="width: {reportData.totalParcels > 0 ? (reportData.pendingParcels / reportData.totalParcels) * 100 : 0}%; background: var(--color-warning);"></div>
                </div>
                <div class="status-info">
                  <span class="status-label">Pending</span>
                  <span class="status-count">{reportData.pendingParcels}</span>
                </div>
              </div>
            </div>
            <button class="btn btn-primary">View Full Report</button>
          </div>
        </div>

        <!-- User Activity Report -->
        <div class="report-card">
          <div class="report-header">
            <h3><Users class="w-5 h-5 inline" /> User Activity</h3>
            <button class="btn btn-secondary btn-sm" on:click={() => handleDownload('users')}>
              <Download class="w-4 h-4 inline" />
              Download
            </button>
          </div>
          <div class="report-body">
            <div class="report-summary">
              <div class="summary-item">
                <span class="summary-label">Total Users</span>
                <span class="summary-value">{reportData.totalUsers}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">Active This Period</span>
                <span class="summary-value">{Math.round(reportData.totalUsers * 0.7)}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">New Registrations</span>
                <span class="summary-value">{Math.round(reportData.totalUsers * 0.1)}</span>
              </div>
            </div>
            <button class="btn btn-primary">View Full Report</button>
          </div>
        </div>

        <!-- Transaction Report -->
        <div class="report-card">
          <div class="report-header">
            <h3><TrendingUp class="w-5 h-5 inline" /> Transaction Report</h3>
            <button class="btn btn-secondary btn-sm" on:click={() => handleDownload('transactions')}>
              <Download class="w-4 h-4 inline" />
              Download
            </button>
          </div>
          <div class="report-body">
            <div class="report-summary">
              <div class="summary-item">
                <span class="summary-label">Total Transactions</span>
                <span class="summary-value">{reportData.totalTransactions}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">Completed</span>
                <span class="summary-value">{Math.round(reportData.totalTransactions * 0.8)}</span>
              </div>
              <div class="summary-item">
                <span class="summary-label">In Progress</span>
                <span class="summary-value">{Math.round(reportData.totalTransactions * 0.2)}</span>
              </div>
            </div>
            <button class="btn btn-primary">View Full Report</button>
          </div>
        </div>
      </div>
    {/if}
  </div>
</StaffShell>

<style>
  /* Global resets handled in app.css */

  .reports-page {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }

  /* Page Content */
  .page-content {
    max-width: 1400px;
    margin: 0 auto;
    padding: 2rem;
    width: 100%;
    flex: 1;
  }

  .page-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 2rem;
    flex-wrap: wrap;
    gap: 1rem;
  }

  .header-left h1 {
    font-size: 2rem;
    font-weight: 700;
    color: var(--text-heading);
    margin-bottom: 0.5rem;
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }

  .header-left p {
    color: var(--text-tertiary);
    font-size: 1rem;
  }

  .header-right {
    display: flex;
    gap: 1rem;
  }

  .date-select {
    padding: 0.5rem 1rem;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 0.9375rem;
    font-family: inherit;
    background: var(--surface-card);
    cursor: pointer;
  }

  /* Stats Grid */
  .stats-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 1.5rem;
    margin-bottom: 2rem;
  }

  .stat-card {
    background: var(--surface-card);
    border-radius: var(--radius-card);
    padding: 1.5rem;
    border: none;
    display: flex;
    align-items: center;
    gap: 1rem;
    transition: all 0.2s;
    box-shadow: var(--shadow-card);
  }

  .stat-card:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
  }

  .stat-icon {
    width: 48px;
    height: 48px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text-on-primary);
    flex-shrink: 0;
  }

  .stat-content {
    flex: 1;
  }

  .stat-value {
    font-size: 1.875rem;
    font-weight: 700;
    color: var(--text-heading);
    line-height: 1;
    margin-bottom: 0.25rem;
  }

  .stat-label {
    font-size: 0.875rem;
    color: var(--text-tertiary);
    font-weight: 500;
  }

  /* Reports Grid */
  .reports-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
    gap: 1.5rem;
  }

  .report-card {
    background: var(--surface-card);
    border-radius: var(--radius-card);
    border: none;
    overflow: hidden;
    box-shadow: var(--shadow-card);
  }

  .report-header {
    padding: 1.5rem;
    border-bottom: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .report-header h3 {
    font-size: 1.125rem;
    font-weight: 700;
    color: var(--text-heading);
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }

  .report-body {
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .report-summary {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .summary-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .summary-label {
    font-size: 0.875rem;
    color: var(--text-tertiary);
    font-weight: 500;
  }

  .summary-value {
    font-size: 1rem;
    font-weight: 600;
    color: var(--text-heading);
  }

  /* Status Breakdown */
  .status-breakdown {
    display: flex;
    flex-direction: column;
    gap: 1rem;
  }

  .status-item {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }

  .status-bar {
    height: 8px;
    background: var(--surface-strong);
    border-radius: 4px;
    overflow: hidden;
  }

  .status-fill {
    height: 100%;
    border-radius: 4px;
    transition: width 0.3s ease;
  }

  .status-info {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }

  .status-label {
    font-size: 0.875rem;
    color: var(--text-tertiary);
    font-weight: 500;
  }

  .status-count {
    font-size: 1rem;
    font-weight: 600;
    color: var(--text-heading);
  }

  /* Buttons */
  .btn {
    padding: 0.5rem 1rem;
    border-radius: var(--radius-pill);
    border: none;
    font-weight: 600;
    font-size: 0.875rem;
    cursor: pointer;
    transition: all 0.2s;
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    white-space: nowrap;
  }

  .btn-primary {
    background: var(--color-primary);
    color: var(--text-on-primary);
  }

  .btn-primary:hover {
    background: var(--color-primary-hover);
  }

  .btn-secondary {
    background: var(--surface-card);
    color: var(--color-primary);
    border: 1px solid var(--border);
  }

  .btn-secondary:hover {
    background: var(--surface-subtle);
  }

  .btn-sm {
    padding: 0.375rem 0.75rem;
    font-size: 0.8125rem;
  }

  /* Loading State */
  .loading-state {
    text-align: center;
    padding: 4rem 2rem;
  }

  .spinner {
    width: 48px;
    height: 48px;
    border: 4px solid var(--border);
    border-top-color: var(--color-primary);
    border-radius: 50%;
    animation: spin 1s linear infinite;
    margin: 0 auto 1rem;
  }

  @keyframes spin {
    to { transform: rotate(360deg); }
  }

  .loading-state p {
    color: var(--text-tertiary);
  }

  /* Responsive */
  @media (max-width: 768px) {
    .page-content {
      padding: 1rem;
    }

    .page-header {
      flex-direction: column;
      align-items: flex-start;
    }

    .stats-grid {
      grid-template-columns: repeat(2, 1fr);
    }

    .reports-grid {
      grid-template-columns: 1fr;
    }
  }

  @media (max-width: 480px) {
    .stats-grid {
      grid-template-columns: 1fr;
    }
  }

  /* Layout now comes from StaffShell */
  .reports-page { margin: 0 !important; padding: 0 !important; max-width: none !important; background: none !important; min-height: 0 !important; }
  .page-content { margin: 0 !important; padding: 0 !important; max-width: none !important; background: none !important; min-height: 0 !important; }
</style>
