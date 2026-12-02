<script>
  // Social-media style verified tick, shown next to people whose national ID
  // has been checked (users.identity_status = 'verified').
  let { size = 16, label = 'ID verified' } = $props();
</script>

<span class="verified-badge" title={label} aria-label={label} role="img" style={`--vb-size:${size}px`}>
  <svg viewBox="0 0 24 24" width={size} height={size} aria-hidden="true">
    <path fill="currentColor" d="M22.25 12c0-1.43-.88-2.67-2.19-3.34.46-1.39.2-2.9-.81-3.91s-2.52-1.27-3.91-.81C14.67 2.63 13.43 1.75 12 1.75s-2.67.88-3.33 2.19c-1.4-.46-2.91-.2-3.92.81s-1.26 2.52-.8 3.91C2.63 9.33 1.75 10.57 1.75 12s.88 2.67 2.2 3.34c-.46 1.39-.21 2.9.8 3.91s2.52 1.26 3.91.81c.67 1.31 1.91 2.19 3.34 2.19s2.68-.88 3.34-2.19c1.39.45 2.9.2 3.91-.81s1.27-2.52.81-3.91c1.31-.67 2.19-1.91 2.19-3.34z" />
    <path fill="#fff" d="M10.54 16.2 6.8 12.46l1.41-1.42 2.26 2.26 4.8-5.23 1.47 1.36-6.2 6.77z" />
  </svg>
</span>

<style>
  .verified-badge { display: inline-flex; align-items: center; justify-content: center; color: var(--color-verified-badge); flex-shrink: 0; line-height: 0; vertical-align: middle; }
</style>
