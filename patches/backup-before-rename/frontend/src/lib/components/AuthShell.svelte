<script>
  // Shared frame for the sign-in and sign-up pages: the form card on the
  // left, the LandLock brand panel on the right (hidden on phones).
  import { ShieldCheck, MapPinned, MessageSquareText } from 'lucide-svelte';
  import ThemeToggle from '$lib/components/ThemeToggle.svelte';

  export let headline = 'Every plot, on record.';
  export let blurb = 'Register your land, prove who owns it, and buy or sell with the chief, a witness and the registry all on the same page.';
</script>

<div class="auth">
  <div class="dots" aria-hidden="true">{#each Array(8) as _}<i></i>{/each}</div>
  <div class="card">
  <section class="form-side">
    <div class="form-top">
      <a class="brand-mark" href="/">
        <img class="logo-light" src="/images/landlock-logo.svg" alt="" />
        <img class="logo-dark" src="/images/landlock-logo-dark.svg" alt="" />
        <span>LandLock</span>
      </a>
      <ThemeToggle size={38} />
    </div>

    <div class="form-wrap">
      <slot />
    </div>

    <p class="legal">Government of Malawi land registry · Secure by design</p>
  </section>

  <aside class="brand-side" aria-hidden="true">
    <svg class="contours" viewBox="0 0 600 800" preserveAspectRatio="xMidYMid slice">
      {#each Array(9) as _, i}
        <path
          d={`M -50 ${120 + i * 70} C 120 ${60 + i * 70}, 260 ${210 + i * 70}, 420 ${130 + i * 70} S 640 ${90 + i * 70}, 700 ${160 + i * 70}`}
        />
      {/each}
    </svg>
    <div class="flag" aria-hidden="true"><i></i><i></i><i></i></div>

    <div class="brand-content">
      <div class="seal">
        <img src="/images/landlock-logo.svg" alt="" />
      </div>
      <h2>{headline}</h2>
      <p>{blurb}</p>

      <div class="tiles">
        <div class="tile">
          <span class="tile-icon"><ShieldCheck size={20} /></span>
          <div>
            <strong>Registry verified</strong>
            <small>Officials and chiefs approve every claim</small>
          </div>
        </div>
        <div class="tile">
          <span class="tile-icon"><MapPinned size={20} /></span>
          <div>
            <strong>Mapped boundaries</strong>
            <small>See exactly where a plot starts and ends</small>
          </div>
        </div>
        <div class="tile">
          <span class="tile-icon"><MessageSquareText size={20} /></span>
          <div>
            <strong>SMS alerts</strong>
            <small>English, Chichewa and Tumbuka</small>
          </div>
        </div>
      </div>
    </div>
  </aside>
  </div>
</div>

<style>
  /* A centred card on a split backdrop: canvas on the left, soft green on
     the right, so the page never stretches edge to edge on wide screens. */
  .auth {
    position: relative;
    min-height: 100vh;
    min-height: 100dvh;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 40px 24px;
    background: linear-gradient(90deg, var(--surface-canvas) 50%, var(--surface-brand-tint) 50%);
    color: var(--text-heading);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    overflow: hidden;
  }
  .auth :global(*) { box-sizing: border-box; }

  .dots {
    position: absolute;
    top: 28px;
    left: 28px;
    display: grid;
    grid-template-columns: repeat(3, 28px);
    gap: 18px;
  }
  .dots i { width: 28px; height: 28px; border-radius: 50%; background: var(--flag-green); opacity: 0.9; }
  .dots i:nth-child(3n + 2) { background: var(--flag-red); opacity: 0.85; }
  .dots i:nth-child(8) { background: var(--flag-black); }

  .card {
    position: relative;
    width: 100%;
    max-width: 960px;
    min-height: 696px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    background: var(--surface-card);
    border-radius: 28px;
    border: 3px solid var(--color-primary-hover);
    overflow: hidden;
    box-shadow: 0 30px 60px -20px rgba(0, 66, 33, 0.35);
  }

  /* ── Form side ── */
  .form-side {
    display: flex;
    flex-direction: column;
    padding: 28px 40px 22px;
  }
  .form-top { display: flex; align-items: center; justify-content: space-between; }
  .form-top :global(.theme-toggle) { background: var(--surface-sunken); }
  .brand-mark {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    text-decoration: none;
    color: var(--text-heading);
    font-weight: 800;
    font-size: 1.0625rem;
    letter-spacing: -0.01em;
    align-self: flex-start;
  }
  .brand-mark img { width: 30px; height: 30px; }
  .form-wrap {
    flex: 1;
    width: 100%;
    max-width: 380px;
    margin: 0 auto;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 24px 0;
  }
  .legal { text-align: center; font-size: 0.75rem; color: var(--text-muted); margin: 0; }

  /* ── Brand side ── */
  .brand-side {
    --brand-g1: var(--auth-brand-1, #0b8a47);
    --brand-g2: var(--auth-brand-2, #007a3d);
    --brand-g3: var(--auth-brand-3, #00562b);
    position: relative;
    overflow: hidden;
    background:
      radial-gradient(120% 80% at 100% 0%, rgba(255, 255, 255, 0.14), transparent 60%),
      linear-gradient(160deg, var(--brand-g1) 0%, var(--brand-g2) 45%, var(--brand-g3) 100%);
    color: var(--text-on-primary);
    display: flex;
    align-items: center;
    padding: 40px 36px;
  }
  .contours { position: absolute; inset: 0; width: 100%; height: 100%; }
  .contours path { fill: none; stroke: rgba(255, 255, 255, 0.09); stroke-width: 1.5; }
  .flag { position: absolute; top: 0; left: 0; right: 0; display: flex; height: 6px; }
  .flag i { flex: 1; }
  .flag i:nth-child(1) { background: var(--flag-black); }
  .flag i:nth-child(2) { background: var(--flag-red); }
  .flag i:nth-child(3) { background: var(--flag-green); }

  .brand-content { position: relative; }
  .seal {
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: rgba(255, 255, 255, 0.95);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.15);
    margin-bottom: 20px;
  }
  .seal img { width: 48px; height: 48px; }
  .brand-content h2 { font-size: 2rem; line-height: 1.1; font-weight: 800; letter-spacing: -0.03em; margin: 0 0 10px; }
  .brand-content p { margin: 0 0 24px; font-size: 0.9375rem; line-height: 1.55; color: rgba(255, 255, 255, 0.85); }

  .tiles { display: flex; flex-direction: column; gap: 8px; }
  .tile {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px 12px;
    border-radius: 16px;
    background: rgba(255, 255, 255, 0.1);
    border: 1px solid rgba(255, 255, 255, 0.12);
  }
  .tile-icon {
    flex: 0 0 34px;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: var(--surface-card);
    color: var(--color-primary);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .tile strong { display: block; font-size: 0.875rem; }
  .tile small { display: block; font-size: 0.75rem; color: rgba(255, 255, 255, 0.75); }

  @media (max-width: 860px) {
    .auth { padding: 0; background: var(--surface-card); align-items: stretch; }
    .dots { display: none; }
    .card { grid-template-columns: 1fr; max-width: none; border: none; border-radius: 0; box-shadow: none; min-height: 100dvh; }
    .brand-side { display: none; }
    .form-side { position: relative; padding: 26px 20px 16px; }
    .form-side::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 6px; background: linear-gradient(90deg, var(--flag-black) 0 33.3%, var(--flag-red) 33.3% 66.6%, var(--flag-green) 66.6%); }
    .form-wrap { padding: 24px 0; justify-content: flex-start; max-width: 420px; }
  }
</style>
