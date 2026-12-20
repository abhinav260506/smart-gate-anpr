import React, { useState, useEffect, useRef } from 'react';
import { Upload, Image as ImageIcon, Search, ShieldCheck, ShieldAlert, CheckCircle2, AlertTriangle, FileImage, Clock, UserCheck } from 'lucide-react';
import { api, API_BASE_URL } from '../services/api';

export default function ImageInspector() {
  const [samples, setSamples] = useState([]);
  const [selectedSample, setSelectedSample] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  
  const [isInspecting, setIsInspecting] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  
  const fileInputRef = useRef(null);

  useEffect(() => {
    // Fetch available sample images
    const fetchSamples = async () => {
      try {
        const res = await api.getSamples();
        setSamples(Array.isArray(res) ? res : []);
      } catch (err) {
        console.error("Failed to load samples", err);
      }
    };
    fetchSamples();
  }, []);

  const handleSampleSelect = (sample) => {
    setSelectedSample(sample);
    setUploadFile(null);
    setPreviewUrl(`${API_BASE_URL}${sample.image_url}`);
    setResult(null);
    setError(null);
  };

  const handleFileUpload = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    
    setUploadFile(file);
    setSelectedSample(null);
    
    // Create local preview
    const objectUrl = URL.createObjectURL(file);
    setPreviewUrl(objectUrl);
    setResult(null);
    setError(null);
  };

  const handleInspect = async () => {
    if (!uploadFile && !selectedSample) {
      setError("Please select a sample or upload an image first.");
      return;
    }
    
    setIsInspecting(true);
    setError(null);
    setResult(null);
    
    try {
      let res;
      if (uploadFile) {
        res = await api.inspectImage(uploadFile, null);
      } else {
        // Backend only accepts the bundled sample photos by name
        const imagePath = selectedSample.image_url.split('/').pop();
        res = await api.inspectImage(null, imagePath);
      }
      // Set result to the primary_result from the backend
      setResult(res.primary_result || null);
    } catch (err) {
      setError(err.message || "Failed to inspect image.");
    } finally {
      setIsInspecting(false);
    }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 1fr) minmax(350px, 2fr)', gap: '24px', minHeight: 'calc(100vh - 120px)' }}>
      {/* Left Column: Image Selection */}
      <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        <h2 style={{ fontSize: '1.2rem', fontWeight: 'bold', display: 'flex', alignItems: 'center', gap: '8px', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '12px' }}>
          <ImageIcon size={20} /> Select Image Source
        </h2>
        
        {/* Upload Section */}
        <div>
          <h3 style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginBottom: '12px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Upload Custom Image</h3>
          
          <input 
            type="file" 
            accept="image/*" 
            style={{ display: 'none' }} 
            ref={fileInputRef}
            onChange={handleFileUpload}
          />
          <button 
            className="btn-primary" 
            style={{ width: '100%', padding: '12px', display: 'flex', justifyContent: 'center', gap: '8px' }}
            onClick={() => fileInputRef.current.click()}
          >
            <Upload size={18} /> Choose Image from Device
          </button>
        </div>
        
        {/* Sample Images Section */}
        {samples.length > 0 && (
          <div style={{ marginTop: '16px' }}>
            <h3 style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginBottom: '12px', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Or Select Sample</h3>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              {samples.map((sample) => (
                <div 
                  key={sample.id}
                  onClick={() => handleSampleSelect(sample)}
                  style={{
                    border: selectedSample?.id === sample.id ? '2px solid var(--color-cyan)' : '1px solid var(--border-subtle)',
                    borderRadius: '8px',
                    padding: '8px',
                    cursor: 'pointer',
                    background: selectedSample?.id === sample.id ? 'rgba(6, 182, 212, 0.1)' : 'rgba(0,0,0,0.2)',
                    transition: 'all 0.2s',
                    textAlign: 'center',
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: '6px'
                  }}
                >
                  <FileImage size={24} color={selectedSample?.id === sample.id ? 'var(--color-cyan)' : 'var(--text-secondary)'} />
                  <span style={{ fontSize: '0.75rem', wordBreak: 'break-all' }}>{sample.title}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right Column: Preview & Results */}
      <div className="glass-panel" style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '12px' }}>
          <h2 style={{ fontSize: '1.2rem', fontWeight: 'bold', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Search size={20} /> Inspection Dashboard
          </h2>
          <button 
            className="btn-primary" 
            onClick={handleInspect}
            disabled={(!uploadFile && !selectedSample) || isInspecting}
            style={{ 
              opacity: (!uploadFile && !selectedSample) || isInspecting ? 0.5 : 1,
              cursor: (!uploadFile && !selectedSample) || isInspecting ? 'not-allowed' : 'pointer'
            }}
          >
            {isInspecting ? 'Analyzing...' : 'Run Analysis'}
          </button>
        </div>

        {error && (
          <div style={{ background: 'rgba(239, 68, 68, 0.1)', color: '#ef4444', padding: '12px', borderRadius: '8px', display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.9rem' }}>
            <AlertTriangle size={18} /> {error}
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', flex: 1 }}>
          {/* Image Preview Container */}
          <div style={{ background: '#0a0a0a', borderRadius: '12px', border: '1px solid var(--border-subtle)', overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
            <div style={{ background: '#171717', padding: '8px 12px', fontSize: '0.8rem', color: 'var(--text-secondary)', borderBottom: '1px solid var(--border-subtle)' }}>
              Source Image Preview
            </div>
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '16px', position: 'relative' }}>
              {previewUrl ? (
                <img 
                  src={previewUrl} 
                  alt="Preview" 
                  style={{ maxWidth: '100%', maxHeight: '400px', objectFit: 'contain', borderRadius: '4px' }}
                />
              ) : (
                <div style={{ color: 'var(--text-tertiary)', textAlign: 'center' }}>
                  <ImageIcon size={48} style={{ opacity: 0.2, margin: '0 auto 12px' }} />
                  <p>No image selected</p>
                </div>
              )}
            </div>
          </div>

          {/* Results Container */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', overflowY: 'auto' }}>
            {result ? (
              <>
                {/* Authorization Status */}
                <div style={{ 
                  background: 'rgba(0,0,0,0.3)', 
                  borderRadius: '12px', 
                  border: '1px solid var(--border-subtle)',
                  padding: '20px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '16px'
                }}>
                  <h3 style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Authorization Status</h3>
                  
                  {(() => {
                    const status = result.authorization?.status || 'UNKNOWN';
                    const reason = result.authorization?.reason || '';
                    if (status === 'AUTHORIZED') return (
                      <div style={{ background: 'rgba(16, 185, 129, 0.15)', color: '#34d399', padding: '16px', borderRadius: '8px', border: '1px solid rgba(16, 185, 129, 0.3)', display: 'flex', alignItems: 'center', gap: '12px' }}>
                        <CheckCircle2 size={32} />
                        <div>
                          <div style={{ fontSize: '1.2rem', fontWeight: 'bold' }}>ACCESS GRANTED (AUTHORIZED)</div>
                          <div style={{ fontSize: '0.85rem', opacity: 0.9 }}>{reason || 'Vehicle found in whitelist'}</div>
                        </div>
                      </div>
                    );
                    if (status === 'DENIED' || status === 'UNAUTHORIZED') return (
                      <div style={{ background: 'rgba(239, 68, 68, 0.15)', color: '#f87171', padding: '16px', borderRadius: '8px', border: '1px solid rgba(239, 68, 68, 0.3)', display: 'flex', alignItems: 'center', gap: '12px' }}>
                        <ShieldAlert size={32} />
                        <div>
                          <div style={{ fontSize: '1.2rem', fontWeight: 'bold' }}>ACCESS DENIED</div>
                          <div style={{ fontSize: '0.85rem', opacity: 0.9 }}>{reason || 'Unauthorized vehicle'}</div>
                        </div>
                      </div>
                    );
                    return (
                      <div style={{ background: 'rgba(245, 158, 11, 0.15)', color: '#fbbf24', padding: '16px', borderRadius: '8px', border: '1px solid rgba(245, 158, 11, 0.3)', display: 'flex', alignItems: 'center', gap: '12px' }}>
                        <ShieldAlert size={32} />
                        <div>
                          <div style={{ fontSize: '1.2rem', fontWeight: 'bold' }}>{status}</div>
                          <div style={{ fontSize: '0.85rem', opacity: 0.9 }}>{reason || 'No plate detected or recognized'}</div>
                        </div>
                      </div>
                    );
                  })()}
                </div>

                {/* Detected Plate Info */}
                {result.raw_text && (
                  <div style={{ 
                    background: 'rgba(0,0,0,0.3)', 
                    borderRadius: '12px', 
                    border: '1px solid var(--border-subtle)',
                    padding: '20px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '16px'
                  }}>
                    <h3 style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', textTransform: 'uppercase', letterSpacing: '0.5px' }}>Detected Plate</h3>
                    
                    <div style={{ background: '#171717', padding: '16px', borderRadius: '8px', border: '1px solid var(--border-subtle)', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                        <div style={{ background: '#262626', padding: '8px 16px', borderRadius: '4px', border: '2px solid #525252', fontFamily: 'monospace', fontSize: '1.3rem', fontWeight: 'bold', color: 'white', letterSpacing: '2px' }}>
                          {result.formatted_plate || result.normalized_plate || result.raw_text}
                        </div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', background: 'rgba(0,0,0,0.5)', padding: '4px 8px', borderRadius: '4px' }}>
                          Conf: {result.confidence ? `${(result.confidence * 100).toFixed(1)}%` : 'N/A'}
                        </div>
                      </div>
                      
                      <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                        {result.state_name && result.state_name !== 'Unknown' && (
                          <span>📍 State: <strong style={{ color: 'var(--text-primary)' }}>{result.state_name}</strong></span>
                        )}
                        {result.series_type && result.series_type !== 'UNKNOWN' && (
                          <span>🔖 Series: <strong style={{ color: 'var(--text-primary)' }}>{result.series_type}</strong></span>
                        )}
                        {result.vehicle_class && (
                          <span>🚗 Class: <strong style={{ color: 'var(--text-primary)' }}>{result.vehicle_class}</strong></span>
                        )}
                      </div>

                      {result.plate_crop_url && (
                        <div>
                          <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginBottom: '6px' }}>Cropped Plate Region</div>
                          <img 
                            src={`${API_BASE_URL}${result.plate_crop_url}`} 
                            alt="Cropped Plate" 
                            style={{ height: '60px', objectFit: 'contain', background: 'black', borderRadius: '4px', border: '1px solid #404040' }} 
                            onError={(e) => e.target.style.display = 'none'}
                          />
                        </div>
                      )}

                      {result.annotated_image_url && (
                        <div>
                          <div style={{ fontSize: '0.75rem', color: 'var(--text-tertiary)', marginBottom: '6px' }}>Annotated Detection</div>
                          <img 
                            src={`${API_BASE_URL}${result.annotated_image_url}`} 
                            alt="Annotated" 
                            style={{ maxWidth: '100%', maxHeight: '200px', objectFit: 'contain', background: 'black', borderRadius: '4px', border: '1px solid #404040' }} 
                            onError={(e) => e.target.style.display = 'none'}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* Entry & Exit History Report (When Authorized or History Available) */}
                {result.authorization?.status === 'AUTHORIZED' && (
                  <div style={{ 
                    background: 'rgba(0,0,0,0.3)', 
                    borderRadius: '12px', 
                    border: '1px solid var(--border-subtle)',
                    padding: '20px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '16px'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                      <h3 style={{ fontSize: '0.9rem', color: 'var(--color-cyan)', textTransform: 'uppercase', letterSpacing: '0.5px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <Clock size={16} /> Vehicle Entry & Exit Report
                      </h3>
                      {result.authorization.vehicle && (
                        <span style={{ fontSize: '0.78rem', background: 'rgba(6, 182, 212, 0.15)', color: 'var(--color-cyan)', padding: '4px 10px', borderRadius: '12px', border: '1px solid rgba(6, 182, 212, 0.3)' }}>
                          Owner: {result.authorization.vehicle.owner_name} ({result.authorization.vehicle.department})
                        </span>
                      )}
                    </div>

                    {result.previous_events && result.previous_events.length > 0 ? (
                      <div style={{ overflowX: 'auto', background: '#121212', borderRadius: '8px', border: '1px solid var(--border-subtle)' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem', textAlign: 'left' }}>
                          <thead>
                            <tr style={{ background: '#1c1c1c', color: 'var(--text-secondary)', borderBottom: '1px solid var(--border-subtle)' }}>
                              <th style={{ padding: '10px 12px' }}>Timestamp</th>
                              <th style={{ padding: '10px 12px' }}>Gate Location</th>
                              <th style={{ padding: '10px 12px' }}>Movement / Action</th>
                              <th style={{ padding: '10px 12px' }}>Status</th>
                              <th style={{ padding: '10px 12px' }}>Conf.</th>
                            </tr>
                          </thead>
                          <tbody>
                            {result.previous_events.map((ev, idx) => (
                              <tr key={ev.id || idx} style={{ borderBottom: '1px solid rgba(255,255,255,0.05)', background: idx % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)' }}>
                                <td style={{ padding: '10px 12px', fontFamily: 'monospace', color: '#e0e0e0', whiteSpace: 'nowrap' }}>
                                  {ev.timestamp ? new Date(ev.timestamp).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'medium' }) : 'N/A'}
                                </td>
                                <td style={{ padding: '10px 12px', fontWeight: 'bold', color: 'var(--color-cyan)' }}>
                                  {ev.gate_id || 'GATE-01'}
                                </td>
                                <td style={{ padding: '10px 12px' }}>
                                  <span style={{ 
                                    padding: '3px 8px', 
                                    borderRadius: '4px', 
                                    fontWeight: '500',
                                    fontSize: '0.78rem',
                                    background: ev.gate_action?.includes('Exit') ? 'rgba(239, 68, 68, 0.15)' : 'rgba(16, 185, 129, 0.15)',
                                    color: ev.gate_action?.includes('Exit') ? '#f87171' : '#34d399',
                                    border: ev.gate_action?.includes('Exit') ? '1px solid rgba(239, 68, 68, 0.3)' : '1px solid rgba(16, 185, 129, 0.3)'
                                  }}>
                                    {ev.gate_action || 'ALLOWED'}
                                  </span>
                                </td>
                                <td style={{ padding: '10px 12px', color: ev.authorization_status === 'AUTHORIZED' ? '#34d399' : '#fbbf24' }}>
                                  {ev.authorization_status}
                                </td>
                                <td style={{ padding: '10px 12px', fontFamily: 'monospace', opacity: 0.8 }}>
                                  {ev.confidence_score ? `${(ev.confidence_score * 100).toFixed(1)}%` : 'N/A'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <div style={{ padding: '16px', background: '#121212', borderRadius: '8px', textAlign: 'center', color: 'var(--text-tertiary)', fontSize: '0.85rem' }}>
                        No prior entry/exit logs recorded for this vehicle. This is the initial entry event.
                      </div>
                    )}
                  </div>
                )}
              </>
            ) : (
              <div style={{ 
                background: 'rgba(0,0,0,0.2)', 
                borderRadius: '12px', 
                border: '1px dashed var(--border-subtle)',
                flex: 1,
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--text-tertiary)',
                gap: '12px'
              }}>
                <ShieldCheck size={48} style={{ opacity: 0.3 }} />
                <p>Run analysis to see results</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

