import React, { useMemo, useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  Coins,
  FilePlus2,
  ListChecks,
  MapPin,
  Search,
  ShieldAlert,
  Sparkles,
  User,
  XCircle,
} from 'lucide-react';
import {
  AppShell,
  canCitizenVerify,
  DEMO_CITIZEN_ID,
  DetectionPreview,
  DetectionResponse,
  formatIstTimestamp,
  IncidentRecord,
  INITIAL_DEMO_INCIDENTS,
  INITIAL_DEMO_LEDGER,
  LifecycleStepper,
  SafaiCoinAccount,
  StatCard,
  StatusBadge,
} from '@safaios/shared';

type CitizenTab = 'incidents' | 'report' | 'coins' | 'profile';
type ReportFilter = 'ALL' | 'TO_VERIFY' | 'ACTIVE' | 'CLOSED';

export function App() {
  const currentUserId = DEMO_CITIZEN_ID;
  const [activeTab, setActiveTab] = useState<CitizenTab>('incidents');
  const [incidents, setIncidents] = useState<IncidentRecord[]>(() =>
    INITIAL_DEMO_INCIDENTS.filter((item) => item.reporter_id === currentUserId)
  );
  const [selectedId, setSelectedId] = useState<string>('inc-101');
  const [searchQuery, setSearchQuery] = useState('');
  const [filterMode, setFilterMode] = useState<ReportFilter>('ALL');
  const [ledger, setLedger] = useState<SafaiCoinAccount>(INITIAL_DEMO_LEDGER);
  const [statusMessage, setStatusMessage] = useState<string>('');
  const [isGpsLoading, setIsGpsLoading] = useState(false);
  const gpsRequestId = useRef(0);

  // Draft report state
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [locationLabel, setLocationLabel] = useState('Dadar West, Mumbai');
  const [latitude, setLatitude] = useState('19.0176');
  const [longitude, setLongitude] = useState('72.8432');
  const [selectedFileName, setSelectedFileName] = useState('');
  const [previewObjectUrl, setPreviewObjectUrl] = useState<string | undefined>(undefined);
  const [draftAiResult, setDraftAiResult] = useState<DetectionResponse | null>(null);
  function handleGetCurrentLocation() {
    const requestId = ++gpsRequestId.current;
    if (!navigator.geolocation) {
      setStatusMessage(
        'Geolocation is not supported by your browser.'
      );
      return;
    }

    setIsGpsLoading(true);
    setStatusMessage('Requesting your current location...');

    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (requestId !== gpsRequestId.current) return;
        setLatitude(position.coords.latitude.toFixed(6));
        setLongitude(position.coords.longitude.toFixed(6));

        setIsGpsLoading(false);
        setStatusMessage('Current location captured successfully.');
      },
      (error) => {
        if (requestId !== gpsRequestId.current) return;
        setIsGpsLoading(false);

        switch (error.code) {
          case error.PERMISSION_DENIED:
            setStatusMessage(
              'Location permission denied. Please enable location access.'
            );
            break;

          case error.POSITION_UNAVAILABLE:
            setStatusMessage(
              'Your current location is unavailable. Please try again.'
            );
            break;

          case error.TIMEOUT:
            setStatusMessage(
              'Location request timed out. Please try again.'
            );
            break;

          default:
            setStatusMessage('Unable to retrieve your location.');
        }
      },
      {
        enableHighAccuracy: true,
        timeout: 10000,
        maximumAge: 0,
      }
    );
  }
  // Profile self-service state
  const [displayName, setDisplayName] = useState('Aarav Sharma');
  const [wardPreference, setWardPreference] = useState('G/North Ward');

  const incidentCounts = useMemo(
    () => ({
      ALL: incidents.length,
      TO_VERIFY: incidents.filter(
        (item) => item.status === 'AWAITING_CITIZEN_VERIFICATION'
      ).length,
      ACTIVE: incidents.filter(
        (item) =>
          item.status !== 'CLOSED' &&
          item.status !== 'AWAITING_CITIZEN_VERIFICATION'
      ).length,
      CLOSED: incidents.filter((item) => item.status === 'CLOSED').length,
    }),
    [incidents]
  );

  const filteredIncidents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return incidents.filter((item) => {
      if (filterMode === 'TO_VERIFY' && item.status !== 'AWAITING_CITIZEN_VERIFICATION') {
        return false;
      }
      if (
        filterMode === 'ACTIVE' &&
        (item.status === 'CLOSED' || item.status === 'AWAITING_CITIZEN_VERIFICATION')
      ) {
        return false;
      }
      if (filterMode === 'CLOSED' && item.status !== 'CLOSED') {
        return false;
      }
      if (
        q &&
        !item.title.toLowerCase().includes(q) &&
        !item.location_label.toLowerCase().includes(q) &&
        !item.id.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [incidents, filterMode, searchQuery]);

  const selectedIncident = useMemo(
    () =>
      filteredIncidents.find((item) => item.id === selectedId) ??
      filteredIncidents[0] ??
      null,
    [filteredIncidents, selectedId]
  );

  function handleRunDraftAnalysis(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setSelectedFileName(file.name);
    if (typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function') {
      setPreviewObjectUrl(URL.createObjectURL(file));
    }
    setDraftAiResult({
      status: 'success',
      num_detections: 2,
      inference_time_ms: 13.48,
      detections: [
        {
          class_id: 0,
          class_name: 'plastic_bottle',
          confidence: 0.94,
          box: { xmin: 0.14, ymin: 0.22, xmax: 0.39, ymax: 0.58 },
        },
        {
          class_id: 1,
          class_name: 'plastic_wrapper_bag',
          confidence: 0.88,
          box: { xmin: 0.45, ymin: 0.31, xmax: 0.74, ymax: 0.69 },
        },
      ],
    });
    setStatusMessage('E002 draft evidence attached. Review details before submitting.');
  }

  function handleSubmitDraft(event: React.FormEvent) {
    event.preventDefault();
    gpsRequestId.current += 1;
    setIsGpsLoading(false);
    const parsedLatitude = Number(latitude.trim());
    const parsedLongitude = Number(longitude.trim());

    if (
      !latitude.trim() ||
      !longitude.trim() ||
      !Number.isFinite(parsedLatitude) ||
      !Number.isFinite(parsedLongitude) ||
      parsedLatitude < -90 ||
      parsedLatitude > 90 ||
      parsedLongitude < -180 ||
      parsedLongitude > 180
    ) {
      setStatusMessage(
        'Please enter valid latitude (-90 to 90) and longitude (-180 to 180).'
      );
      return;
    }
    if (!title.trim() || !description.trim()) {
      setStatusMessage('Please provide both an incident title and description.');
      return;
    }
    const now = new Date().toISOString();
    const newIncident: IncidentRecord = {
      id: `inc-${Math.floor(200 + Math.random() * 799)}`,
      reporter_id: currentUserId,
      title: title.trim(),
      description: description.trim(),
      latitude: parsedLatitude,
      longitude: parsedLongitude,
      location_label: locationLabel.trim() || 'Mumbai',
      status: 'SUBMITTED',
      created_at: now,
      updated_at: now,
      before_media_url: selectedFileName ? `signed://incident-media/${selectedFileName}` : undefined,
      ai_analysis: draftAiResult ?? undefined,
    };

    setIncidents((prev) => [newIncident, ...prev]);
    setSelectedId(newIncident.id);
    setTitle('');
    setDescription('');
    setSelectedFileName('');
    setPreviewObjectUrl(undefined);
    setDraftAiResult(null);
    setActiveTab('incidents');
    setStatusMessage(`Incident ${newIncident.id} submitted to server workflow.`);
  }

  function handleCitizenDecision(incidentId: string, decision: 'APPROVE' | 'DENY') {
    const target = incidents.find((item) => item.id === incidentId);
    if (!target || !canCitizenVerify(target, currentUserId)) {
      setStatusMessage('Verification denied: actor is not eligible to verify this cleanup.');
      return;
    }

    const now = new Date().toISOString();
    if (decision === 'APPROVE') {
      setIncidents((prev) =>
        prev.map((item) =>
          item.id === incidentId ? { ...item, status: 'CLOSED', updated_at: now } : item
        )
      );
      setLedger((prev) => {
        if (prev.transactions.some((tx) => tx.incident_id === incidentId)) {
          return prev;
        }
        return {
          ...prev,
          balance: prev.balance + 25,
          updated_at: now,
          transactions: [
            {
              id: `tx-${Date.now()}`,
              incident_id: incidentId,
              amount: 25,
              direction: 'CREDIT',
              reason: `Verified cleanup closure (${incidentId})`,
              created_at: now,
            },
            ...prev.transactions,
          ],
        };
      });
      setStatusMessage(`Incident ${incidentId} closed. Idempotent Safai Coins entry recorded.`);
    } else {
      setIncidents((prev) =>
        prev.map((item) =>
          item.id === incidentId
            ? { ...item, status: 'AWAITING_ADMIN_REVIEW', updated_at: now }
            : item
        )
      );
      setStatusMessage(`Incident ${incidentId} escalated to AWAITING_ADMIN_REVIEW.`);
    }
  }

  return (
    <AppShell
      brandTitle="SafaiOS Citizen"
      brandSubtitle="Civic Reporting & Verification"
      brandBadge="Citizen Portal"
      activeTab={activeTab}
      onTabChange={setActiveTab}
      navItems={[
        {
          id: 'incidents',
          label: 'My Reports',
          icon: <ListChecks size={17} />,
          count: incidents.length,
        },
        {
          id: 'report',
          label: 'Report Waste',
          icon: <FilePlus2 size={17} />,
        },
        {
          id: 'coins',
          label: `Safai Coins (${ledger.balance})`,
          icon: <Coins size={17} />,
        },
        {
          id: 'profile',
          label: 'Profile',
          icon: <User size={17} />,
        },
      ]}
      topBarRight={
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span className="safai-muted">{displayName}</span>
          <button
            type="button"
            className="safai-btn safai-btn--primary"
            onClick={() => setActiveTab('report')}
          >
            <FilePlus2 size={15} /> Report Waste
          </button>
        </div>
      }
      sidebarFooter={
        <div>
          <strong style={{ color: 'var(--text-primary)' }}>{wardPreference}</strong>
          <div className="safai-mono" style={{ marginTop: 4 }}>
            {currentUserId}
          </div>
        </div>
      }
    >
      {statusMessage && (
        <div className="safai-toast" role="status" aria-live="polite">
          <span>
            <strong>Update:</strong> {statusMessage}
          </span>
          <button
            type="button"
            className="safai-btn safai-btn--ghost"
            style={{ padding: '4px 10px' }}
            onClick={() => setStatusMessage('')}
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="safai-stats-grid">
        <StatCard
          label="My Submitted Reports"
          value={incidents.length}
          subtitle="Tracked end-to-end"
          icon={<ListChecks size={16} />}
        />
        <StatCard
          label="Awaiting Verification"
          value={incidentCounts.TO_VERIFY}
          subtitle="7-day verification window"
          accent="warning"
          icon={<CheckCircle2 size={16} />}
        />
        <StatCard
          label="Closed & Verified"
          value={incidentCounts.CLOSED}
          subtitle="Dual-actor confirmed"
          accent="emerald"
          icon={<Sparkles size={16} />}
        />
        <StatCard
          label="Safai Coins Balance"
          value={ledger.balance}
          subtitle="Read-only server ledger"
          accent="gold"
          icon={<Coins size={16} />}
        />
      </div>

      {activeTab === 'incidents' && (
        <section aria-labelledby="incidents-heading">
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              flexWrap: 'wrap',
              marginBottom: 14,
            }}
          >
            <h1 id="incidents-heading" className="safai-section-title">
              My Reported Incidents
            </h1>
            <div className="safai-chips">
              {(
                [
                  ['ALL', 'All'],
                  ['TO_VERIFY', 'To Verify'],
                  ['ACTIVE', 'In Progress'],
                  ['CLOSED', 'Closed'],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`safai-chip ${filterMode === key ? 'active' : ''}`}
                  onClick={() => setFilterMode(key)}
                >
                  {label}
                  <span
                    aria-label={`${incidentCounts[key]} reports`}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      minWidth: 20,
                      height: 20,
                      marginLeft: 6,
                      padding: '0 5px',
                      borderRadius: 999,
                      background: 'rgba(128, 128, 128, 0.16)',
                      fontSize: '0.75rem',
                      fontWeight: 700,
                      lineHeight: 1,
                    }}
                  >
                    {incidentCounts[key]}
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="safai-split">
            <div>
              <div className="safai-field" style={{ position: 'relative' }}>
                <Search
                  size={15}
                  style={{
                    position: 'absolute',
                    left: 12,
                    top: 13,
                    color: 'var(--text-muted)',
                  }}
                />
                <input
                  className="safai-input"
                  style={{ paddingLeft: 34 }}
                  placeholder="Search by ID, title, or ward..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  aria-label="Search reports"
                />
              </div>

              <div className="safai-list">
                {filteredIncidents.length === 0 ? (
                  <div className="safai-card">No matching reports found.</div>
                ) : (
                  filteredIncidents.map((incident) => (
                    <button
                      key={incident.id}
                      type="button"
                      className={`safai-list-item ${
                        selectedIncident?.id === incident.id ? 'selected' : ''
                      }`}
                      onClick={() => setSelectedId(incident.id)}
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: 8,
                          marginBottom: 6,
                        }}
                      >
                        <span className="safai-mono safai-muted">{incident.id}</span>
                        <StatusBadge status={incident.status} />
                      </div>
                      <div style={{ fontWeight: 600, marginBottom: 4 }}>{incident.title}</div>
                      <div className="safai-muted">
                        <MapPin size={12} style={{ verticalAlign: 'middle' }} />{' '}
                        {incident.location_label}
                      </div>
                    </button>
                  ))
                )}
              </div>
            </div>

            {selectedIncident && (
              <article className="safai-card">
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    gap: 12,
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <div className="safai-mono safai-muted">
                      {selectedIncident.id} • Updated{' '}
                      {formatIstTimestamp(selectedIncident.updated_at)}
                    </div>
                    <h2 style={{ margin: '4px 0 6px', fontSize: '1.2rem' }}>
                      {selectedIncident.title}
                    </h2>
                    <div className="safai-muted">
                      <MapPin size={13} style={{ verticalAlign: 'middle' }} />{' '}
                      {selectedIncident.location_label} ({selectedIncident.latitude},{' '}
                      {selectedIncident.longitude})
                    </div>
                  </div>
                  <StatusBadge status={selectedIncident.status} />
                </div>

                <LifecycleStepper status={selectedIncident.status} />

                <p style={{ marginTop: 0 }}>{selectedIncident.description}</p>

                <DetectionPreview analysis={selectedIncident.ai_analysis} />

                {selectedIncident.cleanup_evidence && (
                  <div className="safai-card-muted" style={{ marginTop: 14 }}>
                    <strong>Driver Cleanup Evidence</strong>
                    <p style={{ margin: '6px 0' }}>
                      {selectedIncident.cleanup_evidence.statement}
                    </p>
                    <div className="safai-mono safai-muted">
                      Submitted {formatIstTimestamp(selectedIncident.cleanup_evidence.submitted_at)}{' '}
                      • {selectedIncident.cleanup_evidence.media_url}
                    </div>
                  </div>
                )}

                {selectedIncident.status === 'AWAITING_CITIZEN_VERIFICATION' && (
                  <div
                    className="safai-card-muted"
                    style={{
                      marginTop: 16,
                      borderColor: 'rgba(16, 185, 129, 0.35)',
                    }}
                  >
                    <strong>Your Verification Decision</strong>
                    {selectedIncident.cleanup_evidence?.performer_id === currentUserId ? (
                      <p className="safai-muted" style={{ marginBottom: 0 }}>
                        <ShieldAlert size={14} style={{ verticalAlign: 'middle' }} /> Cleanup
                        performers cannot verify their own work. An authorized Admin must verify this
                        incident.
                      </p>
                    ) : (
                      <>
                        <p className="safai-muted" style={{ margin: '6px 0 12px' }}>
                          Confirm whether the assigned driver cleared the reported waste. Approval
                          closes the incident and triggers an idempotent Safai Coins entry.
                        </p>
                        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="safai-btn safai-btn--primary"
                            disabled={!canCitizenVerify(selectedIncident, currentUserId)}
                            onClick={() => handleCitizenDecision(selectedIncident.id, 'APPROVE')}
                          >
                            <CheckCircle2 size={15} /> Approve Cleanup
                          </button>
                          <button
                            type="button"
                            className="safai-btn safai-btn--danger"
                            disabled={!canCitizenVerify(selectedIncident, currentUserId)}
                            onClick={() => handleCitizenDecision(selectedIncident.id, 'DENY')}
                          >
                            <XCircle size={15} /> Deny Cleanup
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                )}
              </article>
            )}
          </div>
        </section>
      )}

      {activeTab === 'report' && (
        <section className="safai-split" aria-labelledby="report-heading">
          <div className="safai-card">
            <h1 id="report-heading" className="safai-section-title">
              Report Waste Incident
            </h1>
            <p className="safai-muted" style={{ marginBottom: 16 }}>
              Upload a photo for E002 YOLO11s supporting evidence, verify coordinates, and submit to
              municipal dispatch.
            </p>
            <form onSubmit={handleSubmitDraft}>
              <div className="safai-field">
                <label className="safai-label" htmlFor="incident-title">
                  Incident Title
                </label>
                <input
                  id="incident-title"
                  className="safai-input"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Plastic bottles piled near market gate"
                  required
                />
              </div>

              <div className="safai-field">
                <label className="safai-label" htmlFor="incident-desc">
                  Description
                </label>
                <textarea
                  id="incident-desc"
                  className="safai-textarea"
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe waste accumulation and nearby landmarks"
                  required
                />
              </div>

              <div className="safai-field">
                <label className="safai-label" htmlFor="incident-location">
                  Location Label
                </label>
                <input
                  id="incident-location"
                  className="safai-input"
                  value={locationLabel}
                  onChange={(e) => setLocationLabel(e.target.value)}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <div className="safai-field">
                  <label className="safai-label" htmlFor="incident-lat">
                    Latitude
                  </label>
                  <input
                    id="incident-lat"
                    className="safai-input"
                    value={latitude}
                    onChange={(e) => {
                      gpsRequestId.current += 1;
                      setIsGpsLoading(false);
                      setLatitude(e.target.value);
                    }}
                  />
                </div>
                <div className="safai-field">
                  <label className="safai-label" htmlFor="incident-lon">
                    Longitude
                  </label>
                  <input
                    id="incident-lon"
                    className="safai-input"
                    value={longitude}
                    onChange={(e) => {
                      gpsRequestId.current += 1;
                      setIsGpsLoading(false);
                      setLongitude(e.target.value);
                    }}
                  />
                </div>
              </div>
                <button
                  type="button"
                  className="safai-btn"
                  onClick={handleGetCurrentLocation}
                  disabled={isGpsLoading}
                  style={{ marginBottom: 12 }}
                >
                  <MapPin size={15} />
                  {isGpsLoading ? 'Getting Location...' : 'Use Current Location'}
                </button>
              <div className="safai-field">
                <label className="safai-label" htmlFor="incident-photo">
                  <Camera size={14} style={{ verticalAlign: 'middle' }} /> Upload Waste Photo (E002
                  Draft Analysis)
                </label>
                <input
                  id="incident-photo"
                  className="safai-input"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={handleRunDraftAnalysis}
                />
              </div>

              <button type="submit" className="safai-btn safai-btn--primary">
                Submit Incident Report
              </button>
            </form>
          </div>

          <div className="safai-card">
            <h2 style={{ marginTop: 0, fontSize: '1.05rem' }}>Live AI Evidence Preview</h2>
            {draftAiResult ? (
              <DetectionPreview
                analysis={draftAiResult}
                imageSrc={previewObjectUrl}
                caption="E002 YOLO11s Draft Detection"
              />
            ) : (
              <div className="safai-card-muted">
                <p className="safai-muted" style={{ margin: 0 }}>
                  Select an image to preview E002 bounding boxes and waste classification. AI
                  detections are supporting evidence only and never auto-submit incidents.
                </p>
              </div>
            )}
          </div>
        </section>
      )}

      {activeTab === 'coins' && (
        <section className="safai-card" aria-labelledby="coins-heading">
          <h1 id="coins-heading" className="safai-section-title">
            Safai Coins Ledger (Read-Only)
          </h1>
          <p className="safai-muted">
            Balances are server-authoritative and credited idempotently upon authorized incident
            closure.
          </p>
          <div className="safai-table-wrap">
            <table className="safai-table">
              <thead>
                <tr>
                  <th>Transaction ID</th>
                  <th>Incident</th>
                  <th>Amount</th>
                  <th>Reason</th>
                  <th>Timestamp (IST)</th>
                </tr>
              </thead>
              <tbody>
                {ledger.transactions.map((tx) => (
                  <tr key={tx.id}>
                    <td className="safai-mono">{tx.id}</td>
                    <td className="safai-mono">{tx.incident_id}</td>
                    <td style={{ color: 'var(--accent-gold)', fontWeight: 700 }}>+{tx.amount}</td>
                    <td>{tx.reason}</td>
                    <td className="safai-muted">{formatIstTimestamp(tx.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {activeTab === 'profile' && (
        <section className="safai-card" style={{ maxWidth: 640 }} aria-labelledby="profile-heading">
          <h1 id="profile-heading" className="safai-section-title">
            Citizen Profile
          </h1>
          <div className="safai-field">
            <label className="safai-label" htmlFor="citizen-name">
              Display Name
            </label>
            <input
              id="citizen-name"
              className="safai-input"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </div>
          <div className="safai-field">
            <label className="safai-label" htmlFor="citizen-ward">
              Preferred Ward
            </label>
            <input
              id="citizen-ward"
              className="safai-input"
              value={wardPreference}
              onChange={(e) => setWardPreference(e.target.value)}
            />
          </div>
          <p className="safai-muted">
            Account ID: <code>{currentUserId}</code>. Roles and reward balances are managed
            exclusively by the backend.
          </p>
        </section>
      )}
    </AppShell>
  );
}
