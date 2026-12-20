import React, { useState, useEffect } from 'react';
import { X, ShieldAlert, Check, UserPlus, Car, Building, Phone, Calendar } from 'lucide-react';
import { API_BASE_URL, displayPlate, rawOcrHint } from '../services/api';

export default function SecurityAlertModal({ event, onClose, onSubmitWhitelist }) {
  if (!event) return null;

  const [ownerName, setOwnerName] = useState('');
  const [department, setDepartment] = useState('Engineering & Technology');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [vehicleType, setVehicleType] = useState(event.vehicle_type || 'Car');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!ownerName.trim()) {
      alert('Please enter the vehicle owner name.');
      return;
    }
    setIsSubmitting(true);
    try {
      await onSubmitWhitelist(event.id, {
        owner_name: ownerName,
        department: department,
        phone_number: phoneNumber,
        vehicle_type: vehicleType
      });
      onClose();
    } catch (err) {
      alert('Failed to whitelist vehicle: ' + err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="glass-panel" style={{ width: '100%', maxWidth: '560px', padding: '24px', position: 'relative' }}>
        {/* Close Button */}
        <button
          onClick={onClose}
          style={{
            position: 'absolute',
            top: '18px',
            right: '18px',
            background: 'transparent',
            border: 'none',
            color: 'var(--text-muted)',
            cursor: 'pointer'
          }}
        >
          <X size={20} />
        </button>

        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '18px' }}>
          <div style={{
            background: 'rgba(239, 68, 68, 0.2)',
            padding: '10px',
            borderRadius: '10px',
            border: '1px solid rgba(239, 68, 68, 0.4)'
          }}>
            <ShieldAlert size={28} color="#ef4444" />
          </div>
          <div>
            <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.2rem', fontWeight: 700 }}>
              Vehicle Access Review & Whitelist
            </h3>
            <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Detected plate not found in organization whitelist
            </p>
          </div>
        </div>

        {/* License Plate & Snapshot Banner */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: 'rgba(15, 23, 42, 0.8)',
          padding: '12px 16px',
          borderRadius: '10px',
          border: '1px solid var(--border-subtle)',
          marginBottom: '20px'
        }}>
          <div>
            <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase' }}>Detected Plate</span>
            <div style={{ marginTop: '4px' }}>
              <div className="indian-plate-badge">
                <div className="ind-tag"><span>I</span><span>N</span><span>D</span></div>
                <div className="plate-text">{displayPlate(event)}</div>
              </div>
              {rawOcrHint(event) && (
                  <div title="Raw OCR reading before format correction" style={{ fontSize: '0.68rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                    OCR read: {rawOcrHint(event)}
                  </div>
                )}
            </div>
          </div>

          {event.plate_crop_url && (
            <img
              src={`${API_BASE_URL}${event.plate_crop_url}`}
              alt="Plate Crop"
              style={{ height: '46px', borderRadius: '6px', border: '1px solid rgba(255,255,255,0.15)' }}
            />
          )}
        </div>

        {/* Quick Whitelist Form */}
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px' }}>
              <UserPlus size={14} /> Owner / Driver Full Name *
            </label>
            <input
              type="text"
              className="form-input"
              placeholder="e.g. Anand Mahindra / Dr. Sameer Khan"
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
              required
            />
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
            <div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px' }}>
                <Building size={14} /> Department / Org Unit
              </label>
              <select
                className="form-input"
                value={department}
                onChange={(e) => setDepartment(e.target.value)}
              >
                <option value="Engineering & Technology">Engineering & Tech</option>
                <option value="Operations & Facilities">Operations & Facilities</option>
                <option value="Executive & Directorate">Executive & Directorate</option>
                <option value="Medical & Healthcare">Medical & Healthcare</option>
                <option value="Supply Chain & Delivery">Supply Chain & Delivery</option>
                <option value="Authorized Visitor / Guest">Authorized Visitor / Guest</option>
              </select>
            </div>

            <div>
              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px' }}>
                <Car size={14} /> Vehicle Category
              </label>
              <select
                className="form-input"
                value={vehicleType}
                onChange={(e) => setVehicleType(e.target.value)}
              >
                <option value="Car (Sedan)">Car (Sedan)</option>
                <option value="SUV">SUV</option>
                <option value="Car (Hatchback)">Car (Hatchback)</option>
                <option value="Motorcycle">Motorcycle</option>
                <option value="Truck / Delivery">Truck / Delivery</option>
                <option value="Staff Bus">Staff Bus</option>
              </select>
            </div>
          </div>

          <div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '6px' }}>
              <Phone size={14} /> Contact Phone Number
            </label>
            <input
              type="tel"
              className="form-input"
              placeholder="+91 98765 43210"
              value={phoneNumber}
              onChange={(e) => setPhoneNumber(e.target.value)}
            />
          </div>

          {/* Action Buttons */}
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '12px' }}>
            <button type="button" onClick={onClose} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="btn-success">
              <Check size={16} /> Whitelist Vehicle & Open Barrier
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
