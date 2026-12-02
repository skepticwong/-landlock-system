<script lang="ts">
  import StaffShell from '$lib/components/StaffShell.svelte';
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { status } from '$lib/store';
  import { Check, Shield } from 'lucide-svelte';

  let formData: {
    fullName: string;
    phone: string;
    district: string;
    traditionalAuthority: string;
    village: string;
    relationshipToLand: string;
    additionalNotes: string;
  } = {
    fullName: '',
    phone: '',
    district: '',
    traditionalAuthority: '',
    village: '',
    relationshipToLand: '',
    additionalNotes: ''
  };

  let error = '';
  let isLoading = false;
  let generatedPin = '';
  let showSuccess = false;

  // Mock data for dropdowns - in production, this would come from API
  const districts = [
    { id: 'lilongwe', name: 'Lilongwe' },
    { id: 'blantyre', name: 'Blantyre' },
    { id: 'mzuzu', name: 'Mzuzu' },
    { id: 'zomba', name: 'Zomba' },
    { id: 'kasungu', name: 'Kasungu' }
  ];

  const traditionalAuthorities = {
    lilongwe: [
      { id: 'kapeni', name: 'TA Kapeni' },
      { id: 'jim', name: 'TA Jim' },
      { id: 'masumbankhunda', name: 'TA Masumbankhunda' }
    ],
    blantyre: [
      { id: 'chikowi', name: 'TA Chikowi' },
      { id: 'kuntaja', name: 'TA Kuntaja' },
      { id: 'machinjiri', name: 'TA Machinjiri' }
    ],
    mzuzu: [
      { id: 'mmbelwa', name: 'TA Mmbelwa' },
      { id: 'khosolo', name: 'TA Khosolo' }
    ],
    zomba: [
      { id: 'mwambo', name: 'TA Mwambo' },
      { id: 'malemia', name: 'TA Malemia' }
    ],
    kasungu: [
      { id: 'kawamba', name: 'TA Kawamba' },
      { id: 'mwanza', name: 'TA Mwanza' }
    ]
  };

  const villages = {
    'kapeni': [
      { id: 'chilomoni', name: 'Chilomoni' },
      { id: 'nsenga', name: 'Nsenga' },
      { id: 'matawale', name: 'Matawale' }
    ],
    'jim': [
      { id: 'area-1', name: 'Area 1' },
      { id: 'area-2', name: 'Area 2' }
    ],
    'masumbankhunda': [
      { id: 'city-center', name: 'City Center' },
      { id: 'biwi', name: 'Biwi' }
    ],
    'chikowi': [
      { id: 'limbe', name: 'Limbe' },
      { id: 'sigelege', name: 'Sigelege' }
    ],
    'kuntaja': [
      { id: 'naperi', name: 'Naperi' },
      { id: 'chigumula', name: 'Chigumula' }
    ],
    'machinjiri': [
      { id: 'machinjiri', name: 'Machinjiri' },
      { id: 'misesa', name: 'Misesa' }
    ]
  };

  let availableTAs: typeof traditionalAuthorities.lilongwe = [];
  let availableVillages: typeof villages.kapeni = [];

  function validateForm() {
    // Full name validation
    if (!formData.fullName || formData.fullName.trim().length < 3) {
      error = 'Full name is required (no initials)';
      return false;
    }

    // Phone validation - Malawi format
    if (!formData.phone || !/^(265|0)\d{8,9}$/.test(formData.phone.replace(/\s/g, ''))) {
      error = 'Please enter a valid Malawi phone number';
      return false;
    }

    // Village validation
    if (!formData.district || !formData.traditionalAuthority || !formData.village) {
      error = 'Please select district, traditional authority, and village';
      return false;
    }

    return true;
  }

  async function handleSubmit() {
    if (!validateForm()) {
      return;
    }

    error = '';
    isLoading = true;

    try {
      // Format phone number to standard local format starting with 0
      let cleanPhone = formData.phone.replace(/\s/g, '');
      if (cleanPhone.startsWith('+265')) {
        cleanPhone = '0' + cleanPhone.slice(4);
      } else if (cleanPhone.startsWith('265')) {
        cleanPhone = '0' + cleanPhone.slice(3);
      } else if (!cleanPhone.startsWith('0')) {
        cleanPhone = '0' + cleanPhone;
      }
      const formattedPhone = cleanPhone;

      // Generate temporary 4-digit PIN
      generatedPin = Math.floor(1000 + Math.random() * 9000).toString();

      const payload = {
        full_name: formData.fullName,
        phone: formattedPhone,
        district: formData.district,
        traditional_authority: formData.traditionalAuthority,
        village: formData.village,
        relationship_to_land: formData.relationshipToLand,
        additional_notes: formData.additionalNotes,
        temporary_pin: generatedPin,
        registered_by_officer: true
      };

      // TODO: Replace with actual API endpoint
      const response = await fetch('http://localhost:5000/api/auth/register-citizen', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('token')}`
        },
        body: JSON.stringify(payload)
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || 'Registration failed');
      }

      // Show success message
      showSuccess = true;
      status.set('Citizen registration submitted for administrator review.');

      // Reset form after 3 seconds
      setTimeout(() => {
        resetForm();
        showSuccess = false;
      }, 5000);

    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Unknown error occurred';
      error = errorMessage;
      status.set('Registration failed: ' + errorMessage);
    } finally {
      isLoading = false;
    }
  }

  function resetForm() {
    formData = {
      fullName: '',
      phone: '',
      district: '',
      traditionalAuthority: '',
      village: '',
      relationshipToLand: '',
      additionalNotes: ''
    };
    generatedPin = '';
    availableTAs = [];
    availableVillages = [];
  }

  function handleDistrictChange() {
    formData.traditionalAuthority = '';
    formData.village = '';
    availableTAs = traditionalAuthorities[formData.district as keyof typeof traditionalAuthorities] || [];
    availableVillages = [];
  }

  function handleTAChange() {
    formData.village = '';
    availableVillages = villages[formData.traditionalAuthority as keyof typeof villages] || [];
  }

  // Redirect to login if not authenticated
  onMount(() => {
    if (!localStorage.getItem('token')) {
      goto('/login');
      return;
    }
  });
</script>

<StaffShell role="official" active="/dashboard/register-citizen" title="Register a citizen" subtitle="Sign someone up who cannot do it on their own phone">
  <div class="register-card">
    

    {#if showSuccess}
      <div class="success-message">
        <div class="success-icon"><Check class="w-8 h-8" /></div>
        <h3>Registration Submitted for Review</h3>
        <div class="pin-display">
          <strong>Temporary PIN (share after approval):</strong> <span class="pin-number">{generatedPin}</span>
        </div>
        <p class="success-instructions">
          An administrator must review and approve the citizen's registration before the account can be used. The citizen can submit their National ID for a separate identity review after approval.
        </p>
      </div>
    {:else}
      {#if error}
        <div class="error-message">
          {error}
        </div>
      {/if}

      <form on:submit|preventDefault={handleSubmit}>
        <!-- Full Name -->
        <div class="form-group">
          <label for="fullName">Full Name</label>
          <input
            id="fullName"
            type="text"
            placeholder="Grace Banda"
            bind:value={formData.fullName}
            disabled={isLoading}
          />
          <div class="field-hint">The citizen can submit their National ID for administrator review after signing in.</div>
        </div>

        <!-- Phone Number -->
        <div class="form-group">
          <label for="phone">Phone Number</label>
          <input
            id="phone"
            type="tel"
            placeholder="265888123456 or 0888123456"
            bind:value={formData.phone}
            disabled={isLoading}
          />
          <div class="field-hint">Ask citizen to show their SIM (SIM registration requires NID)</div>
        </div>

        <!-- Village Selection -->
        <div class="form-group">
          <label>Village Location</label>
          <div class="location-selects">
            <select bind:value={formData.district} on:change={handleDistrictChange} disabled={isLoading}>
              <option value="">Select District</option>
              {#each districts as district}
                <option value={district.id}>{district.name}</option>
              {/each}
            </select>

            <select bind:value={formData.traditionalAuthority} on:change={handleTAChange} disabled={isLoading || !formData.district}>
              <option value="">Select Traditional Authority</option>
              {#each availableTAs as ta}
                <option value={ta.id}>{ta.name}</option>
              {/each}
            </select>

            <select bind:value={formData.village} disabled={isLoading || !formData.traditionalAuthority}>
              <option value="">Select Village</option>
              {#each availableVillages as village}
                <option value={village.id}>{village.name}</option>
              {/each}
            </select>
          </div>
          <div class="field-hint">Ensures citizen is registered in the correct jurisdiction</div>
        </div>

        <!-- Relationship to Land -->
        <div class="form-group">
          <label>Relationship to Land (Optional but Recommended)</label>
          <div class="radio-group">
            <label class="radio-option">
              <input type="radio" bind:group={formData.relationshipToLand} value="register_today" disabled={isLoading} />
              <span>This citizen will register land today</span>
            </label>
            <label class="radio-option">
              <input type="radio" bind:group={formData.relationshipToLand} value="followup_needed" disabled={isLoading} />
              <span>Follow-up needed for parcel verification</span>
            </label>
            <label class="radio-option">
              <input type="radio" bind:group={formData.relationshipToLand} value="no_land" disabled={isLoading} />
              <span>No land to register at this time</span>
            </label>
          </div>
        </div>

        <!-- Additional Notes -->
        <div class="form-group">
          <label for="additionalNotes">Additional Notes</label>
          <textarea
            id="additionalNotes"
            placeholder="e.g., Claims plot near mango tree in Chilomoni"
            bind:value={formData.additionalNotes}
            disabled={isLoading}
            rows="3"
          ></textarea>
        </div>

        <button type="submit" class="btn-register" disabled={isLoading}>
          {#if isLoading}
            <span class="btn-content">
              <span class="spinner"></span>
              Registering Citizen...
            </span>
          {:else}
            Register Citizen
          {/if}
        </button>
      </form>
    {/if}

    <div class="audit-notice">
      <h4><Shield class="w-5 h-5 inline" /> Security & Audit Trail</h4>
      <ul>
        <li>Full audit log: Officer ID, timestamp, and device recorded</li>
        <li>No edits allowed: Once registered, NID and name cannot be changed</li>
        <li>Images immutable: Stored with write-once policy</li>
      </ul>
    </div>
  </div>
</StaffShell>

<style>
  .register-container {
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--bg-primary);
    padding: 1rem;
  }

  .register-card {
    background: var(--surface-card);
    border-radius: 16px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.1);
    padding: 2rem;
    width: 100%;
    max-width: 600px;
    max-height: 90vh;
    overflow-y: auto;
  }

  .header-section {
    margin-bottom: 2rem;
  }

  .back-button {
    color: var(--color-primary);
    cursor: pointer;
    font-weight: 600;
    margin-bottom: 1rem;
    transition: color 0.2s;
  }

  .back-button:hover {
    color: var(--color-primary-hover);
  }

  .title-section h1 {
    font-size: 1.75rem;
    font-weight: 700;
    color: var(--color-primary);
    margin: 0.5rem 0;
  }

  .title-section p {
    color: var(--text-tertiary);
    font-weight: 600;
  }

  .form-group {
    margin-bottom: 1.5rem;
  }

  label {
    display: block;
    font-weight: 600;
    font-size: 0.875rem;
    margin-bottom: 0.5rem;
    color: var(--text-body);
  }

  input, select, textarea {
    width: 100%;
    padding: 0.875rem 1rem;
    border: 2px solid var(--border);
    border-radius: 12px;
    font-size: 1rem;
    background: var(--surface-subtle);
    transition: border-color 0.2s;
  }

  input:focus, select:focus, textarea:focus {
    outline: none;
    border-color: var(--color-primary);
    box-shadow: 0 0 0 3px rgba(0,122,61,0.15);
  }

  input:disabled, select:disabled, textarea:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }

  .field-hint {
    font-size: 0.75rem;
    color: var(--text-tertiary);
    margin-top: 0.25rem;
  }

  .location-selects {
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 0.75rem;
  }

  .radio-group {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .radio-option {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    cursor: pointer;
    padding: 0.5rem;
    border-radius: 8px;
    transition: background-color 0.2s;
  }

  .radio-option:hover {
    background: var(--surface-subtle);
  }

  .radio-option input[type="radio"] {
    width: auto;
    margin: 0;
  }

  .error-message {
    background: var(--color-error-soft);
    color: var(--color-error-text);
    padding: 0.75rem;
    border-radius: 8px;
    font-size: 0.875rem;
    margin-bottom: 1.25rem;
    border: 1px solid var(--color-error-border);
  }

  .success-message {
    background: var(--color-success-soft);
    color: var(--color-success);
    padding: 1.5rem;
    border-radius: 12px;
    text-align: center;
    margin-bottom: 1.25rem;
    border: 2px solid var(--color-success-border);
  }

  .success-icon {
    font-size: 3rem;
    margin-bottom: 1rem;
  }

  .success-message h3 {
    margin: 0 0 1rem 0;
    font-size: 1.25rem;
    color: var(--color-success);
  }

  .pin-display {
    background: var(--surface-card);
    padding: 1rem;
    border-radius: 8px;
    margin: 1rem 0;
    border: 1px solid var(--color-success-border);
  }

  .pin-number {
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--color-primary);
    letter-spacing: 0.1em;
  }

  .success-instructions {
    font-size: 0.875rem;
    margin: 0;
    opacity: 0.8;
  }

  .btn-register {
    width: 100%;
    padding: 1rem;
    background: var(--color-primary);
    color: var(--text-on-primary);
    border: none;
    border-radius: var(--radius-pill);
    font-weight: 600;
    font-size: 1rem;
    cursor: pointer;
    box-shadow: 0 4px 10px rgba(0,122,61,0.3);
    transition: all 0.2s;
    margin-top: 1rem;
  }

  .btn-register:hover:not(:disabled) {
    background: var(--color-primary-hover);
    transform: translateY(-2px);
    box-shadow: 0 6px 14px rgba(0,122,61,0.4);
  }

  .btn-register:disabled {
    opacity: 0.6;
    cursor: not-allowed;
    transform: none;
  }

  .btn-content {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
  }

  .spinner {
    width: 16px;
    height: 16px;
    border: 2px solid rgba(255,255,255,0.3);
    border-top: 2px solid var(--surface-card);
    border-radius: 50%;
    animation: spin 1s linear infinite;
  }

  @keyframes spin {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
  }

  .audit-notice {
    margin-top: 2rem;
    padding: 1rem;
    background: var(--surface-subtle);
    border-radius: 8px;
    border: 1px solid var(--border);
  }

  .audit-notice h4 {
    margin: 0 0 0.5rem 0;
    color: var(--text-body);
    font-size: 0.875rem;
  }

  .audit-notice ul {
    margin: 0;
    padding-left: 1.25rem;
    font-size: 0.75rem;
    color: var(--text-tertiary);
  }

  .audit-notice li {
    margin-bottom: 0.25rem;
  }

  /* Responsive adjustments */
  @media (max-width: 768px) {
    .register-card {
      padding: 1.5rem;
      margin: 0.5rem;
    }
    
    .location-selects {
      grid-template-columns: 1fr;
      gap: 0.5rem;
    }
    
  }

  /* Layout now comes from StaffShell */
  .register-container { margin: 0 !important; padding: 0 !important; max-width: none !important; background: none !important; min-height: 0 !important; }
</style>
