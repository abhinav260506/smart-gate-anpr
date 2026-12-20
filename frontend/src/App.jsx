import React, { useState, useEffect, useRef } from 'react';
import Navbar from './components/Navbar';
import LiveGateMonitor from './components/LiveGateMonitor';
import RecentEventsStream from './components/RecentEventsStream';
import VehicleWhitelist from './components/VehicleWhitelist';
import AuditLogs from './components/AuditLogs';
import AnalyticsPanel from './components/AnalyticsPanel';
import SecurityAlertModal from './components/SecurityAlertModal';
import ImageInspector from './components/ImageInspector';
import VisitorPassManager from './components/VisitorPassManager';
import Login from './components/Login';
import { api, WS_URL, onUnauthorized } from './services/api';

// Optional Web Audio synthesizer for security alert tone
function playAlertBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(540, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(320, ctx.currentTime + 0.35);
    gain.gain.setValueAtTime(0.15, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.35);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch (e) {
    // AudioContext might be blocked until user interaction
  }
}

export default function App() {
  // undefined = still checking the session, null = logged out
  const [user, setUser] = useState(undefined);
  const [activeTab, setActiveTab] = useState('monitor');
  const [events, setEvents] = useState([]);
  const [gateStatus, setGateStatus] = useState('CLOSED');
  const [gateOpenUntil, setGateOpenUntil] = useState(0);
  const [wsConnected, setWsConnected] = useState(false);
  const [selectedEventForReview, setSelectedEventForReview] = useState(null);

  const wsRef = useRef(null);

  // Restore an existing session, and drop back to the login screen on any 401
  useEffect(() => {
    onUnauthorized(() => setUser(null));
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch (err) {
      console.error('Logout failed:', err);
    }
    setUser(null);
  };

  // Connect WebSocket for live camera events (only while logged in)
  useEffect(() => {
    if (!user) return undefined;
    let reconnectTimer = null;
    let cancelled = false;

    const connectWS = () => {
      if (cancelled) return;
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
      };

      ws.onmessage = (message) => {
        try {
          const data = JSON.parse(message.data);
          if (data.type === 'NEW_GATE_EVENT') {
            const newEvt = data.event;
            setEvents((prev) => [newEvt, ...prev.slice(0, 49)]);
            if (data.gate_status) {
              setGateStatus(data.gate_status);
            }
            if (data.gate_open_until !== undefined) {
              setGateOpenUntil(data.gate_open_until);
            }
            // Sound alarm if unauthorized
            if (newEvt.authorization_status === 'UNKNOWN') {
              playAlertBeep();
            }
          } else if (data.type === 'GATE_STATUS_UPDATE') {
            setGateStatus(data.status);
            if (data.gate_open_until !== undefined) {
              setGateOpenUntil(data.gate_open_until);
            }
          } else if (data.type === 'EVENT_REVIEWED') {
            setEvents((prev) =>
              prev.map((e) => (e.id === data.event.id ? data.event : e))
            );
            if (data.gate_status) setGateStatus(data.gate_status);
          } else if (data.type === 'CONNECTION_READY') {
            setGateStatus(data.gate_status || 'CLOSED');
            if (data.gate_open_until !== undefined) {
              setGateOpenUntil(data.gate_open_until);
            }
          }
        } catch (err) {
          console.error('WS parse error:', err);
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!cancelled) reconnectTimer = setTimeout(connectWS, 3000);
      };

      ws.onerror = () => {
        setWsConnected(false);
      };
    };

    connectWS();

    // Initial fetch of recent gate events
    api.getEvents('', 20).then((res) => {
      if (res && res.items) {
        setEvents(res.items);
      }
    }).catch(console.error);

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) wsRef.current.close();
    };
  }, [user]);

  const handleToggleGate = async () => {
    try {
      const res = await api.toggleGate();
      setGateStatus(res.gate_status);
      // When manually opened, set a 7s countdown
      if (res.gate_status === 'OPEN') {
        setGateOpenUntil(Date.now() / 1000 + 7);
      } else {
        setGateOpenUntil(0);
      }
    } catch (err) {
      alert('Error toggling gate: ' + err.message);
    }
  };

  const handleReviewEvent = async (eventId, action) => {
    try {
      const updated = await api.reviewEvent(eventId, action);
      setEvents((prev) => prev.map((e) => (e.id === eventId ? updated : e)));
    } catch (err) {
      alert('Error reviewing event: ' + err.message);
    }
  };

  const handleQuickWhitelistSubmit = async (eventId, whitelistData) => {
    const res = await api.quickWhitelist(eventId, whitelistData);
    if (res.event) {
      setEvents((prev) => prev.map((e) => (e.id === eventId ? res.event : e)));
    }
  };

  if (user === undefined) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)' }}>
        Connecting to the gate server...
      </div>
    );
  }

  if (user === null) {
    return <Login onLogin={setUser} />;
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* Top SOC Navbar */}
      <Navbar
        user={user}
        onLogout={handleLogout}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        gateStatus={gateStatus}
        onToggleGate={handleToggleGate}
        wsConnected={wsConnected}
      />

      {/* Main Content Area */}
      <main style={{ flex: 1, padding: '0 20px 24px' }}>
        {activeTab === 'monitor' && (
          <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1.4fr) minmax(0, 1fr)', gap: '20px', minHeight: 'calc(100vh - 120px)' }}>
            {/* Live Camera Feed & Physical Barrier HUD */}
            <LiveGateMonitor
              gateStatus={gateStatus}
              onToggleGate={handleToggleGate}
              gateOpenUntil={gateOpenUntil}
            />

            {/* Real-time Detection Event Stream Cards */}
            <RecentEventsStream
              events={events}
              onReviewEvent={handleReviewEvent}
              onQuickWhitelist={(evt) => setSelectedEventForReview(evt)}
              onSelectEvent={(evt) => setSelectedEventForReview(evt)}
            />
          </div>
        )}

        {activeTab === 'whitelist' && <VehicleWhitelist />}

        {activeTab === 'visitors' && <VisitorPassManager />}

        {activeTab === 'logs' && <AuditLogs />}

        {activeTab === 'inspection' && <ImageInspector />}

        {activeTab === 'analytics' && <AnalyticsPanel />}
      </main>

      {/* Security Review / Quick Whitelist Modal */}
      {selectedEventForReview && (
        <SecurityAlertModal
          event={selectedEventForReview}
          onClose={() => setSelectedEventForReview(null)}
          onSubmitWhitelist={handleQuickWhitelistSubmit}
        />
      )}
    </div>
  );
}
