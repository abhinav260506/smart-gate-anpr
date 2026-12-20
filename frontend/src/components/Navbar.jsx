import React from 'react';
import { ShieldCheck, Video, Users, FileText, BarChart3, Radio, Unlock, Lock, Search, UserCheck, LogOut } from 'lucide-react';

export default function Navbar({ user, onLogout, activeTab, setActiveTab, gateStatus, onToggleGate, wsConnected }) {
  return (
    <header className="glass-panel" style={{ margin: '16px 20px', padding: '12px 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
      {/* Brand & System Title */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
        <div style={{
          background: 'linear-gradient(135deg, #06b6d4 0%, #3b82f6 100%)',
          width: '42px',
          height: '42px',
          borderRadius: '10px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          boxShadow: '0 0 16px rgba(6, 182, 212, 0.4)'
        }}>
          <ShieldCheck size={26} color="#ffffff" />
        </div>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <h1 style={{ fontFamily: 'var(--font-heading)', fontSize: '1.25rem', fontWeight: 800, letterSpacing: '0.5px' }}>
              VIGIL-GATE <span style={{ color: 'var(--color-cyan)', fontWeight: 600 }}>ANPR</span>
            </h1>
            <span style={{
              background: 'rgba(6, 182, 212, 0.15)',
              color: 'var(--color-cyan)',
              border: '1px solid rgba(6, 182, 212, 0.3)',
              fontSize: '0.7rem',
              fontWeight: 700,
              padding: '2px 8px',
              borderRadius: '12px',
              textTransform: 'uppercase'
            }}>
              Enterprise SOC
            </span>
          </div>
          <p style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
            Automated Number Plate Recognition & Gate Access Control
          </p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <nav style={{ display: 'flex', alignItems: 'center', gap: '8px', background: 'rgba(0, 0, 0, 0.25)', padding: '5px', borderRadius: '10px', border: '1px solid var(--border-subtle)' }}>
        <button
          onClick={() => setActiveTab('monitor')}
          className="btn-secondary"
          style={{
            background: activeTab === 'monitor' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
            color: activeTab === 'monitor' ? '#38bdf8' : 'var(--text-secondary)',
            borderColor: activeTab === 'monitor' ? 'rgba(56, 189, 248, 0.4)' : 'transparent'
          }}
        >
          <Video size={16} /> Live Monitor
        </button>
        <button
          onClick={() => setActiveTab('whitelist')}
          className="btn-secondary"
          style={{
            background: activeTab === 'whitelist' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
            color: activeTab === 'whitelist' ? '#38bdf8' : 'var(--text-secondary)',
            borderColor: activeTab === 'whitelist' ? 'rgba(56, 189, 248, 0.4)' : 'transparent'
          }}
        >
          <Users size={16} /> Residents
        </button>
        <button
          onClick={() => setActiveTab('visitors')}
          className="btn-secondary"
          style={{
            background: activeTab === 'visitors' ? 'rgba(245, 158, 11, 0.18)' : 'transparent',
            color: activeTab === 'visitors' ? '#fbbf24' : 'var(--text-secondary)',
            borderColor: activeTab === 'visitors' ? 'rgba(245, 158, 11, 0.4)' : 'transparent'
          }}
        >
          <UserCheck size={16} /> Visitors
        </button>
        <button
          onClick={() => setActiveTab('inspection')}
          className="btn-secondary"
          style={{
            background: activeTab === 'inspection' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
            color: activeTab === 'inspection' ? '#38bdf8' : 'var(--text-secondary)',
            borderColor: activeTab === 'inspection' ? 'rgba(56, 189, 248, 0.4)' : 'transparent'
          }}
        >
          <Search size={16} /> Inspect Image
        </button>
        <button
          onClick={() => setActiveTab('logs')}
          className="btn-secondary"
          style={{
            background: activeTab === 'logs' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
            color: activeTab === 'logs' ? '#38bdf8' : 'var(--text-secondary)',
            borderColor: activeTab === 'logs' ? 'rgba(56, 189, 248, 0.4)' : 'transparent'
          }}
        >
          <FileText size={16} /> Audit History
        </button>
        <button
          onClick={() => setActiveTab('analytics')}
          className="btn-secondary"
          style={{
            background: activeTab === 'analytics' ? 'rgba(56, 189, 248, 0.18)' : 'transparent',
            color: activeTab === 'analytics' ? '#38bdf8' : 'var(--text-secondary)',
            borderColor: activeTab === 'analytics' ? 'rgba(56, 189, 248, 0.4)' : 'transparent'
          }}
        >
          <BarChart3 size={16} /> Analytics
        </button>
      </nav>

      {/* Right Controls: Gate Arm Barrier Manual Override & Live Heartbeat */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
        {/* WebSocket Heartbeat */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.8rem', color: wsConnected ? '#34d399' : '#f87171' }}>
          <span className="pulse-indicator" style={{ color: wsConnected ? '#10b981' : '#ef4444' }}></span>
          {wsConnected ? 'AI PIPELINE LIVE' : 'CONNECTING...'}
        </div>

        {/* Barrier Arm Quick Toggle */}
        <button
          onClick={onToggleGate}
          className={gateStatus === 'OPEN' ? 'btn-success' : 'btn-danger'}
          style={{ fontSize: '0.82rem', padding: '7px 14px' }}
        >
          {gateStatus === 'OPEN' ? (
            <>
              <Unlock size={16} /> Barrier: OPEN (Hold)
            </>
          ) : (
            <>
              <Lock size={16} /> Barrier: CLOSED
            </>
          )}
        </button>

        {/* Signed-in operator */}
        {user && (
          <button onClick={onLogout} className="btn-secondary" title={`Signed in as ${user.username}. Click to sign out.`}
                  style={{ fontSize: '0.8rem', padding: '7px 12px' }}>
            <LogOut size={15} /> {user.username}
          </button>
        )}
      </div>
    </header>
  );
}
