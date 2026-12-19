import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Download,
  History,
  MapPin,
  Search,
  Shield,
  UserCheck,
  XCircle,
} from 'lucide-react';
import {
  AppShell,
  AuditLogEntry,
  DEMO_ADMIN_ID,
  DEMO_DRIVER_ID,
  DetectionPreview,
  formatIstTimestamp,
  IncidentRecord,
  INITIAL_DEMO_AUDIT_LOGS,
  INITIAL_DEMO_INCIDENTS,
  LifecycleStepper,
  StatCard,
  StatusBadge,
  UserRole,
} from '@safaios/shared';

type AdminTab = 'queue' | 'audits' | 'governance';
type AdminScope = Extract<UserRole, 'VIEWER' | 'ADMIN' | 'SUPERADMIN'>;

export function exportAuditLogsCsv(logs: AuditLogEntry[]): string {
  const headers = ['Action', 'Entity', 'Transition', 'Role', 'Timestamp (IST)'];
  return headers.join(',') + '\n' + logs.map((log) => [
    log.action,
    log.entity_id,
    `${log.before_status ?? 'N/A'} → ${log.after_status ?? 'N/A'}`,
    log.actor_role,
    formatIstTimestamp(log.created_at)
  ].map(escapeCsvCell).join(',')).join('\n');
}
export function escapeCsvCell(value: string): string {
  if (
    value.startsWith('=') ||
    value.startsWith('+') ||
    value.startsWith('-') ||
    value.startsWith('@')
  ) {
    value = "'" + value;
  }
  if (
    value.includes(',') ||
    value.includes('"') ||
    value.includes('\n') ||
    value.includes('\r')
  ) {
    return `"${value.replace(/"/g, '""')}"`;
  }
  return value;
}
export function App() {
  const [activeTab, setActiveTab] = useState<AdminTab>('queue');
  const [roleScope, setRoleScope] = useState<AdminScope>('ADMIN');
  const [incidents, setIncidents] = useState<IncidentRecord[]>(INITIAL_DEMO_INCIDENTS);
  const [selectedId, setSelectedId] = useState<string>('inc-103');
  const [searchQuery, setSearchQuery] = useState('');
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>(INITIAL_DEMO_AUDIT_LOGS);
  const [rejectionReasons, setRejectionReasons] = useState<Record<string, string>>({});
  const [statusMessage, setStatusMessage] = useState('');

  const canOperate = roleScope === 'ADMIN' || roleScope === 'SUPERADMIN';
  const isSuperAdmin = roleScope === 'SUPERADMIN';

  const pendingTriageCount = useMemo(
    () => incidents.filter((i) => i.status === 'ADMIN_REVIEW').length,
    [incidents]
  );

  const verificationQueueCount = useMemo(
    () =>
      incidents.filter(
        (i) =>
          i.status === 'AWAITING_CITIZEN_VERIFICATION' ||
          i.status === 'AWAITING_ADMIN_REVIEW'
      ).length,
    [incidents]
  );

  const closedCount = useMemo(
    () => incidents.filter((i) => i.status === 'CLOSED').length,
    [incidents]
  );

  const filteredIncidents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) {
      return incidents;
    }
    return incidents.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.id.toLowerCase().includes(q) ||
        item.location_label.toLowerCase().includes(q)
    );
  }, [incidents, searchQuery]);

  const selectedIncident = useMemo(
    () =>
      filteredIncidents.find((item) => item.id === selectedId) ??
      filteredIncidents[0] ??
      null,
    [filteredIncidents, selectedId]
  );
  // Release the temporary URL after the browser starts the download.
  function handleExportCSV() {
    const csvContent = exportAuditLogsCsv(auditLogs);
    const blob = new Blob([csvContent], {
      type: 'text/csv;charset=utf-8'
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'audit_logs.csv');
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function appendAudit(
    action: string,
    entityId: string,
    beforeStatus: string,
    afterStatus: string
  ) {
    const entry: AuditLogEntry = {
      id: `aud-${Date.now()}`,
      actor_id: DEMO_ADMIN_ID,
      actor_role: roleScope,
      action,
      entity_type: 'incident',
      entity_id: entityId,
      before_status: beforeStatus,
      after_status: afterStatus,
      created_at: new Date().toISOString(),
    };
    setAuditLogs((prev) => [entry, ...prev]);
  }

  function handleAssignDriver(incidentId: string) {
    if (!canOperate) {
      return;
    }
    const now = new Date().toISOString();
    const target = incidents.find((i) => i.id === incidentId);
    if (!target) {
      return;
    }
    setIncidents((prev) =>
      prev.map((item) =>
        item.id === incidentId
          ? {
            ...item,
            status: 'ASSIGNED',
            updated_at: now,
            active_assignment: {
              id: `asg-${Date.now()}`,
              incident_id: incidentId,
              driver_id: DEMO_DRIVER_ID,
              driver_name: 'Ramesh Kumar (Unit MH-01)',
              status: 'ASSIGNED',
              assigned_at: now,
            },
          }
          : item
      )
    );
    appendAudit('ASSIGN_DRIVER', incidentId, target.status, 'ASSIGNED');
    setStatusMessage(`Assigned Unit MH-01 to ${incidentId}.`);
  }

  function handleAdminApprove(incidentId: string) {
    if (!canOperate) {
      return;
    }
    const target = incidents.find((i) => i.id === incidentId);
    if (!target) {
      return;
    }
    const now = new Date().toISOString();
    setIncidents((prev) =>
      prev.map((item) =>
        item.id === incidentId ? { ...item, status: 'CLOSED', updated_at: now } : item
      )
    );
    appendAudit('ADMIN_APPROVE_VERIFICATION', incidentId, target.status, 'CLOSED');
    setStatusMessage(`Incident ${incidentId} closed via Admin verification.`);
  }

  function handleAdminReject(incidentId: string) {
    if (!canOperate) {
      return;
    }
    const reason = (rejectionReasons[incidentId] ?? '').trim();
    if (!reason) {
      setStatusMessage(
        'A written rejection reason is required before moving to RESOLUTION_REQUIRED.'
      );
      return;
    }
    const target = incidents.find((i) => i.id === incidentId);
    if (!target) {
      return;
    }
    const now = new Date().toISOString();
    setIncidents((prev) =>
      prev.map((item) =>
        item.id === incidentId
          ? {
            ...item,
            status: 'RESOLUTION_REQUIRED',
            rejection_reason: reason,
            updated_at: now,
          }
          : item
      )
    );
    appendAudit(
      'ADMIN_REJECT_EVIDENCE',
      incidentId,
      target.status,
      'RESOLUTION_REQUIRED'
    );
    setStatusMessage(`Evidence rejected for ${incidentId}. Status moved to RESOLUTION_REQUIRED.`);
  }

  return (
    <AppShell
      brandTitle="SafaiOS Admin"
      brandSubtitle="Municipal Control Center"
      brandBadge={`${roleScope} Scope`}
      activeTab={activeTab}
      onTabChange={setActiveTab}
      navItems={[
        {
          id: 'queue',
          label: 'Operations Queue',
          icon: <ClipboardList size={17} />,
          count: incidents.length,
        },
        {
          id: 'audits',
          label: 'Audit Logs',
          icon: <History size={17} />,
          count: auditLogs.length,
        },
        {
          id: 'governance',
          label: 'Governance',
          icon: <UserCheck size={17} />,
        },
      ]}
      topBarRight={
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <label className="safai-muted" htmlFor="role-preview-select">
            Demo Role Scope:
          </label>
          <select
            id="role-preview-select"
            className="safai-select"
            style={{ width: 'auto' }}
            value={roleScope}
            onChange={(e) => setRoleScope(e.target.value as AdminScope)}
          >
            <option value="VIEWER">VIEWER (Read-Only)</option>
            <option value="ADMIN">ADMIN (Operational)</option>
            <option value="SUPERADMIN">SUPERADMIN (Governance)</option>
          </select>
        </div>
      }
      sidebarFooter={
        <div>
          <Shield size={14} style={{ verticalAlign: 'middle' }} />{' '}
          <strong>Server RBAC</strong>
          <div className="safai-mono" style={{ marginTop: 4 }}>
            {DEMO_ADMIN_ID}
          </div>
        </div>
      }
    >
      {statusMessage && (
        <div className="safai-toast" role="status" aria-live="polite">
          <span>
            <strong>Action:</strong> {statusMessage}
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
          label="Total Incidents"
          value={incidents.length}
          subtitle="All municipal wards"
          icon={<ClipboardList size={16} />}
        />
        <StatCard
          label="Pending Triage"
          value={pendingTriageCount}
          subtitle="Awaiting driver assignment"
          accent="warning"
          icon={<AlertTriangle size={16} />}
        />
        <StatCard
          label="Verification Queue"
          value={verificationQueueCount}
          subtitle="Evidence submitted"
          icon={<CheckCircle2 size={16} />}
        />
        <StatCard
          label="Closed & Audited"
          value={closedCount}
          subtitle="Verified remediations"
          accent="emerald"
          icon={<Shield size={16} />}
        />
      </div>

      {activeTab === 'queue' && (
        <section aria-labelledby="admin-queue-heading">
          <h1 id="admin-queue-heading" className="safai-section-title">
            Municipal Operations & Verification Queue
          </h1>
          {roleScope === 'VIEWER' && (
            <div className="safai-card-muted" style={{ marginBottom: 16 }}>
              <strong>Read-Only Mode:</strong> <code>VIEWER</code> accounts can inspect queues and
              audit logs but cannot mutate assignments or verification state.
            </div>
          )}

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
                  placeholder="Filter queue by ID, title, or ward..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  aria-label="Filter operations queue"
                />
              </div>

              <div className="safai-list">
                {filteredIncidents.map((incident) => (
                  <button
                    key={incident.id}
                    type="button"
                    className={`safai-list-item ${selectedIncident?.id === incident.id ? 'selected' : ''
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
                ))}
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
                      {selectedIncident.id} • Reporter: {selectedIncident.reporter_id}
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

                {selectedIncident.duplicate_assessments &&
                  selectedIncident.duplicate_assessments.length > 0 && (
                    <div className="safai-card-muted" style={{ marginTop: 14 }}>
                      <strong>Duplicate Assessment (Advisory Only - No Auto-Closure)</strong>
                      <ul style={{ margin: '8px 0 0' }}>
                        {selectedIncident.duplicate_assessments.map((dup) => (
                          <li key={dup.id}>
                            Candidate <code>{dup.candidate_incident_id}</code> • Distance:{' '}
                            {dup.distance_meters}m • Similarity:{' '}
                            {Math.round(dup.similarity_score * 100)}% ({dup.status})
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                {selectedIncident.status === 'ADMIN_REVIEW' && (
                  <div className="safai-card-muted" style={{ marginTop: 14 }}>
                    <strong>Dispatch Assignment</strong>
                    <p className="safai-muted" style={{ margin: '6px 0 12px' }}>
                      Enforces one active driver assignment per incident.
                    </p>
                    <button
                      type="button"
                      className="safai-btn safai-btn--primary"
                      disabled={!canOperate}
                      onClick={() => handleAssignDriver(selectedIncident.id)}
                    >
                      Assign Driver (Unit MH-01)
                    </button>
                  </div>
                )}

                {(selectedIncident.status === 'AWAITING_CITIZEN_VERIFICATION' ||
                  selectedIncident.status === 'AWAITING_ADMIN_REVIEW') && (
                    <div className="safai-card-muted" style={{ marginTop: 14 }}>
                      <strong>Verification Review</strong>
                      {selectedIncident.cleanup_evidence && (
                        <p style={{ margin: '6px 0 12px' }}>
                          {selectedIncident.cleanup_evidence.statement}
                        </p>
                      )}
                      <div className="safai-field">
                        <label className="safai-label" htmlFor={`reject-${selectedIncident.id}`}>
                          Rejection Reason (Required if rejecting)
                        </label>
                        <input
                          id={`reject-${selectedIncident.id}`}
                          className="safai-input"
                          value={rejectionReasons[selectedIncident.id] ?? ''}
                          onChange={(e) =>
                            setRejectionReasons((prev) => ({
                              ...prev,
                              [selectedIncident.id]: e.target.value,
                            }))
                          }
                          placeholder="Specify missing evidence or incomplete cleanup"
                          disabled={!canOperate}
                        />
                      </div>
                      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="safai-btn safai-btn--primary"
                          disabled={!canOperate}
                          onClick={() => handleAdminApprove(selectedIncident.id)}
                        >
                          <CheckCircle2 size={15} /> Admin Approve & Close
                        </button>
                        <button
                          type="button"
                          className="safai-btn safai-btn--danger"
                          disabled={!canOperate}
                          onClick={() => handleAdminReject(selectedIncident.id)}
                        >
                          <XCircle size={15} /> Reject Evidence
                        </button>
                      </div>
                    </div>
                  )}

                {selectedIncident.rejection_reason && (
                  <p className="safai-muted" style={{ marginTop: 10 }}>
                    Recorded Rejection Reason: <strong>{selectedIncident.rejection_reason}</strong>
                  </p>
                )}
              </article>
            )}
          </div>
        </section>
      )}

      {activeTab === 'audits' && (
        <section className="safai-card" aria-labelledby="audit-heading">
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12
            }}
          >
            <h1 id="audit-heading" className="safai-section-title">
              Immutable Audit Trail
            </h1>

            <button
              type="button"
              onClick={handleExportCSV}
              className="safai-btn safai-btn--primary"
            >
              <Download size={16} aria-hidden="true" />
              Export CSV
            </button>
          </div>
          <p className="safai-muted">
            Append-only record of actor identity, role scope, and incident state transitions.
          </p>
          <div className="safai-table-wrap">
            <table className="safai-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Entity</th>
                  <th>Transition</th>
                  <th>Role</th>
                  <th>Timestamp (IST)</th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td>
                      <strong>{log.action}</strong>
                    </td>
                    <td className="safai-mono">{log.entity_id}</td>
                    <td className="safai-mono">
                      {log.before_status} -&gt; {log.after_status}
                    </td>
                    <td>
                      <span className="safai-badge safai-badge--neutral">{log.actor_role}</span>
                    </td>
                    <td className="safai-muted">{formatIstTimestamp(log.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {activeTab === 'governance' && (
        <section className="safai-card" aria-labelledby="gov-heading">
          <h1 id="gov-heading" className="safai-section-title">
            Administrative Role Governance
          </h1>
          {isSuperAdmin ? (
            <p>
              <strong>SUPERADMIN Access Active:</strong> Authorized to review and manage{' '}
              <code>ADMIN</code> and <code>VIEWER</code> role grants via backend commands.
            </p>
          ) : (
            <p className="safai-muted">
              Role grant management is restricted strictly to <code>SUPERADMIN</code>. Current
              scope: <strong>{roleScope}</strong>.
            </p>
          )}
          <div className="safai-table-wrap">
            <table className="safai-table">
              <thead>
                <tr>
                  <th>Role</th>
                  <th>Scope</th>
                  <th>Mutating Commands</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>
                    <code>VIEWER</code>
                  </td>
                  <td>Read-only operational queues & audits</td>
                  <td>Denied</td>
                </tr>
                <tr>
                  <td>
                    <code>ADMIN</code>
                  </td>
                  <td>Triage, assign drivers, fallback verification</td>
                  <td>Authorized</td>
                </tr>
                <tr>
                  <td>
                    <code>SUPERADMIN</code>
                  </td>
                  <td>Full operations + administrative role grants</td>
                  <td>Authorized</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}
    </AppShell>
  );
}
