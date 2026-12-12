import React, { useMemo, useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  CheckSquare,
  ClipboardCheck,
  MapPin,
  Navigation,
  Play,
  ShieldCheck,
  Truck,
} from 'lucide-react';
import {
  AppShell,
  DEMO_DRIVER_ID,
  DetectionPreview,
  formatIstTimestamp,
  IncidentRecord,
  INITIAL_DEMO_INCIDENTS,
  LifecycleStepper,
  StatCard,
  StatusBadge,
} from '@safaios/shared';

type DriverTab = 'assigned' | 'completed' | 'all';
type DriverFilter = 'ALL' | 'ACTIVE' | 'COMPLETED';

const FILTER_TABS: readonly (readonly [DriverFilter, string])[] = [
  ['ALL', 'All'],
  ['ACTIVE', 'Active'],
  ['COMPLETED', 'Completed'],
];

export function App() {
  const currentDriverId = DEMO_DRIVER_ID;
  const [filterMode, setFilterMode] = useState<DriverFilter>('ALL');
  const tabRefs = useRef<Partial<Record<DriverFilter, HTMLButtonElement | null>>>({});
  const activeTab: DriverTab =
    filterMode === 'COMPLETED'
      ? 'completed'
      : filterMode === 'ACTIVE'
        ? 'assigned'
        : 'all';
  const [assignments, setAssignments] = useState<IncidentRecord[]>(() =>
    INITIAL_DEMO_INCIDENTS.filter(
      (item) => item.active_assignment?.driver_id === currentDriverId
    )
  );
  const [selectedId, setSelectedId] = useState<string>('inc-102');
  const [statements, setStatements] = useState<Record<string, string>>({});
  const [mediaNames, setMediaNames] = useState<Record<string, string>>({});
  const [mediaPreviews, setMediaPreviews] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState('');

  const visibleAssignments = useMemo(() => {
    if (filterMode === 'ACTIVE') {
      return assignments.filter(
        (item) =>
          item.status === 'ASSIGNED' || item.status === 'CLEANUP_IN_PROGRESS'
      );
    }
    if (filterMode === 'COMPLETED') {
      return assignments.filter(
        (item) =>
          item.status === 'AWAITING_CITIZEN_VERIFICATION' ||
          item.status === 'CLOSED'
      );
    }
    return assignments;
  }, [assignments, filterMode]);

  const selectedIncident = useMemo(
    () =>
      visibleAssignments.find((item) => item.id === selectedId) ??
      visibleAssignments[0] ??
      null,
    [visibleAssignments, selectedId]
  );

  function handleTabChange(tab: DriverTab) {
    if (tab === 'completed') {
      setFilterMode('COMPLETED');
    } else if (tab === 'assigned') {
      setFilterMode('ACTIVE');
    } else {
      setFilterMode('ALL');
    }
  }

  function handleFilterKeyDown(
    event: React.KeyboardEvent<HTMLButtonElement>,
    currentIndex: number
  ) {
    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % FILTER_TABS.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + FILTER_TABS.length) % FILTER_TABS.length;
    }
    if (nextIndex !== null) {
      event.preventDefault();
      const [nextFilter] = FILTER_TABS[nextIndex];
      setFilterMode(nextFilter);
      tabRefs.current[nextFilter]?.focus();
    }
  }

  const inProgressCount = useMemo(
    () => assignments.filter((item) => item.status === 'CLEANUP_IN_PROGRESS').length,
    [assignments]
  );

  const submittedCount = useMemo(
    () =>
      assignments.filter((item) => item.status === 'AWAITING_CITIZEN_VERIFICATION').length,
    [assignments]
  );

  function handleAcceptAssignment(incidentId: string) {
    const now = new Date().toISOString();
    setAssignments((prev) =>
      prev.map((item) =>
        item.id === incidentId && item.active_assignment
          ? {
              ...item,
              updated_at: now,
              active_assignment: {
                ...item.active_assignment,
                status: 'ACCEPTED',
                accepted_at: now,
              },
            }
          : item
      )
    );
    setStatusMessage(`Assignment for ${incidentId} accepted.`);
  }

  function handleStartCleanup(incidentId: string) {
    const now = new Date().toISOString();
    setAssignments((prev) =>
      prev.map((item) =>
        item.id === incidentId && item.active_assignment
          ? {
              ...item,
              status: 'CLEANUP_IN_PROGRESS',
              updated_at: now,
              active_assignment: {
                ...item.active_assignment,
                status: 'IN_PROGRESS',
              },
            }
          : item
      )
    );
    setStatusMessage(`Cleanup started for ${incidentId} (CLEANUP_IN_PROGRESS).`);
  }

  function handleSubmitEvidence(incidentId: string) {
    const statement = (statements[incidentId] ?? '').trim();
    if (!statement) {
      setStatusMessage('Please enter a completion statement before submitting evidence.');
      return;
    }
    const fileName = mediaNames[incidentId] || `${incidentId}-after.jpg`;
    const now = new Date().toISOString();
    setAssignments((prev) =>
      prev.map((item) =>
        item.id === incidentId && item.active_assignment
          ? {
              ...item,
              status: 'AWAITING_CITIZEN_VERIFICATION',
              updated_at: now,
              active_assignment: {
                ...item.active_assignment,
                status: 'COMPLETED',
              },
              cleanup_evidence: {
                id: `evd-${Date.now()}`,
                incident_id: incidentId,
                assignment_id: item.active_assignment.id,
                performer_id: currentDriverId,
                statement,
                media_url: `signed://cleanup-evidence/${fileName}`,
                submitted_at: now,
              },
            }
          : item
      )
    );
    setStatusMessage(
      `Evidence submitted for ${incidentId}. Incident moved to AWAITING_CITIZEN_VERIFICATION (drivers cannot self-verify or close incidents).`
    );
  }

  return (
    <AppShell
      brandTitle="SafaiOS Driver Console"
      brandSubtitle="Field Dispatch & Evidence"
      brandBadge="Unit MH-01 • Active"
      activeTab={activeTab}
      onTabChange={handleTabChange}
      navItems={[
        {
          id: 'assigned',
          label: 'Active Queue',
          icon: <Truck size={17} />,
          count: assignments.filter(
            (i) => i.status === 'ASSIGNED' || i.status === 'CLEANUP_IN_PROGRESS'
          ).length,
        },
        {
          id: 'completed',
          label: 'Submitted Evidence',
          icon: <ClipboardCheck size={17} />,
          count: submittedCount,
        },
      ]}
      topBarRight={
        <div className="safai-muted">
          Assigned Work Only • <span className="safai-mono">{currentDriverId}</span>
        </div>
      }
      sidebarFooter={
        <div>
          <ShieldCheck size={14} style={{ verticalAlign: 'middle' }} />{' '}
          <strong>Guardrail Active</strong>
          <div style={{ marginTop: 4 }}>
            Evidence submission never closes incidents or issues Safai Coins.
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
          label="Total Assigned"
          value={assignments.length}
          subtitle="Scoped to Unit MH-01"
          icon={<Truck size={16} />}
        />
        <StatCard
          label="In Progress"
          value={inProgressCount}
          subtitle="On-site cleanups"
          accent="warning"
          icon={<Play size={16} />}
        />
        <StatCard
          label="Awaiting Verification"
          value={submittedCount}
          subtitle="Pending citizen/admin review"
          accent="emerald"
          icon={<CheckCircle2 size={16} />}
        />
      </div>

      <section aria-labelledby="driver-heading">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: 12,
            flexWrap: 'wrap',
            marginBottom: 8,
          }}
        >
          <h1 id="driver-heading" className="safai-section-title" style={{ margin: 0 }}>
            My Assigned Cleanup Work ({visibleAssignments.length})
          </h1>
          <div
            className="safai-chips"
            role="tablist"
            aria-label="Filter assignments by status"
          >
            {FILTER_TABS.map(([key, label], index) => (
              <button
                key={key}
                ref={(el) => {
                  tabRefs.current[key] = el;
                }}
                id={`driver-filter-tab-${key.toLowerCase()}`}
                type="button"
                role="tab"
                aria-selected={filterMode === key}
                aria-controls="driver-assignments-panel"
                tabIndex={filterMode === key ? 0 : -1}
                className={`safai-chip ${filterMode === key ? 'active' : ''}`}
                onClick={() => setFilterMode(key)}
                onKeyDown={(e) => handleFilterKeyDown(e, index)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <p className="safai-muted" style={{ marginBottom: 16 }}>
          Drivers see only backend-authorized assignments. Accept dispatch, navigate to site, and
          upload after-cleanup photographic proof.
        </p>

        <div className="safai-split">
          <div
            id="driver-assignments-panel"
            className="safai-list"
            role="tabpanel"
            aria-labelledby={`driver-filter-tab-${filterMode.toLowerCase()}`}
          >
            {visibleAssignments.length === 0 ? (
              <div className="safai-card" role="status">
                No assignments match the selected status filter.
              </div>
            ) : (
              visibleAssignments.map((incident) => (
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
                    <span className="safai-mono safai-muted">
                      {incident.id} • {incident.active_assignment?.status}
                    </span>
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
                    {selectedIncident.id} • Assignment:{' '}
                    <strong>{selectedIncident.active_assignment?.status}</strong> • Updated{' '}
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

              <div style={{ marginBottom: 16 }}>
                <a
                  className="safai-btn"
                  href={`https://www.openstreetmap.org/?mlat=${selectedIncident.latitude}&mlon=${selectedIncident.longitude}#map=16/${selectedIncident.latitude}/${selectedIncident.longitude}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  <Navigation size={15} /> Open Navigation
                </a>
              </div>

              <DetectionPreview
                analysis={selectedIncident.ai_analysis}
                caption="Reported Waste Items (E002)"
              />

              {selectedIncident.active_assignment?.status === 'ASSIGNED' && (
                <div style={{ marginTop: 16 }}>
                  <button
                    type="button"
                    className="safai-btn safai-btn--primary"
                    onClick={() => handleAcceptAssignment(selectedIncident.id)}
                  >
                    <CheckSquare size={15} /> Accept Assignment
                  </button>
                </div>
              )}

              {selectedIncident.active_assignment?.status === 'ACCEPTED' && (
                <div style={{ marginTop: 16 }}>
                  <button
                    type="button"
                    className="safai-btn safai-btn--primary"
                    onClick={() => handleStartCleanup(selectedIncident.id)}
                  >
                    <Play size={15} /> Start Cleanup
                  </button>
                </div>
              )}

              {selectedIncident.status === 'CLEANUP_IN_PROGRESS' && (
                <div className="safai-card-muted" style={{ marginTop: 16 }}>
                  <h3 style={{ marginTop: 0 }}>Submit Cleanup Evidence</h3>
                  <div className="safai-field">
                    <label className="safai-label" htmlFor={`stmt-${selectedIncident.id}`}>
                      Completion Statement
                    </label>
                    <textarea
                      id={`stmt-${selectedIncident.id}`}
                      className="safai-textarea"
                      rows={3}
                      value={statements[selectedIncident.id] ?? ''}
                      onChange={(e) =>
                        setStatements((prev) => ({
                          ...prev,
                          [selectedIncident.id]: e.target.value,
                        }))
                      }
                      placeholder="Describe cleanup completed and area condition"
                    />
                  </div>
                  <div className="safai-field">
                    <label className="safai-label" htmlFor={`photo-${selectedIncident.id}`}>
                      <Camera size={14} style={{ verticalAlign: 'middle' }} /> After-Cleanup Photo
                    </label>
                    <input
                      id={`photo-${selectedIncident.id}`}
                      className="safai-input"
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) {
                          setMediaNames((prev) => ({
                            ...prev,
                            [selectedIncident.id]: file.name,
                          }));
                          if (
                            typeof URL !== 'undefined' &&
                            typeof URL.createObjectURL === 'function'
                          ) {
                            setMediaPreviews((prev) => ({
                              ...prev,
                              [selectedIncident.id]: URL.createObjectURL(file),
                            }));
                          }
                        }
                      }}
                    />
                  </div>
                  {mediaPreviews[selectedIncident.id] && (
                    <img
                      src={mediaPreviews[selectedIncident.id]}
                      alt="After cleanup preview"
                      style={{
                        width: '100%',
                        maxHeight: 220,
                        objectFit: 'cover',
                        borderRadius: 10,
                        marginBottom: 12,
                      }}
                    />
                  )}
                  <button
                    type="button"
                    className="safai-btn safai-btn--primary"
                    onClick={() => handleSubmitEvidence(selectedIncident.id)}
                  >
                    Submit Cleanup Evidence
                  </button>
                </div>
              )}

              {selectedIncident.cleanup_evidence && (
                <div className="safai-card-muted" style={{ marginTop: 16 }}>
                  <strong>Submitted Evidence</strong>
                  <p style={{ margin: '6px 0' }}>{selectedIncident.cleanup_evidence.statement}</p>
                  <div className="safai-mono safai-muted">
                    Submitted {formatIstTimestamp(selectedIncident.cleanup_evidence.submitted_at)}
                  </div>
                </div>
              )}
            </article>
          )}
        </div>
      </section>
    </AppShell>
  );
}
