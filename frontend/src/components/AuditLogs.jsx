import React, { useState, useEffect } from 'react';
import { Download, Filter, RefreshCw, ShieldCheck, AlertOctagon, HelpCircle, Check, X } from 'lucide-react';
import { api, API_BASE_URL, displayPlate, rawOcrHint } from '../services/api';

export default function AuditLogs() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [totalCount, setTotalCount] = useState(0);

  const fetchLogs = async () => {
    setLoading(true);
    try {
      const data = await api.getEvents(statusFilter, 100);
      setEvents(data.items || []);
      setTotalCount(data.total || 0);
    } catch (err) {
      console.error('Failed to load logs:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, [statusFilter]);

  const exportCSV = () => {
    if (events.length === 0) return;
    const headers = ["Event ID", "Timestamp", "Gate ID", "Plate Number", "Raw OCR", "Vehicle Type", "Status", "Action", "Confidence", "Reviewed By", "Notes"];
    const rows = events.map(e => [
      e.id,
      e.timestamp,
      e.gate_id,
      displayPlate(e),
      e.plate_number,
      e.vehicle_type,
      e.authorization_status,
      e.gate_action,
      `${Math.round(e.confidence_score * 100)}%`,
      e.reviewed_by || 'System Auto',
      `"${(e.review_notes || '').replace(/"/g, '""')}"`
    ]);

    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows.map(r => r.join(","))].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `ANPR_Gate_Audit_${new Date().toISOString().slice(0,10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Header & Controls */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '14px' }}>
        <div>
          <h2 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.3rem', fontWeight: 800 }}>
            Gate Entry & Security Audit Logs
          </h2>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            Tamper-evident historical event record for compliance and investigations ({totalCount} total entries)
          </p>
        </div>

        <div style={{ display: 'flex', gap: '10px' }}>
          <button onClick={fetchLogs} className="btn-secondary" title="Refresh">
            <RefreshCw size={14} /> Refresh
          </button>
          <button onClick={exportCSV} className="btn-primary" disabled={events.length === 0}>
            <Download size={14} /> Export CSV Report
          </button>
        </div>
      </div>

      {/* Filter Row */}
      <div style={{ display: 'flex', gap: '12px' }}>
        <select
          className="form-input"
          style={{ width: '220px' }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Security Classifications</option>
          <option value="AUTHORIZED">Authorized Only</option>
          <option value="UNKNOWN">Unknown / Alerts Only</option>
          <option value="LOW_CONFIDENCE">Low Confidence Reviews</option>
        </select>
      </div>

      {/* Events Table */}
      <div style={{ overflowX: 'auto', borderRadius: '8px', border: '1px solid var(--border-subtle)' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.86rem' }}>
          <thead>
            <tr style={{ background: 'rgba(15, 23, 42, 0.8)', color: 'var(--text-secondary)', borderBottom: '1px solid var(--border-subtle)' }}>
              <th style={{ padding: '12px 16px' }}>Event Time</th>
              <th style={{ padding: '12px 16px' }}>Plate Number</th>
              <th style={{ padding: '12px 16px' }}>Snapshot</th>
              <th style={{ padding: '12px 16px' }}>Type</th>
              <th style={{ padding: '12px 16px' }}>AI Confidence</th>
              <th style={{ padding: '12px 16px' }}>Decision</th>
              <th style={{ padding: '12px 16px' }}>Gate Action</th>
              <th style={{ padding: '12px 16px' }}>Audit Details</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={8} style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Loading event logs...
                </td>
              </tr>
            ) : events.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  No gate events recorded yet. Run live detection stream or upload video.
                </td>
              </tr>
            ) : (
              events.map((e) => (
                <tr
                  key={e.id}
                  style={{
                    borderBottom: '1px solid rgba(255, 255, 255, 0.04)',
                    background: 'rgba(10, 16, 28, 0.4)'
                  }}
                >
                  <td style={{ padding: '12px 16px', color: 'var(--text-muted)', fontSize: '0.8rem', whiteSpace: 'nowrap' }}>
                    {e.timestamp ? new Date(e.timestamp).toLocaleString() : 'N/A'}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <div className="indian-plate-badge" style={{ transform: 'scale(0.85)', transformOrigin: 'left center' }}>
                      <div className="ind-tag"><span>I</span><span>N</span><span>D</span></div>
                      <div className="plate-text">{displayPlate(e)}</div>
                    </div>
                    {rawOcrHint(e) && (
                  <div title="Raw OCR reading before format correction" style={{ fontSize: '0.68rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                    OCR read: {rawOcrHint(e)}
                  </div>
                )}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    {e.plate_crop_url ? (
                      <img
                        src={`${API_BASE_URL}${e.plate_crop_url}`}
                        alt="Crop"
                        style={{ height: '32px', borderRadius: '4px', border: '1px solid rgba(255,255,255,0.1)' }}
                      />
                    ) : (
                      <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>No image</span>
                    )}
                  </td>
                  <td style={{ padding: '12px 16px', color: 'var(--text-secondary)' }}>
                    {e.vehicle_type}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <span style={{
                      fontWeight: 700,
                      color: e.confidence_score >= 0.7 ? '#34d399' : '#fbbf24'
                    }}>
                      {Math.round(e.confidence_score * 100)}%
                    </span>
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    {e.authorization_status === 'AUTHORIZED' && (
                      <span className="badge-status badge-authorized" style={{ fontSize: '0.72rem' }}>
                        Authorized
                      </span>
                    )}
                    {e.authorization_status === 'UNKNOWN' && (
                      <span className="badge-status badge-alert" style={{ fontSize: '0.72rem' }}>
                        Unknown
                      </span>
                    )}
                    {e.authorization_status === 'LOW_CONFIDENCE' && (
                      <span className="badge-status badge-warning" style={{ fontSize: '0.72rem' }}>
                        Low Conf
                      </span>
                    )}
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: '0.8rem', fontWeight: 600 }}>
                    <span style={{
                      color: (e.gate_action === 'ALLOWED' || e.gate_action === 'MANUALLY_APPROVED') ? '#34d399' : '#f87171'
                    }}>
                      {e.gate_action}
                    </span>
                  </td>
                  <td style={{ padding: '12px 16px', fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                    {e.reviewed_by && (
                      <div>Guard: <strong>{e.reviewed_by}</strong></div>
                    )}
                    {e.review_notes && (
                      <div style={{ color: 'var(--text-muted)' }}>{e.review_notes}</div>
                    )}
                    {!e.reviewed_by && !e.review_notes && (
                      <span style={{ color: 'var(--text-muted)' }}>Automated Decision</span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
