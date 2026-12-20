import React, { useState, useRef, useEffect } from 'react';
import { Camera, Radio, Upload, Play, Square, Unlock, Lock, RefreshCw, AlertTriangle, Wifi, Timer } from 'lucide-react';
import { api, API_BASE_URL } from '../services/api';

function useGateCountdown(gateStatus, gateOpenUntil) {
  const [secondsLeft, setSecondsLeft] = useState(0);

  useEffect(() => {
    if (gateStatus !== 'OPEN' || !gateOpenUntil) {
      setSecondsLeft(0);
      return;
    }

    const tick = () => {
      const remaining = Math.max(0, Math.ceil(gateOpenUntil - Date.now() / 1000));
      setSecondsLeft(remaining);
    };

    tick();
    const interval = setInterval(tick, 500);
    return () => clearInterval(interval);
  }, [gateStatus, gateOpenUntil]);

  return secondsLeft;
}

export default function LiveGateMonitor({ gateStatus, onToggleGate, gateOpenUntil }) {
  const [sourceType, setSourceType] = useState('demo');
  const [rtspUrl, setRtspUrl] = useState('');
  const [showRtspInput, setShowRtspInput] = useState(false);
  const [isSwitching, setIsSwitching] = useState(false);
  const [streamError, setStreamError] = useState(false);
  const [videoTimestamp, setVideoTimestamp] = useState(Date.now());
  const fileInputRef = useRef(null);

  const secondsLeft = useGateCountdown(gateStatus, gateOpenUntil);

  const handleSourceChange = async (type) => {
    if (type === 'rtsp') {
      setShowRtspInput(true);
      return;
    }
    setShowRtspInput(false);
    setIsSwitching(true);
    setStreamError(false);
    try {
      await api.startStream(type);
      setSourceType(type);
      setVideoTimestamp(Date.now());
    } catch (err) {
      console.error('Source switch failed:', err);
      alert('Could not switch video source: ' + err.message);
    } finally {
      setIsSwitching(false);
    }
  };

  const handleRtspConnect = async () => {
    if (!rtspUrl.trim()) return;
    setIsSwitching(true);
    setStreamError(false);
    try {
      await api.startRtspStream(rtspUrl.trim());
      setSourceType('rtsp');
      setShowRtspInput(false);
      setVideoTimestamp(Date.now());
    } catch (err) {
      alert('Failed to connect RTSP stream: ' + err.message);
    } finally {
      setIsSwitching(false);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setIsSwitching(true);
    try {
      await api.uploadVideo(file);
      setSourceType('file');
      setVideoTimestamp(Date.now());
    } catch (err) {
      alert('Error uploading video: ' + err.message);
    } finally {
      setIsSwitching(false);
    }
  };

  const refreshStream = () => {
    setStreamError(false);
    setVideoTimestamp(Date.now());
  };

  const sourceLabel = {
    demo: 'AI Simulation',
    webcam: 'Live Webcam',
    rtsp: 'IP Camera (RTSP)',
    file: 'Uploaded Video',
  }[sourceType] || sourceType;

  return (
    <div className="glass-panel" style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* CCTV Camera Header Bar */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'rgba(239, 68, 68, 0.15)', color: '#f87171', padding: '4px 10px', borderRadius: '6px', fontSize: '0.75rem', fontWeight: 700, border: '1px solid rgba(239, 68, 68, 0.3)' }}>
            <span className="pulse-indicator" style={{ color: '#ef4444' }}></span>
            CCTV CAM 01 [LIVE FEED]
          </div>
          <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
            MAIN GATE — COMMUNITY ENTRY
          </span>
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontFamily: 'var(--font-mono)', background: 'rgba(255,255,255,0.05)', padding: '2px 8px', borderRadius: '4px' }}>
            {sourceLabel}
          </span>
        </div>

        {/* Source Switcher Buttons */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <button
            onClick={() => handleSourceChange('demo')}
            className="btn-secondary"
            disabled={isSwitching}
            style={{
              padding: '6px 12px',
              fontSize: '0.8rem',
              borderColor: sourceType === 'demo' ? 'var(--color-cyan)' : 'var(--border-subtle)',
              color: sourceType === 'demo' ? 'var(--color-cyan)' : 'var(--text-secondary)'
            }}
          >
            <Radio size={14} /> AI Simulation
          </button>
          <button
            onClick={() => handleSourceChange('webcam')}
            className="btn-secondary"
            disabled={isSwitching}
            style={{
              padding: '6px 12px',
              fontSize: '0.8rem',
              borderColor: sourceType === 'webcam' ? 'var(--color-cyan)' : 'var(--border-subtle)',
              color: sourceType === 'webcam' ? 'var(--color-cyan)' : 'var(--text-secondary)'
            }}
          >
            <Camera size={14} /> Webcam
          </button>
          <button
            onClick={() => handleSourceChange('rtsp')}
            className="btn-secondary"
            disabled={isSwitching}
            style={{
              padding: '6px 12px',
              fontSize: '0.8rem',
              borderColor: (sourceType === 'rtsp' || showRtspInput) ? '#f59e0b' : 'var(--border-subtle)',
              color: (sourceType === 'rtsp' || showRtspInput) ? '#f59e0b' : 'var(--text-secondary)'
            }}
          >
            <Wifi size={14} /> IP Camera
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            className="btn-secondary"
            disabled={isSwitching}
            style={{
              padding: '6px 12px',
              fontSize: '0.8rem',
              borderColor: sourceType === 'file' ? 'var(--color-cyan)' : 'var(--border-subtle)',
              color: sourceType === 'file' ? 'var(--color-cyan)' : 'var(--text-secondary)'
            }}
          >
            <Upload size={14} /> Upload
          </button>
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileUpload}
            accept="video/*"
            style={{ display: 'none' }}
          />
          <button onClick={refreshStream} className="btn-secondary" title="Reload Feed" style={{ padding: '6px 10px' }}>
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {/* RTSP URL Input — shown when IP Camera is selected */}
      {showRtspInput && (
        <div style={{
          display: 'flex',
          gap: '10px',
          alignItems: 'center',
          background: 'rgba(245, 158, 11, 0.08)',
          border: '1px solid rgba(245, 158, 11, 0.3)',
          borderRadius: '10px',
          padding: '12px 16px'
        }}>
          <Wifi size={18} color="#f59e0b" style={{ flexShrink: 0 }} />
          <div style={{ flex: 1 }}>
            <div style={{ fontSize: '0.75rem', color: '#f59e0b', fontWeight: 600, marginBottom: '6px' }}>
              IP Camera RTSP Stream URL
            </div>
            <input
              id="rtsp-url-input"
              type="text"
              className="form-input"
              placeholder="rtsp://admin:password@192.168.1.64:554/ch01/main/av_stream"
              value={rtspUrl}
              onChange={(e) => setRtspUrl(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleRtspConnect()}
              style={{ fontFamily: 'var(--font-mono)', fontSize: '0.82rem' }}
            />
          </div>
          <div style={{ display: 'flex', gap: '8px', flexShrink: 0 }}>
            <button
              onClick={handleRtspConnect}
              className="btn-primary"
              disabled={!rtspUrl.trim() || isSwitching}
              style={{ fontSize: '0.82rem', padding: '8px 14px' }}
            >
              <Play size={14} /> Connect
            </button>
            <button
              onClick={() => { setShowRtspInput(false); setRtspUrl(''); }}
              className="btn-secondary"
              style={{ fontSize: '0.82rem', padding: '8px 10px' }}
            >
              <Square size={14} />
            </button>
          </div>
        </div>
      )}

      {/* Video Viewport Container */}
      <div style={{
        position: 'relative',
        width: '100%',
        height: '420px',
        backgroundColor: '#05080f',
        borderRadius: '10px',
        overflow: 'hidden',
        border: `1px solid ${gateStatus === 'OPEN' ? 'rgba(16, 185, 129, 0.4)' : 'rgba(255, 255, 255, 0.1)'}`,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        boxShadow: gateStatus === 'OPEN'
          ? 'inset 0 0 40px rgba(0,0,0,0.8), 0 0 20px rgba(16, 185, 129, 0.15)'
          : 'inset 0 0 40px rgba(0, 0, 0, 0.8)',
        transition: 'border-color 0.4s, box-shadow 0.4s'
      }}>
        {!streamError ? (
          <img
            key={videoTimestamp}
            src={`${API_BASE_URL}/api/stream/video_feed?t=${videoTimestamp}`}
            alt="Live Gate CCTV Stream"
            onError={() => setStreamError(true)}
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        ) : (
          <div style={{ textAlign: 'center', padding: '20px' }}>
            <AlertTriangle size={40} color="#f59e0b" style={{ margin: '0 auto 12px' }} />
            <p style={{ color: 'var(--text-primary)', fontWeight: 600 }}>Connecting to Video Stream...</p>
            <p style={{ color: 'var(--text-muted)', fontSize: '0.82rem', margin: '6px 0 14px' }}>
              Ensure the backend server is running and you are logged in
            </p>
            <button onClick={refreshStream} className="btn-primary" style={{ fontSize: '0.8rem' }}>
              Retry Stream Connection
            </button>
          </div>
        )}

        {/* HUD Scanner Reticle Overlays */}
        <div style={{ position: 'absolute', top: '14px', left: '16px', pointerEvents: 'none', color: '#38bdf8', fontSize: '0.72rem', fontFamily: 'var(--font-mono)', textShadow: '0 1px 3px black' }}>
          <div>[YOLOv8 DETECTOR: ACTIVE]</div>
          <div>[OCR ENGINE: MULTI-FRAME VOTING]</div>
        </div>

        {/* Gate Countdown Timer Overlay — shown when gate is OPEN */}
        {gateStatus === 'OPEN' && secondsLeft > 0 && (
          <div style={{
            position: 'absolute',
            top: '14px',
            right: '16px',
            pointerEvents: 'none',
            display: 'flex',
            alignItems: 'center',
            gap: '6px',
            background: 'rgba(16, 185, 129, 0.2)',
            border: '1px solid rgba(16, 185, 129, 0.5)',
            borderRadius: '8px',
            padding: '5px 12px',
            color: '#34d399',
            fontSize: '0.82rem',
            fontFamily: 'var(--font-mono)',
            fontWeight: 700,
            backdropFilter: 'blur(6px)'
          }}>
            <Timer size={14} />
            Closing in {secondsLeft}s
          </div>
        )}

        {/* Live Timestamp Overlay */}
        <div style={{ position: 'absolute', bottom: '14px', right: '16px', pointerEvents: 'none', color: '#10b981', fontSize: '0.72rem', fontFamily: 'var(--font-mono)', background: 'rgba(0,0,0,0.6)', padding: '2px 8px', borderRadius: '4px' }}>
          AI VEHICLE TRACKING • REAL-TIME
        </div>
      </div>

      {/* Barrier Gate Arm Visual Simulation HUD */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '16px', background: 'rgba(10, 16, 28, 0.6)', padding: '12px 16px', borderRadius: '10px', border: '1px solid var(--border-subtle)' }}>
        <div style={{ minWidth: '200px' }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>
            Physical Barrier Status
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '4px' }}>
            <span className={`badge-status ${gateStatus === 'OPEN' ? 'badge-authorized' : 'badge-alert'}`}>
              {gateStatus === 'OPEN' ? <Unlock size={14} /> : <Lock size={14} />}
              ARM {gateStatus}
            </span>
            {gateStatus === 'OPEN' && secondsLeft > 0 && (
              <span style={{ fontSize: '0.75rem', color: '#10b981', fontFamily: 'var(--font-mono)' }}>
                ({secondsLeft}s)
              </span>
            )}
          </div>
        </div>

        {/* Animated Barrier Pole Graphic */}
        <div className="barrier-visualization" style={{ flex: 1 }}>
          <div className="barrier-housing"></div>
          <div className={`barrier-pole ${gateStatus === 'OPEN' ? 'open' : 'closed'}`}></div>
          <div style={{ marginLeft: 'auto', zIndex: 2, fontSize: '0.78rem', color: 'var(--text-secondary)', fontFamily: 'var(--font-mono)' }}>
            {gateStatus === 'OPEN' ? '🟢 VEHICLE CLEARANCE ACTIVE' : '🔴 GATE ARMED & SECURED'}
          </div>
        </div>

        {/* Quick Manual Barrier Override Button */}
        <button
          onClick={onToggleGate}
          className={gateStatus === 'OPEN' ? 'btn-danger' : 'btn-success'}
          style={{ fontSize: '0.82rem', padding: '8px 14px', whiteSpace: 'nowrap' }}
        >
          {gateStatus === 'OPEN' ? 'Emergency Close' : 'Manual Open'}
        </button>
      </div>
    </div>
  );
}
