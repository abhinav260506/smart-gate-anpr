import React from 'react';
import { ShieldCheck, AlertOctagon, HelpCircle, CheckCircle, XCircle, UserPlus, Clock, ExternalLink } from 'lucide-react';
import { API_BASE_URL, displayPlate, rawOcrHint } from '../services/api';

export default function RecentEventsStream({ events, onReviewEvent, onQuickWhitelist, onSelectEvent }) {
  const getStatusBadge = (status) => {
    switch (status) {
      case 'AUTHORIZED':
        return (
          <span className="badge-status badge-authorized">
            <ShieldCheck size={14} /> Authorized
          </span>
        );
      case 'UNKNOWN':
        return (
          <span className="badge-status badge-alert">
            <AlertOctagon size={14} /> Unknown / Alert
          </span>
        );
      case 'LOW_CONFIDENCE':
        return (
          <span className="badge-status badge-warning">
            <HelpCircle size={14} /> Low Confidence
          </span>
        );
      default:
        return <span className="badge-status">{status}</span>;
    }
  };

  return (
    <div className="glass-panel" style={{ padding: '20px', height: '100%', display: 'flex', flexDirection: 'column' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <h2 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.05rem', fontWeight: 700 }}>
            Live Gate Detection Stream
          </h2>
          <span style={{
            background: 'rgba(56, 189, 248, 0.15)',
            color: '#38bdf8',
            fontSize: '0.72rem',
            padding: '2px 8px',
            borderRadius: '10px',
            fontWeight: 700
          }}>
            {events.length} Events
          </span>
        </div>
        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
          Real-time Ingress Feed
        </span>
      </div>

      {/* Events List Scrollable Container */}
      <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '12px', paddingRight: '4px' }}>
        {events.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '40px 20px', color: 'var(--text-muted)' }}>
            <Clock size={32} style={{ margin: '0 auto 10px', opacity: 0.5 }} />
            <p style={{ fontSize: '0.9rem' }}>Awaiting approaching vehicles at gate...</p>
            <p style={{ fontSize: '0.75rem', marginTop: '4px' }}>Detections will appear automatically in real-time</p>
          </div>
        ) : (
          events.map((evt) => (
            <div
              key={evt.id || evt.timestamp}
              style={{
                background: 'rgba(15, 23, 42, 0.65)',
                border: evt.authorization_status === 'UNKNOWN' ? '1px solid rgba(239, 68, 68, 0.4)' : '1px solid var(--border-subtle)',
                borderRadius: '10px',
                padding: '12px',
                transition: 'all 0.2s',
                display: 'flex',
                flexDirection: 'column',
                gap: '10px'
              }}
            >
              {/* Header: Plate graphic & Status */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                <div className="indian-plate-badge">
                  <div className="ind-tag">
                    <span>I</span>
                    <span>N</span>
                    <span>D</span>
                  </div>
                  <div className="plate-text">{displayPlate(evt)}</div>
                </div>
                {rawOcrHint(evt) && (
                  <div title="Raw OCR reading before format correction" style={{ fontSize: '0.68rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                    OCR read: {rawOcrHint(evt)}
                  </div>
                )}
                </div>

                <div>{getStatusBadge(evt.authorization_status)}</div>
              </div>

              {/* Middle Row: Vehicle Crop & Metadata */}
              <div style={{ display: 'flex', gap: '12px' }}>
                {evt.plate_crop_url ? (
                  <img
                    src={`${API_BASE_URL}${evt.plate_crop_url}`}
                    alt="Plate Crop"
                    style={{
                      width: '90px',
                      height: '42px',
                      objectFit: 'cover',
                      borderRadius: '6px',
                      border: '1px solid rgba(255, 255, 255, 0.15)'
                    }}
                  />
                ) : (
                  <div style={{ width: '90px', height: '42px', background: '#1e293b', borderRadius: '6px' }} />
                )}

                <div style={{ flex: 1, fontSize: '0.8rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--text-secondary)' }}>
                    <span>Type: <strong style={{ color: 'var(--text-primary)' }}>{evt.vehicle_type || 'Car'}</strong></span>
                    <span>Gate: <strong style={{ color: 'var(--text-primary)' }}>{evt.gate_id || 'GATE-01'}</strong></span>
                  </div>
                  
                  {/* Confidence Bar */}
                  <div style={{ marginTop: '4px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                      <span>AI Confidence</span>
                      <span style={{ color: evt.confidence_score >= 0.7 ? '#34d399' : '#fbbf24' }}>
                        {Math.round(evt.confidence_score * 100)}%
                      </span>
                    </div>
                    <div style={{ width: '100%', height: '4px', background: 'rgba(255,255,255,0.08)', borderRadius: '2px', overflow: 'hidden', marginTop: '2px' }}>
                      <div style={{
                        width: `${Math.round(evt.confidence_score * 100)}%`,
                        height: '100%',
                        background: evt.confidence_score >= 0.7 ? '#10b981' : '#f59e0b',
                        borderRadius: '2px'
                      }} />
                    </div>
                  </div>
                </div>
              </div>

              {/* Action Bar for Security Guard */}
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingTop: '6px', borderTop: '1px solid rgba(255, 255, 255, 0.05)' }}>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                  {evt.timestamp ? new Date(evt.timestamp).toLocaleTimeString() : 'Just now'}
                </div>

                {evt.authorization_status === 'AUTHORIZED' ? (
                  <div style={{ fontSize: '0.75rem', color: '#34d399', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <CheckCircle size={14} /> Entry Allowed • Gate Auto-Opened
                  </div>
                ) : (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <button
                      onClick={() => onReviewEvent(evt.id, 'MANUALLY_APPROVED')}
                      className="btn-success"
                      style={{ padding: '4px 8px', fontSize: '0.72rem' }}
                      title="Approve & Open Barrier"
                    >
                      <CheckCircle size={12} /> Approve
                    </button>
                    <button
                      onClick={() => onReviewEvent(evt.id, 'MANUALLY_DENIED')}
                      className="btn-danger"
                      style={{ padding: '4px 8px', fontSize: '0.72rem' }}
                      title="Deny Vehicle"
                    >
                      <XCircle size={12} /> Deny
                    </button>
                    <button
                      onClick={() => onQuickWhitelist(evt)}
                      className="btn-secondary"
                      style={{ padding: '4px 8px', fontSize: '0.72rem' }}
                      title="Register to Whitelist"
                    >
                      <UserPlus size={12} /> Whitelist
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
