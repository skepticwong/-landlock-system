<script lang="ts">
  import { onMount, onDestroy, tick } from 'svelte';
  import { goto } from '$app/navigation';
  import { browser } from '$app/environment';
  import { Shield, FileText, DollarSign, RefreshCw, MapPin, Paperclip, Check, User, ClipboardList, Camera, Upload, Map as MapIcon, X, Undo2 } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import {
    calculatePolygonArea, formatArea, loadDistrictBoundaries, loadAreaBoundaries,
    detectLocation, districtLabel, traditionalAuthoritiesIn
  } from '$lib/geo';
  import { showToast } from '$lib/notify';

  // Step management
  let currentStep = 1;
  const totalSteps = 5;
  const stepNames = ['Start', 'Location', 'Details', 'Review', 'Done'];
  
  // Map state
  let showMapSection = false;
  let mapInstance: any = null;
  let mapPoints: any[] = [];
  let autoArea: number | null = null;
  let autoDistrict: string | null = null;

  // The boundary map opens in a large pop-up so there is room to work.
  let L: any = null;
  let drawLayer: any = null;

  function redrawBoundary() {
    if (!mapInstance || !L) return;
    if (!drawLayer) drawLayer = L.layerGroup().addTo(mapInstance);
    drawLayer.clearLayers();
    const latlngs = mapPoints.map((p) => [p.lat, p.lng]);
    if (latlngs.length >= 3) {
      L.polygon(latlngs, { color: '#22c55e', weight: 3, fillColor: '#22c55e', fillOpacity: 0.2, interactive: false }).addTo(drawLayer);
    } else if (latlngs.length === 2) {
      L.polyline(latlngs, { color: '#22c55e', weight: 3, dashArray: '6, 6', interactive: false }).addTo(drawLayer);
    }
    latlngs.forEach((ll, i) => {
      L.circleMarker(ll, { radius: 6, color: '#ffffff', weight: 2, fillColor: i === 0 ? '#007a3d' : '#22c55e', fillOpacity: 1, interactive: false }).addTo(drawLayer);
    });
  }

  async function openMap() {
    showMapSection = true;
    if (browser) document.body.style.overflow = 'hidden';
    await tick();
    const mapEl = document.getElementById('boundary-map');
    if (!mapEl) return;
    try {
      loadDistrictBoundaries(); // pre-fetch for instant district detection
      const mapModule = await import('$lib/map');
      const leaflet: any = await import('leaflet');
      L = leaflet.default || leaflet;
      mapInstance = await mapModule.initMap(mapEl, (e: any) => {
        mapPoints = [...mapPoints, e.latlng];
        redrawBoundary();
        updateAutoInfo();
      });
      if (mapPoints.length) {
        redrawBoundary();
        mapInstance.fitBounds(L.latLngBounds(mapPoints.map((p) => [p.lat, p.lng])), { padding: [60, 60], maxZoom: 18 });
      }
      setTimeout(() => mapInstance && mapInstance.invalidateSize(), 200);
    } catch (err) {
      console.error('Failed to init map', err);
    }
  }

  function closeMap() {
    showMapSection = false;
    if (browser) document.body.style.overflow = '';
    if (mapInstance) mapInstance.remove();
    mapInstance = null;
    drawLayer = null;
  }

  function undoLastPoint() {
    mapPoints = mapPoints.slice(0, -1);
    if (mapPoints.length < 3) formData.hasMapBoundary = false;
    redrawBoundary();
    updateAutoInfo();
  }

  onDestroy(() => { if (browser) document.body.style.overflow = ''; });

  function onMapKey(e: KeyboardEvent) {
    if (showMapSection && e.key === 'Escape') closeMap();
  }

  function updateAutoInfo() {
    // Auto-calculate area in m² from the plotted boundary
    if (mapPoints.length >= 3) {
      autoArea = calculatePolygonArea(mapPoints);
      if (autoArea > 0) {
        formData.estimatedSize = autoArea.toFixed(1);
        formData.sizeUnit = 'sqmeters';
      }
    } else {
      autoArea = null;
    }
    // Auto-fill district, TA and village from where the boundary is
    clearTimeout(detectTimer);
    if (mapPoints.length >= 1) {
      const centroid = {
        lat: mapPoints.reduce((s, p) => s + p.lat, 0) / mapPoints.length,
        lng: mapPoints.reduce((s, p) => s + p.lng, 0) / mapPoints.length
      };
      // Wait for the user to pause between clicks, so we look up once.
      detectTimer = setTimeout(() => fillLocationFrom(centroid), 600);
    } else {
      autoDistrict = null;
    }
  }

  // Which location fields were filled from the map (and so may be replaced
  // when the boundary moves). Anything the user picked themselves is kept.
  let autoFilled = { district: false, traditionalAuthority: false, village: false };
  let villageFromOsm = false;
  let detecting = false;
  let detectTimer: any = null;
  let detectRun = 0;

  async function fillLocationFrom(centroid: { lat: number; lng: number }) {
    const run = ++detectRun;
    detecting = true;
    try {
      const found = await detectLocation(centroid);
      if (run !== detectRun) return; // a newer click superseded this lookup
      autoDistrict = found.district;
      const apply = (field: 'district' | 'traditionalAuthority' | 'village', value: string | null) => {
        if (!value) return;
        if (!formData[field] || autoFilled[field]) {
          formData[field] = value;
          autoFilled[field] = true;
        }
      };
      apply('district', found.district);
      apply('traditionalAuthority', found.ta);
      apply('village', found.village);
      if (autoFilled.village) villageFromOsm = found.villageSource === 'osm';
      autoFilled = autoFilled;
    } finally {
      if (run === detectRun) detecting = false;
    }
  }

  // A manual change means the field is the user's choice from now on.
  function chose(field: 'district' | 'traditionalAuthority' | 'village') {
    autoFilled[field] = false;
    autoFilled = autoFilled;
    if (field === 'village') villageFromOsm = false;
  }

  // Options always include the current value, so an auto-filled name that
  // isn't in the default list still shows in the dropdown.
  function withValue(list: string[], value: string) {
    return value && !list.includes(value) ? [value, ...list] : list;
  }
  let taByDistrict: string[] = [];
  $: traditionalAuthoritiesIn(formData.district).then((list) => (taByDistrict = list)).catch(() => {});
  $: districtOptions = withValue(districts, formData.district);
  $: taOptions = withValue(taByDistrict.length ? taByDistrict : traditionalAuthorities, formData.traditionalAuthority);

  function clearMapPoints() {
    mapPoints = [];
    redrawBoundary();
    formData.hasMapBoundary = false;
    updateAutoInfo();
  }

  function confirmBoundary() {
    if (mapPoints.length < 3) {
      showToast('error', 'Please plot at least 3 boundary points on the map to define the boundary.');
      return;
    }

    formData.hasMapBoundary = true;
    formData.mapBoundary = mapPoints;

    // Auto-calculate area (m²) and auto-detect district from the boundary
    updateAutoInfo();
    closeMap();
  }

  // Form data
  let formData = {
    // Step 2: Location
    district: '',
    traditionalAuthority: '',
    village: '',
    landmarkDescription: '',
    boundaryPhotos: [] as File[],
    landAuthority: 'chief' as 'chief' | 'city',
    witnesses: [''],
    hasMapBoundary: false,
    mapBoundary: null as any,
    
    // Step 3: Land Details
    landUse: '',
    acquisitionMethod: '',
    estimatedSize: '',
    sizeUnit: 'meters', // meters, sqmeters, acres, hectares
    
    // Step 4: Confirmation
    confirmed: false
  };

  // UI state
  let isOnline = true;
  let isSubmitting = false;
  let submissionStatus: 'idle' | 'success' | 'offline' = 'idle';
  let tempId = '';
  let currentUser: any = null;

  // Districts and authorities (real data from backend)
  let districts = ['Lilongwe', 'Blantyre', 'Mzuzu', 'Zomba', 'Kasungu', 'Mangochi', 'Salima', 'Dedza', 'Ntcheu', 'Mwanza'];
  let traditionalAuthorities = ['Chief Mwase', 'Chief Bvumbwe', 'Chief Kuntaja', 'Chief Nkhoma', 'Chief Chapola', 'Chief Mbelwa', 'Chief Chikuse'];
  let villages = ['Chilomoni', 'Area 25', 'Kawale', 'Mchenga', 'Njewa', 'Area 18', 'Area 43', 'Biwi', 'Lilongwe City Centre'];

  async function fetchCurrentUser() {
    try {
      const token = localStorage.getItem('token');
      const response = await fetch('http://localhost:5000/api/user/me', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        currentUser = await response.json();
      }
    } catch (error) {
      console.error('Failed to fetch user:', error);
    }
  }

  async function fetchDropdownData() {
    try {
      const [districtsRes, authoritiesRes, villagesRes] = await Promise.all([
        fetch('http://localhost:5000/api/districts'),
        fetch('http://localhost:5000/api/traditional-authorities'),
        fetch('http://localhost:5000/api/villages')
      ]);

      if (districtsRes.ok) {
        const dData = await districtsRes.json();
        if (dData && dData.length > 0) districts = dData;
      }
      if (authoritiesRes.ok) {
        const aData = await authoritiesRes.json();
        if (aData && aData.length > 0) traditionalAuthorities = aData;
      }
      if (villagesRes.ok) {
        const vData = await villagesRes.json();
        if (vData && vData.length > 0) villages = vData;
      }
      // Prefer the full list of districts we have boundaries for.
      const boundaries = await loadDistrictBoundaries();
      const names = Object.keys(boundaries || {}).map(districtLabel).sort();
      if (names.length) districts = names;
      // Village suggestions: named areas with drawn boundaries.
      const areas = await loadAreaBoundaries();
      const areaVillages = (areas || [])
        .filter((a: any) => !a.area_type || a.area_type === 'village')
        .map((a: any) => a.area_name);
      villages = [...new Set([...villages, ...areaVillages])].sort();
    } catch (error) {
      console.error('Failed to fetch dropdown data:', error);
    }
  }

  onMount(() => {
    if (!browser) return;
    
    isOnline = navigator.onLine;
    
    // Check authentication
    if (!localStorage.getItem('token')) {
      goto('/login');
      return;
    }

    // Listen for online/offline changes
    window.addEventListener('online', () => isOnline = true);
    window.addEventListener('offline', () => isOnline = false);

    // Fetch real dropdown data
    fetchCurrentUser();
    fetchDropdownData();
  });

  function nextStep() {
    currentStep = Math.min(currentStep + 1, totalSteps);
  }

  function prevStep() {
    if (currentStep > 1) {
      currentStep--;
    }
  }

  function goToStep(step: number) {
    if (step >= 1 && step <= totalSteps) {
      currentStep = step;
    }
  }

  function addWitness() {
    formData.witnesses.push('');
  }

  function removeWitness(index: number) {
    if (formData.witnesses.length > 1) {
      formData.witnesses.splice(index, 1);
    }
  }

  function handlePhotoUpload(event: Event) {
    const input = event.target as HTMLInputElement;
    if (input.files) {
      formData.boundaryPhotos = Array.from(input.files);
    }
  }

  let authorityDocFile: File | null = null;

  function handleAuthorityDoc(event: Event) {
    const input = event.target as HTMLInputElement;
    authorityDocFile = input.files?.[0] ?? null;
  }

  async function submitRegistration() {
    isSubmitting = true;

    try {
      const token = localStorage.getItem('token');
      
      // Check if user is logged in
      if (!token) {
        showToast('error', 'You must be logged in to submit a land registration. Please log in and try again.');
        goto('/login');
        return;
      }

      // Proof document is mandatory whichever authority controls the land
      if (!authorityDocFile) {
        isSubmitting = false;
        showToast('error', formData.landAuthority === 'city'
          ? 'Please attach the lease or occupancy certificate proving the land is under the City/Town Assembly.'
          : "Please attach the chief's consent letter proving the land is under the Traditional Authority.");
        return;
      }

      const payload = {
        district: formData.district,
        traditional_authority: formData.traditionalAuthority,
        village: formData.village,
        landmark_description: formData.landmarkDescription,
        witnesses: formData.witnesses.filter(w => w),
        land_use: formData.landUse,
        acquisition_method: formData.acquisitionMethod,
        estimated_size: formData.estimatedSize,
        size_unit: formData.sizeUnit,
        has_map_boundary: formData.hasMapBoundary,
        map_boundary: formData.mapBoundary,
        land_authority: formData.landAuthority,
        authority_doc_name: authorityDocFile.name,
        authority_doc_type: authorityDocFile.type || 'application/octet-stream'
      };

      const boundaryPhotos = await Promise.all(
        formData.boundaryPhotos.map((file: File) => new Promise((resolve) => {
          const reader = new FileReader();
          reader.onload = () => resolve({ name: file.name, data_url: reader.result });
          reader.readAsDataURL(file);
        }))
      );
      Object.assign(payload, { boundary_photos: boundaryPhotos });

      // Attach the actual proof document as base64 so officials can view it
      const docFile: File = authorityDocFile;
      const authorityDocData = await new Promise((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve({ name: docFile.name, data_url: reader.result });
        reader.readAsDataURL(docFile);
      });
      Object.assign(payload, { authority_doc_data: authorityDocData });

      if (isOnline) {
        const response = await fetch('http://localhost:5000/api/land-registration', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          },
          body: JSON.stringify(payload)
        });

        if (response.status === 401) {
          // Token expired or invalid - clear and redirect to login
          localStorage.removeItem('token');
          localStorage.removeItem('user');
          showToast('error', 'Your session has expired. Please log in again.');
          goto('/login');
          return;
        }

        if (response.ok) {
          const data = await response.json();
          tempId = data.temp_id || `MLW-${data.id}`;
          submissionStatus = 'success';
        } else {
          const errorData = await response.json().catch(() => ({ error: 'Unknown error' }));
          throw new Error(errorData.error || 'Submission failed');
        }
      } else {
        // Save offline to localStorage
        const offlineSubmissions = JSON.parse(localStorage.getItem('offlineSubmissions') || '[]');
        tempId = `OFFLINE-${Date.now()}`;
        offlineSubmissions.push({ ...payload, tempId, timestamp: new Date().toISOString() });
        localStorage.setItem('offlineSubmissions', JSON.stringify(offlineSubmissions));
        submissionStatus = 'offline';
      }

      currentStep = 5; // Go to confirmation step
    } catch (error) {
      console.error('Submission failed:', error);
      showToast('error', 'Failed to submit registration. Please try again.');
    } finally {
      isSubmitting = false;
    }
  }

  function backToDashboard() {
    goto('/dashboard');
  }

  function handleLogout() {
    if (browser) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      goto('/login');
    }
  }

  // Step validation - simplified to avoid CSP issues
  function isStepValid(step: number): boolean {
    switch (step) {
      case 1:
        return true; // Always valid
      case 2:
        return !!(formData.district && formData.village && formData.landmarkDescription && formData.landmarkDescription.trim());
      case 3:
        return !!(formData.landUse && formData.acquisitionMethod);
      case 4:
        return !!formData.confirmed;
      case 5:
        return true; // Confirmation step
      default:
        return false;
    }
  }

  function getStepTitle(step: number): string {
    const titles = {
      1: 'New Land Registration',
      2: 'Define Your Boundary',
      3: 'Land Details',
      4: 'Review & Submit',
      5: 'Confirmation'
    }
    return (titles as Record<number, string>)[step] || '';
  }

  function getStepSubtitle(step: number): string {
    const subtitles = {
      1: 'Official land registration for secure rights and protection.',
      2: 'Describe your land. You can use words, a map, or both.',
      3: 'Tell us about how you use and acquired this land.',
      4: 'Review your information before submitting.',
      5: 'Your land claim has been created successfully.'
    };
    return (subtitles as Record<number, string>)[step] || '';
  }
</script>

<svelte:head>
  <title>Register Land - LandLock</title>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</svelte:head>

<div class="register-land">
  <Navbar userType="citizen" activeLink="/register-land" userName={currentUser?.full_name || 'User'} />

  <!-- Main Content -->
  <main class="main-content">
    <!-- Progress Bar -->
    <div class="progress-container">
      <div class="progress-bar">
        {#each Array(totalSteps) as _, i}
          <!-- svelte-ignore a11y-click-events-have-key-events -->
          <!-- svelte-ignore a11y-no-static-element-interactions -->
          <div 
            class="progress-step" 
            class:active={currentStep === i + 1}
            class:completed={currentStep > i + 1}
            onclick={() => goToStep(i + 1)}
            style="cursor: pointer;"
          >
            <div class="step-number">{#if currentStep > i + 1}<Check size={16} />{:else}{i + 1}{/if}</div>
            <div class="step-label">{stepNames[i]}</div>
          </div>
        {/each}
      </div>
    </div>

    <!-- Step Content -->
    <div class="step-container">
      <div class="step-header">
        <h1>{getStepTitle(currentStep)}</h1>
        <p class="step-subtitle">{getStepSubtitle(currentStep)}</p>
      </div>

      <!-- Step 1: Start -->
      {#if currentStep === 1}
        <div class="step-content">
          <div class="welcome-card">
            <div class="welcome-icon">
              <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
                <circle cx="32" cy="32" r="32" fill="var(--color-primary)"/>
                <path d="M32 16L40 24H36V36H28V24H24L32 16Z" fill="white"/>
              </svg>
            </div>
            <h2>Transform Your Land Rights</h2>
            <p>Registering your land provides legal protection, prevents disputes, and enables you to access financial opportunities.</p>
            
            <div class="benefits-grid">
              <div class="benefit-item">
                <div class="benefit-icon"><Shield size={24} /></div>
                <div class="benefit-text">Legal Protection</div>
              </div>
              <div class="benefit-item">
                <div class="benefit-icon"><FileText size={24} /></div>
                <div class="benefit-text">Official Certificate</div>
              </div>
              <div class="benefit-item">
                <div class="benefit-icon"><DollarSign size={24} /></div>
                <div class="benefit-text">Access to Loans</div>
              </div>
              <div class="benefit-item">
                <div class="benefit-icon"><RefreshCw size={24} /></div>
                <div class="benefit-text">Easy Transfer</div>
              </div>
            </div>

            <div class="step-actions">
              <button class="btn btn-primary btn-lg" onclick={() => currentStep = 2}>
                Continue
                <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                  <path fill-rule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clip-rule="evenodd"/>
                </svg>
              </button>
            </div>
          </div>
        </div>
      {/if}

      <!-- Step 2: Define Boundary -->
      {#if currentStep === 2}
        <div class="step-content">
          <div class="form-sections">
            <!-- Option A: Describe Location -->
            <div class="form-section">
              <h3><MapPin size={20} /> Describe Location</h3>
              {#if isOnline}
                <p class="section-description">Pick from the lists, or draw your boundary on the map below and we'll fill these in for you.</p>
              {/if}
              
              <div class="form-grid">
                <div class="form-group">
                  <label class="form-label" for="district">District {#if autoFilled.district}<span class="auto-tag">From map</span>{/if}</label>
                  <select id="district" class="form-select" bind:value={formData.district} onchange={() => chose('district')}>
                    <option value="">Select district</option>
                    {#each districtOptions as district}
                      <option value={district}>{district}</option>
                    {/each}
                  </select>
                </div>

                <div class="form-group">
                  <label class="form-label" for="ta">Traditional Authority {#if autoFilled.traditionalAuthority}<span class="auto-tag">From map</span>{/if}</label>
                  <select id="ta" class="form-select" bind:value={formData.traditionalAuthority} onchange={() => chose('traditionalAuthority')}>
                    <option value="">Select authority</option>
                    {#each taOptions as authority}
                      <option value={authority}>{authority}</option>
                    {/each}
                  </select>
                </div>

                <div class="form-group">
                  <label class="form-label" for="village">Village {#if autoFilled.village}<span class="auto-tag">{villageFromOsm ? 'From map, please check' : 'From map'}</span>{/if}</label>
                  <input
                    id="village"
                    class="form-input"
                    list="village-options"
                    placeholder="Type or pick a village"
                    bind:value={formData.village}
                    oninput={() => chose('village')}
                  />
                  <datalist id="village-options">
                    {#each villages as village}
                      <option value={village}></option>
                    {/each}
                  </datalist>
                </div>
              </div>

              <div class="form-group">
                <label class="form-label">Landmark Description</label>
                <textarea 
                  class="form-textarea" 
                  bind:value={formData.landmarkDescription}
                  placeholder="Next to the big mango tree, behind Banda's shop"
                  rows="3"
                ></textarea>
              </div>

              <div class="form-group">
                <label class="form-label">Land Authority</label>
                <div class="authority-choice">
                  <label class:active={formData.landAuthority === 'chief'}>
                    <input type="radio" bind:group={formData.landAuthority} value="chief" />
                    <strong>Chief / Traditional Authority</strong>
                    <small>Customary land. Requires a chief's consent letter. A 5% chief fee applies when the land is sold.</small>
                  </label>
                  <label class:active={formData.landAuthority === 'city'}>
                    <input type="radio" bind:group={formData.landAuthority} value="city" />
                    <strong>City / Town Assembly</strong>
                    <small>Leasehold urban land. Requires a lease or occupancy certificate. Annual land tax is payable via the system.</small>
                  </label>
                </div>
              </div>

              <div class="form-group">
                <label class="form-label">
                  {formData.landAuthority === 'city' ? 'Lease / Occupancy Certificate' : "Chief's Consent Letter"}
                </label>
                <div class="file-upload">
                  <label class="file-label" class:has-file={authorityDocFile}>
                    <input
                      type="file"
                      class="file-input"
                      accept="image/*,.pdf"
                      onchange={handleAuthorityDoc}
                    />
                    {#if authorityDocFile}
                      <Check size={18} /> <span class="file-name">{authorityDocFile.name}</span>
                    {:else}
                      <Upload size={18} /> Upload document (photo or PDF)
                    {/if}
                  </label>
                  <span class="file-hint">Required proof that the land falls under the selected authority.</span>
                </div>
              </div>

              <div class="form-group">
                <label class="form-label">Photos</label>
                <div class="file-upload">
                  <input 
                    type="file" 
                    id="boundary-photos" 
                    multiple 
                    accept="image/*,video/*"
                    onchange={handlePhotoUpload}
                    class="file-input"
                  />
                  <label for="boundary-photos" class="file-label">
                    <Camera size={18} />
                    Add photos or a sketch
                  </label>
                  {#if formData.boundaryPhotos.length > 0}
                    <div class="file-list">
                      {#each formData.boundaryPhotos as photo}
                        <div class="file-item">
                          <span><Paperclip size={16} /> {photo.name}</span>
                        </div>
                      {/each}
                    </div>
                  {/if}
                </div>
              </div>

              <div class="form-group">
                <label class="form-label">Witnesses</label>
                <div class="witnesses-list">
                  {#each formData.witnesses as witness, index}
                    <div class="witness-input">
                      <input 
                        type="tel" 
                        class="form-input" 
                        bind:value={formData.witnesses[index]}
                        placeholder="Witness phone number"
                      />
                      {#if formData.witnesses.length > 1}
                        <button 
                          type="button" 
                          class="btn btn-icon btn-danger"
                          onclick={() => removeWitness(index)}
                        >
                          <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
                            <path d="M2 4h12M4 4v8a2 2 0 002 2h4a2 2 0 002-2V4M6 4V2a1 1 0 011-1h2a1 1 0 011 1v2"/>
                          </svg>
                        </button>
                      {/if}
                    </div>
                  {/each}
                  <button type="button" class="btn btn-secondary btn-sm" onclick={addWitness}>
                    + Add another witness
                  </button>
                </div>
                <p class="form-hint">Witnesses will receive SMS to confirm.</p>
              </div>
            </div>

            <!-- Option B: Draw on Map -->
            {#if isOnline}
              <div class="form-section">
                <h3><MapIcon size={20} /> Draw Boundary on Map <span class="optional">Optional</span></h3>
                <p class="section-description">Click on the map to mark the corners of your land boundary.</p>
                
                <button type="button" class="btn btn-outline" onclick={openMap}>
                  <MapIcon size={18} />
                  {formData.hasMapBoundary ? 'Edit boundary on map' : 'Draw boundary on map'}
                </button>

                {#if detecting}
                  <p class="detecting">Finding the district, TA and village for your boundary…</p>
                {/if}
                {#if showMapSection}
                  <div class="map-modal" role="dialog" aria-modal="true" aria-label="Draw your boundary">
                    <div class="map-modal-backdrop" onclick={closeMap} role="presentation"></div>
                    <div class="map-modal-panel">
                      <header class="map-modal-head">
                        <div>
                          <h3>Draw your boundary</h3>
                          <p>Tap each corner of your land in order. You need at least 3 points.</p>
                        </div>
                        <button type="button" class="map-modal-close" onclick={closeMap} aria-label="Close map"><X size={20} /></button>
                      </header>
                      <div class="map-modal-body">
                        <div id="boundary-map"></div>
                      </div>
                      <footer class="map-modal-foot">
                        <div class="map-chips">
                          <span class="map-chip {mapPoints.length >= 3 ? 'ok' : 'warn'}">
                            {mapPoints.length} point{mapPoints.length !== 1 ? 's' : ''}{mapPoints.length >= 3 ? ', boundary ready' : ', need at least 3'}
                          </span>
                          {#if autoArea !== null}
                            <span class="map-chip info">Area: {formatArea(autoArea)}</span>
                          {/if}
                          {#if autoDistrict}
                            <span class="map-chip info"><MapPin size={14} /> {autoDistrict}</span>
                          {/if}
                          {#if detecting}
                            <span class="map-chip">Finding location…</span>
                          {/if}
                        </div>
                        <div class="map-actions">
                          <button class="btn btn-secondary btn-sm" type="button" onclick={undoLastPoint} disabled={!mapPoints.length}><Undo2 size={16} /> Undo</button>
                          <button class="btn btn-secondary btn-sm" type="button" onclick={clearMapPoints} disabled={!mapPoints.length}>Clear</button>
                          <button class="btn btn-primary btn-sm" type="button" onclick={confirmBoundary} disabled={mapPoints.length < 3}>Save boundary</button>
                        </div>
                      </footer>
                    </div>
                  </div>
                {/if}

                {#if formData.hasMapBoundary}
                  <div class="map-result">
                    <div class="map-info">
                      <span class="status-badge success">Boundary complete <Check size={16} /></span>
                      {#if autoArea !== null}
                        <span class="area-info">{formatArea(autoArea)}</span>
                      {/if}
                      {#if autoDistrict}
                        <span class="area-info">📍 {autoDistrict} district</span>
                      {/if}
                    </div>
                  </div>
                {/if}
              </div>
            {/if}
          </div>

          <div class="step-actions">
            <button class="btn btn-secondary" onclick={prevStep}>
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                <path fill-rule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clip-rule="evenodd"/>
              </svg>
              Back
            </button>
            <button 
              class="btn btn-primary" 
              onclick={() => currentStep = 3}
            >
              Continue to Land Details
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                <path fill-rule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clip-rule="evenodd"/>
              </svg>
            </button>
          </div>
        </div>
      {/if}

      <!-- Step 3: Land Details -->
      {#if currentStep === 3}
        <div class="step-content">
          <div class="form-section">
            <h3>Land Information</h3>
            
            <div class="form-group">
              <label class="form-label">Land Use</label>
              <div class="radio-group">
                {#each ['Farm', 'Home', 'Business', 'Other'] as use}
                  <label class="radio-item">
                    <input 
                      type="radio" 
                      name="landUse" 
                      bind:group={formData.landUse} 
                      value={use}
                    />
                    <span class="radio-label">{use}</span>
                  </label>
                {/each}
              </div>
            </div>

            <div class="form-group">
              <label class="form-label">How you got it</label>
              <div class="radio-group">
                {#each ['Inherited', 'Bought', 'Chief-allocated', 'First-time'] as method}
                  <label class="radio-item">
                    <input 
                      type="radio" 
                      name="acquisitionMethod" 
                      bind:group={formData.acquisitionMethod} 
                      value={method}
                    />
                    <span class="radio-label">{method}</span>
                  </label>
                {/each}
              </div>
            </div>

            <div class="form-group">
              <label class="form-label">Size (optional — auto-calculated if you drew the boundary)</label>
              <div class="size-input-group">
                <input 
                  type="text" 
                  class="form-input" 
                  bind:value={formData.estimatedSize}
                  placeholder="Auto-filled from map boundary"
                />
                <select class="form-select" bind:value={formData.sizeUnit}>
                  <option value="sqmeters">m²</option>
                  <option value="meters">meters</option>
                  <option value="acres">acres</option>
                  <option value="hectares">hectares</option>
                </select>
              </div>
              {#if autoArea !== null}
                <p class="form-hint">✓ Auto-calculated from your plotted boundary: <strong>{formatArea(autoArea)}</strong></p>
              {/if}
            </div>
          </div>

          <div class="step-actions">
            <button class="btn btn-secondary" onclick={prevStep}>
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                <path fill-rule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clip-rule="evenodd"/>
              </svg>
              Back
            </button>
            <button 
              class="btn btn-primary" 
              onclick={() => currentStep = 4}
              >
              Review & Submit
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                <path fill-rule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clip-rule="evenodd"/>
              </svg>
            </button>
          </div>
        </div>
      {/if}

      <!-- Step 4: Review & Submit -->
      {#if currentStep === 4}
        <div class="step-content">
          <div class="review-section">
            <h3>Review Your Information</h3>
            
            <div class="review-grid">
              <div class="review-item">
                <div class="review-label">Location</div>
                <div class="review-value">
                  {formData.village}, {formData.district}{#if autoDistrict} <span style="color:var(--color-primary);font-size:0.8em;">✓ auto-detected</span>{/if}
                </div>
              </div>
              
              <div class="review-item">
                <div class="review-label">Description</div>
                <div class="review-value">{formData.landmarkDescription}</div>
              </div>
              
              <div class="review-item">
                <div class="review-label">Witnesses</div>
                <div class="review-value">{formData.witnesses.filter(w => w).length}</div>
              </div>
              
              <div class="review-item">
                <div class="review-label">Map Boundary</div>
                <div class="review-value">
                  {formData.hasMapBoundary ? 'Yes' : 'No'}
                </div>
              </div>
              
              <div class="review-item">
                <div class="review-label">Land Use</div>
                <div class="review-value">{formData.landUse}</div>
              </div>
              
              <div class="review-item">
                <div class="review-label">Acquisition</div>
                <div class="review-value">{formData.acquisitionMethod}</div>
              </div>
            </div>

            <div class="confirmation-section">
              <label class="checkbox-item">
                <input 
                  type="checkbox" 
                  bind:checked={formData.confirmed}
                />
                <span class="checkbox-label">
                  I confirm this information is true and accurate.
                </span>
              </label>
            </div>
          </div>

          <div class="step-actions">
            <button class="btn btn-secondary" onclick={prevStep}>
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                <path fill-rule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clip-rule="evenodd"/>
              </svg>
              Back
            </button>
            <button 
              class="btn btn-primary btn-lg" 
              onclick={submitRegistration}
              disabled={isSubmitting}
            >
              {#if isSubmitting}
                <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" class="animate-spin">
                  <path fill-rule="evenodd" d="M4 2a1 1 0 011 1v2.101a7.002 7.002 0 0111.601 2.566 1 1 0 11-1.885.666A5.002 5.002 0 005.999 7H9a1 1 0 010 2H4a1 1 0 01-1-1V3a1 1 0 011-1zm.008 9.057a1 1 0 011.276.61A5.002 5.002 0 0014.001 13H11a1 1 0 110-2h5a1 1 0 011 1v5a1 1 0 11-2 0v-2.101a7.002 7.002 0 01-11.601-2.566 1 1 0 01.61-1.276z" clip-rule="evenodd"/>
                </svg>
                Submitting...
              {:else}
                Submit Registration
                <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
                  <path fill-rule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clip-rule="evenodd"/>
                </svg>
              {/if}
            </button>
          </div>
        </div>
      {/if}

      <!-- Step 5: Confirmation -->
      {#if currentStep === 5}
        <div class="step-content">
          <div class="confirmation-card">
            <div class="confirmation-icon">
              {#if submissionStatus === 'success'}
                <div class="success-icon">
                  <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
                    <circle cx="32" cy="32" r="32" fill="#dcfce7"/>
                    <path d="M20 32L28 40L44 24" stroke="#16a34a" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
                  </svg>
                </div>
              {:else if submissionStatus === 'offline'}
                <div class="offline-icon">
                  <svg width="64" height="64" viewBox="0 0 64 64" fill="none">
                    <circle cx="32" cy="32" r="32" fill="#fef3c7"/>
                    <path d="M32 20v12m0 8h.01" stroke="#d97706" stroke-width="4" stroke-linecap="round"/>
                  </svg>
                </div>
              {/if}
            </div>

            <h2>Your claim has been created</h2>
            
            <div class="status-section">
              <div class="status-badge" class:success={submissionStatus === 'success'} class:warning={submissionStatus === 'offline'}>
                {#if submissionStatus === 'success'}
                  🟢 Submitted (online)
                {:else if submissionStatus === 'offline'}
                  🟡 Saved offline (will submit when online)
                {/if}
              </div>
            </div>

            <div class="temp-id-section">
              <div class="temp-id-label">Temporary ID</div>
              <div class="temp-id-value">{tempId}</div>
            </div>

            <div class="message-section">
              <p>A land officer will contact you within 10 days to verify your claim.</p>
            </div>

            <div class="next-steps">
              <h4>What happens next?</h4>
              <ul>
                <li><ClipboardList size={16} /> Your claim appears in Dashboard as "Submitted"</li>
                <li><User size={16} /> Officer verifies your claim</li>
                <li><Check size={16} /> Status becomes "Verified"</li>
                <li><FileText size={16} /> Certificate generated</li>
              </ul>
            </div>

            <div class="step-actions">
              <button class="btn btn-primary btn-lg" onclick={backToDashboard}>
                Back to Dashboard
              </button>
            </div>
          </div>
        </div>
      {/if}
    </div>
  </main>
</div>

<svelte:window onkeydown={onMapKey} />

<style>
  /* Register Land — same look as the rest of the app (global.css tokens):
     soft grey canvas, borderless rounded white cards, pill controls. */
  .register-land {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    background: var(--surface-canvas);
    color: var(--text-heading);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    line-height: 1.5;
  }
  .register-land :global(*) { box-sizing: border-box; }
  .register-land h1, .register-land h2, .register-land h3, .register-land h4,
  .register-land p, .register-land ul { margin: 0; }

  .main-content {
    max-width: 960px;
    margin: 0 auto;
    padding: 1.5rem 1.5rem 4rem;
    width: 100%;
    flex: 1;
  }

  /* ── Stepper: one var(--text-on-primary) pill bar ── */
  .progress-container { margin-bottom: 1.75rem; }
  .progress-bar {
    display: flex;
    gap: 4px;
    background: var(--surface-card);
    border-radius: var(--radius-pill);
    padding: 6px;
    box-shadow: var(--shadow-card);
  }
  .progress-step {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 8px 10px;
    border-radius: var(--radius-pill);
    color: var(--text-muted);
    transition: background 0.2s ease, color 0.2s ease;
    min-width: 0;
  }
  .progress-step:hover { background: var(--surface-canvas); }
  .step-number {
    flex: 0 0 28px;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--surface-canvas);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 700;
    font-size: 0.8125rem;
    color: var(--text-muted);
  }
  .step-label { font-weight: 600; font-size: 0.875rem; white-space: nowrap; }
  .progress-step.active { background: var(--color-primary); color: var(--text-on-primary); }
  .progress-step.active .step-number { background: rgba(255, 255, 255, 0.2); color: var(--text-on-primary); }
  .progress-step.completed { color: var(--color-primary); }
  .progress-step.completed .step-number { background: var(--color-primary-soft); color: var(--color-primary); }

  /* ── Page header (no big outer card) ── */
  .step-container { display: flex; flex-direction: column; gap: 1rem; }
  .step-header { margin-bottom: 0.25rem; }
  .step-header h1 { font-size: 2rem; font-weight: 800; letter-spacing: -0.02em; }
  .step-subtitle { color: var(--text-muted); margin-top: 0.25rem; }
  .step-content { display: flex; flex-direction: column; gap: 1rem; }

  /* ── Cards ── */
  .welcome-card,
  .form-section,
  .review-section,
  .confirmation-card {
    background: var(--surface-card);
    border: none;
    border-radius: var(--radius-card);
    box-shadow: var(--shadow-card);
    padding: 1.5rem;
  }
  .form-sections { display: flex; flex-direction: column; gap: 1rem; }
  .form-section { display: flex; flex-direction: column; gap: 1.25rem; }
  .form-section h3, .review-section h3 {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 1.125rem;
    font-weight: 700;
  }
  .form-section h3 :global(svg) { color: var(--color-primary); }
  .optional {
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--text-muted);
    background: var(--surface-canvas);
    border-radius: var(--radius-pill);
    padding: 2px 10px;
  }
  .auto-tag {
    display: inline-block;
    margin-left: 6px;
    padding: 1px 8px;
    border-radius: var(--radius-pill);
    background: var(--color-primary-soft);
    color: var(--color-primary);
    font-size: 0.6875rem;
    font-weight: 700;
    vertical-align: 1px;
  }
  .detecting { font-size: 0.8125rem; color: var(--color-primary); font-weight: 600; }
  .section-description { color: var(--text-muted); font-size: 0.9375rem; margin-top: -0.75rem; }

  /* Step 1 welcome */
  .welcome-card { text-align: center; padding: 2.5rem 1.5rem; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; }
  .welcome-icon { margin-bottom: 0.25rem; }
  .welcome-card h2 { font-size: 1.5rem; font-weight: 800; }
  .welcome-card p { color: var(--text-muted); max-width: 520px; }
  .benefits-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.75rem;
    width: 100%;
    margin: 1rem 0 0.5rem;
  }
  .benefit-item {
    background: var(--surface-canvas);
    border-radius: 16px;
    padding: 1.25rem 0.75rem;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 0.625rem;
  }
  .benefit-icon {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: var(--surface-card);
    color: var(--color-primary);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .benefit-text { font-weight: 600; font-size: 0.9375rem; }
  .welcome-card .step-actions { justify-content: center; width: 100%; }

  /* ── Form fields ── */
  .form-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; }
  .form-group { display: flex; flex-direction: column; gap: 0.5rem; }
  .form-label { font-weight: 600; font-size: 0.875rem; color: var(--text-body); }
  .form-input,
  .form-select,
  .form-textarea {
    width: 100%;
    border: 1px solid transparent;
    background: var(--surface-canvas);
    border-radius: 14px;
    padding: 0.75rem 1rem;
    font: inherit;
    font-size: 0.9375rem;
    color: var(--text-heading);
    transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
  }
  .form-input:focus,
  .form-select:focus,
  .form-textarea:focus {
    outline: none;
    background: var(--surface-card);
    border-color: var(--color-primary);
    box-shadow: 0 0 0 3px var(--color-primary-soft);
  }
  .form-textarea { resize: vertical; min-height: 96px; }
  .form-hint { font-size: 0.8125rem; color: var(--text-muted); }
  .size-input-group { display: flex; gap: 0.5rem; }
  .size-input-group .form-input { flex: 1; }
  .size-input-group .form-select { width: 140px; flex-shrink: 0; }

  /* Authority choice: two selectable tiles */
  .authority-choice { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; }
  .authority-choice label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 1rem 1.125rem;
    border-radius: 16px;
    background: var(--surface-canvas);
    border: 2px solid transparent;
    cursor: pointer;
    transition: border-color 0.15s ease, background 0.15s ease;
  }
  .authority-choice label:hover { background: var(--surface-hover); }
  .authority-choice label.active { background: var(--color-primary-soft); border-color: var(--color-primary); }
  .authority-choice input { position: absolute; opacity: 0; pointer-events: none; }
  .authority-choice strong { font-size: 0.9375rem; }
  .authority-choice small { color: var(--text-muted); font-size: 0.8125rem; line-height: 1.4; }

  /* File pickers as pill buttons */
  .file-upload { display: flex; flex-direction: column; align-items: flex-start; gap: 0.5rem; }
  .file-input { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
  .file-label {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 0.625rem 1.125rem;
    border-radius: var(--radius-pill);
    background: var(--surface-canvas);
    color: var(--text-heading);
    font-weight: 600;
    font-size: 0.875rem;
    cursor: pointer;
    max-width: 100%;
    transition: background 0.15s ease, color 0.15s ease;
  }
  .file-label:hover { background: var(--color-primary-soft); color: var(--color-primary); }
  .file-label.has-file { background: var(--color-primary-soft); color: var(--color-primary); }
  .file-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .file-hint { font-size: 0.8125rem; color: var(--text-muted); }
  .file-list { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .file-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--surface-canvas);
    border-radius: var(--radius-pill);
    padding: 4px 12px;
    font-size: 0.8125rem;
    color: var(--text-body);
  }
  .file-item :global(svg) { vertical-align: -3px; }

  /* Witnesses */
  .witnesses-list { display: flex; flex-direction: column; gap: 0.5rem; align-items: flex-start; }
  .witness-input { display: flex; gap: 0.5rem; width: 100%; }
  .witness-input .form-input { flex: 1; }

  /* Pill radio chips */
  .radio-group { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .radio-item { position: relative; cursor: pointer; }
  .radio-item input[type="radio"] { position: absolute; opacity: 0; pointer-events: none; }
  .radio-label {
    display: inline-block;
    padding: 0.5625rem 1.125rem;
    border-radius: var(--radius-pill);
    background: var(--surface-canvas);
    font-weight: 600;
    font-size: 0.875rem;
    color: var(--text-body);
    transition: background 0.15s ease, color 0.15s ease;
  }
  .radio-item:hover .radio-label { background: var(--surface-hover); }
  .radio-item input[type="radio"]:checked + .radio-label { background: var(--color-primary); color: var(--text-on-primary); }
  .radio-item input[type="radio"]:focus-visible + .radio-label { box-shadow: 0 0 0 3px var(--color-primary-soft); }

  /* Map result */
  .map-result { margin-top: 0.25rem; }
  .map-info { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
  .area-info {
    background: var(--surface-canvas);
    border-radius: var(--radius-pill);
    padding: 0.35rem 0.75rem;
    font-size: 0.8125rem;
    font-weight: 600;
  }

  /* ── Review ── */
  .review-section { display: flex; flex-direction: column; gap: 1.25rem; }
  .review-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem; }
  .review-item { background: var(--surface-canvas); border-radius: 16px; padding: 0.875rem 1rem; }
  .review-label { font-size: 0.75rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .review-value { font-weight: 600; margin-top: 2px; word-break: break-word; }
  .confirmation-section { padding-top: 0.25rem; }
  .checkbox-item { display: flex; align-items: center; gap: 0.75rem; cursor: pointer; }
  .checkbox-item input[type="checkbox"] { width: 20px; height: 20px; accent-color: var(--color-primary); flex-shrink: 0; }
  .checkbox-label { font-weight: 600; }

  /* ── Confirmation ── */
  .confirmation-card { text-align: center; padding: 2.5rem 1.5rem; display: flex; flex-direction: column; align-items: center; gap: 1rem; }
  .confirmation-card h2 { font-size: 1.5rem; font-weight: 800; }
  .status-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 0.375rem 0.875rem;
    border-radius: var(--radius-pill);
    font-weight: 600;
    font-size: 0.875rem;
    background: var(--surface-canvas);
  }
  .status-badge.success { background: var(--color-primary-soft); color: var(--color-success-text); }
  .status-badge.warning { background: var(--color-warning-soft); color: var(--color-amber-text); }
  .temp-id-section { background: var(--surface-canvas); border-radius: 16px; padding: 1rem 2rem; }
  .temp-id-label { font-size: 0.75rem; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .temp-id-value { font-size: 1.5rem; font-weight: 800; color: var(--color-primary); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .message-section p { color: var(--text-muted); }
  .next-steps { width: 100%; max-width: 460px; text-align: left; background: var(--surface-canvas); border-radius: 16px; padding: 1rem 1.25rem; }
  .next-steps h4 { font-size: 0.9375rem; font-weight: 700; margin-bottom: 0.5rem; }
  .next-steps ul { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 0.5rem; }
  .next-steps li { display: flex; align-items: center; gap: 8px; font-size: 0.9375rem; color: var(--text-body); }
  .next-steps li :global(svg) { color: var(--color-primary); flex-shrink: 0; }

  /* ── Buttons ── */
  .btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    padding: 0.6875rem 1.25rem;
    border-radius: var(--radius-pill);
    border: none;
    font: inherit;
    font-weight: 600;
    font-size: 0.9375rem;
    cursor: pointer;
    text-decoration: none;
    transition: background 0.15s ease, color 0.15s ease, opacity 0.15s ease;
  }
  .btn-primary { background: var(--color-primary); color: var(--text-on-primary); }
  .btn-primary:hover:not(:disabled) { background: var(--color-primary-hover); }
  .btn-primary:disabled { opacity: 0.6; cursor: not-allowed; }
  .btn-secondary { background: var(--surface-card); color: var(--text-heading); box-shadow: var(--shadow-card); }
  .btn-secondary:hover { background: var(--surface-canvas); }
  .form-section .btn-secondary,
  .witnesses-list .btn-secondary { background: var(--surface-canvas); box-shadow: none; color: var(--color-primary); }
  .form-section .btn-secondary:hover { background: var(--color-primary-soft); }
  .btn-outline { background: var(--color-primary-soft); color: var(--color-primary); align-self: flex-start; }
  .btn-outline:hover { background: var(--color-success-border); }
  .btn-danger { background: var(--color-danger-soft); color: var(--color-error); }
  .btn-danger:hover { background: var(--color-error-soft); }
  .btn-icon { width: 46px; height: 46px; padding: 0; flex-shrink: 0; }
  .btn-icon svg { stroke: currentColor; fill: none; stroke-width: 1.5; }
  .btn-lg { padding: 0.8125rem 1.75rem; font-size: 1rem; }
  .btn-sm { padding: 0.5rem 1rem; font-size: 0.8125rem; }

  .step-actions { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; margin-top: 0.5rem; }
  .step-actions:has(> .btn:only-child) { justify-content: flex-end; }
  .welcome-card .step-actions, .confirmation-card .step-actions { justify-content: center; }

  @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
  .animate-spin { animation: spin 1s linear infinite; }

  @media (max-width: 768px) {
    .main-content { padding: 1rem 1rem 3rem; }
    .step-header h1 { font-size: 1.5rem; }
    .progress-bar { justify-content: space-between; }
    .progress-step { flex: 0 0 auto; padding: 6px; }
    .progress-step.active { flex: 1 1 auto; padding: 6px 12px 6px 6px; justify-content: flex-start; }
    .step-label { display: none; }
    .progress-step.active .step-label { display: inline; }
    .form-grid { grid-template-columns: 1fr; }
    .authority-choice { grid-template-columns: 1fr; }
    .benefits-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .review-grid { grid-template-columns: 1fr; }
    .welcome-card, .form-section, .review-section, .confirmation-card { padding: 1.25rem; }
  }

  @media (max-width: 480px) {
    .step-actions { flex-direction: column-reverse; align-items: stretch; }
    .step-actions .btn { width: 100%; }
    .size-input-group .form-select { width: 110px; }
  }

  /* Boundary map pop-up */
  .map-modal { position: fixed; inset: 0; z-index: 3000; display: flex; align-items: center; justify-content: center; padding: 24px; }
  .map-modal-backdrop { position: absolute; inset: 0; background: rgba(8, 20, 14, 0.6); backdrop-filter: blur(2px); }
  .map-modal-panel { position: relative; width: min(1280px, 100%); height: min(92vh, 960px); display: flex; flex-direction: column; background: var(--surface-card); border-radius: 24px; overflow: hidden; box-shadow: 0 30px 80px rgba(0, 0, 0, 0.35); }
  .map-modal-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; padding: 18px 22px; border-bottom: 1px solid var(--border); }
  .map-modal-head h3 { margin: 0 0 2px; font-size: 1.125rem; font-weight: 700; color: var(--text-heading); }
  .map-modal-head p { margin: 0; font-size: 0.875rem; color: var(--text-secondary); }
  .map-modal-close { flex: 0 0 40px; width: 40px; height: 40px; border-radius: 50%; border: none; background: var(--surface-sunken); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  .map-modal-close:hover { background: var(--surface-hover); }
  .map-modal-body { position: relative; flex: 1; min-height: 0; }
  #boundary-map { position: absolute; inset: 0; cursor: crosshair; }
  .map-modal-foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; padding: 14px 22px; border-top: 1px solid var(--border); }
  .map-chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .map-chip { display: inline-flex; align-items: center; gap: 4px; padding: 6px 12px; border-radius: 999px; font-size: 0.8125rem; font-weight: 600; background: var(--surface-sunken); color: var(--text-secondary); }
  .map-chip.ok { background: var(--color-success-soft-strong); color: var(--color-success-text); }
  .map-chip.warn { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .map-chip.info { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .map-actions { display: flex; gap: 8px; margin-left: auto; }
  .map-actions .btn { display: inline-flex; align-items: center; gap: 6px; }
  .map-actions .btn:disabled { opacity: 0.5; cursor: not-allowed; }
  @media (max-width: 640px) {
    .map-modal { padding: 0; }
    .map-modal-panel { width: 100%; height: 100%; border-radius: 0; }
    .map-modal-head { padding: 14px 16px; }
    .map-modal-foot { padding: 12px 16px; }
    .map-actions { width: 100%; }
    .map-actions .btn { flex: 1; justify-content: center; }
  }
</style>
