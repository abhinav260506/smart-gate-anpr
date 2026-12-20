import React, { useState, useEffect } from 'react';
import { UserPlus, Trash2, Clock, Home, Car, Shield, CheckCircle, XCircle, AlertTriangle, Phone } from 'lucide-react';
import { api } from '../services/api';

const VALIDITY_OPTIONS = [
  { value: '4h', label: '4 Hours' },
  { value: '12h', label: '12 Hours (Half Day)' },
  { value: '24h', label: '24 Hours (1 Day)' },
  { value: '48h', label: '48 Hours (2 Days)' },
  { value: '7d', label: '7 Days (Week Pass)' },
];

function formatExpiry(isoStr) {
  if (!isoStr) return '—';
  const d = new Date(isoStr + 'Z');
  return d.toLocaleString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hour12: true
  });
}

function timeUntil(isoStr) {
  if (!isoStr) return null;
  const diff = new Date(isoStr + 'Z') - Date.now();
  if (diff <= 0) return 'Expired';
  const h = Math.floor(diff / 3600000);
  const m = Math.floor((diff % 3600000) / 60000);
  if (h >= 24) return `${Math.floor(h / 24)}d ${h % 24}h remaining`;
  if (h > 0) return `${h}h ${m}m remaining`;
  return `${m}m remaining`;
}

export default function VisitorPassManager() {
  const [passes, setPasses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [formError, setFormError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [successMsg, setSuccessMsg] = useState('');

  // Form fields
  const [plate, setPlate] = useState('');
  const [visitorName, setVisitorName] = useState('');
  const [hostFlat, setHostFlat] = useState('');
  const [hostResident, setHostResident] = useState('');
  const [phone, setPhone] = useState('');
  const [vehicleType, setVehicleType] = useState('Car (Sedan)');
  const [validity, setValidity] = useState('24h');

  const fetchPasses = async () => {
    setLoading(true);
    try {
      const data = await api.getVisitorPasses();
      setPasses(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load visitor passes:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPasses();
  }, []);

  const resetForm = () => {
    setPlate('');
    setVisitorName('');
    setHostFlat('');
    setHostResident('');
    setPhone('');
    setVehicleType('Car (Sedan)');
    setValidity('24h');
    setFormError('');
  };

  const handleIssuePass = async (e) => {
    e.preventDefault();
    if (!plate.trim() || !visitorName.trim() || !hostFlat.trim() || !hostResident.trim()) {
      setFormError('Visitor name, plate, host flat, and host resident name are required.');
      return;
    }
    setIsSubmitting(true);
    setFormError('');
    try {
      const result = await api.createVisitorPass({
        plate_number: plate.replace(/\s+/g, '').toUpperCase(),
        visitor_name: visitorName,
        host_flat: hostFlat.toUpperCase(),
        host_resident: hostResident,
        phone_number: phone || null,
        vehicle_type: vehicleType,
        validity,
      });
      setSuccessMsg(
        `✅ Visitor pass issued for ${result.plate_number}${result.refreshed ? ' (existing pass renewed)' : ''}. Valid until ${formatExpiry(result.valid_until)}.`
      );
      resetForm();
      setShowForm(false);
      fetchPasses();
      setTimeout(() => setSuccessMsg(''), 7000);
    } catch (err) {
      setFormError(err.message || 'Failed to issue visitor pass.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRevoke = async (pass) => {
    if (!window.confirm(`Revoke visitor pass for ${pass.plate_number} (${pass.owner_name})?`)) return;
    try {
      await api.revokeVisitorPass(pass.id);
      fetchPasses();
    } catch (err) {
      alert('Error revoking pass: ' + err.message);
    }
  };

  const activePasses = passes.filter(p => !p.is_expired);
  const expiredPasses = passes.filter(p => p.is_expired);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Header */}
      <div className="glass-panel" style={{ padding: '24px' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '14px' }}>
          <div>
            <h2 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.3rem', fontWeight: 800, display: 'flex', alignItems: 'center', gap: '10px' }}>
              <Shield size={22} color="var(--color-cyan)" />
              Visitor Pass Management
            </h2>
            <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', marginTop: '4px' }}>
              Issue temporary access passes for guests, delivery agents, and service personnel. Passes are auto-verified by ANPR.
            </p>
          </div>
          <button
            onClick={() => { resetForm(); setShowForm(true); }}
            className="btn-primary"
            id="issue-visitor-pass-btn"
          >
            <UserPlus size={16} /> Issue Visitor Pass
          </button>
        </div>

        {/* KPI Row */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '14px', marginTop: '20px' }}>
          {[
            { label: 'Active Passes', value: activePasses.length, color: '#10b981', icon: <CheckCircle size={18} /> },
            { label: 'Expired Today', value: expiredPasses.length, color: '#f59e0b', icon: <AlertTriangle size={18} /> },
            { label: 'Total Issued', value: passes.length, color: 'var(--color-cyan)', icon: <Shield size={18} /> },
          ].map(kpi => (
            <div key={kpi.label} style={{
              background: 'rgba(255,255,255,0.04)',
              borderRadius: '10px',
              padding: '14px 18px',
              border: '1px solid var(--border-subtle)',
              display: 'flex',
              alignItems: 'center',
              gap: '14px'
            }}>
              <div style={{ color: kpi.color }}>{kpi.icon}</div>
              <div>
                <div style={{ fontSize: '1.6rem', fontWeight: 800, color: kpi.color, fontFamily: 'var(--font-heading)' }}>{kpi.value}</div>
                <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>{kpi.label}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Success Alert */}
      {successMsg && (
        <div style={{
          background: 'rgba(16, 185, 129, 0.12)',
          border: '1px solid rgba(16, 185, 129, 0.4)',
          color: '#34d399',
          padding: '12px 18px',
          borderRadius: '10px',
          fontSize: '0.88rem',
          fontWeight: 500
        }}>
          {successMsg}
        </div>
      )}

      {/* Issue Pass Form */}
      {showForm && (
        <div className="glass-panel" style={{ padding: '24px' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '20px' }}>
            <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <UserPlus size={18} color="var(--color-cyan)" />
              Issue New Visitor Pass
            </h3>
            <button
              onClick={() => { setShowForm(false); setFormError(''); }}
              style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', padding: '4px' }}
            >
              <XCircle size={20} />
            </button>
          </div>

          {formError && (
            <div style={{
              background: 'rgba(239, 68, 68, 0.12)',
              border: '1px solid rgba(239, 68, 68, 0.35)',
              color: '#f87171',
              padding: '10px 14px',
              borderRadius: '8px',
              fontSize: '0.85rem',
              marginBottom: '16px'
            }}>
              ⚠️ {formError}
            </div>
          )}

          <form onSubmit={handleIssuePass}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '14px' }}>
              {/* Vehicle Plate */}
              <div style={{ gridColumn: '1 / -1' }}>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Car size={14} /> Vehicle Plate Number *
                </label>
                <input
                  id="visitor-plate-input"
                  type="text"
                  className="form-input"
                  placeholder="e.g. MH12XY5678, DL01AB9999"
                  value={plate}
                  onChange={(e) => setPlate(e.target.value.toUpperCase())}
                  required
                  style={{ fontFamily: 'var(--font-mono)', fontSize: '1rem', fontWeight: 700, letterSpacing: '1px' }}
                />
              </div>

              {/* Visitor Name */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <UserPlus size={14} /> Visitor Name *
                </label>
                <input
                  id="visitor-name-input"
                  type="text"
                  className="form-input"
                  placeholder="e.g. Ravi Kumar, Zomato Delivery"
                  value={visitorName}
                  onChange={(e) => setVisitorName(e.target.value)}
                  required
                />
              </div>

              {/* Phone */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Phone size={14} /> Visitor Phone
                </label>
                <input
                  type="tel"
                  className="form-input"
                  placeholder="+91 98765 43210"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
              </div>

              {/* Host Flat */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Home size={14} /> Host Flat / Unit *
                </label>
                <input
                  id="host-flat-input"
                  type="text"
                  className="form-input"
                  placeholder="e.g. A-304, B-102"
                  value={hostFlat}
                  onChange={(e) => setHostFlat(e.target.value)}
                  required
                />
              </div>

              {/* Host Resident */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Shield size={14} /> Authorized by (Resident) *
                </label>
                <input
                  id="host-resident-input"
                  type="text"
                  className="form-input"
                  placeholder="Resident's full name"
                  value={hostResident}
                  onChange={(e) => setHostResident(e.target.value)}
                  required
                />
              </div>

              {/* Vehicle Type */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'block' }}>
                  Vehicle Type
                </label>
                <select className="form-input" value={vehicleType} onChange={(e) => setVehicleType(e.target.value)}>
                  <option>Car (Sedan)</option>
                  <option>Car (Hatchback)</option>
                  <option>SUV</option>
                  <option>Motorcycle</option>
                  <option>Truck</option>
                  <option>Auto Rickshaw</option>
                </select>
              </div>

              {/* Validity */}
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Clock size={14} /> Pass Validity
                </label>
                <select className="form-input" value={validity} onChange={(e) => setValidity(e.target.value)}>
                  {VALIDITY_OPTIONS.map(o => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>
            </div>

            {/* Info note */}
            <div style={{
              marginTop: '16px',
              padding: '10px 14px',
              background: 'rgba(6, 182, 212, 0.07)',
              border: '1px solid rgba(6, 182, 212, 0.2)',
              borderRadius: '8px',
              fontSize: '0.8rem',
              color: 'var(--text-secondary)'
            }}>
              ℹ️ The ANPR system will automatically recognize this plate and allow entry during the validity window. No manual intervention is needed.
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '18px' }}>
              <button
                type="button"
                onClick={() => { setShowForm(false); setFormError(''); }}
                className="btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={isSubmitting} className="btn-primary" id="confirm-issue-pass-btn">
                <CheckCircle size={16} />
                {isSubmitting ? 'Issuing...' : 'Issue Pass'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Active Visitor Passes */}
      <div className="glass-panel" style={{ padding: '20px' }}>
        <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1rem', fontWeight: 700, marginBottom: '16px', color: '#34d399', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <CheckCircle size={18} />
          Active Visitor Passes ({activePasses.length})
        </h3>

        {loading ? (
          <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '24px' }}>Loading passes...</div>
        ) : activePasses.length === 0 ? (
          <div style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '24px', fontSize: '0.9rem' }}>
            No active visitor passes. Issue a pass to allow temporary vehicle access.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {activePasses.map(p => (
              <div key={p.id} style={{
                display: 'flex',
                alignItems: 'center',
                gap: '16px',
                background: 'rgba(16, 185, 129, 0.06)',
                border: '1px solid rgba(16, 185, 129, 0.2)',
                borderRadius: '10px',
                padding: '14px 18px',
                flexWrap: 'wrap'
              }}>
                {/* Plate Badge */}
                <div className="indian-plate-badge" style={{ transform: 'scale(0.9)', transformOrigin: 'left center', flexShrink: 0 }}>
                  <div className="ind-tag"><span>I</span><span>N</span><span>D</span></div>
                  <div className="plate-text">{p.plate_number}</div>
                </div>

                {/* Visitor Info */}
                <div style={{ flex: 1, minWidth: '160px' }}>
                  <div style={{ fontWeight: 700, fontSize: '0.95rem', color: 'var(--text-primary)' }}>{p.owner_name}</div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                    {p.phone_number && <span>{p.phone_number} · </span>}
                    {p.vehicle_type}
                  </div>
                </div>

                {/* Host Info */}
                <div style={{ minWidth: '140px' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Visiting</div>
                  <div style={{ fontSize: '0.85rem', color: 'var(--color-cyan)', fontWeight: 600, marginTop: '2px' }}>
                    {p.flat_unit || '—'}
                  </div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>Auth: {p.tower_block || '—'}</div>
                </div>

                {/* Expiry */}
                <div style={{ minWidth: '140px' }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Valid Until</div>
                  <div style={{ fontSize: '0.82rem', color: '#fbbf24', marginTop: '2px', fontFamily: 'var(--font-mono)' }}>
                    {formatExpiry(p.valid_until)}
                  </div>
                  <div style={{ fontSize: '0.76rem', color: '#10b981', marginTop: '2px' }}>
                    {timeUntil(p.valid_until)}
                  </div>
                </div>

                {/* Revoke Button */}
                <button
                  onClick={() => handleRevoke(p)}
                  className="btn-secondary"
                  style={{ padding: '7px 12px', color: '#f87171', borderColor: 'rgba(239, 68, 68, 0.2)', flexShrink: 0 }}
                  title="Revoke Pass"
                >
                  <Trash2 size={14} /> Revoke
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Expired Passes (collapsible history) */}
      {expiredPasses.length > 0 && (
        <div className="glass-panel" style={{ padding: '20px', opacity: 0.75 }}>
          <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1rem', fontWeight: 700, marginBottom: '14px', color: '#f59e0b', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <AlertTriangle size={18} />
            Expired Passes ({expiredPasses.length})
          </h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {expiredPasses.map(p => (
              <div key={p.id} style={{
                display: 'flex',
                alignItems: 'center',
                gap: '12px',
                background: 'rgba(245, 158, 11, 0.05)',
                border: '1px solid rgba(245, 158, 11, 0.15)',
                borderRadius: '8px',
                padding: '10px 16px',
                flexWrap: 'wrap'
              }}>
                <div style={{
                  fontFamily: 'var(--font-mono)',
                  fontWeight: 800,
                  fontSize: '0.92rem',
                  color: 'var(--text-muted)',
                  background: 'rgba(255,255,255,0.05)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  padding: '3px 10px',
                  borderRadius: '5px'
                }}>
                  {p.plate_number}
                </div>
                <div style={{ flex: 1, fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                  {p.owner_name}
                </div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                  Expired {formatExpiry(p.valid_until)}
                </div>
                <button
                  onClick={() => handleRevoke(p)}
                  className="btn-secondary"
                  style={{ padding: '5px 10px', color: 'var(--text-muted)', fontSize: '0.78rem' }}
                  title="Remove from records"
                >
                  <Trash2 size={12} /> Remove
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
