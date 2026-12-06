<script lang="ts">
  import { browser } from "$app/environment";
  import { goto } from "$app/navigation";
  import { page } from "$app/stores";
  import { onMount, onDestroy } from "svelte";
  import ThemeToggle from "$lib/components/ThemeToggle.svelte";
  import {
    Bell,
    Check,
    CheckCheck,
    Clock,
    Shield,
    AlertTriangle,
    Ban,
    MessageSquare,
    ArrowRight,
    X,
    LayoutDashboard,
    Store,
    Map,
    MapPinned,
    Building2,
    KeyRound,
    FilePlus,
    ArrowLeftRight,
    FileText,
    FolderOpen,
    Users,
    ChartBarBig as BarChartBig,
    ChevronRight,
    Search,
    LogOut,
    Heart,
    Inbox,
    Settings,
    SlidersHorizontal,
    Flag,
    Handshake,
    Briefcase,
    Globe,
  } from "lucide-svelte";
  import { workspace, switchTo, checkWorkspace } from "$lib/workspace.js";

  export let userType: "citizen" | "official" | "chief" | "admin" = "citizen";
  export let activeLink: string = "";
  export let userName: string = "";
  export let userRole: string = "";
  export let showNotification: boolean = true;

  let showUserMenu = false;
  let showNotifPanel = false;
  let showSearchPanel = false;
  let sidebarHover = false;

  // ── User identity (name + role + avatar) ──
  let profileName = userName;
  let profileRole = userRole || "Citizen";
  let hasAdminAccess = false;
  let isOfficialProfile = false;
  let avatarUrl: string | null = null;
  // Extra tools shown only to people who help others or work for a company (FR-10.10)
  let work: { helping: number; orgs: any[] } = { helping: 0, orgs: [] };

  // ── Search state ──
  let searchQuery = "";
  let searchResults: { parcels: any[]; transactions: any[] } = {
    parcels: [],
    transactions: [],
  };
  let searchTimer: ReturnType<typeof setTimeout> | null = null;
  let searching = false;

  // ── Notification state ──
  let notifications: any[] = [];
  let unreadCount = 0;
  let notifLoading = false;
  let pollTimer: ReturnType<typeof setInterval> | null = null;

  const API_BASE = "http://localhost:5000";

  // When the rail opens, push the whole page (top bar and content) right
  // instead of covering it. See body.sidebar-open in lib/styles/global.css.
  $: if (browser) document.body.classList.toggle("sidebar-open", sidebarHover);

  onMount(() => {
    if (!browser) return;
    // Pushes page content clear of the fixed sidebar (see lib/styles/global.css)
    document.body.classList.add("has-sidebar");
    loadProfile();
    if (showNotification) {
      fetchNotifications();
      pollTimer = setInterval(fetchNotifications, 30000);
    }
  });

  onDestroy(() => {
    if (browser) document.body.classList.remove("has-sidebar", "sidebar-open");
    if (pollTimer) clearInterval(pollTimer);
    if (searchTimer) clearTimeout(searchTimer);
  });

  function authHeaders(): Record<string, string> {
    const token = browser ? localStorage.getItem("token") : null;
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  function handleUnauthorized(res: Response) {
    if (res.status !== 401 || !browser) return;
    // A visitor who never signed in stays on public pages (marketplace, plots, sellers)
    if (!localStorage.getItem("token")) return;
    localStorage.removeItem("token");
    localStorage.removeItem("user");
    if (pollTimer) clearInterval(pollTimer);
    goto("/login");
  }

  async function loadProfile() {
    try {
      const res = await fetch(`${API_BASE}/api/user/me`, {
        headers: authHeaders(),
      });
      if (!res.ok) {
        handleUnauthorized(res);
        return;
      }
      const u = await res.json();
      if (u.full_name || u.username) profileName = u.full_name || u.username;
      hasAdminAccess = Boolean(u.is_superuser);
      isOfficialProfile = u.role === "official";
      if (hasAdminAccess && isOfficialProfile) profileRole = "Official (Admin)";
      else if (hasAdminAccess) profileRole = "Administrator";
      else if (u.role) profileRole = String(u.role);
      if (u.avatar_url || u.photo_url) avatarUrl = u.avatar_url || u.photo_url;
      const w = await fetch(`${API_BASE}/api/me/work`, { headers: authHeaders() });
      if (w.ok) {
        work = await w.json();
        checkWorkspace(work.orgs);
      }
    } catch {
      /* silent */
    }
  }

  function initials(name: string): string {
    return (name || "U").trim().charAt(0).toUpperCase();
  }

  // ── Search across plots / transactions / ids ──
  function onSearchInput() {
    showSearchPanel = true;
    if (searchTimer) clearTimeout(searchTimer);
    const q = searchQuery.trim();
    if (q.length < 2) {
      searchResults = { parcels: [], transactions: [] };
      searching = false;
      return;
    }
    searching = true;
    searchTimer = setTimeout(() => runSearch(q), 300);
  }

  async function runSearch(q: string) {
    try {
      const [parcelsRes, txRes] = await Promise.all([
        fetch(`${API_BASE}/api/parcels`, { headers: authHeaders() }),
        fetch(`${API_BASE}/api/transactions`, { headers: authHeaders() }),
      ]);
      const parcels = parcelsRes.ok ? await parcelsRes.json() : [];
      const transactions = txRes.ok ? await txRes.json() : [];
      const needle = q.toLowerCase();
      searchResults = {
        parcels: parcels
          .filter((p: any) =>
            [p.id, p.location, p.plot_number, p.owner_name, p.size].some(
              (v) => v && String(v).toLowerCase().includes(needle),
            ),
          )
          .slice(0, 5),
        transactions: transactions
          .filter((t: any) =>
            [
              t.id,
              t.parcel_id,
              t.plot_id,
              t.transaction_type,
              t.status,
              t.counterparty,
            ].some((v) => v && String(v).toLowerCase().includes(needle)),
          )
          .slice(0, 5),
      };
    } catch {
      /* silent */
    }
    searching = false;
  }

  function goToParcel(p: any) {
    clearSearch();
    goto("/my-plots");
  }

  function goToTransaction(t: any) {
    clearSearch();
    goto("/transactions");
  }

  function clearSearch() {
    searchQuery = "";
    searchResults = { parcels: [], transactions: [] };
    showSearchPanel = false;
  }

  // ── Notifications ──
  async function fetchNotifications() {
    if (!browser) return;
    try {
      const res = await fetch(`${API_BASE}/api/notifications`, {
        headers: authHeaders(),
      });
      if (res.ok) {
        const data = await res.json();
        notifications = data.notifications || [];
        unreadCount = data.unread_count || 0;
      } else {
        handleUnauthorized(res);
      }
    } catch {
      /* silent */
    }
  }

  async function markRead(notifId: number) {
    try {
      await fetch(`${API_BASE}/api/notifications/${notifId}/read`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
      });
      notifications = notifications.map((n) =>
        n.id === notifId ? { ...n, is_read: 1 } : n,
      );
      unreadCount = Math.max(0, unreadCount - 1);
    } catch {
      /* silent */
    }
  }

  async function markAllRead() {
    try {
      await fetch(`${API_BASE}/api/notifications/read-all`, {
        method: "POST",
        headers: { ...authHeaders(), "Content-Type": "application/json" },
      });
      notifications = notifications.map((n) => ({ ...n, is_read: 1 }));
      unreadCount = 0;
    } catch {
      /* silent */
    }
  }

  function handleNotifClick(notif: any) {
    markRead(notif.id);
    showNotifPanel = false;
    if (notif.link && browser) {
      goto(notif.link);
    }
  }

  function toggleNotifPanel() {
    showNotifPanel = !showNotifPanel;
    if (showNotifPanel) {
      showUserMenu = false;
      fetchNotifications();
    }
  }

  function getNotifIcon(type: string) {
    switch (type) {
      case "pending_approval":
        return Shield;
      case "buyer_confirm":
        return ArrowRight;
      case "approved":
        return Check;
      case "completed":
        return CheckCheck;
      case "rejected":
        return Ban;
      case "interest":
        return MessageSquare;
      case "visit":
        return Clock;
      case "search_alert":
        return Search;
      default:
        return Bell;
    }
  }

  function getNotifColor(type: string): string {
    switch (type) {
      case "pending_approval":
        return "#d97706";
      case "buyer_confirm":
        return "#2563eb";
      case "approved":
        return "#007A3D";
      case "completed":
        return "#007A3D";
      case "rejected":
        return "#dc2626";
      case "interest":
        return "#007A3D";
      case "visit":
        return "#7c3aed";
      case "search_alert":
        return "#2563eb";
      default:
        return "#6b7280";
    }
  }

  function timeAgo(dateStr: string): string {
    const now = new Date();
    const then = new Date(dateStr);
    const diffMs = now.getTime() - then.getTime();
    const diffMin = Math.floor(diffMs / 60000);
    if (diffMin < 1) return "Just now";
    if (diffMin < 60) return `${diffMin}m ago`;
    const diffHr = Math.floor(diffMin / 60);
    if (diffHr < 24) return `${diffHr}h ago`;
    const diffDay = Math.floor(diffHr / 24);
    if (diffDay < 7) return `${diffDay}d ago`;
    return then.toLocaleDateString();
  }

  // ── Working as yourself or as one of your companies ──
  function workAs(org: any) {
    showUserMenu = false;
    switchTo(org);
    goto(org ? "/company" : "/dashboard");
  }

  function handleLogout() {
    if (browser) {
      switchTo(null);
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      goto("/login");
    }
  }

  // Click outside to close panels
  function handleOutsideClick(e: MouseEvent) {
    const target = e.target as HTMLElement;
    if (!target.closest(".notif-wrapper")) showNotifPanel = false;
    if (!target.closest(".user-menu")) showUserMenu = false;
    if (!target.closest(".search-wrapper")) showSearchPanel = false;
  }

  // ── Sidebar menu items (with icons) per user type ──
  $: inCompany = userType === "citizen" && !!$workspace;
  $: menuItems = inCompany
    ? companyMenu($workspace)
    : getMenuItems(userType, isOfficialProfile, hasAdminAccess, work);

  function companyMenu(ws: any) {
    return [
      { label: "Company home", href: "/company", icon: Briefcase },
      { label: "Enquiries", href: "/leads", icon: Inbox },
      { label: "Marketplace", href: "/marketplace", icon: Store },
      { label: "Plots we manage", href: "/helpers", icon: Handshake },
      { label: "Public page", href: `/companies/${ws.id}`, icon: Globe },
    ];
  }

  function getMenuItems(type: string, officialProfile = false, adminAccess = false, myWork = work) {
    switch (type) {
      case "admin": {
        const items = [
          {
            label: "Dashboard",
            href: "/dashboard/admin",
            icon: LayoutDashboard,
          },
          {
            label: "User Management",
            href: "/dashboard/admin/users",
            icon: Users,
          },
          {
            label: "Chief Areas",
            href: "/dashboard/admin/chief-areas",
            icon: Map,
          },
          {
            label: "Citizen Review",
            href: "/dashboard/admin/citizen-registrations",
            icon: Users,
          },
          {
            label: "National ID Review",
            href: "/dashboard/admin/identity-verifications",
            icon: Shield,
          },
          {
            label: "System Settings",
            href: "/dashboard/admin/settings",
            icon: SlidersHorizontal,
          },
          {
            label: "Reported Listings",
            href: "/dashboard/admin/reports",
            icon: Flag,
          },
          {
            label: "Company Checks",
            href: "/dashboard/admin/companies",
            icon: Briefcase,
          },
          { label: "Account", href: "/profile", icon: Shield },
        ];
        if (officialProfile) {
          items.splice(1, 0, {
            label: "Official Workspace",
            href: "/dashboard/official",
            icon: LayoutDashboard,
          });
        }
        return items;
      }
      case "official": {
        const items = [
          {
            label: "Dashboard",
            href: "/dashboard/official",
            icon: LayoutDashboard,
          },
          {
            label: "My Caseload",
            href: "/dashboard/official/caseload",
            icon: FolderOpen,
          },
          {
            label: "Chief Areas",
            href: "/dashboard/official/chief-areas",
            icon: Map,
          },
          {
            label: "Land Registration",
            href: "/register-plot",
            icon: FilePlus,
          },
          { label: "Buildings", href: "/buildings", icon: Building2 },
          { label: "Map View", href: "/map", icon: MapPinned },
          { label: "Account", href: "/profile", icon: Shield },
        ];
        if (adminAccess) {
          items.unshift({
            label: "Admin Console",
            href: "/dashboard/admin",
            icon: Shield,
          });
        }
        return items;
      }
      case "chief":
        return [
          {
            label: "Dashboard",
            href: "/dashboard/chief",
            icon: LayoutDashboard,
          },
          {
            label: "Pending Claims",
            href: "/dashboard/chief/pending",
            icon: Clock,
          },
          {
            label: "Verified Claims",
            href: "/dashboard/chief/verified",
            icon: Check,
          },
          {
            label: "Disputed Claims",
            href: "/dashboard/chief/disputed",
            icon: AlertTriangle,
          },
          {
            label: "Reports",
            href: "/dashboard/chief/reports",
            icon: BarChartBig,
          },
        ];
      case "citizen":
      default:
        return [
          { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
          { label: "Marketplace", href: "/marketplace", icon: Store },
          { label: "Saved Plots", href: "/saved", icon: Heart },
          { label: "Leads", href: "/leads", icon: Inbox },
          { label: "My Plots", href: "/my-plots", icon: Map },
          { label: "Helpers", href: "/helpers", icon: Handshake },
          { label: "Buildings", href: "/buildings", icon: Building2 },
          { label: "My Rentals", href: "/my-rentals", icon: KeyRound },
          { label: "Public Map", href: "/public-map", icon: MapPinned },
          { label: "Register Land", href: "/register-land", icon: FilePlus },
          {
            label: "Transactions",
            href: "/transactions",
            icon: ArrowLeftRight,
          },
          { label: "Certificates", href: "/certificates", icon: FileText },
        ];
    }
  }

  $: brandText = getBrandText(userType);

  function getBrandText(type: string) {
    switch (type) {
      case "admin":
        return "Admin Portal";
      case "official":
        return "Official Portal";
      case "chief":
        return "Village Authority";
      case "citizen":
      default:
        return "LandLock";
    }
  }

  // ── Breadcrumbs derived from current route ──
  $: pathname = $page.url.pathname;
  $: crumbs = buildCrumbs(pathname, userType);

  function buildCrumbs(path: string, type: string) {
    const brand =
      type === "admin"
        ? "Admin"
        : type === "official"
          ? "Official"
          : type === "chief"
            ? "Chief"
            : "Home";
    const parts = path.split("/").filter(Boolean);
    const home = type === "citizen" ? "/dashboard" : `/dashboard/${type}`;
    const items: { label: string; href: string }[] = [
      { label: brand, href: home },
    ];
    let acc = "";
    parts.forEach((seg) => {
      acc += "/" + seg;
      // "dashboard" and the role segment are already covered by the brand crumb
      if (seg === "dashboard" || acc === home) return;
      const pretty = seg
        .replace(/-/g, " ")
        .replace(/^\d+$/, "Details") // numeric ids
        .replace(/\b\w/g, (c) => c.toUpperCase());
      items.push({ label: pretty, href: acc });
    });
    if (items.length === 1) items.push({ label: "Dashboard", href: path });
    return items;
  }
</script>

<svelte:window on:click={handleOutsideClick} />

<!-- ── Fixed sidebar rail (expands on hover) ── -->
<aside
  class="sidebar"
  class:expanded={sidebarHover}
  on:mouseenter={() => (sidebarHover = true)}
  on:mouseleave={() => (sidebarHover = false)}
>
  <a class="side-brand" href="/">
    <img class="logo-light" src="/images/landlock-logo.svg" alt="LandLock Logo" width="32" height="32" />
    <img class="logo-dark" src="/images/landlock-logo-dark.svg" alt="LandLock Logo" width="32" height="32" />
    <span class="side-brand-name">{brandText}</span>
  </a>

  <nav class="side-nav">
    {#each menuItems as item (item.href)}
      <a
        href={item.href}
        class="side-link"
        class:active={pathname === item.href || activeLink === item.href}
      >
        <span class="side-icon"
          ><svelte:component this={item.icon} class="w-5 h-5" /></span
        >
        <span class="side-label">{item.label}</span>
      </a>
    {/each}
  </nav>

  <div class="side-footer">
    <a href="/settings" class="side-link" class:active={pathname === "/settings"}>
      <span class="side-icon"><Settings class="w-5 h-5" /></span>
      <span class="side-label">Settings</span>
    </a>
    <button class="side-link side-logout" on:click={handleLogout}>
      <span class="side-icon"><LogOut class="w-5 h-5" /></span>
      <span class="side-label">Logout</span>
    </button>
  </div>
</aside>

<!-- ── Phone tab bar (replaces the sidebar below 768px) ── -->
<nav class="bottom-nav" aria-label="Main">
  {#each menuItems as item (item.href)}
    <a
      href={item.href}
      class="bottom-link"
      class:active={pathname === item.href || activeLink === item.href}
    >
      <svelte:component this={item.icon} size={20} />
      <span>{item.label}</span>
    </a>
  {/each}
  <button class="bottom-link bottom-logout" on:click={handleLogout}>
    <LogOut size={20} />
    <span>Logout</span>
  </button>
</nav>

<!-- ── Top bar: search + breadcrumbs + notifications + user ── -->
<header class="topbar">
  <div class="topbar-inner">
    <!-- Search -->
    <div class="search-wrapper">
      <div class="search-box">
        <Search class="w-4 h-4 search-icon" />
        <input
          type="text"
          placeholder="Search plots, transactions, IDs..."
          bind:value={searchQuery}
          on:input={onSearchInput}
          on:focus={() => (showSearchPanel = true)}
        />
        {#if searchQuery}
          <button
            class="search-clear"
            on:click={clearSearch}
            aria-label="Clear search"
          >
            <X class="w-3.5 h-3.5" />
          </button>
        {/if}
      </div>

      {#if showSearchPanel && searchQuery.trim().length >= 2}
        <div class="search-panel">
          {#if searching}
            <div class="search-empty"><p>Searching…</p></div>
          {:else if searchResults.parcels.length === 0 && searchResults.transactions.length === 0}
            <div class="search-empty">
              <Search class="w-8 h-8 empty-icon" />
              <p>No results found</p>
              <span>Try a plot ID, location or transaction type</span>
            </div>
          {:else}
            {#if searchResults.parcels.length > 0}
              <div class="search-group-title">Plots</div>
              {#each searchResults.parcels as p (p.id)}
                <button class="search-item" on:click={() => goToParcel(p)}>
                  <span class="search-item-icon"><Map class="w-4 h-4" /></span>
                  <span class="search-item-body">
                    <span class="search-item-title">{p.id}</span>
                    <span class="search-item-meta"
                      >{p.location || "Unknown location"}</span
                    >
                  </span>
                </button>
              {/each}
            {/if}
            {#if searchResults.transactions.length > 0}
              <div class="search-group-title">Transactions</div>
              {#each searchResults.transactions as t (t.id)}
                <button class="search-item" on:click={() => goToTransaction(t)}>
                  <span class="search-item-icon"
                    ><ArrowLeftRight class="w-4 h-4" /></span
                  >
                  <span class="search-item-body">
                    <span class="search-item-title"
                      >{t.transaction_type || "Transaction"} · {t.plot_id ||
                        t.parcel_id ||
                        t.id}</span
                    >
                    <span class="search-item-meta">{t.status}</span>
                  </span>
                </button>
              {/each}
            {/if}
          {/if}
        </div>
      {/if}
    </div>

    <!-- Breadcrumbs -->
    <nav class="breadcrumbs" aria-label="Breadcrumb">
      {#each crumbs as crumb, i (crumb.href + i)}
        {#if i > 0}
          <ChevronRight class="w-3.5 h-3.5 crumb-sep" />
        {/if}
        {#if i === crumbs.length - 1}
          <span class="crumb current">{crumb.label}</span>
        {:else}
          <a class="crumb" href={crumb.href}>{crumb.label}</a>
        {/if}
      {/each}
    </nav>

    <!-- Actions -->
    <div class="topbar-actions">
      <ThemeToggle />
      {#if showNotification}
        <div class="notif-wrapper">
          <button
            class="icon-btn notif-btn"
            on:click|stopPropagation={toggleNotifPanel}
          >
            <Bell class="w-5 h-5" />
            {#if unreadCount > 0}
              <span class="notif-badge"
                >{unreadCount > 99 ? "99+" : unreadCount}</span
              >
            {/if}
          </button>

          {#if showNotifPanel}
            <div class="notif-panel" on:click|stopPropagation>
              <div class="notif-header">
                <h3>Notifications</h3>
                {#if unreadCount > 0}
                  <button class="mark-all-btn" on:click={markAllRead}>
                    <CheckCheck class="w-3.5 h-3.5" />
                    Mark all read
                  </button>
                {/if}
              </div>

              <div class="notif-list">
                {#if notifications.length === 0}
                  <div class="notif-empty">
                    <Bell class="w-8 h-8 empty-icon" />
                    <p>No notifications yet</p>
                    <span>Transaction updates will appear here</span>
                  </div>
                {:else}
                  {#each notifications as notif (notif.id)}
                    <button
                      class="notif-item"
                      class:unread={!notif.is_read}
                      on:click={() => handleNotifClick(notif)}
                    >
                      <div
                        class="notif-icon-wrap"
                        style="background: {getNotifColor(
                          notif.type,
                        )}15; color: {getNotifColor(notif.type)};"
                      >
                        <svelte:component
                          this={getNotifIcon(notif.type)}
                          class="w-4 h-4"
                        />
                      </div>
                      <div class="notif-content">
                        <div class="notif-title">{notif.title}</div>
                        <div class="notif-message">{notif.message}</div>
                        <div class="notif-time">
                          <Clock class="w-3 h-3" />
                          {timeAgo(notif.created_at)}
                        </div>
                      </div>
                      {#if !notif.is_read}
                        <div class="unread-dot"></div>
                      {/if}
                    </button>
                  {/each}
                {/if}
              </div>
            </div>
          {/if}
        </div>
      {/if}

      <!-- User chip: avatar + name + role -->
      <div class="user-menu">
        <button
          class="user-chip"
          on:click|stopPropagation={() => {
            showUserMenu = !showUserMenu;
            showNotifPanel = false;
          }}
        >
          {#if inCompany}
            <span class="avatar org"><Briefcase size={18} /></span>
            <span class="user-meta">
              <span class="user-name">{$workspace.name}</span>
              <span class="user-role">as {(profileName || "you").split(" ")[0]}</span>
            </span>
          {:else}
          {#if avatarUrl}
            <img class="avatar-img" src={avatarUrl} alt={profileName} />
          {:else}
            <span class="avatar">{initials(profileName)}</span>
          {/if}
          <span class="user-meta">
            <span class="user-name">{profileName || "User"}</span>
            <span class="user-role">{profileRole}</span>
          </span>
          {/if}
        </button>
        {#if showUserMenu}
          <div class="dropdown-menu">
            {#if userType === "citizen" && work.orgs.length}
              <div class="ws-head">Working as</div>
              <button class="ws-item" class:on={!inCompany} on:click={() => workAs(null)}>
                <span class="ws-ic">{initials(profileName)}</span>
                <span class="ws-name">{profileName || "You"}<small>Your own account</small></span>
                {#if !inCompany}<Check size={16} />{/if}
              </button>
              {#each work.orgs as o (o.id)}
                <button class="ws-item" class:on={inCompany && $workspace.id === o.id} on:click={() => workAs(o)}>
                  <span class="ws-ic org"><Briefcase size={15} /></span>
                  <span class="ws-name">{o.name}<small>{o.verified ? `Company · ${o.member_role}` : "Waiting for checks"}</small></span>
                  {#if inCompany && $workspace.id === o.id}<Check size={16} />{/if}
                </button>
              {/each}
              <div class="ws-sep"></div>
            {/if}
            <button
              on:click={() => goto("/profile")}
              class="dropdown-item profile">My Profile</button
            >
            <button on:click={() => goto("/settings")} class="dropdown-item"
              >Settings</button
            >
            {#if !hasAdminAccess && userType === "citizen" && !work.orgs.length}
              <button on:click={() => goto("/company")} class="dropdown-item profile"
                >Start a company</button
              >
            {/if}
            <button on:click={handleLogout} class="dropdown-item">Logout</button
            >
          </div>
        {/if}
      </div>
    </div>
  </div>
  {#if inCompany}
    <div class="ws-banner" role="status">
      <Briefcase size={15} />
      <span>Working as <b>{$workspace.name}</b><em class="ws-more">. What you list, answer and offer is done for the company.</em></span>
      <button type="button" on:click={() => workAs(null)}>Switch back to you</button>
    </div>
  {/if}
</header>

<style>
  /* LANDLOCK-UNIFIED-CHROME: rail and top bar share the page canvas */
  /* ═══════════ Sidebar ═══════════ */
  .sidebar {
    position: fixed;
    top: 12px;
    left: 12px;
    bottom: 12px;
    width: 72px;
    background: var(--surface-card);
    display: flex;
    flex-direction: column;
    z-index: 200;
    overflow: hidden;
    transition: width 0.25s ease;
    box-shadow: 0 1px 2px rgba(16, 24, 40, 0.05);
    border-radius: 24px;
  }

  .sidebar.expanded {
    width: 240px;
    box-shadow: 0 12px 32px rgba(16, 24, 40, 0.14);
  }


  .side-brand {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    height: 64px;
    padding: 0 1.25rem;
    flex-shrink: 0;
    text-decoration: none;
    justify-content: flex-start;
  }

  .side-brand img {
    flex-shrink: 0;
  }

  .side-brand-name {
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--text-heading);
    letter-spacing: -0.5px;
    white-space: nowrap;
    opacity: 0;
    transition: opacity 0.2s;
  }

  .sidebar.expanded .side-brand-name {
    opacity: 1;
  }

  .side-nav {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    padding: 1rem 0.625rem;
    overflow-y: auto;
    overflow-x: hidden;
  }

  .side-link {
    display: flex;
    align-items: center;
    gap: 0.875rem;
    padding: 0.75rem 0.875rem;
    border-radius: 14px;
    text-decoration: none;
    color: var(--text-tertiary);
    font-weight: 500;
    font-size: 0.9375rem;
    white-space: nowrap;
    transition: all 0.2s;
    border: none;
    background: none;
    cursor: pointer;
    width: 100%;
    text-align: left;
  }

  .side-link:hover {
    background: var(--color-primary-soft);
    color: var(--text-strong);
  }
  .side-link.active {
    background: var(--color-primary);
    color: var(--text-on-primary);
  }

  .side-icon {
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .side-label {
    opacity: 0;
    transition: opacity 0.2s;
  }

  .sidebar.expanded .side-label {
    opacity: 1;
  }

  .side-footer {
    padding: 0.625rem;
  }

  .side-logout {
    color: var(--color-error);
  }
  .side-logout:hover {
    background: var(--color-error-soft);
    color: var(--color-error);
  }

  /* ═══════════ Topbar ═══════════ */
  .topbar {
    position: sticky;
    top: 0;
    z-index: 150;
    /* body.has-sidebar already reserves the rail's width */
    margin-left: 0;
    background: color-mix(in srgb, var(--surface-canvas) 88%, transparent);
    transition: margin-left 0.25s ease;
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
  }

  .topbar-inner {
    height: 72px;
    padding: 0 1.5rem;
    display: flex;
    align-items: center;
    gap: 1.25rem;
  }

  /* ── Search ── */
  .search-wrapper {
    position: relative;
    width: 320px;
    flex-shrink: 0;
  }

  .search-box {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    background: var(--surface-card);
    border: 1px solid transparent;
    border-radius: 999px;
    padding: 0 1rem;
    height: 44px;
    transition:
      border-color 0.2s,
      box-shadow 0.2s;
  }

  .search-box:focus-within {
    border-color: var(--color-primary);
    box-shadow: 0 0 0 3px rgba(0, 122, 61, 0.12);
    background: var(--surface-card);
  }

  .search-icon {
    color: var(--text-subtle);
    flex-shrink: 0;
  }

  .search-box input {
    flex: 1;
    border: none;
    outline: none;
    background: transparent;
    font-size: 0.875rem;
    color: var(--text-strong);
    min-width: 0;
  }

  .search-box input::placeholder {
    color: var(--text-subtle);
  }

  .search-clear {
    border: none;
    background: none;
    color: var(--text-subtle);
    cursor: pointer;
    display: flex;
    padding: 0.25rem;
    border-radius: 6px;
  }

  .search-clear:hover {
    color: var(--text-tertiary);
    background: var(--surface-strong);
  }

  .search-panel {
    position: absolute;
    top: calc(100% + 8px);
    left: 0;
    width: 100%;
    min-width: 360px;
    background: var(--surface-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.12);
    z-index: 1000;
    max-height: 420px;
    overflow-y: auto;
    animation: slideDown 0.15s ease-out;
  }

  .search-group-title {
    padding: 0.5rem 1rem 0.25rem;
    font-size: 0.6875rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-subtle);
  }

  .search-item {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    width: 100%;
    padding: 0.625rem 1rem;
    border: none;
    background: none;
    cursor: pointer;
    text-align: left;
    transition: background 0.15s;
  }

  .search-item:hover {
    background: var(--color-success-soft);
  }

  .search-item-icon {
    flex-shrink: 0;
    width: 32px;
    height: 32px;
    border-radius: 8px;
    background: rgba(0, 122, 61, 0.1);
    color: var(--color-primary);
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .search-item-body {
    min-width: 0;
    display: flex;
    flex-direction: column;
  }

  .search-item-title {
    font-size: 0.875rem;
    font-weight: 600;
    color: var(--text-heading);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .search-item-meta {
    font-size: 0.75rem;
    color: var(--text-tertiary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .search-empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 2rem 1.5rem;
    color: var(--text-subtle);
    text-align: center;
  }

  .search-empty .empty-icon {
    color: var(--border-strong);
    margin-bottom: 0.5rem;
  }
  .search-empty p {
    font-size: 0.875rem;
    font-weight: 600;
    color: var(--text-tertiary);
    margin: 0 0 0.25rem;
  }
  .search-empty span {
    font-size: 0.75rem;
  }

  /* ── Breadcrumbs ── */
  .breadcrumbs {
    display: flex;
    align-items: center;
    gap: 0.375rem;
    flex: 1;
    min-width: 0;
    overflow: hidden;
  }

  .crumb {
    font-size: 0.8125rem;
    color: var(--text-tertiary);
    text-decoration: none;
    white-space: nowrap;
    font-weight: 500;
  }

  a.crumb:hover {
    color: var(--color-primary);
  }

  .crumb.current {
    color: var(--text-heading);
    font-weight: 700;
  }

  .crumb-sep {
    color: var(--border-strong);
    flex-shrink: 0;
  }

  /* ── Actions ── */
  .topbar-actions {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    flex-shrink: 0;
  }

  .icon-btn {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    border: none;
    background: var(--surface-card);
    color: var(--text-tertiary);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s;
  }

  .icon-btn:hover {
    background: var(--surface-sunken);
    color: var(--text-body);
  }

  /* ── Notification bell ── */
  .notif-wrapper {
    position: relative;
  }
  .notif-btn {
    position: relative;
  }

  .notif-badge {
    position: absolute;
    top: -4px;
    right: -4px;
    background: var(--color-error);
    color: var(--text-on-primary);
    font-size: 0.625rem;
    font-weight: 700;
    min-width: 18px;
    height: 18px;
    border-radius: 9px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0 4px;
    line-height: 1;
    border: 2px solid var(--surface-card);
  }

  /* ── Notification panel ── */
  .notif-panel {
    position: absolute;
    top: calc(100% + 8px);
    right: 0;
    width: 400px;
    max-height: 520px;
    background: var(--surface-card);
    border: 1px solid var(--border);
    border-radius: 12px;
    box-shadow: 0 8px 30px rgba(0, 0, 0, 0.12);
    display: flex;
    flex-direction: column;
    overflow: hidden;
    z-index: 1000;
    animation: slideDown 0.15s ease-out;
  }

  @keyframes slideDown {
    from {
      opacity: 0;
      transform: translateY(-8px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }

  .notif-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.875rem 1rem;
    border-bottom: 1px solid var(--border);
    background: var(--surface-subtle);
  }

  .notif-header h3 {
    font-size: 0.9375rem;
    font-weight: 700;
    color: var(--text-heading);
    margin: 0;
  }

  .mark-all-btn {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    background: none;
    border: none;
    color: var(--color-primary);
    font-size: 0.75rem;
    font-weight: 600;
    cursor: pointer;
    padding: 0.25rem 0.5rem;
    border-radius: 6px;
    transition: background 0.15s;
  }

  .mark-all-btn:hover {
    background: var(--color-success-soft);
  }

  .notif-list {
    overflow-y: auto;
    flex: 1;
    max-height: 440px;
  }

  .notif-empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 3rem 1.5rem;
    color: var(--text-subtle);
  }

  .empty-icon {
    color: var(--border-strong);
    margin-bottom: 0.75rem;
  }

  .notif-empty p {
    font-size: 0.875rem;
    font-weight: 600;
    color: var(--text-tertiary);
    margin: 0 0 0.25rem;
  }

  .notif-empty span {
    font-size: 0.75rem;
    color: var(--text-subtle);
  }

  .notif-item {
    display: flex;
    align-items: flex-start;
    gap: 0.75rem;
    width: 100%;
    padding: 0.875rem 1rem;
    border: none;
    background: none;
    cursor: pointer;
    text-align: left;
    border-bottom: 1px solid var(--border-subtle);
    transition: background 0.15s;
    position: relative;
  }

  .notif-item:hover {
    background: var(--surface-subtle);
  }
  .notif-item:last-child {
    border-bottom: none;
  }

  .notif-item.unread {
    background: var(--color-success-soft);
  }
  .notif-item.unread:hover {
    background: var(--color-success-soft);
  }

  .notif-icon-wrap {
    flex-shrink: 0;
    width: 36px;
    height: 36px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .notif-content {
    flex: 1;
    min-width: 0;
  }

  .notif-title {
    font-size: 0.8125rem;
    font-weight: 600;
    color: var(--text-heading);
    margin-bottom: 0.125rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .notif-message {
    font-size: 0.75rem;
    color: var(--text-tertiary);
    line-height: 1.4;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }

  .notif-time {
    display: flex;
    align-items: center;
    gap: 0.25rem;
    font-size: 0.6875rem;
    color: var(--text-subtle);
    margin-top: 0.375rem;
  }

  .unread-dot {
    flex-shrink: 0;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--color-primary);
    margin-top: 0.5rem;
  }

  /* ── User chip ── */
  .user-menu {
    position: relative;
  }

  .user-chip {
    display: flex;
    align-items: center;
    gap: 0.625rem;
    padding: 0.3rem 0.9rem 0.3rem 0.3rem;
    border-radius: 999px;
    border: 1px solid transparent;
    background: var(--surface-card);
    cursor: pointer;
    transition: all 0.2s;
  }

  .user-chip:hover {
    background: var(--surface-sunken);
    border-color: var(--border);
  }

  .avatar {
    width: 40px;
    height: 40px;
    border-radius: 10px;
    background: var(--color-primary);
    color: var(--text-on-primary);
    display: flex;
    align-items: center;
    justify-content: center;
    font-weight: 600;
    font-size: 0.875rem;
    flex-shrink: 0;
  }

  .avatar-img {
    width: 40px;
    height: 40px;
    border-radius: 10px;
    object-fit: cover;
    flex-shrink: 0;
  }

  .user-meta {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    line-height: 1.2;
  }

  .user-name {
    font-size: 0.8125rem;
    font-weight: 700;
    color: var(--text-heading);
    white-space: nowrap;
  }

  .user-role {
    font-size: 0.6875rem;
    color: var(--text-tertiary);
    font-weight: 500;
    white-space: nowrap;
  }

  .dropdown-menu {
    position: absolute;
    top: 100%;
    right: 0;
    margin-top: 0.5rem;
    background: var(--surface-card);
    border: 1px solid var(--border);
    border-radius: 8px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
    min-width: 150px;
    width: max-content;
    max-width: min(300px, calc(100vw - 2rem));
    z-index: 1000;
    overflow: hidden;
  }

  .dropdown-item {
    display: block;
    width: 100%;
    text-align: left;
    padding: 0.75rem 1rem;
    border: none;
    background: none;
    cursor: pointer;
    color: var(--color-error);
    font-weight: 600;
    font-size: 0.875rem;
  }

  .avatar.org {
    background: var(--color-primary-soft);
    color: var(--color-primary);
  }
  .ws-head {
    padding: 0.7rem 1rem 0.3rem;
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--text-muted);
  }
  .ws-item {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    width: 100%;
    padding: 0.55rem 1rem;
    border: none;
    background: none;
    cursor: pointer;
    text-align: left;
    color: var(--text-heading);
    font: inherit;
  }
  .ws-item:hover { background: var(--surface-sunken); }
  .ws-item.on { color: var(--color-primary); }
  .ws-ic {
    width: 30px;
    height: 30px;
    border-radius: 9px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--color-primary);
    color: var(--text-on-primary);
    font-weight: 700;
    font-size: 0.85rem;
  }
  .ws-ic.org { background: var(--color-primary-soft); color: var(--color-primary); }
  .ws-name {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    font-weight: 600;
    font-size: 0.875rem;
    overflow-wrap: anywhere;
  }
  .ws-name small { font-weight: 500; font-size: 0.75rem; color: var(--text-muted); }
  .ws-sep { height: 1px; background: var(--border-subtle); margin: 0.35rem 0; }
  .ws-banner {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
    margin: 0 1.5rem 0.5rem;
    padding: 0.5rem 0.9rem;
    border-radius: 14px;
    background: var(--color-primary-soft);
    color: var(--color-primary);
    font-size: 0.85rem;
  }
  .ws-banner span { flex: 1; min-width: 0; color: var(--text-body); }
  .ws-banner b { color: var(--text-heading); }
  .ws-more { font-style: normal; }
  .ws-banner button {
    border: none;
    background: var(--color-primary);
    color: var(--text-on-primary);
    border-radius: 999px;
    padding: 0.35rem 0.85rem;
    font: inherit;
    font-weight: 700;
    font-size: 0.8rem;
    cursor: pointer;
  }
  .dropdown-item.profile {
    color: var(--text-body);
  }
  .dropdown-item.profile:hover {
    background: var(--surface-sunken);
  }
  .dropdown-item:hover {
    background: var(--color-error-soft);
  }

  /* ═══════════ Phone tab bar ═══════════ */
  .bottom-nav {
    display: none;
  }

  /* ── Responsive ── */
  @media (max-width: 1100px) {
    .breadcrumbs {
      display: none;
    }
    .search-wrapper {
      width: 260px;
    }
  }

  @media (max-width: 768px) {
    .sidebar {
      width: 0;
      border-right: none;
    }
    .sidebar.expanded {
      width: 0;
    }
    .topbar {
      margin-left: 0;
    }
    .topbar-inner {
      padding: 0 1rem;
      gap: 0.75rem;
    }
    .search-wrapper {
      flex: 1;
      min-width: 0;
      width: auto;
    }
    .user-meta {
      display: none;
    }
    .ws-banner {
      margin: 0 1rem 0.5rem;
      font-size: 0.8rem;
      flex-wrap: nowrap;
    }
    .ws-more {
      display: none;
    }
    .ws-banner span {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .ws-banner button {
      white-space: nowrap;
    }
    .notif-panel {
      width: calc(100vw - 2rem);
      right: -0.5rem;
    }
    .side-brand,
    .side-nav,
    .side-footer {
      display: none;
    }
    .bottom-nav {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 200;
      display: flex;
      gap: 0.25rem;
      height: calc(var(--bottom-nav-height, 64px) + env(safe-area-inset-bottom, 0px));
      padding: 0 0.5rem env(safe-area-inset-bottom, 0px);
      background: var(--surface-card);
      border-top: 1px solid var(--border);
      box-shadow: 0 -2px 10px rgba(0, 0, 0, 0.05);
      overflow-x: auto;
      scrollbar-width: none;
    }
    .bottom-nav::-webkit-scrollbar {
      display: none;
    }
    .bottom-link {
      flex: 1 0 auto;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 0.2rem;
      min-width: 64px;
      padding: 0 0.5rem;
      border: none;
      background: none;
      color: var(--text-tertiary);
      font-size: 0.6875rem;
      font-weight: 500;
      line-height: 1.1;
      text-align: center;
      text-decoration: none;
      white-space: nowrap;
      cursor: pointer;
    }
    .bottom-link.active {
      color: var(--color-primary);
      font-weight: 600;
    }
    .bottom-logout {
      color: var(--color-error);
    }
  }
</style>
