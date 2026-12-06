<script>
  import { goto } from "$app/navigation";
  import { browser } from "$app/environment";
  import { Eye, EyeOff, Phone, Lock, ArrowRight, AlertCircle } from "lucide-svelte";
  import AuthShell from "$lib/components/AuthShell.svelte";

  let phone = "";
  let password = "";
  let showPassword = false;
  let error = "";
  let isLoading = false;

  async function handleLogin() {
    error = "";

    if (!phone || !password) {
      error = "Please enter both phone number and password";
      return;
    }

    isLoading = true;

    try {
      // Corrected API endpoint with /api/ prefix
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone, password }),
      });

      const data = await response.json();

      if (response.ok && data.access_token) {
        // Save token to localStorage
        if (browser) {
          localStorage.setItem("token", data.access_token);
          localStorage.setItem("user", JSON.stringify(data.user || { phone }));
        }

        if (data.user?.must_change_password) {
          goto("/change-password");
          return;
        }

        // Redirect based on role
        const userRole = data.user?.role || "citizen";
        if (data.user && data.user.is_superuser) {
          goto("/dashboard/admin");
        } else if (userRole === "chief") {
          goto("/dashboard/chief");
        } else if (userRole === "official") {
          goto("/dashboard/official");
        } else {
          goto("/marketplace");
        }
      } else {
        error = data.error || "Login failed. Please check your credentials.";
      }
    } catch (err) {
      error = "Network error. Please try again.";
      console.error("Login error:", err);
    } finally {
      isLoading = false;
    }
  }
</script>

<svelte:head>
  <title>Sign in · LandLock</title>
</svelte:head>

<AuthShell>
  <div class="head">
    <h1>Welcome back</h1>
    <p>Sign in with the phone number you registered with.</p>
  </div>

  <form on:submit|preventDefault={handleLogin} novalidate>
    <div class="field">
      <label for="phone">Phone number</label>
      <div class="control">
        <Phone size={18} class="lead" />
        <input
          id="phone"
          type="tel"
          inputmode="tel"
          autocomplete="tel"
          placeholder="0888 123 456"
          bind:value={phone}
          disabled={isLoading}
        />
      </div>
    </div>

    <div class="field">
      <div class="field-top">
        <label for="password">Password</label>
        <a class="link" href="/reset-password" on:click|preventDefault={() => goto("/reset-password")}>Forgot password?</a>
      </div>
      <div class="control">
        <Lock size={18} class="lead" />
        <input
          id="password"
          class="has-eye"
          type={showPassword ? "text" : "password"}
          autocomplete="current-password"
          placeholder="Your password"
          bind:value={password}
          disabled={isLoading}
        />
        <button
          type="button"
          class="eye"
          on:click={() => (showPassword = !showPassword)}
          disabled={isLoading}
          aria-label={showPassword ? "Hide password" : "Show password"}
        >
          {#if showPassword}<EyeOff size={18} />{:else}<Eye size={18} />{/if}
        </button>
      </div>
    </div>

    {#if error}
      <div class="error" role="alert"><AlertCircle size={18} /> <span>{error}</span></div>
    {/if}

    <button type="submit" class="btn primary" disabled={isLoading}>
      {#if isLoading}
        <span class="spinner"></span> Signing in…
      {:else}
        Sign in <ArrowRight size={18} />
      {/if}
    </button>
  </form>

  <p class="switch">
    New to LandLock?
    <a class="link" href="/register" on:click|preventDefault={() => goto("/register")}>Create an account</a>
  </p>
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
  input {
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
  input::placeholder { color: var(--text-subtle); }
  input:focus { outline: none; background: var(--surface-card); border-color: var(--color-primary); box-shadow: 0 0 0 4px rgba(0, 122, 61, 0.12); }
  .control:focus-within > :global(svg.lead) { color: var(--color-primary); }
  input:disabled { opacity: 0.6; }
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
</style>
