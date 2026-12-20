import React, { useState, useEffect } from 'react';
import { Search, Plus, Trash2, Edit2, Shield, User, Building, Phone, Calendar, Check, X } from 'lucide-react';
import { api } from '../services/api';

export default function VehicleWhitelist() {
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [addError, setAddError] = useState('');

  // Add vehicle form state
  const [newPlate, setNewPlate] = useState('');
  const [newOwner, setNewOwner] = useState('');
  const [newDept, setNewDept] = useState('Resident');
  const [newFlatUnit, setNewFlatUnit] = useState('');
  const [newTowerBlock, setNewTowerBlock] = useState('');
  const [newPhone, setNewPhone] = useState('');
  const [newType, setNewType] = useState('Car (Sedan)');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fetchVehicles = async () => {
    setLoading(true);
    try {
      const data = await api.getVehicles(searchQuery, statusFilter);
      setVehicles(data);
    } catch (err) {
      console.error('Failed to load whitelist:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchVehicles();
  }, [searchQuery, statusFilter]);

  const openAddModal = () => {
    setAddError('');
    setNewPlate('');
    setNewOwner('');
    setNewDept('Resident');
    setNewFlatUnit('');
    setNewTowerBlock('');
    setNewPhone('');
    setNewType('Car (Sedan)');
    setShowAddModal(true);
  };

  const closeAddModal = () => {
    setShowAddModal(false);
    setAddError('');
  };

  const handleAddVehicle = async (e) => {
    e.preventDefault();
    if (!newPlate.trim() || !newOwner.trim()) {
      setAddError('Please fill in both plate number and owner name.');
      return;
    }
    setIsSubmitting(true);
    setAddError('');
    try {
      const dept = newFlatUnit
        ? `${newDept} - Flat ${newFlatUnit}${newTowerBlock ? ` (${newTowerBlock})` : ''}`
        : newDept;
      await api.addVehicle({
        plate_number: newPlate.replace(/\s+/g, '').toUpperCase(),
        owner_name: newOwner,
        department: dept,
        flat_unit: newFlatUnit || null,
        tower_block: newTowerBlock || null,
        phone_number: newPhone,
        vehicle_type: newType,
        status: 'ACTIVE'
      });
      closeAddModal();
      fetchVehicles();
    } catch (err) {
      setAddError(err.message || 'Failed to add vehicle. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (id, plate) => {
    if (!window.confirm(`Are you sure you want to remove ${plate} from the authorized whitelist?`)) return;
    try {
      await api.deleteVehicle(id);
      fetchVehicles();
    } catch (err) {
      alert('Error deleting vehicle: ' + err.message);
    }
  };

  const handleToggleStatus = async (vehicle) => {
    const nextStatus = vehicle.status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE';
    try {
      await api.updateVehicle(vehicle.id, { status: nextStatus });
      fetchVehicles();
    } catch (err) {
      alert('Error updating status: ' + err.message);
    }
  };

  return (
    <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Header & Controls */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '14px' }}>
        <div>
          <h2 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.3rem', fontWeight: 800 }}>
            Authorized Vehicle Whitelist
          </h2>
          <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
            Manage campus/company registered staff, executive, and authorized contractor vehicles
          </p>
        </div>

        <button onClick={openAddModal} className="btn-primary">
          <Plus size={16} /> Register New Vehicle
        </button>
      </div>

      {/* Search & Filter Row */}
      <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
        <div style={{ position: 'relative', flex: 1, minWidth: '240px' }}>
          <Search size={16} color="var(--text-muted)" style={{ position: 'absolute', left: '12px', top: '12px' }} />
          <input
            type="text"
            className="form-input"
            style={{ paddingLeft: '36px' }}
            placeholder="Search by plate number, owner or department..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>

        <select
          className="form-input"
          style={{ width: '160px' }}
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <option value="ACTIVE">Active Only</option>
          <option value="SUSPENDED">Suspended</option>
          <option value="TEMPORARY">Temporary</option>
        </select>
      </div>

      {/* Vehicles Table */}
      <div style={{ overflowX: 'auto', borderRadius: '8px', border: '1px solid var(--border-subtle)' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.86rem' }}>
          <thead>
            <tr style={{ background: 'rgba(15, 23, 42, 0.8)', color: 'var(--text-secondary)', borderBottom: '1px solid var(--border-subtle)' }}>
              <th style={{ padding: '12px 16px' }}>License Plate</th>
              <th style={{ padding: '12px 16px' }}>Owner / Resident</th>
              <th style={{ padding: '12px 16px' }}>Flat / Unit</th>
              <th style={{ padding: '12px 16px' }}>Tower / Block</th>
              <th style={{ padding: '12px 16px' }}>Type</th>
              <th style={{ padding: '12px 16px' }}>Status</th>
              <th style={{ padding: '12px 16px' }}>Registered On</th>
              <th style={{ padding: '12px 16px', textAlign: 'right' }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Loading authorized vehicles...
                </td>
              </tr>
            ) : vehicles.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ padding: '32px', textAlign: 'center', color: 'var(--text-muted)' }}>
                  No vehicles found matching your criteria.
                </td>
              </tr>
            ) : (
              vehicles.map((v) => (
                <tr
                  key={v.id}
                  style={{
                    borderBottom: '1px solid rgba(255, 255, 255, 0.04)',
                    background: 'rgba(10, 16, 28, 0.4)',
                    transition: 'background 0.15s'
                  }}
                >
                  <td style={{ padding: '12px 16px' }}>
                    <div className="indian-plate-badge" style={{ transform: 'scale(0.9)', transformOrigin: 'left center' }}>
                      <div className="ind-tag"><span>I</span><span>N</span><span>D</span></div>
                      <div className="plate-text">{v.plate_number}</div>
                    </div>
                  </td>
                  <td style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--text-primary)' }}>
                    {v.owner_name}
                    {v.phone_number && (
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-muted)', fontWeight: 400 }}>
                        {v.phone_number}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: '12px 16px', color: 'var(--text-secondary)' }}>
                    {v.flat_unit ? (
                      <span style={{
                        background: 'rgba(6, 182, 212, 0.12)',
                        color: '#38bdf8',
                        border: '1px solid rgba(6, 182, 212, 0.25)',
                        padding: '2px 8px',
                        borderRadius: '6px',
                        fontSize: '0.8rem',
                        fontFamily: 'var(--font-mono)',
                        fontWeight: 700
                      }}>
                        {v.flat_unit}
                      </span>
                    ) : (
                      <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>—</span>
                    )}
                  </td>
                  <td style={{ padding: '12px 16px', color: 'var(--text-secondary)', fontSize: '0.84rem' }}>
                    {v.tower_block || <span style={{ color: 'var(--text-muted)' }}>—</span>}
                  </td>
                  <td style={{ padding: '12px 16px', color: 'var(--text-secondary)' }}>
                    {v.vehicle_type}
                  </td>
                  <td style={{ padding: '12px 16px' }}>
                    <span
                      onClick={() => handleToggleStatus(v)}
                      style={{
                        cursor: 'pointer',
                        padding: '3px 8px',
                        borderRadius: '12px',
                        fontSize: '0.75rem',
                        fontWeight: 700,
                        background: v.status === 'ACTIVE' ? 'rgba(16, 185, 129, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                        color: v.status === 'ACTIVE' ? '#34d399' : '#f87171',
                        border: v.status === 'ACTIVE' ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(239, 68, 68, 0.3)'
                      }}
                      title="Click to toggle Active / Suspended"
                    >
                      {v.status}
                    </span>
                  </td>
                  <td style={{ padding: '12px 16px', color: 'var(--text-muted)', fontSize: '0.78rem' }}>
                    {v.created_at ? new Date(v.created_at).toLocaleDateString() : 'N/A'}
                  </td>
                  <td style={{ padding: '12px 16px', textAlign: 'right' }}>
                    <button
                      onClick={() => handleDelete(v.id, v.plate_number)}
                      className="btn-secondary"
                      style={{ padding: '6px 10px', color: '#f87171', borderColor: 'rgba(239, 68, 68, 0.2)' }}
                      title="Remove Vehicle"
                    >
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Add New Vehicle Modal */}
      {showAddModal && (
        <div className="modal-backdrop">
          <div className="glass-panel" style={{ width: '100%', maxWidth: '520px', padding: '24px' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px' }}>
              <h3 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.2rem', fontWeight: 700 }}>
                Register New Authorized Vehicle
              </h3>
              <button onClick={closeAddModal} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>

            {addError && (
              <div style={{
                background: 'rgba(239, 68, 68, 0.12)',
                border: '1px solid rgba(239, 68, 68, 0.4)',
                color: '#f87171',
                padding: '10px 14px',
                borderRadius: '8px',
                fontSize: '0.85rem',
                marginBottom: '14px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px'
              }}>
                ⚠️ {addError}
              </div>
            )}

            <form onSubmit={handleAddVehicle} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                  License Plate Number (Indian Registration) *
                </label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="e.g. MH12AB1234 or DL01C4321"
                  value={newPlate}
                  onChange={(e) => setNewPlate(e.target.value.toUpperCase())}
                  required
                />
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                  Owner Full Name *
                </label>
                <input
                  type="text"
                  className="form-input"
                  placeholder="e.g. Rajesh Sharma"
                  value={newOwner}
                  onChange={(e) => setNewOwner(e.target.value)}
                  required
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                    Flat / Unit No.
                  </label>
                  <input
                    type="text"
                    className="form-input"
                    placeholder="e.g. A-304, B-102"
                    value={newFlatUnit}
                    onChange={(e) => setNewFlatUnit(e.target.value.toUpperCase())}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                    Tower / Block
                  </label>
                  <input
                    type="text"
                    className="form-input"
                    placeholder="e.g. Tower Ashoka, Block C"
                    value={newTowerBlock}
                    onChange={(e) => setNewTowerBlock(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                    Category
                  </label>
                  <select
                    className="form-input"
                    value={newDept}
                    onChange={(e) => setNewDept(e.target.value)}
                  >
                    <option value="Resident">Resident</option>
                    <option value="Society Staff">Society Staff</option>
                    <option value="Authorized Vendor / Supply">Authorized Vendor</option>
                    <option value="Committee Member">Committee Member</option>
                    <option value="Security Personnel">Security Personnel</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                    Vehicle Type
                  </label>
                  <select
                    className="form-input"
                    value={newType}
                    onChange={(e) => setNewType(e.target.value)}
                  >
                    <option value="Car (Sedan)">Car (Sedan)</option>
                    <option value="SUV">SUV</option>
                    <option value="Car (Hatchback)">Car (Hatchback)</option>
                    <option value="Motorcycle">Motorcycle</option>
                    <option value="Truck">Truck</option>
                    <option value="Staff Bus">Staff Bus</option>
                  </select>
                </div>
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '4px', display: 'block' }}>
                  Contact Phone Number
                </label>
                <input
                  type="tel"
                  className="form-input"
                  placeholder="+91 98230 11223"
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '12px' }}>
                <button type="button" onClick={closeAddModal} className="btn-secondary">
                  Cancel
                </button>
                <button type="submit" disabled={isSubmitting} className="btn-primary">
                  <Check size={16} /> Save to Whitelist
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
