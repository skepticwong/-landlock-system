<script>
  // Grey placeholder shown while content loads. Pulses gently; respects
  // "reduce motion". Usage: <Skeleton width="60%" height="1rem" />
  let { width = '100%', height = '1rem', radius = '8px', circle = false, style = '' } = $props();
</script>

<span
  class="skeleton"
  aria-hidden="true"
  style="width: {circle ? height : width}; height: {height}; border-radius: {circle ? '50%' : radius}; {style}"
></span>
