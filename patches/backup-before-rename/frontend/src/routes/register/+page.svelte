<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { status } from '$lib/store';
  import { Globe, Check, Lock, User, Phone, Mail, Eye, EyeOff, ArrowRight, ArrowLeft, AlertCircle } from 'lucide-svelte';
  import AuthShell from '$lib/components/AuthShell.svelte';
  let formData: {
    fullName: string;
    phone: string;
    email: string;
    password: string;
    confirmPassword: string;
    language: 'en' | 'ny' | 'tum';
  } = {
    fullName: '',
    phone: '',
    email: '',
    password: '',
    confirmPassword: '',
    language: 'en'
  };
  let error = '';
  let isLoading = false;
  let isOnline = true;
  let currentStep = 1;
  const stepTitles = ['Your name', 'Contact', 'Password'];
  let showPassword = false;

  // Rough strength guide: length plus mixing letters, numbers and symbols.
  $: strength = (() => {
    const p = formData.password;
    if (!p) return 0;
    let score = p.length >= 8 ? 1 : 0;
    if (p.length >= 12) score++;
    if (/[a-z]/.test(p) && /[A-Z]/.test(p)) score++;
    if (/\d/.test(p) && /[^A-Za-z0-9]/.test(p)) score++;
    return Math.max(1, score);
  })();
  const strengthLabels = ['', 'Weak', 'Okay', 'Good', 'Strong'];
  // Language options
  const languages = [
    { code: 'en', name: 'English' },
    { code: 'ny', name: 'Chichewa' },
    { code: 'tum', name: 'Tumbuka' }
  ];
  function validateForm() {
    // Full name validation
    if (!formData.fullName || formData.fullName.trim().length < 3) {
      error = 'Full name is required (no initials)';
      return false;
    }
    // Phone validation - Malawi format (starting with 0)
    if (!formData.phone || !/^0\d{9}$/.test(formData.phone.replace(/\s/g, ''))) {
      error = 'Please enter a valid Malawi phone number starting with 0';
      return false;
    }
    // Email validation
    if (!formData.email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
      error = 'Please enter a valid email address';
      return false;
    }
    if (!formData.password || formData.password.length < 8) {
      error = 'Password must be at least 8 characters';
      return false;
    }
    if (formData.password !== formData.confirmPassword) {
      error = 'Passwords do not match';
      return false;
    }
    return true;
  }

  function validateStep() {
    error = '';

    if (currentStep === 1) {
      if (!formData.fullName.trim() || formData.fullName.trim().length < 3) {
        error = 'Full name is required (no initials)';
        return false;
      }
    } else if (currentStep === 2) {
      if (!/^0\d{9}$/.test(formData.phone.replace(/\s/g, ''))) {
        error = 'Please enter a valid Malawi phone number starting with 0';
        return false;
      }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email)) {
        error = 'Please enter a valid email address';
        return false;
      }
    } else if (currentStep === 3) {
      if (formData.password.length < 8) {
        error = 'Password must be at least 8 characters';
        return false;
      }
      if (formData.password !== formData.confirmPassword) {
        error = 'Passwords do not match';
        return false;
      }
    }

    return true;
  }

  function nextStep() {
    if (!validateStep()) return;
    if (currentStep < 3) {
      currentStep += 1;
    }
  }

  function previousStep() {
    error = '';
    if (currentStep > 1) currentStep -= 1;
  }
  async function handleSubmit() {
    if (!validateForm()) {
      return;
    }
    error = '';
    isLoading = true;
    try {
      // Format phone number (remove spaces)
      const formattedPhone = formData.phone.replace(/\s/g, '');
      const payload = {
        full_name: formData.fullName,
        phone: formattedPhone,
        email: formData.email,
        password: formData.password,
        language: formData.language
      };
      const response = await fetch('http://localhost:5000/api/auth/register', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || 'Registration failed');
      }
      // Store the token and user data
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));
      
      // Update the store
      status.set('Account created! You\'re logged in.');
      
      // Redirect to dashboard
      setTimeout(() => {
        goto('/dashboard');
      }, 1500);
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Unknown error occurred';
      error = errorMessage;
      status.set('Registration failed: ' + errorMessage);
    } finally {
      isLoading = false;
    }
  }
  onMount(() => {
    isOnline = navigator.onLine;
    // Detect device language
    const browserLang = navigator.language.split('-')[0];
    if (browserLang === 'ny') formData.language = 'ny';
    else if (browserLang === 'tum') formData.language = 'tum';
    else formData.language = 'en';
  });
</script>

<svelte:head>
  <title>Create account · LandLock</title>
</svelte:head>

<AuthShell headline="Your land, protected." blurb="Create a free account to register plots, keep your documents in one place and get an SMS whenever anything changes.">
  <div class="head">
    <h1>Create your account</h1>
    <p>It takes about a minute. You can verify your ID later from your profile.</p>
  </div>

  <ol class="stepper" aria-label="Registration progress">
    {#each stepTitles as title, index}
      <li
        class:active={currentStep === index + 1}
        class:done={currentStep > index + 1}
        aria-current={currentStep === index + 1 ? 'step' : undefined}
      >
        <span class="bar"></span>
        <span class="step-name">
          {#if currentStep > index + 1}<Check size={13} />{:else}{index + 1}.{/if} {title}
        </span>
      </li>
    {/each}
  </ol>

  <form on:submit|preventDefault={handleSubmit} novalidate>
    {#if currentStep === 1}
      <div class="field">
        <label for="fullName">Full name</label>
        <div class="control">
          <User size={18} class="lead" />
          <input
            id="fullName"
            type="text"
            placeholder="Grace Banda"
            autocomplete="name"
            bind:value={formData.fullName}
            disabled={isLoading}
          />
        </div>
        <span class="hint">Use the name on your national ID, without initials.</span>
      </div>
    {/if}

    {#if currentStep === 2}
      <div class="field">
        <label for="phone">Phone number</label>
        <div class="control">
          <Phone size={18} class="lead" />
          <input
            id="phone"
            type="tel"
            inputmode="tel"
            placeholder="0888 123 456"
            autocomplete="tel"
            bind:value={formData.phone}
            disabled={isLoading}
          />
        </div>
        <span class="hint">You'll sign in with this number and get SMS alerts on it.</span>
      </div>

      <div class="field">
        <label for="email">Email address</label>
        <div class="control">
          <Mail size={18} class="lead" />
          <input
            id="email"
            type="email"
            placeholder="grace.banda@example.com"
            autocomplete="email"
            bind:value={formData.email}
            disabled={isLoading}
          />
        </div>
        <span class="hint">For account recovery and receipts.</span>
      </div>

      <div class="field">
        <label for="language">Language</label>
        <div class="control">
          <Globe size={18} class="lead" />
          <select id="language" bind:value={formData.language} disabled={isLoading}>
            {#each languages as lang}
              <option value={lang.code}>{lang.name}</option>
            {/each}
          </select>
        </div>
      </div>
    {/if}

    {#if currentStep === 3}
      <div class="field">
        <label for="password">Password</label>
        <div class="control">
          <Lock size={18} class="lead" />
          <input
            id="password"
            class="has-eye"
            type={showPassword ? 'text' : 'password'}
            autocomplete="new-password"
            placeholder="At least 8 characters"
            minlength="8"
            bind:value={formData.password}
            disabled={isLoading}
          />
          <button
            type="button"
            class="eye"
            on:click={() => (showPassword = !showPassword)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
          >
            {#if showPassword}<EyeOff size={18} />{:else}<Eye size={18} />{/if}
          </button>
        </div>
        {#if formData.password}
          <div class="strength s{strength}" aria-live="polite">
            <span class="meter"><i></i><i></i><i></i><i></i></span>
            <span>{formData.password.length < 8 ? 'Too short' : strengthLabels[strength]}</span>
          </div>
        {/if}
      </div>

      <div class="field">
        <label for="confirm-password">Confirm password</label>
        <div class="control">
          <Lock size={18} class="lead" />
          <input
            id="confirm-password"
            type={showPassword ? 'text' : 'password'}
            autocomplete="new-password"
            placeholder="Type it again"
            minlength="8"
            bind:value={formData.confirmPassword}
            disabled={isLoading}
          />
        </div>
        {#if formData.confirmPassword && formData.confirmPassword === formData.password}
          <span class="hint ok"><Check size={14} /> Passwords match</span>
        {/if}
      </div>
    {/if}

    {#if error}
      <div class="error" role="alert"><AlertCircle size={18} /> <span>{error}</span></div>
    {/if}

    <div class="actions">
      {#if currentStep > 1}
        <button type="button" class="btn ghost back" on:click={previousStep} disabled={isLoading} aria-label="Back">
          <ArrowLeft size={18} />
        </button>
      {/if}
      {#if currentStep < 3}
        <button type="button" class="btn primary grow" on:click={nextStep} disabled={isLoading}>
          Continue <ArrowRight size={18} />
        </button>
      {:else}
        <button type="submit" class="btn primary grow" disabled={isLoading}>
          {#if isLoading}
            <span class="spinner"></span> Creating account…
          {:else}
            Create account
          {/if}
        </button>
      {/if}
    </div>
  </form>

  <p class="switch">
    Already have an account?
    <a class="link" href="/login" on:click|preventDefault={() => goto('/login')}>Sign in</a>
  </p>
  <p class="secure"><Lock size={13} /> Your ID is checked by an official after sign-up, never shared publicly.</p>
</AuthShell>

<style>
  .head { margin-bottom: 28px; }
  .head h1 { font-size: 2rem; font-weight: 800; letter-spacing: -0.03em; margin: 0 0 6px; }
  .head p { margin: 0; color: var(--text-muted); font-size: 0.9375rem; }

  form { display: flex; flex-direction: column; gap: 18px; }
  .field { display: flex; flex-direction: column; gap: 6px; }
  .field-top { display: flex; justify-content: space-between; align-items: baseline; }
  label { font-weight: 600; font-size: 0.875rem; color: var(--text-body); }
  .control { position: relative; display: flex; align-items: center; }
  .control > :global(svg.lead) { position: absolute; left: 16px; color: var(--text-subtle); pointer-events: none; }
  input, select {
    width: 100%;
    height: 52px;
    border: 1.5px solid transparent;
    background: var(--surface-canvas);
    border-radius: 16px;
    padding: 0 16px 0 46px;
    font: inherit;
    font-size: 0.9375rem;
    color: var(--text-heading);
    transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
  }
  select { appearance: none; cursor: pointer; }
  input::placeholder { color: var(--text-subtle); }
  input:focus, select:focus { outline: none; background: var(--surface-card); border-color: var(--color-primary); box-shadow: 0 0 0 4px rgba(0, 122, 61, 0.12); }
  .control:focus-within > :global(svg.lead) { color: var(--color-primary); }
  input:disabled, select:disabled { opacity: 0.6; }
  .eye {
    position: absolute;
    right: 8px;
    width: 38px;
    height: 38px;
    border: none;
    border-radius: 50%;
    background: transparent;
    color: var(--text-tertiary);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
  }
  .eye:hover { background: var(--surface-card); color: var(--color-primary); }
  input.has-eye { padding-right: 52px; }
  .hint { font-size: 0.8125rem; color: var(--text-muted); }
  .link { color: var(--color-primary); font-weight: 600; text-decoration: none; font-size: 0.875rem; }
  .link:hover { text-decoration: underline; }

  .error {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    background: var(--color-danger-soft);
    color: var(--color-error-text);
    border-radius: 14px;
    padding: 12px 14px;
    font-size: 0.875rem;
    font-weight: 500;
  }

  .btn {
    height: 52px;
    border: none;
    border-radius: 999px;
    font: inherit;
    font-weight: 700;
    font-size: 1rem;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    transition: background 0.15s ease, transform 0.1s ease, opacity 0.15s ease;
  }
  .btn:active:not(:disabled) { transform: scale(0.99); }
  .btn.primary { background: var(--color-primary); color: var(--text-on-primary); box-shadow: 0 8px 20px rgba(0, 122, 61, 0.22); }
  .btn.primary:hover:not(:disabled) { background: var(--color-primary-hover); }
  .btn.ghost { background: var(--surface-canvas); color: var(--text-heading); }
  .btn.ghost:hover:not(:disabled) { background: var(--surface-hover); }
  .btn:disabled { opacity: 0.65; cursor: not-allowed; }
  .spinner {
    width: 18px;
    height: 18px;
    border: 2.5px solid rgba(255, 255, 255, 0.35);
    border-top-color: var(--surface-card);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .switch { text-align: center; margin: 24px 0 0; font-size: 0.9375rem; color: var(--text-muted); }

  .stepper { list-style: none; padding: 0; margin: 0 0 24px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .stepper li { display: flex; flex-direction: column; gap: 8px; }
  .bar { height: 6px; border-radius: 999px; background: var(--surface-canvas); transition: background 0.2s ease; }
  .stepper li.done .bar, .stepper li.active .bar { background: var(--color-primary); }
  .step-name { display: inline-flex; align-items: center; gap: 4px; font-size: 0.8125rem; font-weight: 600; color: var(--text-subtle); }
  .stepper li.active .step-name { color: var(--text-heading); }
  .stepper li.done .step-name { color: var(--color-primary); }

  .control select { padding-right: 40px; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' fill='none' stroke='%2364748b' stroke-width='2' viewBox='0 0 24 24'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 16px center; }
  .hint.ok { color: var(--color-primary); display: inline-flex; align-items: center; gap: 4px; font-weight: 600; }

  .strength { display: flex; align-items: center; gap: 10px; font-size: 0.8125rem; font-weight: 600; color: var(--text-muted); }
  .meter { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; flex: 1; }
  .meter i { height: 4px; border-radius: 999px; background: var(--surface-canvas); }
  .strength.s1 .meter i:nth-child(-n + 1) { background: var(--color-error); }
  .strength.s2 .meter i:nth-child(-n + 2) { background: var(--color-amber); }
  .strength.s3 .meter i:nth-child(-n + 3) { background: var(--color-success); }
  .strength.s4 .meter i:nth-child(-n + 4) { background: var(--color-primary); }

  .actions { display: flex; gap: 10px; margin-top: 4px; }
  .btn.grow { flex: 1; }
  .btn.back { width: 52px; flex: 0 0 52px; padding: 0; }
  .secure { display: flex; align-items: center; justify-content: center; gap: 6px; margin: 12px 0 0; font-size: 0.8125rem; color: var(--text-muted); text-align: center; }
</style>
