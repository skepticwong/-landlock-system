<script lang="ts">
  import { onMount, tick } from "svelte";
  import { browser } from "$app/environment";
  import { page } from "$app/stores";
  import { goto } from "$app/navigation";
  import {
    ArrowLeft,
    MapPin,
    Calendar,
    User,
    Shield,
    Check,
    X,
    FileText,
    Image,
    Ruler,
  } from "lucide-svelte";
  import StaffShell from "$lib/components/StaffShell.svelte";
  import { showToast, confirmDialog } from "$lib/notify";

  const API = "http://localhost:5000";
  let claim: any = null;
  let loading = true;
  let error = "";
  let map: any;

  function authHeaders() {
    return { Authorization: `Bearer ${localStorage.getItem("token")}` };
  }

  async function fetchClaimDetails() {
    try {
      const response = await fetch(
        `${API}/api/official/caseload/${$page.params.id}`,
        {
          headers: authHeaders(),
        },
      );
      const data = await response.json();
      if (!response.ok)
        throw new Error(data.error || "Could not load claim details");
      claim = data;
      loading = false;
      await renderMap();
    } catch (err) {
      error =
        err instanceof Error ? err.message : "Failed to fetch claim details";
      loading = false;
    }
  }

  async function renderMap() {
    if (!browser || !claim?.points?.length) return;
    await tick();
    const mapElement = document.getElementById("claim-map");
    if (!mapElement) return;
    const leaflet = await import("leaflet");
    const L = leaflet.default || leaflet;
    if (map) map.remove();
    map = L.map(mapElement, { scrollWheelZoom: false });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    const coordinates = claim.points.map((point: any) => [
      Number(point.lat),
      Number(point.lng),
    ]);
    const polygon = L.polygon(coordinates, {
      color: "#007A3D",
      weight: 3,
      fillOpacity: 0.25,
    }).addTo(map);
    polygon.bindPopup(claim.plot_name || "Claimed boundary");
    map.fitBounds(polygon.getBounds(), { padding: [20, 20] });
  }

  async function decide(action: "approve" | "reject") {
    if (!(await confirmDialog(`Are you sure you want to ${action} this claim?`, {
      title: action === "approve" ? "Approve claim" : "Reject claim",
      confirmText: action === "approve" ? "Approve" : "Reject",
      danger: action === "reject",
    }))) return;

    try {
      const response = await fetch(
        `${API}/api/official/caseload/${claim.id}/approve`,
        {
          method: "POST",
          headers: { ...authHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ action }),
        },
      );

      if (response.ok) {
        showToast(
          "success",
          `Claim ${action === "approve" ? "approved" : "rejected"} successfully`,
        );
        await fetchClaimDetails();
      } else {
        showToast("error", `Failed to ${action} claim`);
      }
    } catch (err) {
      console.error(`Error ${action} claim:`, err);
      showToast("error", `Failed to ${action} claim`);
    }
  }

  const approveClaim = () => decide("approve");
  const rejectClaim = () => decide("reject");

  function goBack() {
    goto("/dashboard/official/caseload");
  }

  function formatDate(dateString: string): string {
    if (!dateString) return "N/A";
    return new Date(dateString).toLocaleDateString("en-US", {
      year: "numeric",
      month: "long",
      day: "numeric",
    });
  }

  function getStatusColor(status: string): string {
    switch (status) {
      case "approved":
        return "#16a34a";
      case "rejected":
        return "#dc2626";
      case "pending":
        return "#f59e0b";
      default:
        return "#6b7280";
    }
  }

  function mediaUrl(path: string) {
    return path?.startsWith("/uploads/")
      ? `${API}${path}`
      : `${API}/uploads/${path}`;
  }

  async function setAuthorityVerified(verified: boolean) {
    try {
      const res = await fetch(
        `${API}/api/official/caseload/${claim.id}/verify-authority`,
        {
          method: "POST",
          headers: { ...authHeaders(), "Content-Type": "application/json" },
          body: JSON.stringify({ verified }),
        },
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to update verification");
      claim = { ...claim, authority_verified: verified };
    } catch (err) {
      console.error("Authority verification failed:", err);
      showToast(err instanceof Error ? err.message : "Failed to update verification");
    }
  }

  onMount(() => {
    if (!browser) return undefined;
    if (!localStorage.getItem("token")) {
      goto("/login");
      return undefined;
    }
    fetchClaimDetails();
    return () => map?.remove();
  });
</script>

<svelte:head>
  <title>{claim?.plot_name || "Claim Details"} - LandLock Official</title>
  <link
    rel="stylesheet"
    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
  />
</svelte:head>

<StaffShell role="official" active="/dashboard/official/caseload" backHref="/dashboard/official/caseload" backLabel="Caseload" title={claim?.plot_name || (loading ? 'Loading claim…' : 'Claim details')}>

<main class="main-content">

  {#if loading}
    <div class="loading-state"><p>Loading complete claim details...</p></div>
  {:else if error}
    <div class="error-state"><p>{error}</p></div>
  {:else if claim}
    <div class="claim-details-container">
      <!-- Claim Header -->
      <div class="claim-header">
        <div class="header-left">
          <div
            class="status-badge"
            style="background-color: {getStatusColor(claim.status)}"
          >
            {(claim.status || "pending").charAt(0).toUpperCase() +
              (claim.status || "").slice(1)}
          </div>
          <h1>{claim.plot_name || "Claim Details"}</h1>
          <div class="parcel-id">
            MLW-{claim.id} &middot; Submitted {formatDate(claim.created_at)}
          </div>
        </div>

        {#if claim.status === "pending"}
          <div class="actions-section">
            {#if claim.reviewed}
              <button class="btn btn-approve" onclick={approveClaim}>
                <Check size={18} /><span>Approve Claim</span>
              </button>
              <button class="btn btn-reject" onclick={rejectClaim}>
                <X size={18} /><span>Reject Claim</span>
              </button>
            {:else}
              <p class="review-required">
                Review the documents, boundary map and claim details below, then
                approve or reject. Decisions cannot be made without opening the claim.
              </p>
            {/if}
          </div>
        {/if}
      </div>

      <!-- Map -->
      <article class="panel wide">
        <div class="section-header">
          <MapPin size={20} />
          <h3>Boundary Map</h3>
        </div>
        {#if claim.points?.length}
          <div id="claim-map"></div>
          <div class="points-list">
            {#each claim.points as point, i}
              <div class="point-item">
                <span class="point-number">{i + 1}</span>
                <span class="point-coords"
                  >Lat: {Number(point.lat).toFixed(6)}, Lng: {Number(
                    point.lng,
                  ).toFixed(6)}</span
                >
              </div>
            {/each}
          </div>
        {:else}
          <p class="empty">No map boundary was submitted for this claim.</p>
        {/if}
      </article>

      <!-- Claimant -->
      <div class="claim-info-grid">
        <article class="panel">
          <div class="section-header">
            <User size={20} />
            <h3>Claimant Information</h3>
          </div>
          <dl>
            <dt>Name</dt>
            <dd>
              {claim.owner?.full_name || claim.claimant || "Not recorded"}
            </dd>
            <dt>Phone</dt>
            <dd>{claim.owner?.phone || claim.owner_phone || "Not recorded"}</dd>
            <dt>Email</dt>
            <dd>{claim.owner?.email || "Not recorded"}</dd>
          </dl>
        </article>

        <article class="panel">
          <div class="section-header">
            <Ruler size={20} />
            <h3>Plot Size & Location</h3>
          </div>
          <dl>
            <dt>Estimated size</dt>
            <dd>
              {claim.estimated_size || "Not recorded"}
              {claim.size_unit || ""}
            </dd>
            <dt>District</dt>
            <dd>{claim.district || "Not recorded"}</dd>
            <dt>Traditional authority</dt>
            <dd>{claim.traditional_authority || "Not recorded"}</dd>
            <dt>Village</dt>
            <dd>{claim.village || claim.location || "Not recorded"}</dd>
            <dt>Land authority</dt>
            <dd>
              {#if (claim.land_authority || "chief") === "city"}
                <span class="authority-badge city">City / Town Assembly</span>
                <small class="authority-note">Annual land tax payable via the system</small>
              {:else}
                <span class="authority-badge chief">Chief / Traditional Authority</span>
                <small class="authority-note">5% chief fee applies on sale</small>
              {/if}
            </dd>
            <dt>Land use</dt>
            <dd>{claim.land_use || "Not recorded"}</dd>
          </dl>
        </article>
      </div>

      <!-- Registration details -->
      <article class="panel wide">
        <div class="section-header">
          <FileText size={20} />
          <h3>Registration Details</h3>
        </div>
        <dl class="two-column">
          <div>
            <dt>Acquisition method</dt>
            <dd>{claim.acquisition_method || "Not recorded"}</dd>
          </div>
          <div>
            <dt>Landmark</dt>
            <dd>{claim.landmark_description || "Not recorded"}</dd>
          </div>
          <div>
            <dt>Map boundary</dt>
            <dd>{claim.has_map_boundary ? "Provided" : "Not provided"}</dd>
          </div>
          <div>
            <dt>Authority document</dt>
            <dd>
              {#if claim.authority_doc_name}
                {claim.authority_doc_name}
                {#if claim.authority_doc}
                  <a class="doc-link" href={mediaUrl(claim.authority_doc)} target="_blank" rel="noopener">View document</a>
                {/if}
                {#if claim.authority_verified}
                  <span class="badge verified">Verified</span>
                  <button class="verify-btn" onclick={() => setAuthorityVerified(false)}>Undo</button>
                {:else}
                  <span class="badge unverified">Awaiting verification</span>
                  <button class="verify-btn" onclick={() => setAuthorityVerified(true)}>Mark verified</button>
                {/if}
              {:else}
                Not provided
              {/if}
            </dd>
          </div>
          <div>
            <dt>Submitted</dt>
            <dd>{formatDate(claim.created_at)}</dd>
          </div>
          <div class="span">
            <dt>Description</dt>
            <dd>{claim.description || "No description provided."}</dd>
          </div>
          <div class="span">
            <dt>Witnesses</dt>
            <dd>
              {Array.isArray(claim.witnesses)
                ? claim.witnesses.join(", ") || "None recorded"
                : claim.witnesses || "None recorded"}
            </dd>
          </div>
        </dl>
      </article>

      <!-- Media -->
      <article class="panel wide">
        <div class="section-header">
          <Image size={20} />
          <h3>Photos & Videos</h3>
        </div>
        {#if claim.media?.length}
          <div class="media-grid">
            {#each claim.media as media}
              <figure>
                {#if media.media_type === "video"}
                  <video controls src={mediaUrl(media.file_path)}
                    ><track kind="captions" /></video
                  >
                {:else}
                  <img src={mediaUrl(media.file_path)} alt={media.file_name} />
                {/if}
                <figcaption>{media.file_name}</figcaption>
              </figure>
            {/each}
          </div>
        {:else}
          <p class="empty">No photos or videos were attached to this claim.</p>
        {/if}
      </article>

      <!-- Approval Information -->
      {#if claim.approved_by_name || claim.approved_at}
        <article class="panel wide">
          <div class="section-header">
            <Shield size={20} />
            <h3>Approval Information</h3>
          </div>
          <dl>
            <dt>Approved By</dt>
            <dd>{claim.approved_by_name || "N/A"}</dd>
            <dt>Approved At</dt>
            <dd>{formatDate(claim.approved_at)}</dd>
          </dl>
        </article>
      {/if}
    </div>
  {/if}
</main>
</StaffShell>

<style>
  :global(*) {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }
  :global(body) {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Roboto",
      sans-serif;
    background: var(--surface-canvas);
    color: var(--text-strong);
    line-height: 1.5;
  }

  .main-content {
    margin-left: 260px;
    max-width: 1400px;
    padding: 2rem;
    width: calc(100% - 260px);
  }

  .back-button {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.75rem 1rem;
    background: var(--surface-card);
    border: 1px solid var(--border);
    border-radius: var(--radius-pill);
    cursor: pointer;
    font-weight: 600;
    color: var(--text-tertiary);
    transition: all 0.2s;
    margin-bottom: 1.5rem;
    width: fit-content;
  }
  .back-button:hover {
    background: var(--surface-subtle);
    color: var(--text-body);
  }

  .loading-state,
  .error-state {
    text-align: center;
    padding: 4rem;
    color: var(--text-tertiary);
  }
  .error-state {
    color: var(--color-error);
  }

  .claim-details-container {
    display: flex;
    flex-direction: column;
    gap: 1.5rem;
  }

  .claim-header {
    background: var(--surface-card);
    border-radius: var(--radius-card);
    padding: 2rem;
    border: none;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    box-shadow: var(--shadow-card);
  }
  .header-left h1 {
    font-size: 1.75rem;
    font-weight: 700;
    color: var(--text-heading);
    margin: 0.5rem 0 0.25rem;
  }
  .parcel-id {
    font-size: 0.95rem;
    color: var(--text-tertiary);
    font-weight: 500;
  }
  .status-badge {
    display: inline-block;
    padding: 0.35rem 0.85rem;
    border-radius: 999px;
    color: var(--text-on-primary);
    font-weight: 700;
    font-size: 0.8rem;
    text-transform: capitalize;
  }

  .claim-info-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 1rem;
  }

  .panel {
    background: var(--surface-card);
    border-radius: var(--radius-card);
    padding: 1.5rem;
    border: none;
    box-shadow: var(--shadow-card);
  }
  .wide {
    grid-column: 1 / -1;
  }

  .section-header {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    margin-bottom: 1rem;
    padding-bottom: 0.75rem;
    border-bottom: 1px solid var(--border);
  }
  .section-header h3 {
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--text-heading);
  }

  #claim-map {
    height: 420px;
    border-radius: 10px;
    overflow: hidden;
    z-index: 0;
  }

  dl {
    display: grid;
    grid-template-columns: minmax(140px, 0.5fr) 1fr;
    gap: 0.7rem 1rem;
    margin-top: 0.5rem;
  }
  dt {
    color: var(--text-tertiary);
    font-weight: 600;
    font-size: 0.875rem;
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
    font-weight: 500;
  }
  .two-column {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .two-column div {
    display: grid;
    grid-template-columns: 160px 1fr;
    gap: 0.5rem;
  }
  .span {
    grid-column: 1 / -1;
  }

  .points-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 0.75rem;
    margin-top: 1rem;
  }
  .point-item {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.6rem 0.75rem;
    background: var(--surface-subtle);
    border-radius: 8px;
  }
  .point-number {
    width: 26px;
    height: 26px;
    background: var(--color-primary);
    color: var(--text-on-primary);
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 600;
    font-size: 0.75rem;
    flex-shrink: 0;
  }
  .point-coords {
    color: var(--text-heading);
    font-weight: 500;
    font-size: 0.85rem;
  }

  .media-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    gap: 1rem;
    margin-top: 0.5rem;
  }
  figure {
    margin: 0;
    border: none;
    border-radius: var(--radius-card);
    overflow: hidden;
    background: var(--surface-card);
    box-shadow: var(--shadow-card);
  }
  img,
  video {
    width: 100%;
    height: 220px;
    object-fit: cover;
    background: var(--surface-inverse);
    display: block;
  }
  figcaption {
    padding: 0.65rem;
    font-size: 0.8rem;
    color: var(--text-secondary);
    overflow-wrap: anywhere;
  }

  .actions-section {
    display: flex;
    gap: 1rem;
  }
  .btn {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.75rem 1.5rem;
    border-radius: var(--radius-pill);
    border: none;
    font-weight: 600;
    font-size: 0.9375rem;
    cursor: pointer;
    transition: all 0.2s;
  }
  .btn-approve {
    background: var(--color-success);
    color: var(--text-on-primary);
  }
  .btn-approve:hover {
    background: var(--color-success-text);
  }
  .btn-reject {
    background: var(--color-error);
    color: var(--text-on-primary);
  }
  .btn-reject:hover {
    background: var(--color-error-text);
  }

  .empty {
    color: var(--text-tertiary);
  }

  .authority-badge {
    display: inline-block;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 700;
    margin-right: 0.4rem;
  }
  .authority-badge.chief { background: rgba(0, 122, 61, 0.12); color: var(--color-primary); }
  .authority-badge.city { background: rgba(37, 99, 235, 0.12); color: var(--color-blue); }
  .authority-note { display: block; color: var(--text-tertiary); margin-top: 0.15rem; }

  .badge {
    display: inline-block;
    margin-left: 0.4rem;
    padding: 0.15rem 0.5rem;
    border-radius: 999px;
    font-size: 0.7rem;
    font-weight: 700;
  }
  .badge.verified { background: rgba(5, 150, 105, 0.12); color: var(--color-success); }
  .badge.unverified { background: rgba(217, 119, 6, 0.12); color: var(--color-amber); }

  .verify-btn {
    margin-left: 0.4rem;
    padding: 0.2rem 0.6rem;
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-pill);
    background: var(--surface-card);
    color: var(--text-body);
    font-size: 0.72rem;
    font-weight: 600;
    cursor: pointer;
  }
  .verify-btn:hover { background: var(--surface-sunken); }

  .review-required {
    font-size: 0.85rem;
    color: var(--color-amber-text);
    background: var(--color-amber-soft);
    border: 1px solid var(--color-amber-border);
    border-radius: 8px;
    padding: 0.6rem 0.9rem;
    margin: 0;
  }

  .doc-link {
    margin-left: 0.4rem;
    color: var(--color-blue);
    font-size: 0.8rem;
    font-weight: 600;
  }

  @media (max-width: 768px) {
    .main-content {
      margin-left: 0;
      width: 100%;
      padding: 1rem;
    }
    .claim-header {
      flex-direction: column;
      align-items: flex-start;
    }
    .claim-info-grid,
    .two-column {
      grid-template-columns: 1fr;
    }
    .wide,
    .span {
      grid-column: auto;
    }
    #claim-map {
      height: 300px;
    }
    .actions-section {
      width: 100%;
      flex-direction: column;
    }
    .btn {
      width: 100%;
      justify-content: center;
    }
  }

  /* Layout now comes from StaffShell */
  .main-content { margin: 0 !important; padding: 0 !important; max-width: none !important; background: none !important; }
</style>
