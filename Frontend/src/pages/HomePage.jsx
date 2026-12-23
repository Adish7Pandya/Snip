import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Archive,
  ArrowLeft,
  Bell,
  Check,
  Copy,
  ExternalLink,
  FileBarChart2,
  FolderOpen,
  Link2,
  LogOut,
  Mail,
  Palette,
  Pencil,
  Plus,
  QrCode,
  RefreshCw,
  RotateCcw,
  Share2,
  Shield,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import {
  addWorkspaceMember,
  archiveWorkspace,
  createLink,
  createReport,
  createShare,
  createWorkspace,
  deleteLink,
  deleteShare,
  getCurrentUser,
  getEmailLog,
  getInvites,
  getLinks,
  getNotifications,
  getQrImage,
  getReports,
  getSharedWithMe,
  getShares,
  getTrash,
  getWorkspaceMembers,
  getWorkspaces,
  inviteUser,
  logout,
  markAllNotificationsRead,
  updateNotificationPref,
  reportDownloadUrl,
  removeWorkspaceMember,
  resendInvite,
  restoreLink,
  retryEmail,
  retryFailedEmails,
  updateLink,
  updateWorkspaceMember,
} from "../api.js";
import Alert from "../components/Alert.jsx";
import Button from "../components/Button.jsx";
import Card from "../components/Card.jsx";
import CustomShortLinkBox from "../components/CustomShortLinkBox.jsx";
import Field from "../components/Field.jsx";
import Logo from "../components/Logo.jsx";
import Modal from "../components/Modal.jsx";
import QrCard from "../components/QrCard.jsx";
import Skeleton from "../components/Skeleton.jsx";

function CopyCodeButton({ code }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(`${window.location.origin}/${code}`);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard may be unavailable.
    }
  }

  return (
    <button
      type="button"
      onClick={handleCopy}
      aria-label={copied ? "Copied" : `Copy snip.to/${code}`}
      className="inline-flex items-center gap-1 rounded-[var(--r-control-inner)] px-2 py-1 font-mono-code text-xs font-medium text-[var(--jet-black)] hover:bg-[var(--surface-subtle)] transition-colors"
    >
      <span>snip.to/{code}</span>
      {copied ? (
        <Check size={13} strokeWidth={2} aria-hidden="true" />
      ) : (
        <Copy size={13} strokeWidth={1.75} className="text-[var(--blue-slate)]" aria-hidden="true" />
      )}
    </button>
  );
}

// The API sends a type and a body; the heading is chosen here from the type.
const NOTIFICATION_TITLES = {
  "report.ready": "Your report is ready",
  "link.shared": "A link was shared with you",
};

function HomePage() {
  const navigate = useNavigate();
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [tab, setTab] = useState("workspaces");
  const [workspaces, setWorkspaces] = useState([]);
  const [activeWsId, setActiveWsId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Workspace data
  const [links, setLinks] = useState([]);
  const [trash, setTrash] = useState([]);
  const [members, setMembers] = useState([]);
  const [sharedLinks, setSharedLinks] = useState([]);
  const [invites, setInvites] = useState([]);
  const [emails, setEmails] = useState([]);
  const [reports, setReports] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [prefs, setPrefs] = useState({
    "link.shared": { in_app: true, email: true },
    "report.ready": { in_app: true, email: true },
  });
  const [reportBusy, setReportBusy] = useState(false);
  const [reportForm, setReportForm] = useState(() => {
    const today = new Date().toISOString().slice(0, 10);
    const monthAgo = new Date(Date.now() - 30 * 24 * 60 * 60 * 1000)
      .toISOString()
      .slice(0, 10);
    return { date_from: monthAgo, date_to: today, file_format: "pdf" };
  });
  const [loadingView, setLoadingView] = useState(false);

  // Selected link detail
  const [selectedLink, setSelectedLink] = useState(null);
  const [qrUrl, setQrUrl] = useState("");
  const [qrBusy, setQrBusy] = useState(null);
  const [shares, setShares] = useState([]);

  // Forms / Modals
  const [newWsOpen, setNewWsOpen] = useState(false);
  const [wsName, setWsName] = useState("");
  const [wsDesc, setWsDesc] = useState("");
  const [wsBusy, setWsBusy] = useState(false);

  const [destInput, setDestInput] = useState("");
  const [titleInput, setTitleInput] = useState("");
  const [creatingLink, setCreatingLink] = useState(false);

  const [editLinkOpen, setEditLinkOpen] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editDest, setEditDest] = useState("");
  const [editBusy, setEditBusy] = useState(false);

  const [shareOpen, setShareOpen] = useState(false);
  const [shareEmail, setShareEmail] = useState("");
  const [shareDays, setShareDays] = useState("30");
  const [shareBusy, setShareBusy] = useState(false);

  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState("member");
  const [memberBusy, setMemberBusy] = useState(false);

  const [inviteOpen, setInviteOpen] = useState(false);
  const [invName, setInvName] = useState("");
  const [invEmail, setInvEmail] = useState("");
  const [invRole, setInvRole] = useState("member");
  const [invBusy, setInvBusy] = useState(false);

  const activeWs = workspaces.find((w) => w.id === activeWsId) || null;
  const wsRole = activeWs?.role || "";
  const isAdmin = user?.role === "admin";
  const isCoordinator = wsRole === "coordinator";
  const canCreateLink = wsRole === "coordinator" || wsRole === "member";

  function canEditLink(link) {
    if (!user || !link) return false;
    return wsRole === "coordinator" || String(link.owner_id) === String(user.id);
  }

  function showNotice(msg) {
    setNotice(msg);
    setError("");
    setTimeout(() => {
      setNotice((prev) => (prev === msg ? "" : prev));
    }, 3200);
  }

  // Initial auth + workspaces load
  useEffect(() => {
    let cancelled = false;
    getCurrentUser()
      .then((u) => {
        if (cancelled) return;
        setUser(u);
        return getWorkspaces().then((wsList) => {
          if (cancelled) return;
          setWorkspaces(wsList || []);
          if (wsList && wsList.length > 0) {
            setActiveWsId(wsList[0].id);
          }
          if (u.role === "admin") {
            setTab("admin");
          }
        });
      })
      .catch(() => {
        if (!cancelled) navigate("/login", { replace: true });
      })
      .finally(() => {
        if (!cancelled) setAuthLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [navigate]);

  const loadWorkspaces = useCallback(async () => {
    const wsList = await getWorkspaces();
    setWorkspaces(wsList || []);
    if (wsList && wsList.length > 0 && !wsList.some((w) => w.id === activeWsId)) {
      setActiveWsId(wsList[0].id);
    }
  }, [activeWsId]);

  const loadLinks = useCallback(async () => {
    if (!activeWsId) {
      setLinks([]);
      return;
    }
    setLoadingView(true);
    try {
      const data = await getLinks(activeWsId);
      setLinks(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, [activeWsId]);

  const loadTrash = useCallback(async () => {
    if (!activeWsId) {
      setTrash([]);
      return;
    }
    setLoadingView(true);
    try {
      const data = await getTrash(activeWsId);
      setTrash(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, [activeWsId]);

  const loadMembers = useCallback(async () => {
    if (!activeWsId) {
      setMembers([]);
      return;
    }
    setLoadingView(true);
    try {
      const data = await getWorkspaceMembers(activeWsId);
      setMembers(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, [activeWsId]);

  const loadShared = useCallback(async () => {
    setLoadingView(true);
    try {
      const data = await getSharedWithMe();
      setSharedLinks(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, []);

  const loadInvites = useCallback(async () => {
    if (!isAdmin) return;
    setLoadingView(true);
    try {
      const data = await getInvites();
      setInvites(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, [isAdmin]);

  // Load the admin email log (every send attempt and its result).
  const loadEmails = useCallback(async () => {
    if (!isAdmin) return;
    setLoadingView(true);
    try {
      const data = await getEmailLog();
      setEmails(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, [isAdmin]);

  const loadReports = useCallback(async () => {
    setLoadingView(true);
    try {
      const data = await getReports();
      setReports(data || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    setLoadingView(true);
    try {
      const data = await getNotifications();
      setNotifications(data?.items || []);
      setUnreadCount(data?.unread_count || 0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingView(false);
    }
  }, []);

  // Save one preference change right away and show the new value.
  const handlePrefChange = useCallback(
    async (eventType, field, value) => {
      const next = { ...prefs[eventType], [field]: value };
      try {
        await updateNotificationPref({ event_type: eventType, ...next });
        setPrefs((current) => ({ ...current, [eventType]: next }));
      } catch (err) {
        setError(err.message);
      }
    },
    [prefs],
  );

  const handleMarkNotificationsRead = useCallback(async () => {
    try {
      await markAllNotificationsRead();
      setNotifications((items) =>
        items.map((item) => ({ ...item, read_at: item.read_at || new Date().toISOString() })),
      );
      setUnreadCount(0);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  // Workspace shown in the Reports dropdown: the chosen one, else the active one,
  // else the first in the list (what the browser would display anyway).
  const reportWorkspaceId = [reportForm.workspace_id, activeWsId].find((id) =>
    workspaces.some((w) => w.id === id),
  ) || workspaces[0]?.id || "";

  const handleCreateReport = useCallback(
    async (override = null) => {
      const source = override || reportForm;
      const workspaceId = source.workspace_id || reportWorkspaceId;
      if (!workspaceId) {
        setError("Choose a workspace first.");
        return;
      }
      setError("");
      setNotice("");
      setReportBusy(true);
      try {
        const key =
          typeof crypto !== "undefined" && crypto.randomUUID
            ? crypto.randomUUID()
            : `${Date.now()}-${Math.random()}`;
        const created = await createReport(
          {
            workspace_id: workspaceId,
            date_from: source.date_from,
            date_to: source.date_to,
            file_format: source.file_format,
          },
          key,
        );
        setNotice("Report queued. It will appear below when it is ready.");
        setReports((current) => [
          created,
          ...current.filter((r) => r.id !== created.id),
        ]);
      } catch (err) {
        setError(err.message);
      } finally {
        setReportBusy(false);
      }
    },
    [reportWorkspaceId, reportForm],
  );

  useEffect(() => {
    if (!user) return;
    setSelectedLink(null);
    setError("");
    if (tab === "links") loadLinks();
    if (tab === "trash") loadTrash();
    if (tab === "people") loadMembers();
    if (tab === "shared") loadShared();
    if (tab === "admin") loadInvites();
    if (tab === "emails") loadEmails();
    if (tab === "reports") loadReports();
    if (tab === "notifications") loadNotifications();
  }, [
    tab,
    activeWsId,
    user,
    loadLinks,
    loadTrash,
    loadMembers,
    loadShared,
    loadInvites,
    loadEmails,
    loadReports,
    loadNotifications,
  ]);

  // Keep the bell badge and running reports fresh without a page reload.
  useEffect(() => {
    if (!user) return undefined;
    const timer = setInterval(async () => {
      try {
        const data = await getNotifications();
        setUnreadCount(data?.unread_count || 0);
        if (tab === "notifications") setNotifications(data?.items || []);
        if (tab === "reports") setReports((await getReports()) || []);
      } catch {
        // Ignore a failed poll; the next one will try again.
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [user, tab]);

  // Load QR image when selecting a link
  useEffect(() => {
    let activeUrl = "";
    let cancelled = false;
    if (!selectedLink) {
      setQrUrl("");
      setShares([]);
      return undefined;
    }
    getQrImage(selectedLink.id, "svg")
      .then((blob) => {
        if (cancelled) return;
        activeUrl = URL.createObjectURL(blob);
        setQrUrl(activeUrl);
      })
      .catch(() => {
        if (!cancelled) setQrUrl("");
      });

    if (canEditLink(selectedLink)) {
      getShares(selectedLink.id)
        .then((list) => {
          if (!cancelled) setShares(list || []);
        })
        .catch(() => {
          if (!cancelled) setShares([]);
        });
    }

    return () => {
      cancelled = true;
      if (activeUrl) URL.revokeObjectURL(activeUrl);
    };
  }, [selectedLink]); // eslint-disable-line react-hooks/exhaustive-deps

  async function handleLogout() {
    try {
      await logout();
    } finally {
      navigate("/login", { replace: true });
    }
  }

  async function handleCreateWorkspace(e) {
    e.preventDefault();
    setWsBusy(true);
    setError("");
    try {
      const created = await createWorkspace({
        name: wsName.trim(),
        description: wsDesc.trim(),
        members: [],
      });
      await loadWorkspaces();
      if (created?.id) setActiveWsId(created.id);
      setWsName("");
      setWsDesc("");
      setNewWsOpen(false);
      showNotice("Workspace created.");
    } catch (err) {
      setError(err.message);
    } finally {
      setWsBusy(false);
    }
  }

  async function handleArchiveWorkspace() {
    if (!activeWs) return;
    try {
      await archiveWorkspace(activeWs.id);
      await loadWorkspaces();
      showNotice("Workspace archived.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateLink(e) {
    e.preventDefault();
    if (!activeWsId) return;
    setCreatingLink(true);
    setError("");
    try {
      const created = await createLink({
        workspace_id: activeWsId,
        destination: destInput.trim(),
        title: titleInput.trim(),
      });
      setDestInput("");
      setTitleInput("");
      await loadLinks();
      showNotice(`Created short link snip.to/${created.code}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreatingLink(false);
    }
  }

  async function handleUpdateLink(e) {
    e.preventDefault();
    if (!selectedLink) return;
    setEditBusy(true);
    setError("");
    try {
      const updated = await updateLink(selectedLink.id, {
        title: editTitle.trim(),
        destination: editDest.trim(),
      });
      setSelectedLink({ ...selectedLink, ...updated });
      setEditLinkOpen(false);
      await loadLinks();
      showNotice("Link updated.");
    } catch (err) {
      setError(err.message);
    } finally {
      setEditBusy(false);
    }
  }

  async function handleDeleteLink(linkId) {
    setError("");
    try {
      await deleteLink(linkId);
      setSelectedLink(null);
      await loadLinks();
      showNotice("Link moved to Trash.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRestoreLink(linkId) {
    setError("");
    try {
      await restoreLink(linkId);
      await loadTrash();
      showNotice("Link restored.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDownloadQr(format) {
    if (!selectedLink) return;
    setQrBusy(format);
    try {
      const blob = await getQrImage(selectedLink.id, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `snip-${selectedLink.code}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setQrBusy(null);
    }
  }

  async function handleCreateShare(e) {
    e.preventDefault();
    if (!selectedLink) return;
    setShareBusy(true);
    setError("");
    try {
      const daysVal = shareDays === "null" ? null : Number(shareDays);
      await createShare(selectedLink.id, {
        email: shareEmail.trim(),
        days: daysVal,
      });
      setShareEmail("");
      const updatedShares = await getShares(selectedLink.id);
      setShares(updatedShares || []);
      setShareOpen(false);
      showNotice("Link shared with Viewer.");
    } catch (err) {
      setError(err.message);
    } finally {
      setShareBusy(false);
    }
  }

  async function handleDeleteShare(userId) {
    if (!selectedLink) return;
    try {
      await deleteShare(selectedLink.id, userId);
      setShares((prev) => prev.filter((s) => s.user_id !== userId));
      showNotice("Share removed.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAddMember(e) {
    e.preventDefault();
    if (!activeWsId) return;
    setMemberBusy(true);
    setError("");
    try {
      await addWorkspaceMember(activeWsId, {
        email: memberEmail.trim(),
        role: memberRole,
      });
      setMemberEmail("");
      await loadMembers();
      showNotice("Member added to workspace.");
    } catch (err) {
      setError(err.message);
    } finally {
      setMemberBusy(false);
    }
  }

  async function handleUpdateMemberRole(userId, role) {
    if (!activeWsId) return;
    try {
      await updateWorkspaceMember(activeWsId, userId, role);
      await loadMembers();
      showNotice("Member role updated.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRemoveMember(userId) {
    if (!activeWsId) return;
    try {
      await removeWorkspaceMember(activeWsId, userId);
      await loadMembers();
      showNotice("Member removed.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleInviteUser(e) {
    e.preventDefault();
    setInvBusy(true);
    setError("");
    try {
      await inviteUser({
        full_name: invName.trim(),
        email: invEmail.trim(),
        role: invRole,
      });
      setInvName("");
      setInvEmail("");
      setInviteOpen(false);
      await loadInvites();
      showNotice("Invite sent.");
    } catch (err) {
      setError(err.message);
    } finally {
      setInvBusy(false);
    }
  }

  // Retry one failed email, then refresh the log.
  async function handleRetryEmail(emailId) {
    try {
      await retryEmail(emailId);
      showNotice("Email queued again.");
      await loadEmails();
    } catch (err) {
      setError(err.message);
    }
  }

  // Retry every failed email, then refresh the log.
  async function handleRetryAllFailed() {
    try {
      const result = await retryFailedEmails();
      showNotice(result.message);
      await loadEmails();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleResendInvite(userId) {
    try {
      await resendInvite(userId);
      await loadInvites();
      showNotice("New invite sent. The previous link is now revoked.");
    } catch (err) {
      setError(err.message);
    }
  }

  if (authLoading) {
    return (
      <div className="min-h-screen bg-[var(--light-cyan)] p-8">
        <div className="mx-auto max-w-5xl space-y-6">
          <Skeleton className="h-10 w-40" />
          <div className="grid gap-4 md:grid-cols-3">
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
          </div>
        </div>
      </div>
    );
  }

  const navItems = [
    { id: "workspaces", label: "Workspaces", icon: FolderOpen, show: true },
    { id: "links", label: "Links", icon: Link2, show: workspaces.length > 0 },
    { id: "people", label: "People", icon: Users, show: workspaces.length > 0 && wsRole !== "viewer" },
    { id: "trash", label: "Trash", icon: Trash2, show: workspaces.length > 0 && wsRole !== "viewer" },
    { id: "shared", label: "Shared with me", icon: Share2, show: true },
    { id: "reports", label: "Reports", icon: FileBarChart2, show: true },
    {
      id: "notifications",
      label: unreadCount ? `Notifications (${unreadCount})` : "Notifications",
      icon: Bell,
      show: true,
    },
    { id: "admin", label: "Admin invites", icon: Shield, show: isAdmin },
    { id: "emails", label: "Email log", icon: Mail, show: isAdmin },
  ].filter((item) => item.show);

  return (
    <div className="min-h-screen bg-[var(--light-cyan)] flex flex-col md:flex-row">
      {/* Sidebar */}
      <aside className="w-full md:w-64 shrink-0 border-b md:border-b-0 md:border-r border-[var(--border-default)] bg-[var(--surface-subtle)] p-4 flex flex-col gap-5">
        <div className="flex items-center justify-between px-1">
          <Logo size="sm" />
          <span className="snip-badge snip-badge-dark capitalize">{user?.role}</span>
        </div>

        {workspaces.length > 0 && (
          <div className="space-y-1">
            <label
              htmlFor="ws-select"
              className="block px-1 text-xs font-medium text-[var(--blue-slate)]"
            >
              Active workspace
            </label>
            <select
              id="ws-select"
              value={activeWsId}
              onChange={(e) => setActiveWsId(e.target.value)}
              className="snip-input text-sm font-medium"
            >
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </div>
        )}

        <nav className="flex flex-row md:flex-col gap-1 overflow-x-auto" aria-label="Primary">
          {navItems.map(({ id, label, icon: Icon }) => {
            const active = tab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`flex items-center gap-2.5 rounded-[var(--r-control)] px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors ${
                  active
                    ? "bg-[var(--jet-black)] text-[var(--light-cyan)]"
                    : "text-[var(--blue-slate)] hover:bg-[var(--light-blue)] hover:text-[var(--jet-black)]"
                }`}
              >
                <Icon size={16} strokeWidth={1.75} aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
          <Link
            to="/design"
            className="flex items-center gap-2.5 rounded-[var(--r-control)] px-3 py-2 text-sm font-medium whitespace-nowrap text-[var(--blue-slate)] hover:bg-[var(--light-blue)] hover:text-[var(--jet-black)] transition-colors"
          >
            <Palette size={16} strokeWidth={1.75} aria-hidden="true" />
            <span>Design system</span>
          </Link>
        </nav>

        <div className="mt-auto hidden md:flex flex-col gap-3 border-t border-[var(--border-default)] pt-4">
          <div className="px-1">
            <p className="text-sm font-semibold text-[var(--jet-black)] truncate">
              {user?.name}
            </p>
            <p className="text-xs text-[var(--blue-slate)] truncate">{user?.email}</p>
          </div>
          <Button variant="secondary" size="sm" fullWidth onClick={handleLogout}>
            <LogOut size={14} strokeWidth={1.75} aria-hidden="true" />
            <span>Sign out</span>
          </Button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 p-5 md:p-8 lg:p-10 animate-fade-up">
        <div className="mx-auto max-w-5xl space-y-6">
          <Alert type="error">{error}</Alert>
          <Alert type="success">{notice}</Alert>

          {/* WORKSPACES TAB */}
          {tab === "workspaces" && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                    Workspaces
                  </h1>
                  <p className="mt-1 text-sm text-[var(--blue-slate)]">
                    {workspaces.length} active workspace{workspaces.length === 1 ? "" : "s"} you belong to.
                  </p>
                </div>
                {(isAdmin || user?.role === "coordinator") && (
                  <Button onClick={() => setNewWsOpen(true)}>
                    <Plus size={15} strokeWidth={1.75} aria-hidden="true" />
                    <span>New workspace</span>
                  </Button>
                )}
              </div>

              {workspaces.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">
                    No workspaces yet. Coordinators and Admins can create one to start shortening links.
                  </p>
                </Card>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  {workspaces.map((ws) => (
                    <Card
                      key={ws.id}
                      interactive
                      className="flex flex-col justify-between gap-4"
                    >
                      <div>
                        <div className="flex items-start justify-between gap-3">
                          <h2 className="text-lg font-semibold text-[var(--jet-black)]">
                            {ws.name}
                          </h2>
                          <span className="snip-badge snip-badge-light capitalize">
                            {ws.role}
                          </span>
                        </div>
                        <p className="mt-1.5 text-sm text-[var(--blue-slate)]">
                          {ws.description || "No description provided."}
                        </p>
                      </div>
                      <div className="flex items-center justify-between pt-2 border-t border-[var(--border-subtle)]">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            setActiveWsId(ws.id);
                            setTab("links");
                          }}
                        >
                          <Link2 size={14} strokeWidth={1.75} aria-hidden="true" />
                          <span>Open links</span>
                        </Button>
                        {ws.role === "coordinator" && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => {
                              setActiveWsId(ws.id);
                              handleArchiveWorkspace();
                            }}
                          >
                            <Archive size={14} strokeWidth={1.75} aria-hidden="true" />
                            <span>Archive</span>
                          </Button>
                        )}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* LINKS TAB & LINK DETAIL */}
          {tab === "links" && !selectedLink && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                  Links
                </h1>
                <p className="mt-1 text-sm text-[var(--blue-slate)]">
                  {activeWs?.name} · {links.length} link{links.length === 1 ? "" : "s"}
                </p>
              </div>

              {canCreateLink && (
                <Card>
                  <form onSubmit={handleCreateLink} className="grid gap-3 md:grid-cols-12 items-end">
                    <div className="md:col-span-5">
                      <Field
                        id="link-dest"
                        label="Destination URL"
                        type="url"
                        placeholder="https://example.com/campaign"
                        required
                        value={destInput}
                        onChange={(e) => setDestInput(e.target.value)}
                      />
                    </div>
                    <div className="md:col-span-4">
                      <Field
                        id="link-title"
                        label="Title (optional)"
                        type="text"
                        placeholder="Diwali campaign page"
                        value={titleInput}
                        onChange={(e) => setTitleInput(e.target.value)}
                      />
                    </div>
                    <div className="md:col-span-3">
                      <Button type="submit" fullWidth busy={creatingLink}>
                        <Plus size={15} strokeWidth={1.75} aria-hidden="true" />
                        <span>Create link</span>
                      </Button>
                    </div>
                  </form>
                  <p className="mt-2.5 text-xs text-[var(--blue-slate)]">
                    Short codes are automatically generated as 7-character base62 identifiers.
                  </p>
                </Card>
              )}

              {loadingView ? (
                <div className="space-y-3">
                  <Skeleton className="h-14" />
                  <Skeleton className="h-14" />
                </div>
              ) : links.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">
                    No links in this workspace yet.
                  </p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">Short link</th>
                          <th className="px-4 py-3">Title & destination</th>
                          <th className="px-4 py-3">Owner</th>
                          <th className="px-4 py-3 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {links.map((link) => (
                          <tr
                            key={link.id}
                            className="hover:bg-[var(--surface-subtle)] transition-colors"
                          >
                            <td className="px-4 py-3 whitespace-nowrap">
                              <CopyCodeButton code={link.code} />
                            </td>
                            <td className="px-4 py-3 min-w-[220px]">
                              <button
                                type="button"
                                onClick={() => setSelectedLink(link)}
                                className="text-left group"
                              >
                                <p className="font-medium text-[var(--jet-black)] group-hover:underline">
                                  {link.title || "Untitled link"}
                                </p>
                                <p className="text-xs text-[var(--blue-slate)] truncate max-w-sm">
                                  {link.destination}
                                </p>
                              </button>
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap text-[var(--blue-slate)]">
                              {link.owner_name}
                            </td>
                            <td className="px-4 py-3 whitespace-nowrap text-right">
                              <Button
                                variant="secondary"
                                size="sm"
                                onClick={() => setSelectedLink(link)}
                              >
                                <QrCode size={13} strokeWidth={1.75} aria-hidden="true" />
                                <span>Details</span>
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}

          {/* LINK DETAIL VIEW */}
          {tab === "links" && selectedLink && (
            <div className="space-y-6 animate-fade-up">
              <button
                type="button"
                onClick={() => setSelectedLink(null)}
                className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--blue-slate)] hover:text-[var(--jet-black)] transition-colors"
              >
                <ArrowLeft size={15} strokeWidth={1.75} aria-hidden="true" />
                <span>Back to links</span>
              </button>

              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 space-y-2">
                  <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                    {selectedLink.title || "Untitled link"}
                  </h1>
                  <p className="text-sm text-[var(--blue-slate)] break-all">
                    {selectedLink.destination}
                  </p>
                  <p className="text-xs text-[var(--blue-slate)]">
                    Owner: {selectedLink.owner_name}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={`/${encodeURIComponent(selectedLink.code)}`}
                    target="_blank"
                    rel="noreferrer"
                    className="snip-btn snip-btn-secondary snip-btn-sm"
                  >
                    <ExternalLink size={13} strokeWidth={1.75} aria-hidden="true" />
                    <span>Open</span>
                  </a>
                  {canEditLink(selectedLink) && (
                    <>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => setShareOpen(true)}
                      >
                        <Share2 size={13} strokeWidth={1.75} aria-hidden="true" />
                        <span>Share</span>
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setEditTitle(selectedLink.title || "");
                          setEditDest(selectedLink.destination);
                          setEditLinkOpen(true);
                        }}
                      >
                        <Pencil size={13} strokeWidth={1.75} aria-hidden="true" />
                        <span>Edit</span>
                      </Button>
                      <Button
                        variant="slate"
                        size="sm"
                        onClick={() => handleDeleteLink(selectedLink.id)}
                      >
                        <Trash2 size={13} strokeWidth={1.75} aria-hidden="true" />
                        <span>Move to trash</span>
                      </Button>
                    </>
                  )}
                </div>
              </div>

              <div className="grid gap-6 md:grid-cols-12">
                <Card className="md:col-span-7 space-y-5">
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--jet-black)] mb-2">
                      Short link
                    </h2>
                    <CustomShortLinkBox
                      prefix="snip.to/"
                      value={selectedLink.code}
                      readOnly
                      showCopy
                      copyValue={`${window.location.origin}/${selectedLink.code}`}
                    />
                  </div>

                  {canEditLink(selectedLink) && (
                    <div className="pt-4 border-t border-[var(--border-subtle)] space-y-3">
                      <div className="flex items-center justify-between">
                        <h2 className="text-sm font-semibold text-[var(--jet-black)]">
                          Shared individually
                        </h2>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setShareOpen(true)}
                        >
                          <Plus size={13} strokeWidth={1.75} aria-hidden="true" />
                          <span>Add viewer</span>
                        </Button>
                      </div>

                      {shares.length === 0 ? (
                        <p className="text-xs text-[var(--blue-slate)]">
                          Not shared individually with any Viewer yet.
                        </p>
                      ) : (
                        <ul className="space-y-2">
                          {shares.map((s) => (
                            <li
                              key={s.user_id}
                              className="snip-card-inner flex items-center justify-between gap-3 py-2.5"
                            >
                              <div className="min-w-0">
                                <p className="text-sm font-medium text-[var(--jet-black)] truncate">
                                  {s.full_name}
                                </p>
                                <p className="text-xs text-[var(--blue-slate)] truncate">
                                  {s.email} · {s.ends ? `until ${new Date(s.ends).toLocaleDateString()}` : "no end date"}
                                </p>
                              </div>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => handleDeleteShare(s.user_id)}
                              >
                                Remove
                              </Button>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </Card>

                <Card className="md:col-span-5 flex flex-col items-center justify-center gap-3">
                  <QrCard
                    src={qrUrl}
                    code={selectedLink.code}
                    size={168}
                    busyFormat={qrBusy}
                    onDownloadPng={() => handleDownloadQr("png")}
                    onDownloadSvg={() => handleDownloadQr("svg")}
                  />
                  <p className="text-center text-xs text-[var(--blue-slate)] max-w-[240px]">
                    Encodes the short link, not the destination. Changing the destination keeps printed QR codes working.
                  </p>
                </Card>
              </div>
            </div>
          )}

          {/* PEOPLE TAB */}
          {tab === "people" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                  People in {activeWs?.name}
                </h1>
                <p className="mt-1 text-sm text-[var(--blue-slate)]">
                  Manage workspace access (Option A).
                </p>
              </div>

              {isCoordinator && (
                <Card>
                  <form onSubmit={handleAddMember} className="grid gap-3 md:grid-cols-12 items-end">
                    <div className="md:col-span-6">
                      <Field
                        id="member-email"
                        label="Verified company email"
                        type="email"
                        placeholder="teammate@company.com"
                        required
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                      />
                    </div>
                    <div className="md:col-span-3 space-y-1.5">
                      <label htmlFor="member-role" className="block text-xs font-medium text-[var(--jet-black)]">
                        Workspace role
                      </label>
                      <select
                        id="member-role"
                        value={memberRole}
                        onChange={(e) => setMemberRole(e.target.value)}
                        className="snip-input"
                      >
                        <option value="member">Member</option>
                        <option value="viewer">Viewer</option>
                      </select>
                    </div>
                    <div className="md:col-span-3">
                      <Button type="submit" fullWidth busy={memberBusy}>
                        <UserPlus size={15} strokeWidth={1.75} aria-hidden="true" />
                        <span>Add person</span>
                      </Button>
                    </div>
                  </form>
                </Card>
              )}

              <Card className="p-0 overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                        <th className="px-4 py-3">Person</th>
                        <th className="px-4 py-3">Role</th>
                        {isCoordinator && <th className="px-4 py-3 text-right">Actions</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                      {members.map((m) => (
                        <tr key={m.id}>
                          <td className="px-4 py-3">
                            <p className="font-medium text-[var(--jet-black)]">{m.full_name}</p>
                            <p className="text-xs text-[var(--blue-slate)]">{m.email}</p>
                          </td>
                          <td className="px-4 py-3">
                            {isCoordinator && m.role !== "coordinator" ? (
                              <select
                                value={m.role}
                                onChange={(e) => handleUpdateMemberRole(m.id, e.target.value)}
                                className="snip-input max-w-[140px] min-h-[34px] text-xs"
                              >
                                <option value="member">Member</option>
                                <option value="viewer">Viewer</option>
                              </select>
                            ) : (
                              <span className="snip-badge snip-badge-light capitalize">
                                {m.role}
                              </span>
                            )}
                          </td>
                          {isCoordinator && (
                            <td className="px-4 py-3 text-right">
                              {m.role === "coordinator" ? (
                                <span className="text-xs text-[var(--blue-slate)]">
                                  Coordinator
                                </span>
                              ) : (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => handleRemoveMember(m.id)}
                                >
                                  Remove
                                </Button>
                              )}
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )}

          {/* TRASH TAB */}
          {tab === "trash" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                  Trash
                </h1>
                <p className="mt-1 text-sm text-[var(--blue-slate)]">
                  Deleted links stop redirecting immediately (410) and can be restored within 30 days.
                </p>
              </div>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : trash.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">Trash is empty.</p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">Short link</th>
                          <th className="px-4 py-3">Title</th>
                          <th className="px-4 py-3">Owner</th>
                          <th className="px-4 py-3 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {trash.map((item) => (
                          <tr key={item.id}>
                            <td className="px-4 py-3 font-mono-code text-xs text-[var(--blue-slate)]">
                              snip.to/{item.code}
                            </td>
                            <td className="px-4 py-3 font-medium text-[var(--jet-black)]">
                              {item.title || "Untitled link"}
                            </td>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {item.owner_name}
                            </td>
                            <td className="px-4 py-3 text-right">
                              {canEditLink(item) && (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleRestoreLink(item.id)}
                                >
                                  <RotateCcw size={13} strokeWidth={1.75} aria-hidden="true" />
                                  <span>Restore</span>
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}

          {/* SHARED WITH ME TAB */}
          {tab === "shared" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                  Shared with me
                </h1>
                <p className="mt-1 text-sm text-[var(--blue-slate)]">
                  Single links shared with you from workspaces you do not belong to (Option B).
                </p>
              </div>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : sharedLinks.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">
                    No links have been shared with you yet.
                  </p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">Short link</th>
                          <th className="px-4 py-3">Title</th>
                          <th className="px-4 py-3">Workspace</th>
                          <th className="px-4 py-3">Shared by</th>
                          <th className="px-4 py-3">Access ends</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {sharedLinks.map((item) => (
                          <tr key={item.id}>
                            <td className="px-4 py-3">
                              <CopyCodeButton code={item.code} />
                            </td>
                            <td className="px-4 py-3 font-medium text-[var(--jet-black)]">
                              {item.title || "Untitled link"}
                            </td>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {item.workspace_name}
                            </td>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {item.shared_by}
                            </td>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {item.access_ends
                                ? new Date(item.access_ends).toLocaleDateString()
                                : "No end date"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}

          {/* REPORTS TAB */}
          {tab === "reports" && (
            <div className="space-y-6">
              <div>
                <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                  Reports
                </h1>
                <p className="mt-1 text-sm text-[var(--blue-slate)]">
                  Build a PDF or CSV of your clicks in the background.
                </p>
              </div>

              <Card>
                <div className="grid gap-4 md:grid-cols-2">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="report-workspace"
                      className="block text-xs font-medium text-[var(--jet-black)]"
                    >
                      Workspace
                    </label>
                    <select
                      id="report-workspace"
                      className="snip-input"
                      value={reportWorkspaceId}
                      onChange={(e) =>
                        setReportForm({ ...reportForm, workspace_id: e.target.value })
                      }
                    >
                      {workspaces.map((w) => (
                        <option key={w.id} value={w.id}>
                          {w.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <label
                      htmlFor="report-format"
                      className="block text-xs font-medium text-[var(--jet-black)]"
                    >
                      Format
                    </label>
                    <select
                      id="report-format"
                      className="snip-input"
                      value={reportForm.file_format}
                      onChange={(e) =>
                        setReportForm({ ...reportForm, file_format: e.target.value })
                      }
                    >
                      <option value="pdf">PDF</option>
                      <option value="csv">CSV</option>
                    </select>
                  </div>
                  <Field
                    id="report-from"
                    label="From"
                    type="date"
                    value={reportForm.date_from}
                    onChange={(e) =>
                      setReportForm({ ...reportForm, date_from: e.target.value })
                    }
                  />
                  <Field
                    id="report-to"
                    label="To"
                    type="date"
                    value={reportForm.date_to}
                    onChange={(e) =>
                      setReportForm({ ...reportForm, date_to: e.target.value })
                    }
                  />
                </div>
                <div className="mt-5 flex items-center gap-3">
                  <Button
                    onClick={() => handleCreateReport()}
                    busy={reportBusy}
                    disabled={workspaces.length === 0}
                  >
                    <FileBarChart2 size={15} strokeWidth={1.75} aria-hidden="true" />
                    <span>Queue report</span>
                  </Button>
                  <span className="text-xs text-[var(--blue-slate)]">
                    You can leave once it says Queued.
                  </span>
                </div>
              </Card>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : reports.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">
                    No reports yet. Request one above.
                  </p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">Requested</th>
                          <th className="px-4 py-3">Range</th>
                          <th className="px-4 py-3">Format</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3 text-right">Download</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {reports.map((report) => (
                          <tr key={report.id}>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {String(report.created_at || "").slice(0, 10)}
                            </td>
                            <td className="px-4 py-3 text-[var(--blue-slate)]">
                              {report.date_from} → {report.date_to}
                            </td>
                            <td className="px-4 py-3 uppercase text-[var(--blue-slate)]">
                              {report.file_format}
                            </td>
                            <td className="px-4 py-3">
                              <span className="snip-badge snip-badge-light capitalize">
                                {report.status}
                              </span>
                              {report.status === "running" && (
                                <div className="mt-2 h-1.5 w-24 rounded-full bg-[var(--light-blue)]">
                                  <div
                                    className="h-1.5 rounded-full bg-[var(--jet-black)]"
                                    style={{ width: `${report.progress || 0}%` }}
                                  />
                                </div>
                              )}
                            </td>
                            <td className="px-4 py-3 text-right">
                              {report.status === "ready" ? (
                                <a
                                  className="snip-btn snip-btn-secondary snip-btn-sm"
                                  href={reportDownloadUrl(report.id)}
                                >
                                  Download
                                </a>
                              ) : report.status === "failed" ? (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() =>
                                    handleCreateReport({
                                      workspace_id: report.workspace_id,
                                      date_from: report.date_from,
                                      date_to: report.date_to,
                                      file_format: report.file_format,
                                    })
                                  }
                                >
                                  Try again
                                </Button>
                              ) : (
                                <span className="text-xs text-[var(--blue-slate)]">—</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}

          {/* NOTIFICATIONS TAB */}
          {tab === "notifications" && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                    Notifications
                  </h1>
                  <p className="mt-1 text-sm text-[var(--blue-slate)]">
                    Updates from your links and reports.
                  </p>
                </div>
                <Button variant="secondary" onClick={handleMarkNotificationsRead}>
                  Mark all as read
                </Button>
              </div>

              <Card>
                <p className="text-sm font-semibold text-[var(--jet-black)]">Preferences</p>
                <p className="mt-1 text-xs text-[var(--blue-slate)]">
                  Choose how you hear about each event. Security emails (codes, reset links) always stay on.
                </p>
                <div className="mt-3 space-y-2">
                  {[
                    ["link.shared", "A link is shared with me"],
                    ["report.ready", "My report is ready"],
                  ].map(([eventType, label]) => (
                    <div key={eventType} className="flex flex-wrap items-center justify-between gap-3 text-sm">
                      <span>{label}</span>
                      <span className="flex gap-4">
                        {[["in_app", "In app"], ["email", "Email"]].map(([field, text]) => (
                          <label key={field} className="flex items-center gap-1.5">
                            <input
                              type="checkbox"
                              checked={prefs[eventType][field]}
                              onChange={(e) => handlePrefChange(eventType, field, e.target.checked)}
                            />
                            {text}
                          </label>
                        ))}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : notifications.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">No notifications yet.</p>
                </Card>
              ) : (
                <div className="space-y-3">
                  {notifications.map((item) => (
                    <Card key={item.id} className={item.read_at ? "" : "border-[var(--jet-black)]"}>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="text-sm font-semibold text-[var(--jet-black)]">
                            {NOTIFICATION_TITLES[item.type] || "Notification"}
                          </p>
                          <p className="mt-1 text-sm text-[var(--blue-slate)]">{item.body}</p>
                          <p className="mt-2 text-xs text-[var(--blue-slate)]">
                            {String(item.created_at || "").replace("T", " ").slice(0, 16)}
                          </p>
                        </div>
                        {!item.read_at && <span className="snip-badge snip-badge-dark">Unread</span>}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* ADMIN INVITES TAB */}
          {tab === "admin" && isAdmin && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                    Pending invites
                  </h1>
                  <p className="mt-1 text-sm text-[var(--blue-slate)]">
                    Invite teammates on your company domain with one-time magic links.
                  </p>
                </div>
                <Button onClick={() => setInviteOpen(true)}>
                  <UserPlus size={15} strokeWidth={1.75} aria-hidden="true" />
                  <span>Invite user</span>
                </Button>
              </div>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : invites.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">
                    No pending invites right now.
                  </p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">User</th>
                          <th className="px-4 py-3">Role</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {invites.map((inv) => {
                          const statusLabel = inv.revoked_at
                            ? "Revoked"
                            : inv.expired
                              ? "Expired"
                              : "Invite sent";
                          return (
                            <tr key={inv.id}>
                              <td className="px-4 py-3">
                                <p className="font-medium text-[var(--jet-black)]">
                                  {inv.full_name}
                                </p>
                                <p className="text-xs text-[var(--blue-slate)]">{inv.email}</p>
                              </td>
                              <td className="px-4 py-3">
                                <span className="snip-badge snip-badge-light capitalize">
                                  {inv.role}
                                </span>
                              </td>
                              <td className="px-4 py-3">
                                <span className="snip-badge snip-badge-slate">
                                  {statusLabel}
                                </span>
                              </td>
                              <td className="px-4 py-3 text-right">
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleResendInvite(inv.id)}
                                >
                                  <RefreshCw size={13} strokeWidth={1.75} aria-hidden="true" />
                                  <span>Resend</span>
                                </Button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}
          {tab === "emails" && isAdmin && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h1 className="text-2xl font-semibold text-[var(--jet-black)]">
                    Email log
                  </h1>
                  <p className="mt-1 text-sm text-[var(--blue-slate)]">
                    Every email Snip tried to send, with the last SMTP answer.
                  </p>
                </div>
                <Button variant="secondary" onClick={handleRetryAllFailed}>
                  <RefreshCw size={15} strokeWidth={1.75} aria-hidden="true" />
                  <span>Retry all failed</span>
                </Button>
              </div>

              {loadingView ? (
                <Skeleton className="h-24" />
              ) : emails.length === 0 ? (
                <Card>
                  <p className="text-sm text-[var(--blue-slate)]">No emails yet.</p>
                </Card>
              ) : (
                <Card className="p-0 overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[var(--border-default)] bg-[var(--surface-subtle)] text-xs font-medium text-[var(--blue-slate)]">
                          <th className="px-4 py-3">Template</th>
                          <th className="px-4 py-3">Recipient</th>
                          <th className="px-4 py-3">Attempt</th>
                          <th className="px-4 py-3">Last SMTP response</th>
                          <th className="px-4 py-3">Next try</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-subtle)] text-sm">
                        {emails.map((mail) => (
                          <tr key={mail.id}>
                            <td className="px-4 py-3">{mail.template}</td>
                            <td className="px-4 py-3">{mail.recipient}</td>
                            <td className="px-4 py-3">{mail.attempt}/4</td>
                            <td className="px-4 py-3 text-xs text-[var(--blue-slate)]">
                              {mail.last_response}
                            </td>
                            <td className="px-4 py-3 text-xs">
                              {mail.status === "retrying" && mail.next_attempt_at
                                ? new Date(mail.next_attempt_at).toLocaleTimeString()
                                : "-"}
                            </td>
                            <td className="px-4 py-3">
                              <span className="snip-badge snip-badge-slate capitalize">
                                {mail.status}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-right">
                              {mail.status === "failed" && (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleRetryEmail(mail.id)}
                                >
                                  <RefreshCw size={13} strokeWidth={1.75} aria-hidden="true" />
                                  <span>Retry</span>
                                </Button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>
          )}
        </div>
      </main>

      {/* Modals */}
      <Modal
        open={newWsOpen}
        onClose={() => setNewWsOpen(false)}
        title="New workspace"
        subtitle="Group links for one team or campaign."
      >
        <form onSubmit={handleCreateWorkspace} className="space-y-4">
          <Field
            id="ws-name"
            label="Name"
            placeholder="Diwali Campaign 2026"
            required
            value={wsName}
            onChange={(e) => setWsName(e.target.value)}
          />
          <Field
            id="ws-desc"
            label="Description (optional)"
            placeholder="Sale links for WhatsApp, Instagram, and SMS."
            value={wsDesc}
            onChange={(e) => setWsDesc(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setNewWsOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" busy={wsBusy}>
              Create workspace
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={editLinkOpen}
        onClose={() => setEditLinkOpen(false)}
        title="Edit link"
        subtitle="The short code never changes. The next redirect uses the new destination."
      >
        <form onSubmit={handleUpdateLink} className="space-y-4">
          <Field
            id="edit-title"
            label="Title"
            value={editTitle}
            onChange={(e) => setEditTitle(e.target.value)}
          />
          <Field
            id="edit-dest"
            label="Destination URL"
            type="url"
            required
            value={editDest}
            onChange={(e) => setEditDest(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditLinkOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" busy={editBusy}>
              Save changes
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={shareOpen}
        onClose={() => setShareOpen(false)}
        title={`Share snip.to/${selectedLink?.code || ""}`}
        subtitle="Only active, verified Viewers in your company can be granted access."
      >
        <form onSubmit={handleCreateShare} className="space-y-4">
          <Field
            id="share-email"
            label="Viewer email"
            type="email"
            placeholder="viewer@company.com"
            required
            value={shareEmail}
            onChange={(e) => setShareEmail(e.target.value)}
          />
          <div className="space-y-1.5">
            <label htmlFor="share-days" className="block text-xs font-medium text-[var(--jet-black)]">
              Access ends
            </label>
            <select
              id="share-days"
              value={shareDays}
              onChange={(e) => setShareDays(e.target.value)}
              className="snip-input"
            >
              <option value="7">In 7 days</option>
              <option value="30">In 30 days</option>
              <option value="null">Never</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setShareOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" busy={shareBusy}>
              Share link
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite teammate"
        subtitle="Send a one-time magic invite link to someone on your company domain."
      >
        <form onSubmit={handleInviteUser} className="space-y-4">
          <Field
            id="inv-name"
            label="Full name"
            placeholder="Meena S"
            required
            value={invName}
            onChange={(e) => setInvName(e.target.value)}
          />
          <Field
            id="inv-email"
            label="Work email"
            type="email"
            placeholder="meena@company.com"
            required
            value={invEmail}
            onChange={(e) => setInvEmail(e.target.value)}
          />
          <div className="space-y-1.5">
            <label htmlFor="inv-role" className="block text-xs font-medium text-[var(--jet-black)]">
              Company role
            </label>
            <select
              id="inv-role"
              value={invRole}
              onChange={(e) => setInvRole(e.target.value)}
              className="snip-input"
            >
              <option value="coordinator">Coordinator</option>
              <option value="member">Member</option>
              <option value="viewer">Viewer</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setInviteOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" busy={invBusy}>
              Send invite
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export default HomePage;
